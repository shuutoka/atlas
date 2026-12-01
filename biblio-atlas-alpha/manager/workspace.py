"""Manager 2. Organization, normalized geography, transactional editing and history."""

import base64
import contextlib
import csv
import io
import json
import re
import shutil
import sqlite3
import tempfile
import uuid
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import atlas as A
import project as P
import geography as G

SLOTS = ["continent", "country", "region", "subregion"]
MULTI = A.ARRAYS
TRACKED = [
    "element",
    "folder",
    "locality",
    "location_link",
    "vocabulary",
    "imports",
    "legacy",
]
KEYS = {"imports": "hash", "legacy": "element_id"}
LABELS = {
    "create": "Créer une fiche",
    "save": "Modifier une fiche",
    "bulk": "Modifier un lot",
    "delete": "Mettre à la corbeille",
    "restore": "Restaurer",
    "folder": "Organiser les dossiers",
    "locality": "Gérer les localités",
    "vocabulary": "Gérer les catégories",
    "duplicate": "Dupliquer",
    "import": "Importer",
    "replace": "Rechercher et remplacer",
    "paste": "Coller des cellules",
    "purge": "Suppression définitive",
}


def uid():
    return str(uuid.uuid4())


def full_backup(c, label="manuelle"):
    dest = P.directory("backups")
    dest.mkdir(exist_ok=True, parents=True)
    name = A.clock().replace(":", "-") + "-" + label + ".zip"
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        db = Path(tmp) / "atlas.sqlite"
        with contextlib.closing(sqlite3.connect(db)) as out:
            c.backup(out)
        stage = Path(tmp) / "complete.zip"
        with zipfile.ZipFile(stage, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(db, "atlas.sqlite")
            for f in (A.ROOT / "media").glob("*"):
                if f.is_file():
                    z.write(f, "media/" + f.name)
        final = dest / name
        stage.replace(final)
    return str(final)


def audit(c, tables):
    for table in tables:
        cols = [r[1] for r in c.execute(f"PRAGMA table_info({table})")]

        def obj(alias):
            return (
                "json_object("
                + ",".join(
                    "'"
                    + k
                    + "',"
                    + (
                        "hex(" + alias + "." + k + ")"
                        if table == "imports" and k == "original"
                        else alias + "." + k
                    )
                    for k in cols
                )
                + ")"
            )

        for verb in ["INSERT", "UPDATE", "DELETE"]:
            before = "NULL" if verb == "INSERT" else obj("old")
            after = "NULL" if verb == "DELETE" else obj("new")
            key = ("old" if verb == "DELETE" else "new") + "." + KEYS.get(table, "id")
            c.execute(f"""CREATE TRIGGER audit_{table}_{verb} AFTER {verb} ON {table}
            WHEN (SELECT action_id FROM workspace_meta WHERE id=1) IS NOT NULL
            BEGIN INSERT INTO changes(action_id,tab,row_key,before_row,after_row)
            VALUES((SELECT action_id FROM workspace_meta WHERE id=1),'{table}',{key},{before},{after}); END""")


def migrate(c):
    version = c.execute("PRAGMA user_version").fetchone()[0]
    if version > 3:
        raise ValueError("Base créée par une version plus récente du Manager.")
    if version >= 2:
        return G.migrate(c)
    full_backup(c, "avant-migration-v2")
    c.execute("BEGIN IMMEDIATE")
    try:
        for statement in (
            (A.HERE / "workspace.sql").read_text(encoding="utf8").split(";")
        ):
            if statement.strip():
                c.execute(statement)
        recover_folders(c)
        for r in c.execute("SELECT id,payload FROM element").fetchall():
            sync_locations(c, r["id"], json.loads(r["payload"]))
        for field in ["morphology", "style", "context", "tags", "kind"]:
            for r in c.execute("SELECT payload FROM element"):
                v = json.loads(r[0])[field]
                for name in v if isinstance(v, list) else [v]:
                    c.execute(
                        "INSERT OR IGNORE INTO vocabulary VALUES(?,?,?,?)",
                        (uid(), field, name, "{}"),
                    )
        # Search stays in SQLite. Large descriptions are never sent with table pages.
        expression = (
            "json_extract(new.payload,'$.name') || ' ' || new.id || ' ' || new.payload"
        )
        c.execute(
            "INSERT INTO element_fts(rowid,body) SELECT id,json_extract(payload,'$.name') || ' ' || id || ' ' || payload FROM element"
        )
        c.execute(
            f"CREATE TRIGGER search_insert AFTER INSERT ON element BEGIN INSERT INTO element_fts(rowid,body) VALUES(new.id,{expression}); END"
        )
        c.execute(
            f"CREATE TRIGGER search_update AFTER UPDATE OF payload ON element BEGIN DELETE FROM element_fts WHERE rowid=old.id; INSERT INTO element_fts(rowid,body) VALUES(new.id,{expression}); END"
        )
        c.execute(
            "CREATE TRIGGER search_delete AFTER DELETE ON element BEGIN DELETE FROM element_fts WHERE rowid=old.id; END"
        )
        audit(c, TRACKED)
        c.execute("PRAGMA user_version=2")
        c.commit()
    except Exception:
        c.rollback()
        raise

    G.migrate(c)


def descendants(c, table, key):
    return [
        r[0]
        for r in c.execute(
            f"WITH RECURSIVE t(id) AS (SELECT id FROM {table} WHERE id=? UNION SELECT f.id FROM {table} f JOIN t ON f.parent=t.id) SELECT id FROM t",
            (key,),
        )
    ]


def require(c, table, key):
    r = c.execute(f"SELECT * FROM {table} WHERE id=?", (key,)).fetchone()
    if not r:
        raise ValueError("Élément introuvable.")
    return dict(r)


def recover_folders(c, digest=None, destination=None):
    """Create actual KML folders, including empty folders; match legacy paths afterwards."""
    imports = c.execute(
        "SELECT hash,original FROM imports" + (" WHERE hash=?" if digest else ""),
        (digest,) if digest else (),
    ).fetchall()
    for imported in imports:
        try:
            root = ET.fromstring(imported["original"])
        except ET.ParseError:
            continue
        paths = {}
        origins = {}
        ordinal = 0

        def walk(node, parent, path):
            nonlocal ordinal
            for child in node:
                tag = child.tag.split("}")[-1]
                if tag == "Folder":
                    name = child.findtext("{*}name", "") or "Dossier sans nom"
                    ident = uid()
                    c.execute(
                        "INSERT INTO folder(id,parent,name) VALUES(?,?,?)",
                        (ident, parent, name),
                    )
                    next_path = path + [child.findtext("{*}name", "")]
                    paths.setdefault(tuple(next_path), ident)
                    walk(child, ident, next_path)
                elif tag == "Placemark":
                    ordinal += 1
                    origins[
                        child.get("id") or imported["hash"] + ":" + str(ordinal)
                    ] = parent
                elif tag in ["Document", "kml"]:
                    walk(child, parent, path)

        walk(root, destination, [])
        for row in c.execute(
            "SELECT element_id,payload FROM legacy WHERE import_hash=?",
            (imported["hash"],),
        ):
            legacy = json.loads(row["payload"])
            path = tuple(legacy.get("legacyGoogleEarthPath", []))
            c.execute(
                "UPDATE element SET folder_id=? WHERE id=?",
                (
                    origins.get(legacy.get("origin"), paths.get(path, destination)),
                    row["element_id"],
                ),
            )


def sync_locations(c, ident, data):
    parent = None
    for slot in SLOTS:
        value = data.get(slot, "").strip()
        old = c.execute(
            "SELECT l.* FROM location_link x JOIN locality l ON l.id=x.locality_id WHERE x.element_id=? AND x.slot=?",
            (ident, slot),
        ).fetchone()
        if old and old["name"] == value:
            parent = old["id"]
            continue
        c.execute(
            "DELETE FROM location_link WHERE element_id=? AND slot=?", (ident, slot)
        )
        if not value:
            continue
        row = c.execute(
            "SELECT id FROM locality WHERE name=? AND kind=? AND parent IS ?",
            (value, slot, parent),
        ).fetchone()
        key = row[0] if row else uid()
        if not row:
            c.execute(
                "INSERT INTO locality VALUES(?,?,?,?)", (key, parent, value, slot)
            )
        c.execute(
            "INSERT INTO location_link VALUES(?,?,?,?)", (uid(), ident, key, slot)
        )
        parent = key


def set_locations(c, ident, links):
    c.execute("DELETE FROM location_link WHERE element_id=?", (ident,))
    patch = dict.fromkeys(SLOTS, "")
    used = set()
    for link in links:
        l = require(c, "locality", link["id"])
        slot = link.get("slot", "extra")
        if slot not in SLOTS + ["extra"]:
            raise ValueError("Association géographique invalide.")
        if slot != "extra" and slot in used:
            raise ValueError("Une seule localité par champ géographique.")
        if (slot, l["id"]) in used:
            continue
        used.add((slot, l["id"]))
        if slot != "extra":
            used.add(slot)
            patch[slot] = l["name"]
        c.execute(
            "INSERT INTO location_link VALUES(?,?,?,?)", (uid(), ident, l["id"], slot)
        )
    A.save(c, A.ident(ident), patch)


def hierarchy(c, table, key, parent):
    if parent:
        r = require(c, table, parent)
        if table == "folder" and r["deleted"]:
            raise ValueError("Dossier dans la corbeille.")
        if parent in descendants(c, table, key):
            raise ValueError("Ce déplacement créerait un cycle.")


def update(c, key, patch, version=None, folder="keep", links=None, parent="keep"):
    if require(c, "element", A.num(key))["deleted"]:
        raise ValueError("Restaurez la fiche avant de la modifier.")
    A.save(c, key, patch, version)
    ident = A.num(key)
    if links is not None:
        set_locations(c, ident, links)
    elif set(patch) & set(SLOTS):
        sync_locations(c, ident, A.get(c, key))
    if folder != "keep":
        if folder and require(c, "folder", folder)["deleted"]:
            raise ValueError("Dossier supprimé.")
        c.execute("UPDATE element SET folder_id=? WHERE id=?", (folder, ident))
    if parent != "keep":
        if parent:
            target = A.get(c, parent)
            if (
                parent == key
                or target["parent_id"]
                or c.execute(
                    "SELECT 1 FROM element WHERE parent=?", (ident,)
                ).fetchone()
            ):
                raise ValueError("Parent incompatible avec les sous-édifices.")
            if require(c, "element", A.num(parent))["deleted"]:
                raise ValueError("Parent dans la corbeille.")
        c.execute(
            "UPDATE element SET parent=? WHERE id=?",
            (A.num(parent) if parent else None, ident),
        )


def detail(c, key):
    row = require(c, "element", A.num(key))
    r = A.record(row)
    r.update(folder_id=row["folder_id"], deleted=row["deleted"])
    legacy = c.execute(
        "SELECT payload FROM legacy WHERE element_id=?", (row["id"],)
    ).fetchone()
    r["legacy"] = json.loads(legacy[0]) if legacy else None
    r["locations"] = [
        dict(x)
        for x in c.execute(
            "SELECT x.locality_id id,x.slot,l.name,l.kind FROM location_link x JOIN locality l ON x.locality_id=l.id WHERE x.element_id=?",
            (row["id"],),
        )
    ]
    r["inherit"] = G.inherited(c, row["id"])
    r["geography"] = G.path_for(c, row["folder_id"])
    r["children"] = [
        {"id": A.ident(x[0]), "name": x[1]}
        for x in c.execute(
            "SELECT id,json_extract(payload,'$.name') FROM element WHERE parent=? AND deleted IS NULL",
            (row["id"],),
        )
    ]
    return r


DIAGNOSTICS = {
    "sans_nom": "trim(json_extract(e.payload,'$.name'))=''",
    "sans_description": "trim(json_extract(e.payload,'$.description'))=''",
    "sans_sources": "json_array_length(e.payload,'$.sources')=0",
    "coordonnees": "(json_extract(e.payload,'$.lat') IS NULL OR json_extract(e.payload,'$.lon') IS NULL OR abs(json_extract(e.payload,'$.lat'))>90 OR abs(json_extract(e.payload,'$.lon'))>180)",
    "identiques": """EXISTS(SELECT 1 FROM element d WHERE d.id<>e.id AND d.deleted IS NULL
 AND json_extract(d.payload,'$.lat')=json_extract(e.payload,'$.lat') AND json_extract(d.payload,'$.lon')=json_extract(e.payload,'$.lon'))""",
    "doublons": """trim(json_extract(e.payload,'$.name'))<>'' AND EXISTS(SELECT 1 FROM element d WHERE d.id<>e.id AND d.deleted IS NULL AND json_extract(d.payload,'$.name') COLLATE NOCASE=json_extract(e.payload,'$.name') COLLATE NOCASE)""",
    "localites": "NOT EXISTS(SELECT 1 FROM location_link x WHERE x.element_id=e.id)",
    "inconnus": "json_extract(e.payload,'$.status')='Inconnu'",
    "incomplets": "json_extract(e.payload,'$.incomplete')=1",
    "a_verifier": "json_extract(e.payload,'$.review')=1",
    "non_classes": "e.folder_id IS NULL",
    "orphelins": "e.parent IS NOT NULL AND NOT EXISTS(SELECT 1 FROM element p WHERE p.id=e.parent AND p.deleted IS NULL)",
    "publies": "json_extract(e.payload,'$.published')=1",
    "brouillons": "json_extract(e.payload,'$.published')=0",
}
TABLE_FIELDS = [
    "name",
    "lat",
    "lon",
    "altitude",
    "country",
    "region",
    "status",
    "kind",
    "published",
    "incomplete",
    "review",
]


def where(c, a):
    clauses = [
        "e.deleted IS NOT NULL AND e.deleted<>'purged'"
        if a.get("trash")
        else "e.deleted IS NULL"
    ]
    params = []
    folder = a.get("folder")
    if folder == "unfiled":
        clauses.append("e.folder_id IS NULL")
    elif folder:
        require(c, "folder", folder)
        if a.get("recursive", True):
            clauses.append(
                "e.folder_id IN (WITH RECURSIVE t(id) AS (SELECT ? UNION SELECT f.id FROM folder f JOIN t ON f.parent=t.id) SELECT id FROM t)"
            )
        else:
            clauses.append("e.folder_id=?")
        params.append(folder)
    if a.get("q"):
        tokens = re.findall(r"\w+", a["q"], re.UNICODE)
        if tokens:
            # VOL-000403 is a permanent ID, not two unrelated search terms.
            if re.fullmatch(r"VOL-\d+", a["q"], re.I):
                clauses.append("e.id=?")
                params.append(A.num(a["q"].upper()))
            else:
                clauses.append(
                    "(e.id IN (SELECT rowid FROM element_fts WHERE element_fts MATCH ?) OR EXISTS(SELECT 1 FROM location_link x JOIN locality l ON l.id=x.locality_id WHERE x.element_id=e.id AND l.name LIKE ?))"
                )
                params.append(" AND ".join('"' + t + '"*' for t in tokens))
                params.append("%" + a["q"] + "%")
    diagnostic = a.get("diagnostic")
    if diagnostic in DIAGNOSTICS:
        clauses.append("(" + DIAGNOSTICS[diagnostic] + ")")
    elif diagnostic == "images":
        ids = missing_images(c)
        clauses.append("e.id IN (SELECT value FROM json_each(?))")
        params.append(A.dump(ids))
    if a.get("locality"):
        clauses.append(
            "EXISTS(SELECT 1 FROM location_link x WHERE x.element_id=e.id AND x.locality_id=?)"
        )
        params.append(a["locality"])
    return " AND ".join(clauses), params


def missing_images(c):
    ids = []
    for row in c.execute(
        "SELECT id,json_extract(payload,'$.images') FROM element WHERE deleted IS NULL"
    ):
        if any(
            im.get("url", "").startswith("media/")
            and not (A.ROOT / im["url"]).is_file()
            for im in json.loads(row[1])
        ):
            ids.append(row[0])
    return ids


def query(c, a, ids_only=False):
    condition, params = where(c, a)
    sort = a.get("sort", "name")
    expression = (
        "e.updated"
        if sort == "updated"
        else "e.id"
        if sort == "id"
        else "json_extract(e.payload,'$."
        + (sort if sort in TABLE_FIELDS else "name")
        + "')"
    )
    if sort == "name":
        expression += " COLLATE NOCASE"
    order = " DESC" if a.get("descending") else " ASC"
    sql = (
        " FROM element e WHERE "
        + condition
        + " ORDER BY "
        + expression
        + order
        + ",e.id"
    )
    if ids_only:
        return [A.ident(r[0]) for r in c.execute("SELECT e.id" + sql, params)]
    columns = ["e.id", "e.parent", "e.folder_id", "e.updated", "e.deleted"] + [
        "json_extract(e.payload,'$." + k + "') AS " + k for k in TABLE_FIELDS
    ]
    total = c.execute(
        "SELECT count(*) FROM element e WHERE " + condition, params
    ).fetchone()[0]
    rows = []
    for r in c.execute(
        "SELECT " + ",".join(columns) + sql + " LIMIT ? OFFSET ?",
        params + [min(200, int(a.get("limit", 100))), max(0, int(a.get("offset", 0)))],
    ):
        row = dict(r)
        row["id"] = A.ident(row["id"])
        row["parent"] = A.ident(row["parent"]) if row["parent"] else None
        rows.append(row)
    return {"total": total, "rows": rows, "revision": revision(c)}


def revision(c):
    return c.execute("SELECT revision FROM workspace_meta").fetchone()[0]


def selection(c, a):
    ids = a.get("ids") if "ids" in a else ([a["id"]] if a.get("id") else None)
    if ids is None:
        ids = query(c, a.get("query", {}), True)
    return list(dict.fromkeys(ids))


def batch_changes(c, a):
    ids = selection(c, a)
    for key in ids:
        original = detail(c, key)
        patch = dict(a.get("patch", {}))
        if not set(patch) <= set(A.empty()):
            raise ValueError("Champ invalide.")
        for field, operation in a.get("arrays", {}).items():
            if field not in MULTI:
                raise ValueError("Champ multiple invalide.")
            values = operation["values"]
            if not isinstance(values, list) or any(
                not isinstance(x, str) for x in values
            ):
                raise ValueError("Liste de textes attendue.")
            mode = operation["mode"]
            if mode == "add":
                patch[field] = list(dict.fromkeys(original[field] + values))
            elif mode == "remove":
                patch[field] = [x for x in original[field] if x not in values]
            elif mode == "replace":
                patch[field] = values
            else:
                raise ValueError("Mode de lot invalide.")
        if a.get("replace"):
            rep = a["replace"]
            field = rep["field"]
            if field not in A.TEXT + MULTI or not rep["find"]:
                raise ValueError("Rechercher/remplacer invalide.")
            old = original[field]
            patch[field] = (
                [x.replace(rep["find"], rep["with"]) for x in old]
                if isinstance(old, list)
                else old.replace(rep["find"], rep["with"])
            )
        A.validate(dict({k: original[k] for k in A.empty()}, **patch))
        changes = {
            k: {"before": original[k], "after": v}
            for k, v in patch.items()
            if original[k] != v
        }
        if a.get("folder", "keep") != "keep" and original["folder_id"] != a["folder"]:
            changes["folder_id"] = {
                "before": original["folder_id"],
                "after": a["folder"],
            }
        if a.get("locations") is not None:
            changes["locations"] = {
                "before": original["locations"],
                "after": a["locations"],
            }
        if a.get("extra_locations") is not None:
            links = bulk_locations(original, a["extra_locations"])
            if {(x["id"], x["slot"]) for x in links} != {
                (x["id"], x["slot"]) for x in original["locations"]
            }:
                changes["locations"] = {"before": original["locations"], "after": links}
        yield key, patch, changes


def bulk_locations(original, operation):
    existing = [x["id"] for x in original["locations"] if x["slot"] == "extra"]
    values = operation["ids"]
    mode = operation["mode"]
    if mode == "add":
        values = list(dict.fromkeys(existing + values))
    elif mode == "remove":
        values = [v for v in existing if v not in values]
    elif mode != "replace":
        raise ValueError("Mode de lot invalide.")
    return [x for x in original["locations"] if x["slot"] != "extra"] + [
        {"id": v, "slot": "extra"} for v in values
    ]


def preview(c, a):
    total = 0
    examples = []
    for key, patch, changes in batch_changes(c, a):
        if changes:
            total += 1
            if len(examples) < 100:
                examples.append({"id": key, "changes": changes})
    return {"count": total, "examples": examples, "revision": revision(c)}


def info(c):
    folders = [
        dict(x)
        for x in c.execute(
            "SELECT f.*,coalesce(b.kind,'free') kind,b.locality_id FROM folder f LEFT JOIN folder_geo b ON b.id=f.id ORDER BY name COLLATE NOCASE"
        )
    ]
    counts = {
        r[0]: r[1]
        for r in c.execute(
            "SELECT folder_id,count(*) FROM element WHERE deleted IS NULL GROUP BY folder_id"
        )
    }
    byid = {f["id"]: f for f in folders}
    for f in folders:
        f["count"] = counts.get(f["id"], 0)
        f["defaults"] = json.loads(f["defaults"])
    for f in folders:
        amount = counts.get(f["id"], 0)
        parent = f["parent"]
        visited = set()
        while parent and parent not in visited:
            visited.add(parent)
            byid[parent]["count"] += amount
            parent = byid[parent]["parent"]
    return {
        "folders": folders,
        "localities": [
            dict(r) for r in c.execute("SELECT * FROM locality ORDER BY name")
        ],
        "vocabulary": [
            dict(r)
            for r in c.execute("SELECT * FROM vocabulary ORDER BY category,name")
        ],
        "revision": revision(c),
        "version": "2.0.0-alpha.2",
        "root": str(A.ROOT),
        "undo": bool(
            c.execute(
                "SELECT 1 FROM history WHERE id>(SELECT id FROM history_boundary) AND undone=0 LIMIT 1"
            ).fetchone()
        ),
        "redo": bool(
            c.execute(
                "SELECT 1 FROM history WHERE id>(SELECT id FROM history_boundary) AND undone=1 LIMIT 1"
            ).fetchone()
        ),
    }


def duplicate(c, key, folder="keep", parent="keep"):
    row = require(c, "element", A.num(key))
    r = A.record(row)
    if row["deleted"]:
        raise ValueError("Restaurez la fiche avant de la dupliquer.")
    data = {k: r[k] for k in A.empty()}
    data.update(name=(r["name"] or key) + " (copie)", published=False)
    new = A.insert(c, data, r["parent_id"] if parent == "keep" else parent)
    c.execute(
        "UPDATE element SET folder_id=? WHERE id=?",
        (row["folder_id"] if folder == "keep" else folder, A.num(new)),
    )
    for link in c.execute(
        "SELECT * FROM location_link WHERE element_id=?", (row["id"],)
    ).fetchall():
        c.execute(
            "INSERT INTO location_link VALUES(?,?,?,?)",
            (uid(), A.num(new), link["locality_id"], link["slot"]),
        )
    c.execute(
        "INSERT INTO inheritance SELECT ?,slots FROM inheritance WHERE id=?",
        (A.num(new), row["id"]),
    )
    return new


def copy_elements(c, ids, folder):
    if folder not in [None, "keep"] and require(c, "folder", folder)["deleted"]:
        raise ValueError("Dossier supprimé.")
    result = []
    mapping = {}
    # Parents before their children.
    rows = sorted((detail(c, k) for k in ids), key=lambda r: bool(r["parent_id"]))
    for r in rows:
        parent = mapping.get(r["parent_id"], r["parent_id"])
        new = duplicate(c, r["id"], folder, parent)
        mapping[r["id"]] = new
        result.append(new)
    return result


def trash(c, ids, token=None):
    token = token or uid()
    numbers = [A.num(k) for k in ids]
    # A parent and its children enter the same recoverable deletion group.
    c.execute(
        "UPDATE element SET deleted=?,updated=? WHERE deleted IS NULL AND (id IN (SELECT value FROM json_each(?)) OR parent IN (SELECT value FROM json_each(?)))",
        (token, A.clock(), A.dump(numbers), A.dump(numbers)),
    )
    return token


def folder_action(c, a):
    action = a["action"]
    key = a.get("id")
    if action == "create":
        parent = a.get("parent")
        if parent and require(c, "folder", parent)["deleted"]:
            raise ValueError("Dossier supprimé.")
        key = uid()
        c.execute(
            "INSERT INTO folder(id,parent,name,defaults) VALUES(?,?,?,?)",
            (
                key,
                parent,
                a["name"].strip() or "Nouveau dossier",
                A.dump(a.get("defaults", {})),
            ),
        )
        return key
    row = require(c, "folder", key)
    nodes = descendants(c, "folder", key)
    if action in ["rename", "move", "properties"]:
        parent = a.get("parent", row["parent"])
        hierarchy(c, "folder", key, parent)
        c.execute(
            "UPDATE folder SET name=?,parent=?,defaults=? WHERE id=?",
            (
                a.get("name", row["name"]).strip() or row["name"],
                parent,
                A.dump(a["defaults"]) if "defaults" in a else row["defaults"],
                key,
            ),
        )
    elif action == "delete":
        token = uid()
        ids = [
            A.ident(r[0])
            for r in c.execute(
                "SELECT id FROM element WHERE folder_id IN (SELECT value FROM json_each(?))",
                (A.dump(nodes),),
            )
        ]
        trash(c, ids, token)
        c.execute(
            "UPDATE folder SET deleted=? WHERE deleted IS NULL AND id IN (SELECT value FROM json_each(?))",
            (token, A.dump(nodes)),
        )
    elif action == "restore":
        token = row["deleted"]
        if not token:
            return
        # Restore ancestors necessary to make the subtree navigable.
        parent = row["parent"]
        while parent:
            p = require(c, "folder", parent)
            c.execute("UPDATE folder SET deleted=NULL WHERE id=?", (parent,))
            parent = p["parent"]
        c.execute("UPDATE folder SET deleted=NULL WHERE deleted=?", (token,))
        c.execute(
            "UPDATE element SET deleted=NULL,updated=? WHERE deleted=?",
            (A.clock(), token),
        )
    elif action in ("merge", "unpack"):
        target = a.get("target")
        hierarchy(c, "folder", key, target)
        c.execute("UPDATE element SET folder_id=? WHERE folder_id=?", (target, key))
        c.execute("UPDATE folder SET parent=? WHERE parent=?", (target, key))
        c.execute("UPDATE folder SET deleted=? WHERE id=?", (uid(), key))
    elif action == "duplicate":
        target = a.get("parent", row["parent"])
        hierarchy(c, "folder", key, target)
        mapping = {}
        pending = list(nodes)
        while pending:
            for old in pending[:]:
                r = require(c, "folder", old)
                if old != key and r["parent"] not in mapping:
                    continue
                new = uid()
                mapping[old] = new
                c.execute(
                    "INSERT INTO folder(id,parent,name,defaults) VALUES(?,?,?,?)",
                    (
                        new,
                        target if old == key else mapping[r["parent"]],
                        r["name"] + " (copie)" if old == key else r["name"],
                        r["defaults"],
                    ),
                )
                kind = c.execute(
                    "SELECT kind FROM folder_geo WHERE id=?", (old,)
                ).fetchone()
                if kind:
                    G.binding(c, new, kind[0])
                pending.remove(old)
        ids = [
            A.ident(r[0])
            for r in c.execute(
                "SELECT id FROM element WHERE deleted IS NULL AND folder_id IN (SELECT value FROM json_each(?))",
                (A.dump(nodes),),
            )
        ]
        copies = copy_elements(c, ids, None)
        for old, new in zip(
            sorted((detail(c, k) for k in ids), key=lambda r: bool(r["parent_id"])),
            copies,
        ):
            c.execute(
                "UPDATE element SET folder_id=? WHERE id=?",
                (mapping[old["folder_id"]], A.num(new)),
            )
        return mapping[key]
    else:
        raise ValueError("Action de dossier inconnue.")
    return key


def locality_action(c, a):
    action = a["action"]
    key = a.get("id")
    if "name" in a and not a["name"].strip():
        raise ValueError("Nom requis.")
    if action == "create":
        if a.get("parent"):
            require(c, "locality", a["parent"])
        key = uid()
        c.execute(
            "INSERT INTO locality VALUES(?,?,?,?)",
            (key, a.get("parent"), a["name"].strip(), a.get("kind", "other")),
        )
        return key
    row = require(c, "locality", key)
    if action in ["rename", "move"]:
        parent = a.get("parent", row["parent"])
        hierarchy(c, "locality", key, parent)
        name = a.get("name", row["name"]).strip()
        c.execute("UPDATE locality SET parent=?,name=? WHERE id=?", (parent, name, key))
        for x in c.execute(
            "SELECT * FROM location_link WHERE locality_id=?", (key,)
        ).fetchall():
            if x["slot"] in SLOTS:
                A.save(c, A.ident(x["element_id"]), {x["slot"]: name})
    elif action in ["merge", "delete"]:
        target = a.get("target")
        if action == "merge" and not target:
            raise ValueError("Destination requise.")
        if target:
            hierarchy(c, "locality", key, target)
        for x in c.execute(
            "SELECT * FROM location_link WHERE locality_id=?", (key,)
        ).fetchall():
            if target:
                c.execute(
                    "INSERT OR IGNORE INTO location_link VALUES(?,?,?,?)",
                    (uid(), x["element_id"], target, x["slot"]),
                )
            if x["slot"] in SLOTS:
                A.save(
                    c,
                    A.ident(x["element_id"]),
                    {
                        x["slot"]: require(c, "locality", target)["name"]
                        if target
                        else ""
                    },
                )
        c.execute("DELETE FROM location_link WHERE locality_id=?", (key,))
        c.execute(
            "UPDATE locality SET parent=? WHERE parent=?",
            (target or row["parent"], key),
        )
        c.execute("DELETE FROM locality WHERE id=?", (key,))
    else:
        raise ValueError("Action géographique inconnue.")
    return key


def vocabulary_action(c, a):
    action = a["action"]
    key = a.get("id")
    if action == "create":
        category = a["category"]
        if category not in ["morphology", "style", "context", "tags", "kind", "source"]:
            raise ValueError("Catégorie invalide.")
        data = a.get("data", {})
        if category == "kind" and data.get("base") not in A.KINDS:
            raise ValueError("Choisir un pictogramme de base.")
        key = uid()
        c.execute(
            "INSERT INTO vocabulary VALUES(?,?,?,?)",
            (key, category, a["name"], A.dump(data)),
        )
        return key
    row = require(c, "vocabulary", key)
    category = row["category"]
    if category == "kind" and row["name"] in A.KINDS:
        raise ValueError("Les pictogrammes de référence sont conservés.")
    new = a.get("name") if action == "rename" else None
    if action == "merge":
        dest = require(c, "vocabulary", a["target"])
        if dest["category"] != category:
            raise ValueError("Catégories différentes.")
        new = dest["name"]
    if category in MULTI:
        for r in c.execute("SELECT id,payload FROM element").fetchall():
            values = json.loads(r["payload"])[category]
            if row["name"] in values:
                A.save(
                    c,
                    A.ident(r["id"]),
                    {
                        category: list(
                            dict.fromkeys(
                                new if v == row["name"] else v
                                for v in values
                                if v != row["name"] or new
                            )
                        )
                    },
                )
    if action == "rename":
        c.execute(
            "UPDATE vocabulary SET name=?,data=? WHERE id=?",
            (new, A.dump(a["data"]) if "data" in a else row["data"], key),
        )
    elif action in ["merge", "delete"]:
        c.execute("DELETE FROM vocabulary WHERE id=?", (key,))
    else:
        raise ValueError("Action de catégorie inconnue.")
    return key


def replay(c, redo):
    row = c.execute(
        "SELECT * FROM history WHERE id>(SELECT id FROM history_boundary) AND undone=? ORDER BY id "
        + ("ASC" if redo else "DESC")
        + " LIMIT 1",
        (1 if redo else 0,),
    ).fetchone()
    if not row:
        raise ValueError("Aucune action disponible.")
    c.execute("PRAGMA defer_foreign_keys=ON")
    changes = c.execute(
        "SELECT * FROM changes WHERE action_id=? ORDER BY id "
        + ("ASC" if redo else "DESC"),
        (row["id"],),
    ).fetchall()
    c.execute("UPDATE workspace_meta SET action_id=NULL,replay=1")
    for change in changes:
        data = (
            json.loads(change["after_row"] if redo else change["before_row"])
            if (change["after_row"] if redo else change["before_row"])
            else None
        )
        table = change["tab"]
        if data:
            if table == "imports":
                data["original"] = bytes.fromhex(data["original"])
            columns = list(data)
            c.execute(
                f"INSERT INTO {table}({','.join(columns)}) VALUES({','.join('?' for _ in columns)}) ON CONFLICT({KEYS.get(table, 'id')}) DO UPDATE SET "
                + ",".join(
                    k + "=excluded." + k for k in columns if k != KEYS.get(table, "id")
                ),
                list(data.values()),
            )
        else:
            c.execute(
                f"DELETE FROM {table} WHERE {KEYS.get(table, 'id')}=?",
                (change["row_key"],),
            )
    c.execute("UPDATE history SET undone=? WHERE id=?", (0 if redo else 1, row["id"]))
    c.execute("UPDATE workspace_meta SET revision=revision+1,replay=0")
    return row["label"]


def dispatch(c, a, legacy_dispatch):
    cmd = a["cmd"]
    if cmd == "save_site":
        local = dispatch(c, dict(a, cmd="save"), legacy_dispatch)
        c.commit()
        config = P.settings()
        result = P.sync(c) if config["repo"] and config["onSave"] else None
        return {"local": local, "sync": result}
    if cmd == "settings":
        return dict(P.settings(), activeDatabase=str(A.DB_PATH))
    if cmd == "set_settings":
        return P.configure(a["values"])
    if cmd == "appearance":
        return P.appearance(a["values"])
    if cmd == "detect":
        return P.detect(a["repo"])
    if cmd == "verify":
        return str(P.check(a["values"]))
    if cmd == "browse":
        return P.pick(a.get("path", ""), a.get("file", False))
    if cmd == "sync":
        return P.sync(c)
    if cmd == "status":
        return P.status(c, include_git=a.get("git", False))
    if cmd == "info":
        return info(c)
    if cmd == "query":
        return query(c, a)
    if cmd == "ids":
        return query(c, a, True)
    if cmd == "detail":
        return detail(c, a["id"])
    if cmd == "preview":
        return preview(c, a)
    if cmd == "diagnostics":
        result = {
            k: c.execute(
                "SELECT count(*) FROM element e WHERE deleted IS NULL AND (" + v + ")"
            ).fetchone()[0]
            for k, v in DIAGNOSTICS.items()
        }
        result["images"] = len(missing_images(c))
        return result
    if cmd == "history":
        if a.get("id"):
            return [
                dict(r)
                for r in c.execute(
                    "SELECT DISTINCT h.* FROM history h JOIN changes x ON x.action_id=h.id WHERE x.tab='element' AND x.row_key=? ORDER BY h.id DESC LIMIT 200",
                    (str(A.num(a["id"])),),
                )
            ]
        return [
            dict(r)
            for r in c.execute("SELECT * FROM history ORDER BY id DESC LIMIT 200")
        ]
    if cmd == "history_detail":
        return [
            dict(r)
            for r in c.execute(
                "SELECT tab,row_key,before_row,after_row FROM changes WHERE action_id=? LIMIT 500",
                (a["id"],),
            )
        ]
    if cmd == "backups":
        return [
            {"name": f.name, "size": f.stat().st_size}
            for f in sorted(P.directory("backups").glob("*.zip"), reverse=True)
        ]
    if cmd == "backup":
        return full_backup(c)
    if cmd == "restore_backup":
        return restore_backup(c, a)
    if cmd == "export":
        return A.export(c)
    if cmd == "export_selection":
        return export_selection(c, a)
    if cmd == "reports":
        return legacy_dispatch(c, a)
    if cmd == "import_preview":
        raw = base64.b64decode(a["raw"], validate=True)
        with contextlib.closing(sqlite3.connect(":memory:")) as sandbox:
            sandbox.row_factory = sqlite3.Row
            c.backup(sandbox)
            before = sandbox.execute("SELECT max(id) FROM element").fetchone()[0] or 0
            report = import_data(sandbox, a, raw)
            examples = [
                dict(r)
                for r in sandbox.execute(
                    "SELECT id,json_extract(payload,'$.name') name,json_extract(payload,'$.lat') lat,json_extract(payload,'$.lon') lon FROM element WHERE id>? LIMIT 100",
                    (before,),
                )
            ]
            return {"report": report, "examples": examples, "revision": revision(c)}
    if cmd == "media":
        return legacy_dispatch(c, a)
    if cmd == "list":
        return query(c, {"limit": 200})["rows"]
    P.backups_before(c, a)
    c.execute("BEGIN IMMEDIATE")
    if "revision" in a and a["revision"] != revision(c):
        raise ValueError("La base a changé. Actualisez l’aperçu avant validation.")
    if cmd in ["undo", "redo"]:
        return replay(c, cmd == "redo")
    c.execute(
        "DELETE FROM history WHERE id>(SELECT id FROM history_boundary) AND undone=1"
    )
    action = c.execute(
        "INSERT INTO history(label,created) VALUES(?,?)",
        (LABELS.get(cmd, cmd), A.clock()),
    ).lastrowid
    c.execute("UPDATE workspace_meta SET action_id=?", (action,))
    result = mutate(c, a)
    G.after(c, a, result, action)
    c.execute("UPDATE workspace_meta SET action_id=NULL,revision=revision+1")
    if cmd == "purge":
        c.execute("DELETE FROM history")
    return result


def import_data(c, a, raw):
    before = c.execute("SELECT max(id) FROM element").fetchone()[0] or 0
    name = a.get("name", "import.kml")
    report = (
        A.import_table(c, raw, name)
        if name.lower().endswith((".json", ".geojson", ".csv"))
        else A.import_kml(c, raw)
    )
    if report.get("alreadyImported"):
        return report
    digest = __import__("hashlib").sha256(raw).hexdigest()
    if name.lower().endswith(".kml"):
        recover_folders(c, digest, a.get("folder"))
    else:
        c.execute(
            "UPDATE element SET folder_id=? WHERE id>?", (a.get("folder"), before)
        )
    for r in c.execute(
        "SELECT id,payload FROM element WHERE id>?", (before,)
    ).fetchall():
        sync_locations(c, r["id"], json.loads(r["payload"]))
    return report


def mutate(c, a):
    cmd = a["cmd"]
    if cmd == "folder":
        return folder_action(c, a)
    if cmd == "locality":
        return G.edit_locality(c, a)
    if cmd == "vocabulary":
        return vocabulary_action(c, a)
    if cmd == "import":
        return import_data(c, a, base64.b64decode(a["raw"], validate=True))
    if cmd == "create":
        defaults = {}
        if a.get("folder"):
            f = require(c, "folder", a["folder"])
            if f["deleted"]:
                raise ValueError("Dossier supprimé.")
            defaults = json.loads(f["defaults"])
        data = dict(
            A.empty(),
            **{
                k: v
                for k, v in (defaults | a.get("data", {})).items()
                if k in A.empty()
            },
        )
        key = A.insert(c, data, a.get("parent"))
        update(c, key, {}, folder=a.get("folder"), links=a.get("locations"))
        if a.get("locations") is None:
            sync_locations(c, A.num(key), data)
        return key
    if cmd == "save":
        update(
            c,
            a["id"],
            a["data"],
            a.get("updated"),
            a.get("folder", "keep"),
            a.get("locations"),
            a.get("parent", "keep"),
        )
        return a["id"]
    if cmd == "duplicate":
        return copy_elements(c, selection(c, a) or [a["id"]], a.get("folder", "keep"))
    if cmd in ["bulk", "replace"]:
        count = 0
        for key, patch, changes in batch_changes(c, a):
            if changes:
                update(
                    c,
                    key,
                    patch,
                    folder=a.get("folder", "keep"),
                    links=a.get("locations"),
                )
                if a.get("extra_locations") is not None:
                    set_locations(
                        c,
                        A.num(key),
                        bulk_locations(detail(c, key), a["extra_locations"]),
                    )
                count += 1
        return count
    if cmd == "delete":
        ids = a.get("ids") or [a["id"]]
        for key in ids:
            require(c, "element", A.num(key))
        trash(c, ids)
        return len(ids)
    if cmd == "restore":
        for key in a["ids"]:
            r = require(c, "element", A.num(key))
            if r["deleted"] == "purged":
                raise ValueError("Fiche supprimée définitivement.")
            if r["folder_id"] and require(c, "folder", r["folder_id"])["deleted"]:
                folder_action(c, {"id": r["folder_id"], "action": "restore"})
            c.execute(
                "UPDATE element SET deleted=NULL,updated=? WHERE deleted=?",
                (A.clock(), r["deleted"]),
            )
            if r["parent"]:
                c.execute("UPDATE element SET deleted=NULL WHERE id=?", (r["parent"],))
        return len(a["ids"])
    if cmd == "purge":
        if a.get("confirm") != "SUPPRIMER":
            raise ValueError("Confirmation requise.")
        for key in a["ids"]:
            r = require(c, "element", A.num(key))
            if not r["deleted"]:
                raise ValueError("Passez d’abord par la corbeille.")
            if c.execute("SELECT 1 FROM element WHERE parent=?", (r["id"],)).fetchone():
                raise ValueError(
                    "Supprimez définitivement les sous-édifices en premier."
                )
            # Reserve the permanent identifier; remove live data. Archives remain unchanged.
            c.execute("DELETE FROM legacy WHERE element_id=?", (r["id"],))
            c.execute(
                "UPDATE element SET payload=?,origin=NULL,parent=NULL,folder_id=NULL,updated=? WHERE id=?",
                (A.dump(A.empty()), A.clock(), r["id"]),
            )
            c.execute("DELETE FROM location_link WHERE element_id=?", (r["id"],))
            c.execute("UPDATE element SET deleted='purged' WHERE id=?", (r["id"],))
        return len(a["ids"])
    if cmd == "paste":
        count = 0
        for cell in a["cells"]:
            field = cell["field"]
            if field not in TABLE_FIELDS:
                raise ValueError("Colonne non modifiable.")
            update(c, cell["id"], {field: cell["value"]})
            count += 1
        return count
    raise ValueError("Commande inconnue.")


def restore_backup(c, a):
    previous_revision = revision(c)
    name = Path(a["name"]).name
    path = P.directory("backups") / name
    if a.get("confirm") != "RESTAURER":
        raise ValueError("Confirmation requise.")
    if not path.is_file():
        raise ValueError("Sauvegarde introuvable.")
    with tempfile.TemporaryDirectory(dir=A.ROOT) as tmp:
        with zipfile.ZipFile(path) as z:
            z.extract("atlas.sqlite", tmp)
            for n in z.namelist():
                if re.fullmatch(r"media/[a-f0-9]{64}\.(png|jpg|jpeg|webp|gif)", n):
                    dest = Path(tmp) / n
                    dest.parent.mkdir(exist_ok=True)
                    dest.write_bytes(z.read(n))
        with contextlib.closing(sqlite3.connect(Path(tmp) / "atlas.sqlite")) as source:
            if source.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Archive endommagée.")
            if source.execute("PRAGMA user_version").fetchone()[0] not in [1, 2, 3]:
                raise ValueError("Version incompatible.")
            if source.execute("PRAGMA foreign_key_check").fetchall():
                raise ValueError("Relations invalides dans cette archive.")
            full_backup(c, "avant-restauration")
            source.backup(c)
        migrate(c)
        c.execute(
            "UPDATE workspace_meta SET revision=?",
            (max(previous_revision, revision(c)) + 1,),
        )
        (A.ROOT / "media").mkdir(exist_ok=True)
        for f in (Path(tmp) / "media").glob("*"):
            shutil.copy2(f, A.ROOT / "media" / f.name)
    return True


def export_selection(c, a):
    ids = selection(c, a)
    rows = [detail(c, k) for k in ids]
    kind = a.get("format", "csv")
    if kind in ["csv", "tsv"]:
        f = io.StringIO()
        columns = ["id"] + TABLE_FIELDS + ["updated"]
        if kind == "tsv":
            columns = [
                k
                for k in a.get("columns", TABLE_FIELDS)
                if k in TABLE_FIELDS + ["id", "updated"]
            ]
        w = csv.DictWriter(
            f,
            fieldnames=columns,
            extrasaction="ignore",
            delimiter=";" if kind == "csv" else "\t",
        )
        if kind == "csv":
            w.writeheader()
        w.writerows(rows)
        return {
            "name": "selection." + kind,
            "text": ("\ufeff" if kind == "csv" else "") + f.getvalue(),
        }
    if kind == "json":
        return {
            "name": "selection.json",
            "text": json.dumps(rows, ensure_ascii=False, indent=2),
        }
    raise ValueError("Format invalide.")
