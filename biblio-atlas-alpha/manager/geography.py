"""Typed folders, explicit exceptions and inherited public geography."""

import json
from pathlib import Path
import atlas as A

SLOTS = ("continent", "country", "region", "subregion")
KINDS = (
    *SLOTS,
    "macroregion",
    "territory",
    "island",
    "archipelago",
    "massif",
    "complex",
    "other",
    "free",
)


def path_for(c, folder):
    if not folder:
        return []
    return [
        dict(r)
        for r in c.execute(
            """WITH RECURSIVE tree(id,parent,name,depth) AS (
        SELECT id,parent,name,0 FROM folder WHERE id=? UNION ALL
        SELECT f.id,f.parent,f.name,t.depth+1 FROM folder f JOIN tree t ON t.parent=f.id)
        SELECT tree.id,tree.name,b.kind,b.locality_id FROM tree JOIN folder_geo b ON b.id=tree.id ORDER BY depth DESC""",
            (folder,),
        )
    ]


def geography(path):
    return {f["kind"]: f for f in path if f["kind"] in SLOTS}


def binding(c, folder, kind, existing=None):
    import workspace as W

    old = c.execute("SELECT * FROM folder_geo WHERE id=?", (folder,)).fetchone()
    if kind not in KINDS:
        raise ValueError("Type géographique invalide.")
    if kind == "free":
        c.execute("DELETE FROM folder_geo WHERE id=?", (folder,))
        return
    f = W.require(c, "folder", folder)
    parent = path_for(c, f["parent"])
    parent_id = parent[-1]["locality_id"] if parent else None
    if old:
        loc = old["locality_id"]
        # Explicit references to the same locality follow its rename too.
        row = W.require(c, "locality", loc)
        if row["name"] != f["name"] or row["parent"] != parent_id:
            W.locality_action(
                c, dict(action="rename", id=loc, name=f["name"], parent=parent_id)
            )
        c.execute("UPDATE locality SET kind=? WHERE id=?", (kind, loc))
        c.execute("UPDATE folder_geo SET kind=? WHERE id=?", (kind, folder))
    else:
        loc = existing or W.uid()
        if not existing:
            c.execute(
                "INSERT INTO locality VALUES(?,?,?,?)",
                (loc, parent_id, f["name"], kind),
            )
        c.execute("INSERT INTO folder_geo VALUES(?,?,?)", (folder, kind, loc))


