"""Independent organization and classification, shared by Manager and export."""
import json
import uuid

import atlas as A

FAMILIES = ("geography", "morphology", "style", "context", "tags")
TYPES = ("continent", "country", "region", "territory", "island", "archipelago", "ocean", "other")


def term(c, family, kind, name):
    name = " ".join(name.split())
    key = str(uuid.uuid4())
    c.execute("INSERT OR IGNORE INTO variable VALUES(?,?,?,?,?)",
              (key, family, kind, name, name.casefold()))
    return c.execute("SELECT id FROM variable WHERE family=? AND kind=? AND normalized=?",
                     (family, kind, name.casefold())).fetchone()[0]


def migrate(c):
    import workspace as W

    if c.execute("PRAGMA user_version").fetchone()[0] == 4:
        return
    W.full_backup(c, "avant-migration-v4")
    with c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("PRAGMA user_version").fetchone()[0] == 4:
            return
        c.execute("ALTER TABLE folder ADD COLUMN display_order INTEGER NOT NULL DEFAULT 0")
        # Before v4 the Manager presented existing folders alphabetically.
        order = [row[0] for row in c.execute("SELECT id FROM folder ORDER BY name COLLATE NOCASE,rowid")]
        c.executemany("UPDATE folder SET display_order=? WHERE id=?", enumerate(order, 1))
        c.execute("""CREATE TABLE variable(
            id TEXT PRIMARY KEY, family TEXT NOT NULL, kind TEXT NOT NULL,
            name TEXT NOT NULL, normalized TEXT NOT NULL,
            UNIQUE(family,kind,normalized))""")
        c.execute("""CREATE TABLE variable_link(
            id TEXT PRIMARY KEY,
            element_id INTEGER NOT NULL REFERENCES element(id) ON DELETE CASCADE,
            variable_id TEXT NOT NULL REFERENCES variable(id) ON DELETE CASCADE,
            UNIQUE(element_id,variable_id))""")
        c.execute("CREATE INDEX variable_usage ON variable_link(variable_id)")
        c.execute("CREATE TABLE migration_review(id INTEGER PRIMARY KEY, element_id INTEGER, kind TEXT, value TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS history_boundary(id INTEGER)")
        c.execute("DELETE FROM history_boundary")
        c.execute("INSERT INTO history_boundary SELECT coalesce(max(id),0) FROM history")
        has_inheritance = c.execute(
            "SELECT 1 FROM sqlite_master WHERE name='inheritance'"
        ).fetchone()
        inherited = dict(c.execute("SELECT id,slots FROM inheritance")) if has_inheritance else {}
        aliases = {"subregion": "region", "macroregion": "region", "extra": "other"}
        links = {}
        for element, slot, kind, name in c.execute("""
            SELECT x.element_id,x.slot,l.kind,l.name
            FROM location_link x JOIN locality l ON l.id=x.locality_id
        """):
            links.setdefault(element, []).append((slot, kind, name))
        for row in c.execute("SELECT id,payload FROM element"):
            ident, payload = row
            data = json.loads(payload)
            blocked = set(json.loads(inherited.get(ident, "[]")))
            choices = links.get(ident, [])
            for slot in W.SLOTS:
                if data.get(slot) and not any(s == slot for s, _, _ in choices):
                    choices.append((slot, slot, data[slot]))
            for slot, kind, name in choices:
                kind = aliases.get(kind, kind)
                slot_mismatch = slot in W.SLOTS and kind != aliases.get(slot, slot)
                if slot in blocked or slot_mismatch or name.casefold().endswith("à préciser"):
                    c.execute(
                        "INSERT INTO migration_review(element_id,kind,value) VALUES(?,?,?)",
                        (ident, slot, name),
                    )
                elif name.strip():
                    link(c, ident, term(c, "geography", kind if kind in TYPES else "other", name))
            for family in FAMILIES[1:]:
                for name in data.get(family, []):
                    if name.strip():
                        link(c, ident, term(c, family, "", name))
        for family, name in c.execute("SELECT category,name FROM vocabulary"):
            if family in FAMILIES[1:] and name.strip():
                term(c, family, "", name)
        for verb in ("INSERT", "UPDATE", "DELETE"):
            c.execute(f"DROP TRIGGER audit_folder_{verb}")
        W.audit(c, ["folder", "variable", "variable_link", "migration_review"])
        c.execute("PRAGMA user_version=4")


