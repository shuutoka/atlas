"""Private desktop preferences and publication into an existing local checkout."""

import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import uuid


PROFILE = Path(os.environ.get("BIBLIO_ATLAS_HOME", Path.home() / "Biblio-Atlas"))
CONFIG = PROFILE / "manager-settings.json"


def read_file(path, fallback):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else fallback


def write_file(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=path.parent, mode="w", encoding="utf-8", delete=False
    ) as out:
        json.dump(value, out, ensure_ascii=False, indent=2)
    os.replace(out.name, path)


def settings():
    return dict(
        {
            "database": str(PROFILE / "atlas.sqlite"),
            "repo": "",
            "web": "",
            "data": "",
            "exports": "",
            "backups": "",
            "onSave": True,
            "automatic": True,
            "hours": 24,
            "retain": 8,
            "beforeImportant": True,
            "appearance": {},
        },
        **read_file(CONFIG, {}),
    )


def directory(key):
    import atlas as A

    return Path(
        settings()[key]
        or A.ROOT / {"exports": "exports", "backups": "sauvegardes"}[key]
    )


def contained(path, root):
    return path == root or root in path.parents


def check_private(config):
    import atlas as A

    repo = config.get("repo")
    if not repo:
        return
    root = Path(repo).resolve()
    for path in [
        PROFILE,
        Path(config["database"]).parent,
        Path(config["backups"] or A.ROOT / "sauvegardes"),
        Path(config["exports"] or A.ROOT / "exports"),
    ]:
        if contained(path.resolve(), root):
            raise ValueError(
                "La base, les préférences et les sauvegardes doivent rester hors du dépôt."
            )


def configure(values):
    import atlas as A

    config = settings()
    for k in ("database", "repo", "web", "data", "exports", "backups"):
        if k in values:
            v = str(values[k]).strip()
            if v and not Path(v).expanduser().is_absolute():
                raise ValueError("Choisissez un chemin absolu.")
            config[k] = str(Path(v).expanduser().resolve()) if v else ""
    if not config["database"]:
        raise ValueError("Chemin de base requis.")
    if config["database"] != str(A.DB_PATH):
        import sqlite3

        path = Path(config["database"])
        if not path.is_file():
            raise ValueError("Choisissez une base Biblio-Atlas existante.")
        with contextlib.closing(
            sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        ) as db:
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE name='element'"
            ).fetchone():
                raise ValueError("Base incompatible.")
    for k in ("automatic", "beforeImportant", "onSave"):
        if k in values:
            config[k] = bool(values[k])
    for k, maximum in [("retain", 1000), ("hours", 8760)]:
        if k in values:
            config[k] = int(values[k])
            if not 1 <= config[k] <= maximum:
                raise ValueError("Intervalle ou rétention hors limites.")
    check_private(config)
    if config["repo"]:
        check(config)
    write_file(CONFIG, config)
    return config


def appearance(values):
    config = settings()
    config["appearance"] = {
        k: v
        for k, v in values.items()
        if k
        in {
            "theme",
            "Left",
            "Right",
            "hideLeft",
            "hideRight",
            "folder",
            "expanded",
            "view",
            "scope",
            "recursive",
            "sort",
            "descending",
            "columns",
            "widths",
        }
    }
    write_file(CONFIG, config)


def git(repo, args):
    try:
        p = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            encoding="utf8",
            errors="replace",
            timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return p.stdout.strip() if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def catalogs(root):
    # Bound discovery to the checkout; skip build outputs, dependencies and linked directories.
    for dirname, dirs, files in os.walk(root):
        d = Path(dirname)
        dirs[:] = [
            n
            for n in dirs
            if not n.startswith(".")
            and n
            not in ("node_modules", "dist", "target", "vendor", "archives", "manager")
            and not (d / n).is_symlink()
        ]
        if "projects.json" in files and (d / "volcans/index.json").is_file():
            yield d


