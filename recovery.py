"""Offline recovery for the contained development profile. Never replaces active files."""
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import zipfile

CONFIG=("features.json","intelligence.json","hermes.lock")
STATE=("sleep.sqlite","agent-id","hermes/SOUL.md")
FOLDERS=("letta","hermes/memories","hermes/skills","hermes/sessions")


def allowed(name):
    path=PurePosixPath(name)
    if path.is_absolute() or name!=str(path) or ".." in path.parts or ":" in name or "\\" in name:
        return False
    if name in CONFIG:
        return True
    if not name.startswith("state/"):
        return False
    rel=name[6:]
    return rel in STATE or any(rel.startswith(folder+"/") for folder in FOLDERS)


def save(root,archive):
    state=root/"state"
    # A raw main-file snapshot is safe only after the profile has quiesced.
    for suffix in ("-wal","-journal"):
        sidecar=state/("sleep.sqlite"+suffix)
        if sidecar.is_symlink() or sidecar.exists() and sidecar.stat().st_size:
            raise ValueError("sleep database has outstanding journal data")
    receipt=archive.with_suffix(".sha256")
    if receipt.exists() or receipt.is_symlink():
        raise ValueError("backup receipt already exists")
    paths=[root/k for k in CONFIG]+[state/k for k in STATE]
    for folder in FOLDERS:
        paths.extend((state/folder).rglob("*"))
    manifest={}
    with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED) as z:
        for item in paths:
            name=item.relative_to(root).as_posix()
            if not item.exists() and name=="state/hermes/SOUL.md":
                continue
            if not allowed(name) or item.resolve()!=item or item.is_symlink() or item.is_junction():
                raise ValueError("invalid snapshot path")
            if item.is_dir():
                continue
            if item.stat().st_nlink!=1:
                raise ValueError("linked snapshot file")
            data=item.read_bytes()
            manifest[name]=sha256(data).hexdigest()
            z.writestr(name,data)
        z.writestr("manifest.json",json.dumps(manifest,sort_keys=True))
    checksum=sha256(archive.read_bytes()).hexdigest()
    with receipt.open("x") as stream:
        stream.write(checksum)
    return checksum


def restore(archive,target,expected):
    if target.exists() or target.resolve()!=target or sha256(archive.read_bytes()).hexdigest()!=expected:
        raise ValueError("unsafe target or damaged archive")
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read("manifest.json"))
        required=set(CONFIG)|{"state/sleep.sqlite","state/agent-id"}
        if not required<=manifest.keys() or set(z.namelist())!=set(manifest)|{"manifest.json"}:
            raise ValueError("incomplete archive")
        if len(z.namelist())!=len(manifest)+1 or len({n.casefold() for n in manifest})!=len(manifest):
            raise ValueError("duplicate entries")
        for name,digest in manifest.items():
            if not allowed(name) or sha256(z.read(name)).hexdigest()!=digest:
                raise ValueError("invalid snapshot entry")
        target.mkdir()
        for name in manifest:
            dest=target/name
            dest.parent.mkdir(exist_ok=True,parents=True)
            with dest.open("xb") as f:
                f.write(z.read(name))
