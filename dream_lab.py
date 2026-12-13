"""Stage a pinned CPU engine and local weights in the offline workspace."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

from contained import BASE, stage, launch

BUILD = "5d91f747a77f5418ba825ec7f6b7a51c31fdbada720a51ad6ba3c3982525fbef"
MODEL = "a9d0a3e1d8c91732a3812becd31f8d4a8ff57414903f226306069f0437e2ac50"


def verify(path, digest):
    with path.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=digest:
            raise ValueError(f"checksum mismatch for {path.name}")


def prepare(mode,*,secondary=False):
    root=stage(mode,secondary=secondary)
    return stage_model(root)


def stage_model(root):
    archive=BASE/".inference.zip"
    verify(archive,BUILD)
    runtime=root/"inference"
    runtime.mkdir(exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if Path(name).name==name and (name.endswith(".dll") or name=="llama-completion.exe"):
                z.extract(name,runtime)
    weights=runtime/"qwen4.gguf"
    if not weights.exists():
        source=Path("D:/AI_JARVIS/ollama-models/blobs")/("sha256-"+MODEL)
        temp=weights.with_suffix(".part")
        shutil.copyfile(source,temp)
        verify(temp,MODEL)
        temp.replace(weights)
    verify(weights,MODEL)
    for name in ("dream_worker.py","investigation.py","dreams.json","night_cases.py","blind_checks.py"):
        shutil.copyfile(BASE/name,root/name)
    return root


def execute(root,action,cancel=None):
    if action not in ("demo","again","review","submit","validate"):
        raise ValueError("unsupported action")
    launch(root,root/"python.exe",["-I","-S","-B","dream_worker.py",action],
           timeout=235,cancel=cancel)
    print((root/"state/dream.txt").read_text(encoding="utf8")[:1800])


def watch_idle(root,sample,stop,run=execute):
    """At most one investigation per hour. Activity cancels the entire job."""
    while not stop.wait(15):
        if sample()!="dream":
            continue
        try:
            run(root,"review",lambda:stop.is_set() or sample()!="dream")
        except InterruptedError:
            continue
        if stop.wait(3600):
            return


if __name__=="__main__":
    from argparse import ArgumentParser
    import threading
    from sleep_cycle import WindowsIdle
    parser=ArgumentParser()
    parser.add_argument("--secondary",action="store_true")
    parser.add_argument("mode",choices=["lab","dev"])
    parser.add_argument("action",choices=["demo","review","again","watch","validate"],default="review",nargs="?")
    args=parser.parse_args()
    if args.action=="validate" and not (args.secondary and args.mode=="dev"):
        parser.error("validate requires dev --secondary")
    sys.stdout.reconfigure(encoding="utf8")
    root=prepare(args.mode,secondary=args.secondary)
    if args.action=="submit":
        # Only structured offline verifier data may cross into the lab.
        from sleep_cycle import Sleep
        import tempfile
        data=json.loads(sys.stdin.read(32769))
        if not isinstance(data,list) or not 1<=len(data)<=32:
            raise ValueError("expected a batch of 1-32 synthetic receipts")
        with tempfile.TemporaryDirectory(dir=BASE) as temp:
            check=Sleep(Path(temp)/"receipts.sqlite",{"memory":True})
            for item in data:
                check.record(**item)
        (root/"submission.json").write_text(json.dumps(data),encoding="utf8")
    if args.action=="watch":
        watch_idle(root,WindowsIdle().sample,threading.Event())
    else:
        execute(root,args.action)