def detect(repo):
    root = Path(repo).resolve()
    if not (root / ".git").exists():
        raise ValueError("Choisissez la racine du clone contenant .git.")
    matches = []
    for data in catalogs(root):
        for parent in data.parents:
            if not contained(parent, root):
                break
            if (parent / "package.json").is_file():
                proposal = dict(repo=str(root), web=str(parent), data=str(data))
                try:
                    check(proposal)
                except (ValueError, OSError):
                    pass
                else:
                    matches.append(proposal)
                break
    if len(matches) != 1:
        raise ValueError(
            "Détection ambiguë ou impossible. Indiquez le projet web et les données, puis cliquez sur Vérifier."
        )
    return matches[0]


def check(config):
    if not all(config.get(k) for k in ("repo", "web", "data")):
        raise ValueError("Renseignez le dépôt, le projet web et les données.")
    root, web, data = (Path(config[k]).resolve() for k in ("repo", "web", "data"))
    if (
        not (root / ".git").exists()
        or not contained(web, root)
        or not contained(data, web)
        or data == web
    ):
        raise ValueError(
            "Les données doivent appartenir au projet web du clone sélectionné."
        )
    if any(
        n.lower() in ("dist", "node_modules", ".git", "target", "build")
        for n in data.relative_to(root).parts
    ):
        raise ValueError("Destination compilée ou interne interdite.")
    catalog = read_file(data / "projects.json", [])
    if (
        not any(
            x.get("slug") == "volcans" and x.get("schema") == "volcan-v1"
            for x in catalog
        )
        or not (data / "volcans/index.json").is_file()
    ):
        raise ValueError("Catalogue volcan-v1 ou index introuvable.")
    # Resolve the literal catalogue reference from the JavaScript shipped with the source HTML.
    source = data.parent
    if not (web / "package.json").exists() or not (source / "atlas.html").is_file():
        raise ValueError("Projet web ou atlas.html introuvable.")
    refs = re.findall(
        r'<script[^>]+src=["\']([^"\']+)["\']',
        (source / "atlas.html").read_text(encoding="utf8"),
    )
    needle = data.name + "/projects.json"
    if not any(
        needle in p.read_text(encoding="utf8")
        for ref in refs
        if (p := (source / ref).resolve()).is_file() and contained(p, source)
    ):
        raise ValueError(
            "Les scripts de la carte ne référencent pas ce catalogue de données."
        )
    return data


def pick(path, file=False):
    if os.name != "nt":
        raise ValueError(
            "Le sélecteur natif est disponible sous Windows. Vous pouvez saisir le chemin."
        )
    # The embedded Python ships without Tk; Windows Forms is supplied by the OS.
    cls = "OpenFileDialog" if file else "FolderBrowserDialog"
    prop = "FileName" if file else "SelectedPath"
    code = f"""
Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$d=New-Object System.Windows.Forms.{cls}
$d.{prop}=$env:ATLAS_PICK_START
if($d.ShowDialog() -eq 'OK'){{[Console]::Write($d.{prop})}}
"""
    return subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-STA", "-Command", code],
        env=dict(os.environ, ATLAS_PICK_START=path or ""),
        encoding="utf8",
        creationflags=subprocess.CREATE_NO_WINDOW,
    ).strip()


def backups_before(c, a):
    from workspace import full_backup

    config = settings()
    dest = directory("backups")
    times = sorted(dest.glob("*-automatique.zip"), reverse=True)
    if config["automatic"] and (
        not times or time.time() - times[0].stat().st_mtime >= config["hours"] * 3600
    ):
        full_backup(c, "automatique")
        for path in sorted(dest.glob("*-automatique.zip"), reverse=True)[
            config["retain"] :
        ]:
            path.unlink()
    if config["beforeImportant"] and (
        a["cmd"] in ("import", "purge", "bulk", "replace", "paste")
        or a.get("action") in ("delete", "merge")
    ):
        full_backup(c, "avant-operation")
        for path in sorted(dest.glob("*-avant-operation.zip"), reverse=True)[
            config["retain"] :
        ]:
            path.unlink()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest_path(config):
    import atlas as A

    key = hashlib.sha256((config["data"] + "\n" + str(A.DB_PATH)).encode()).hexdigest()
    return PROFILE / "synchronisations" / (key + ".json")


