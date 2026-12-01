"""Integration with an expendable Git checkout and a private copy of the collection."""

import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def run():
    with tempfile.TemporaryDirectory() as test:
        root = Path(test)
        os.environ["BIBLIO_ATLAS_HOME"] = str(root / "private")
        import atlas as A
        import project as P
        from server import dispatch

        source = A.HERE.parent
        repo = root / "clone"
        web = repo / "web-renomme"
        data = web / "site/data"
        for name in ["site", "package.json", "package-lock.json", "vite.config.js"]:
            src = source / name
            if src.is_dir():
                shutil.copytree(src, web / name)
            else:
                shutil.copy2(src, web / name)
        git = lambda *args: subprocess.check_output(
            ["git", "-C", str(repo), *args], text=True
        ).strip()
        git("init", "-b", "main")
        git("add", ".")
        git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "fixture",
        )
        head = git("rev-parse", "HEAD")
        with contextlib.closing(A.connect()) as c:

            def op(cmd, **args):
                with c:
                    return dispatch(c, dict(cmd=cmd, **args))

            found = op("detect", repo=str(repo))
            assert found["data"] == str(data) and found["web"] == str(web)
            op(
                "set_settings",
                values=dict(
                    found,
                    automatic=False,
                    beforeImportant=False,
                    backups=str(root / "backups"),
                    exports=str(root / "exports"),
                ),
            )
            op("appearance", values={"theme": "dark", "expanded": ["a"], "Left": 275})

            def place(name, kind, parent=None):
                return op(
                    "folder", action="create", name=name, kind=kind, parent=parent
                )

            continent = place("Europe test", "continent")
            macro = place("Europe occidentale", "macroregion", continent)
            country = place("France test", "country", macro)
            region = place("Massif central", "region", country)
            mountain = place("Chaîne des Puys", "massif", region)
            free = place("Observations", "free", mountain)
            key = op(
                "create",
                folder=free,
                data={
                    "name": "Puy témoin",
                    "lat": 45,
                    "lon": 3,
                    "published": True,
                    "notes": "PRIVÉ",
                },
            )
            other = op(
                "create",
                folder=free,
                data={"name": "Exception", "country": "Exception conservée"},
            )
            assert op("detail", id=key)["country"] == "France test"
            op("folder", action="rename", id=country, name="France test renommée")
            assert op("detail", id=key)["country"] == "France test renommée"
            assert op("detail", id=other)["country"] == "Exception conservée"
            land = place("Autre pays", "country", continent)
            op("folder", action="move", id=region, parent=land)
            assert op("detail", id=key)["country"] == "Autre pays"
            op("bulk", ids=[key], folder=country)
            assert op("detail", id=key)["country"] == "France test renommée"
            op("folder", action="unpack", id=country, target=macro)
            assert op("detail", id=key)["folder_id"] == macro
            op("undo")
            assert op("detail", id=key)["folder_id"] == country
            op("folder", action="delete", id=country)
            assert op("detail", id=key)["deleted"]
            op("folder", action="restore", id=country)
            op("folder", action="unpack", id=country, target=land)
            assert (
                not op("detail", id=key)["deleted"]
                and op("detail", id=key)["country"] == "Autre pays"
            )
            # Merging two typed places reassigns explicit associations outside the branch.
            source_place = place("Source fusion", "country", continent)
            target_place = place("Cible fusion", "country", continent)
            source_id = c.execute(
                "SELECT locality_id FROM folder_geo WHERE id=?", (source_place,)
            ).fetchone()[0]
            target_id = c.execute(
                "SELECT locality_id FROM folder_geo WHERE id=?", (target_place,)
            ).fetchone()[0]
            example = op(
                "create",
                data={"name": "Repère explicite"},
                locations=[{"slot": "extra", "id": source_id}],
            )
            op("folder", action="merge", id=source_place, target=target_place)
            assert target_id in [v["id"] for v in op("detail", id=example)["locations"]]
            op("undo")
            assert source_id in [v["id"] for v in op("detail", id=example)["locations"]]
            before = (data / "volcans/fiches/VOL-000001.json").stat().st_mtime_ns
            result = op(
                "save_site", id=key, data={"description": "Visible dans le clone"}
            )
            assert result["sync"]["ok"], result
            assert git("rev-parse", "HEAD") == head
            changes = git("status", "--porcelain")
            assert changes and all(
                "/site/data/" in line for line in changes.splitlines()
            )
            path = data / "volcans/fiches" / (key + ".json")
            assert (
                json.loads(path.read_text())["description"] == "Visible dans le clone"
            )
            assert (
                "PRIVÉ" not in path.read_text()
                and not (data / "volcans/fiches" / (other + ".json")).exists()
            )
            assert (
                data / "volcans/fiches/VOL-000001.json"
            ).stat().st_mtime_ns == before
            assert op("sync")["changed"] == 0
            good = path.read_bytes()
            path.write_text('{"external":true}')
            res = op(
                "save_site", id=key, data={"description": "Sauvegarde locale valide"}
            )
            assert not res["sync"]["ok"] and path.read_text() == '{"external":true}'
            assert op("detail", id=key)["description"] == "Sauvegarde locale valide"
            path.write_bytes(good)
            assert op("sync")["ok"]
            assert (
                json.loads(path.read_text())["description"]
                == "Sauvegarde locale valide"
            )
            op("save", id=key, data={"images": [{"url": "media/" + 64 * "a" + ".png"}]})
            previous = path.read_bytes()
            assert not op("sync")["ok"] and path.read_bytes() == previous
            img = op(
                "media",
                raw="iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jXxkAAAAASUVORK5CYII=",
            )
            assert op("save_site", id=key, data={"images": [{"url": img}]})["sync"][
                "ok"
            ]
            assert (data / "volcans" / img).exists()
            assert not c.execute("PRAGMA foreign_key_check").fetchall()
            assert Path(op("backup")).parent == root / "backups"
            assert Path(op("export")).is_relative_to(root / "exports")
            settings = json.loads(
                subprocess.check_output(
                    [
                        os.sys.executable,
                        "-c",
                        "import atlas,project,json;print(json.dumps(project.settings()))",
                    ],
                    cwd=A.HERE,
                    text=True,
                )
            )
            assert settings["appearance"]["theme"] == "dark" and settings[
                "repo"
            ] == str(repo)
            if (source / "node_modules").is_dir():
                (web / "node_modules").symlink_to(
                    source / "node_modules", target_is_directory=True
                )
                subprocess.run(
                    ["npm", "run", "build"],
                    cwd=web,
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
                assert (
                    web / "dist/data/volcans/fiches" / (key + ".json")
                ).read_bytes() == path.read_bytes()
            print(
                "OK · héritage et exception · migration · corbeille · clone renommé · fichiers et images publics · conflits externes · échec puis reprise · préférences après redémarrage · Git HEAD inchangé"
            )


if __name__ == "__main__":
    run()
