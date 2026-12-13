"""Download only explicitly pinned wheels into a private development cache."""
import hashlib
from pathlib import Path
import tomllib
import urllib.request
import zipfile
import io

CACHE=Path(__file__).parent/".hermes-wheels"
LOCK="D:/AI_JARVIS/Hermes/hermes-agent/uv.lock"
NAMES={"requests","python-dotenv","psutil","idna","certifi","urllib3","charset-normalizer"}


def wheels():
    source=Path(LOCK).read_bytes().replace(b"\r\n",b"\n")
    if hashlib.sha256(source).hexdigest()!="b2809c540cc550b192e2112c415183e559ce7472bea6f0be61238c3830aa4dea":
        raise ValueError("unexpected dependency lock")
    found=set()
    for p in tomllib.loads(source.decode())["package"]:
        if p["name"] not in NAMES:
            continue
        for w in p.get("wheels",[]):
            url=w["url"]
            if url.startswith("https://files.pythonhosted.org/") and url.endswith(("py3-none-any.whl","cp37-abi3-win_amd64.whl")):
                found.add(p["name"])
                yield url,CACHE/url.split("/")[-1],w["hash"].split(":")[1]
                break
    if found!=NAMES:
        raise ValueError(NAMES-found)


def install(root=None):
    if root is None:
        CACHE.mkdir(exist_ok=True)
    for url,path,digest in wheels():
        if root is None and not path.exists():
            with urllib.request.urlopen(url,timeout=20) as resp:
                data=resp.read(5000000)
        else:
            data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError(path.name)
        if root is None:
            if not path.exists():
                path.write_bytes(data)
        else:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                z.extractall(root)


if __name__=="__main__":
    install()