def migrate(c):
    import workspace as W

    if c.execute("PRAGMA user_version").fetchone()[0] == 3:
        return
    W.full_backup(c, "avant-migration-v3")
    with c:
        c.execute("BEGIN IMMEDIATE")
        c.execute(
            "CREATE TABLE folder_geo(id TEXT PRIMARY KEY REFERENCES folder(id) ON DELETE CASCADE,kind TEXT NOT NULL,locality_id TEXT UNIQUE REFERENCES locality(id) DEFERRABLE INITIALLY DEFERRED)"
        )
        c.execute(
            "CREATE TABLE inheritance(id INTEGER PRIMARY KEY REFERENCES element(id) ON DELETE CASCADE,slots TEXT NOT NULL)"
        )
        c.execute("CREATE TABLE history_boundary(id INTEGER)")
        c.execute(
            "INSERT INTO history_boundary SELECT coalesce(max(id),0) FROM history"
        )
        localities = [dict(x) for x in c.execute("SELECT * FROM locality")]
        folders = [
            dict(x)
            for x in c.execute(
                "SELECT * FROM folder WHERE deleted IS NULL ORDER BY rowid"
            )
        ]
        used = {}
        aliases = {"usa": "états-unis", "irelande": "irlande"}
        for f in folders:
            name = f["name"].casefold()
            candidates = [
                l for l in localities if l["name"].casefold() == aliases.get(name, name)
            ]
            available = [l for l in candidates if l["id"] not in used]
            if len(available) > 1:
                ancestors = {x["locality_id"] for x in path_for(c, f["parent"])}
                available = [l for l in available if l["parent"] in ancestors]
            if len(available) == 1:
                l = available[0]
                binding(c, f["id"], l["kind"], l["id"])
                used[l["id"]] = f["id"]
            elif name.startswith("europe ") and f["parent"]:
                binding(c, f["id"], "macroregion")

        # Make localities created in the previous independent manager reachable from the tree.
        def add(l, ancestors):
            if l["id"] in used:
                return used[l["id"]]
            if l["id"] in ancestors:
                raise ValueError("Cycle dans les localités existantes.")
            parent = next((x for x in localities if x["id"] == l["parent"]), None)
            p = add(parent, ancestors | {l["id"]}) if parent else None
            folder = W.folder_action(c, dict(action="create", name=l["name"], parent=p))
            binding(c, folder, l["kind"] if l["kind"] in KINDS else "other", l["id"])
            used[l["id"]] = folder
            return folder

        for l in localities:
            add(l, set())
        for row in c.execute(
            "SELECT e.id,e.folder_id,e.payload,e.created,e.updated,l.payload AS legacy FROM element e LEFT JOIN legacy l ON l.element_id=e.id"
        ):
            data = json.loads(row["payload"])
            tree = geography(path_for(c, row["folder_id"]))
            original = (
                A.geo(json.loads(row["legacy"]).get("legacyGoogleEarthPath") or [""])
                if row["legacy"]
                else {}
            )
            # Never overwrite existing values during migration. Only verifiable import-derived matches follow later moves.
            slots = [
                s
                for s in SLOTS
                if (not data[s] and s not in tree)
                or (
                    row["created"] == row["updated"]
                    and tree.get(s, {}).get("name") == data[s] == original.get(s)
                )
            ]
            c.execute("INSERT INTO inheritance VALUES(?,?)", (row["id"], A.dump(slots)))
        W.audit(c, ["folder_geo", "inheritance"])
        c.execute("PRAGMA user_version=3")


def inherited(c, i):
    row = c.execute("SELECT slots FROM inheritance WHERE id=?", (i,)).fetchone()
    return json.loads(row[0]) if row else []


def apply(c, i, slots):
    import workspace as W

    r = W.require(c, "element", i)
    if r["deleted"]:
        return
    values = json.loads(r["payload"])
    tree = geography(path_for(c, r["folder_id"]))
    patch = {}
    for s in slots:
        target = tree.get(s)
        desired = target["name"] if target else ""
        if values[s] != desired:
            patch[s] = desired
        loc = target["locality_id"] if target else None
        before = c.execute(
            "SELECT locality_id FROM location_link WHERE element_id=? AND slot=?",
            (i, s),
        ).fetchone()
        if (before[0] if before else None) != loc:
            c.execute("DELETE FROM location_link WHERE element_id=? AND slot=?", (i, s))
            if loc:
                c.execute(
                    "INSERT INTO location_link VALUES(?,?,?,?)", (W.uid(), i, loc, s)
                )
    if patch:
        A.save(c, A.ident(i), patch)
    if (
        slots != inherited(c, i)
        or not c.execute("SELECT id FROM inheritance WHERE id=?", (i,)).fetchone()
    ):
        c.execute(
            "INSERT INTO inheritance VALUES(?,?) ON CONFLICT(id) DO UPDATE SET slots=excluded.slots",
            (i, A.dump(slots)),
        )


def edit_locality(c, a):
    import workspace as W

    def linked_folder(key):
        row = c.execute(
            "SELECT id FROM folder_geo WHERE locality_id=?", (key,)
        ).fetchone()
        return row[0] if row else None

    action = a["action"]
    key = a.get("id")
    folder = linked_folder(key)
    parent = linked_folder(a.get("parent"))
    if action == "create":
        key = W.locality_action(c, a)
        f = W.folder_action(c, dict(action="create", name=a["name"], parent=parent))
        binding(c, f, a.get("kind", "other"), key)
    elif folder and action in ("rename", "move"):
        f = W.require(c, "folder", folder)
        W.folder_action(
            c,
            dict(
                action="properties",
                id=folder,
                name=a.get("name", f["name"]),
                parent=parent if "parent" in a else f["parent"],
            ),
        )
    elif folder and action in ("merge", "delete"):
        f = W.require(c, "folder", folder)
        W.folder_action(
            c,
            dict(
                action="unpack",
                id=folder,
                target=linked_folder(a.get("target")) or f["parent"],
            ),
        )
        c.execute("DELETE FROM folder_geo WHERE id=?", (folder,))
        W.locality_action(c, a)
    else:
        W.locality_action(c, a)
    return key