def status(c, config=None, include_git=False):
    from workspace import revision

    config = config or settings()
    state = read_file(manifest_path(config), {}) if config["repo"] else {}
    result = {
        "configured": bool(config["repo"]),
        "onSave": config["onSave"],
        "synced": state.get("revision") == revision(c),
        "error": state.get("error", ""),
    }
    if include_git and config["repo"]:
        result["branch"] = git(config["repo"], ["branch", "--show-current"])
        result["changes"] = git(config["repo"], ["status", "--porcelain"])
        if result["changes"] is not None:
            result["changes"] = bool(result["changes"])
    return result


def eligible(rel):
    return bool(
        re.fullmatch(
            r"projects\.json|volcans/(?:index\.json|structure\.json|geography\.json|fiches/VOL-[0-9]+\.json|media/[a-f0-9]{64}\.(?:jpg|jpeg|webp|gif|png))",
            rel,
        )
    )


def validate_export(folder):
    import atlas as A

    items = read_file(folder / "projects.json", [])
    project = next(x for x in items if x["slug"] == "volcans")
    index = read_file(folder / "volcans/index.json", [])
    records = {}
    for path in (folder / "volcans/fiches").glob("*.json"):
        item = read_file(path, {})
        if item["id"] != path.stem or set(item) - set(
            A.PUBLIC + ["id", "parent_id", "children"]
        ):
            raise ValueError("Fiche publique incompatible.")
        A.validate(
            A.empty()
            | {k: v for k, v in item.items() if k in A.empty()}
            | {"published": True}
        )
        for im in item["images"]:
            if (
                im.get("url", "").startswith("media/")
                and not (folder / "volcans" / im["url"]).is_file()
            ):
                raise ValueError("Image publique absente.")
        records[item["id"]] = item
    if (
        set(x["id"] for x in index)
        != {k for k, v in records.items() if not v["parent_id"]}
        or len(records) != project["total"]
    ):
        raise ValueError("Index et fiches incohérents.")
    if any(r["parent_id"] and r["parent_id"] not in records for r in records.values()):
        raise ValueError("Parent public absent.")
    catalog = read_file(folder / "volcans/structure.json", {})
    if catalog.get("version") != 1:
        raise ValueError("Version de l’arborescence publique invalide.")
    folders = {f["id"]: f for f in catalog["folders"]}
    variables = {v["id"] for v in catalog["variables"]}
    if len(folders) != len(catalog["folders"]) or len(variables) != len(catalog["variables"]):
        raise ValueError("Identifiants publics en double.")
    for key in folders:
        visited = set()
        while key is not None:
            if key not in folders or key in visited:
                raise ValueError("Parent de dossier absent ou cycle dans les dossiers.")
            visited.add(key)
            key = folders[key]["parent"]
    membership = catalog["ficheFolders"]
    associations = catalog["ficheVariables"]
    if (set(membership) != records.keys() or set(associations) - records.keys()
        or any(key is not None and key not in folders for key in membership.values())
        or any(len(set(ids)) != len(ids) or set(ids) - variables for ids in associations.values())):
        raise ValueError("Associations publiques invalides.")



def file_stamps(root):
    stamps = {}
    for path in root.rglob("*"):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError("Lien de fichiers dans les données publiques.")
        if path.is_file():
            stat = path.stat()
            stamps[path.relative_to(root).as_posix()] = (
                stat.st_size,
                stat.st_mtime_ns,
                stat.st_ino,
            )
    return stamps