def link(c, ident, variable):
    c.execute("INSERT OR IGNORE INTO variable_link VALUES(?,?,?)",
              (str(uuid.uuid4()), ident, variable))


def assign(c, ident, values):
    requested = set(values)
    known = {row[0] for row in c.execute("SELECT id FROM variable")}
    if not requested <= known:
        raise ValueError("Une variable a été supprimée ou fusionnée. Actualisez la fiche.")
    current = {row[0] for row in c.execute(
        "SELECT variable_id FROM variable_link WHERE element_id=?", (ident,))}
    for key in current - requested:
        c.execute("DELETE FROM variable_link WHERE element_id=? AND variable_id=?", (ident, key))
    for key in requested - current:
        link(c, ident, key)


def terms(c):
    return [dict(row) for row in c.execute("""
        SELECT v.id,v.family,v.kind,v.name,
        (SELECT count(*) FROM variable_link x WHERE x.variable_id=v.id) AS usage
        FROM variable v ORDER BY family,kind,name COLLATE NOCASE,id
    """)]


def operate(c, a):
    action = a["action"]
    key = a.get("id")
    if action in ("create", "edit"):
        family = a["family"]
        kind = a.get("kind", "") if family == "geography" else ""
        name = " ".join(a["name"].split())
        if not name or family not in FAMILIES or (family == "geography" and kind not in TYPES):
            raise ValueError("Nom, famille ou type de variable invalide.")
        collision = c.execute("SELECT id FROM variable WHERE family=? AND kind=? AND normalized=?",
                              (family, kind, name.casefold())).fetchone()
        if collision and collision[0] != key:
            raise ValueError("Cette variable existe déjà. Vous pouvez fusionner les deux valeurs.")
        if action == "create":
            return term(c, family, kind, name)
        if not c.execute("UPDATE variable SET family=?,kind=?,name=?,normalized=? WHERE id=?",
                         (family, kind, name, name.casefold(), key)).rowcount:
            raise ValueError("Variable introuvable.")
        return key
    if action not in ("merge", "delete"):
        raise ValueError("Action de variable inconnue.")
    if not c.execute("SELECT 1 FROM variable WHERE id=?", (key,)).fetchone():
        raise ValueError("Variable introuvable.")
    ids = [row[0] for row in c.execute("SELECT element_id FROM variable_link WHERE variable_id=?", (key,))]
    if action == "merge":
        target = a["target"]
        if key == target or not c.execute("SELECT 1 FROM variable WHERE id=?", (target,)).fetchone():
            raise ValueError("Choisissez une autre variable existante.")
        for ident in ids:
            link(c, ident, target)
    if a.get("confirmedUsage") != len(ids):
        raise ValueError("Le nombre de fiches concernées a changé. Vérifiez et confirmez à nouveau.")
    c.execute("DELETE FROM variable WHERE id=?", (key,))
    return len(ids)


def projection(c, rows):
    published = {row["id"] for row in rows}
    folders = [dict(row) for row in c.execute("""
        SELECT id,parent,name,display_order AS 'order' FROM folder
        WHERE deleted IS NULL ORDER BY display_order,rowid
    """)]
    associations = {}
    for ident, key in c.execute("SELECT element_id,variable_id FROM variable_link ORDER BY variable_id"):
        label = A.ident(ident)
        if label in published:
            associations.setdefault(label, []).append(key)
    used = {key for keys in associations.values() for key in keys}
    variables = [{k: v for k, v in t.items() if k != "usage"} for t in terms(c) if t["id"] in used]
    return dict(version=1, folders=folders, variables=variables, ficheVariables=associations,
                ficheFolders={row["id"]: row["folder_id"] for row in rows})