def after(c, a, result, action_id):
    import workspace as W

    cmd = a["cmd"]
    if cmd == "folder":
        if "kind" in a:
            binding(c, result, a["kind"])
        if a["action"] == "merge":
            pair = c.execute(
                "SELECT a.locality_id,b.locality_id FROM folder_geo a JOIN folder_geo b ON b.id=? WHERE a.id=?",
                (a["target"], result),
            ).fetchone()
            if pair:
                c.execute("DELETE FROM folder_geo WHERE id=?", (result,))
                W.locality_action(c, dict(action="merge", id=pair[0], target=pair[1]))
    if cmd in ("folder", "locality"):
        branches = {
            r[0]
            for r in c.execute(
                "SELECT DISTINCT row_key FROM changes WHERE action_id=? AND tab='folder'",
                (action_id,),
            )
        }
        affected = {
            key for branch in branches for key in W.descendants(c, "folder", branch)
        }
        for key in affected:
            x = c.execute(
                "SELECT b.kind FROM folder_geo b JOIN folder f ON f.id=b.id WHERE b.id=? AND f.deleted IS NULL",
                (key,),
            ).fetchone()
            if x:
                binding(c, key, x[0])
    changed = list(
        c.execute(
            "SELECT DISTINCT tab,row_key FROM changes WHERE action_id=? AND tab IN ('folder','element')",
            (action_id,),
        )
    )
    ids = set()
    for tab, key in changed:
        if tab == "folder":
            nodes = W.descendants(c, "folder", key)
            for x in c.execute(
                "SELECT id FROM element WHERE folder_id IN (SELECT value FROM json_each(?))",
                (A.dump(nodes),),
            ):
                ids.add(x[0])
        else:
            ids.add(int(key))
    for i in ids:
        r = c.execute("SELECT payload FROM element WHERE id=?", (i,)).fetchone()
        if not r:
            continue
        d = json.loads(r[0])
        mask = inherited(c, i)
        if not c.execute("SELECT 1 FROM inheritance WHERE id=?", (i,)).fetchone():
            mask = [s for s in SLOTS if not d[s]]
        if cmd == "save" and "inherit" in a:
            if not set(a["inherit"]) <= set(SLOTS):
                raise ValueError("Champ géographique invalide.")
            mask = list(a["inherit"])
        else:
            patch = a.get("patch", a.get("data", {}))
            explicit = (
                set(patch) & set(SLOTS)
                if cmd in ("bulk", "replace", "save", "create")
                else set()
            )
            if a.get("replace"):
                explicit.add(a["replace"]["field"])
            if cmd == "paste":
                explicit = {v["field"] for v in a["cells"] if A.num(v["id"]) == i}
            mask = [s for s in mask if s not in explicit]
        apply(c, i, mask)


def public_paths(c, rows):
    cache = {}
    result = {}
    for r in rows:
        folder = r.get("folder_id")
        if folder not in cache:
            cache[folder] = [dict(x) for x in c.execute("""
                WITH RECURSIVE tree(id,parent,name,depth) AS (
                    SELECT id,parent,name,0 FROM folder WHERE id=? UNION ALL
                    SELECT f.id,f.parent,f.name,t.depth+1 FROM folder f JOIN tree t ON t.parent=f.id)
                SELECT tree.id,tree.name,coalesce(b.kind,'free') kind FROM tree
                LEFT JOIN folder_geo b ON b.id=tree.id ORDER BY depth DESC""",(folder,))]
        result[r["id"]] = cache[folder]
    return result