def copy_link(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def sync(c):
    # Serialise publications from different instances, even when they use different databases.
    import sqlite3

    config = settings()
    if not config["repo"]:
        return {"ok": False, "error": "Dépôt à configurer."}
    lockdir = Path(tempfile.gettempdir()) / "biblio-atlas-publish"
    lockdir.mkdir(exist_ok=True)
    identity = hashlib.sha256(
        os.path.normcase(str(Path(config["data"]).resolve())).encode()
    ).hexdigest()
    try:
        with contextlib.closing(
            sqlite3.connect(lockdir / (identity + ".sqlite"), timeout=10)
        ) as lock:
            lock.execute("BEGIN EXCLUSIVE")
            # A consistent view of the collection across validation and file generation.
            with c:
                c.execute("BEGIN")
                return publish_snapshot(c, config)
    except (OSError, sqlite3.Error) as exc:
        return {"ok": False, "error": str(exc)}


def publish_snapshot(c, config):
    import atlas as A
    from workspace import revision

    record = manifest_path(config)
    state = read_file(record, {})
    try:
        data = Path(config["data"])
        # Recover an interrupted directory swap only if we recorded ownership of its rollback path.
        rollback = data.parent / (".atlas-previous-" + state.get("swap", "invalid"))
        if state.get("swap") and rollback.is_dir():
            if not data.exists():
                os.replace(rollback, data)
            else:
                shutil.rmtree(rollback)
        data = check(config)
        check_private(config)
        base = read_file(A.HERE / "public-baseline.json", {})
        expected = dict(state.get("hashes", base))
        # A first v4 installation may add the release catalog to a checkout synchronized by v3.
        contract = "volcans/structure.json"
        if contract not in expected and (data / contract).is_file():
            if digest(data / contract) == base.get(contract):
                expected[contract] = base[contract]

        with tempfile.TemporaryDirectory(dir=PROFILE) as temp:
            built = Path(A.export(c, Path(temp)))
            validate_export(built)
            generated = {
                p.relative_to(built).as_posix(): digest(p)
                for p in built.rglob("*")
                if p.is_file()
            }
            if any(not eligible(k) for k in generated):
                raise ValueError("Fichier exporté hors périmètre.")
            original_stamps = file_stamps(data)
            actual = {}
            for path in data.rglob("*"):
                if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
                    raise ValueError(
                        "Lien de fichiers dans les données publiques. Synchronisation interrompue."
                    )
                rel = path.relative_to(data).as_posix()
                if path.is_file() and eligible(rel):
                    actual[rel] = digest(path)
            changed = {
                k
                for k in set(expected) | set(generated)
                if actual.get(k) != generated.get(k)
            }
            conflicts = [k for k in changed if actual.get(k) != expected.get(k)]
            unknown = set(actual) - set(expected) - set(generated)
            if conflicts or unknown:
                raise ValueError(
                    "Modifications externes à examiner dans GitHub Desktop : "
                    + ", ".join(sorted(set(conflicts) | unknown)[:8])
                )
            if changed:
                swap = uuid.uuid4().hex
                rollback = data.parent / (".atlas-previous-" + swap)
                with tempfile.TemporaryDirectory(
                    prefix=".atlas-sync-", dir=data.parent
                ) as stage:
                    staged = Path(stage) / "data"
                    shutil.copytree(data, staged, copy_function=copy_link)
                    for rel in changed:
                        path = staged / rel
                        path.unlink(missing_ok=True)
                        if rel in generated:
                            path.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(built / rel, path)
                    validate_export(staged)
                    # Recheck affected files after staging to catch concurrent external changes.
                    for rel in changed:
                        path = data / rel
                        if (digest(path) if path.is_file() else None) != actual.get(
                            rel
                        ):
                            raise ValueError(
                                "Fichiers modifiés pendant la synchronisation."
                            )
                    if file_stamps(data) != original_stamps:
                        raise ValueError(
                            "Le dossier public a changé pendant la préparation."
                        )
                    write_file(record, dict(state, swap=swap))
                    os.replace(data, rollback)
                    try:
                        os.replace(staged, data)
                    except BaseException:
                        os.replace(rollback, data)
                        raise
                    shutil.rmtree(rollback)
            write_file(
                record, {"hashes": generated, "revision": revision(c), "error": ""}
            )
            return {"ok": True, "changed": len(changed), "data": str(data)}
    except Exception as exc:
        latest = read_file(record, state)
        write_file(record, dict(latest, error=str(exc), revision=None))
        return {"ok": False, "error": str(exc)}
