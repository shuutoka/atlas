"""Isolated regression suite: seed migration, journal, organization and restore."""

import base64
import contextlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile


def run():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["BIBLIO_ATLAS_HOME"] = tmp
        import atlas as A
        from server import dispatch
        from workspace import TRACKED

        with contextlib.closing(A.connect()) as db:

            def op(cmd, **args):
                with db:
                    result = dispatch(db, {"cmd": cmd, **args})
                assert not db.execute("PRAGMA foreign_key_check").fetchall()
                return result

            def rejected(cmd, **args):
                try:
                    op(cmd, **args)
                except (ValueError, sqlite3.IntegrityError):
                    return
                raise AssertionError("Invalid operation accepted: " + cmd)

            def snapshot():
                return {
                    t: [dict(r) for r in db.execute(f"SELECT * FROM {t} ORDER BY 1")]
                    for t in TRACKED
                }

            def reversible(cmd, **args):
                before = snapshot()
                result = op(cmd, **args)
                after = snapshot()
                op("undo")
                assert snapshot() == before, ("undo", cmd)
                op("redo")
                assert snapshot() == after, ("redo", cmd)
                return result

            assert op("query")["total"] == 699
            assert len(op("info")["folders"]) == 93
            assert len(op("info")["localities"]) == 84
            original = snapshot()
            # Full legacy bytes are checked by check_release; here check reopen migration idempotence.
            with contextlib.closing(A.connect()) as second:
                assert (
                    second.execute("SELECT count(*) FROM element").fetchone()[0] == 699
                )
            assert snapshot() == original
            root = reversible(
                "folder", action="create", name="Essais", defaults={"country": "France"}
            )
            branch = reversible("folder", action="create", name="Groupe", parent=root)
            leaf = reversible(
                "folder", action="create", name="Sous-groupe", parent=branch
            )
            rejected("folder", action="move", id=root, parent=leaf)
            first = reversible(
                "create", folder=root, data={"name": "Essai", "lat": 40, "lon": 5}
            )
            assert op("detail", id=first)["country"] == "France"
            second = reversible(
                "create", folder=leaf, data={"name": "Essai bis", "lat": 41, "lon": 6}
            )
            child = reversible(
                "create",
                parent=first,
                folder=leaf,
                data={"name": "Crater", "lat": 40, "lon": 5},
            )
            loc = reversible(
                "locality", action="create", name="Île témoin", kind="island"
            )
            dest = reversible(
                "locality", action="create", name="Archipel témoin", kind="archipelago"
            )
            args = dict(
                ids=[first, second],
                patch={"status": "Dormant"},
                extra_locations={"mode": "add", "ids": [loc]},
                arrays={"tags": {"mode": "add", "values": ["révision"]}},
            )
            preview = op("preview", **args)
            assert preview["count"] == 2
            reversible("bulk", **args, revision=preview["revision"])
            rejected("bulk", **args, revision=preview["revision"])
            assert {first, second} <= set(op("ids", q="Île témoin"))
            reversible("locality", action="rename", id=loc, name="Île renommée")
            assert op("query", q="Île renommée")["total"] == 2
            reversible("locality", action="merge", id=loc, target=dest)
            assert op("query", locality=dest)["total"] == 2
            reversible("locality", action="delete", id=dest)
            assert op("query", q="Essai")["total"] >= 2
            country = next(
                x for x in op("detail", id=first)["locations"] if x["slot"] == "country"
            )
            reversible(
                "locality", action="rename", id=country["id"], name="France renommée"
            )
            assert op("detail", id=first)["country"] == "France renommée"
            reversible("folder", action="move", id=branch, parent=None)
            assert op("query", folder=branch)["total"] == 2
            reversible("bulk", ids=[first, second], folder=branch)
            assert op("query", folder=branch)["total"] == 3
            before = snapshot()
            rejected(
                "bulk",
                ids=[first, "VOL-99999999"],
                patch={"country": "Perte interdite"},
            )
            assert snapshot() == before
            rejected(
                "paste",
                cells=[
                    {"id": first, "field": "name", "value": "Rollback"},
                    {"id": second, "field": "lat", "value": 100},
                ],
            )
            assert snapshot() == before
            old = op("detail", id=first)["updated"]
            reversible(
                "save", id=first, updated=old, data={"description": "Texte recherché"}
            )
            rejected("save", id=first, updated=old, data={"name": "Périmé"})
            reversible(
                "replace",
                ids=[first],
                replace={
                    "field": "description",
                    "find": "recherché",
                    "with": "remplacé",
                },
            )
            assert op("query", q="remplacé")["total"] == 1
            copies = reversible("duplicate", ids=[first, child])
            assert (
                len(copies) == 2
                and op("detail", id=copies[1])["parent_id"] == copies[0]
            )
            cloned = reversible("folder", action="duplicate", id=branch)
            assert op("query", folder=cloned)["total"] >= 3
            reversible("folder", action="merge", id=cloned, target=root)
            reversible("folder", action="delete", id=branch)
            assert op("query", trash=True)["total"] >= 3
            reversible("folder", action="restore", id=branch)
            reversible("delete", ids=[first])
            assert op("detail", id=child)["deleted"]
            reversible("restore", ids=[first])
            assert op("detail", id=child)["deleted"] is None
            term = reversible(
                "vocabulary", action="create", category="tags", name="révision"
            )
            reversible("vocabulary", action="rename", id=term, name="vérifié")
            assert "vérifié" in op("detail", id=first)["tags"]
            term2 = reversible(
                "vocabulary", action="create", category="tags", name="relire"
            )
            reversible("vocabulary", action="merge", id=term, target=term2)
            assert "relire" in op("detail", id=first)["tags"]
            reversible("vocabulary", action="delete", id=term2)
            kml = b"""<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Folder><name>Test KML</name><Folder><name>Vide</name></Folder><Placemark><name>Import journal</name><description>Original</description><Point><coordinates>9,43,12</coordinates></Point></Placemark></Folder></Document></kml>"""
            raw = base64.b64encode(kml).decode()
            before = snapshot()
            p = op("import_preview", name="test.kml", raw=raw, folder=root)
            assert p["report"]["inserted"] == 1 and snapshot() == before
            reversible("import", name="test.kml", raw=raw, folder=root)
            assert op("import_preview", name="test.kml", raw=raw)["report"][
                "alreadyImported"
            ]
            # Undo and abandon redo then import again: source hash must not prevent reimport.
            op("undo")
            op("create", data={"name": "Branche nouvelle"})
            assert (
                op("import_preview", name="test.kml", raw=raw)["report"]["inserted"]
                == 1
            )
            op("import", name="test.kml", raw=raw)
            assert (
                db.execute(
                    "SELECT original FROM imports WHERE original=?", (kml,)
                ).fetchone()[0]
                == kml
            )
            png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jXxkAAAAASUVORK5CYII="
            media = op("media", raw=png)
            op(
                "save",
                id=first,
                data={"published": True, "images": [{"url": media}], "notes": "PRIVÉ"},
            )
            public = Path(op("export")) / "volcans/fiches" / (first + ".json")
            assert public.exists() and "PRIVÉ" not in public.read_text()
            op("delete", ids=[first])
            assert not (
                Path(op("export")) / "volcans/fiches" / (first + ".json")
            ).exists()
            op("restore", ids=[first])
            archive = op("backup")
            before = snapshot()
            op("save", id=first, data={"name": "À restaurer"})
            (A.ROOT / media).unlink()
            op("restore_backup", name=Path(archive).name, confirm="RESTAURER")
            assert snapshot() == before and (A.ROOT / media).is_file()
            op("delete", ids=[second])
            rejected("purge", ids=[second], confirm="")
            op("purge", ids=[second], confirm="SUPPRIMER")
            assert not op("info")["undo"] and not op("info")["redo"]
            rejected("restore", ids=[second])
            assert second not in op("ids", trash=True)
            diagnostics = op("diagnostics")
            assert diagnostics["incomplets"] > 0
            assert op("query", q="VOL-000001")["total"] == 1
            assert op("query", limit=50000)["rows"].__len__() <= 200
            assert op("export_selection", ids=[], format="json")["text"] == "[]"
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            print(
                "OK · migration · 93 dossiers · 84 localités · CRUD/merge · lots · conflits · cycles · annuler/rétablir · import/provenance · corbeille · export privé/public · restauration médias"
            )


if __name__ == "__main__":
    run()
