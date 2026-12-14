"""Give the offline lab worker a reviewed snapshot, never a live checkout."""
import json
import hashlib
import zipfile
import os
from pathlib import Path
import sys
import shutil
import subprocess
import uuid

ROOT=Path("D:/Jarvis-Offline-Dev")
BASE=Path(__file__).resolve().parent
SUITES={"delivery":"test_memory_intelligence","recovery":"test_recovery","learning":"test_intelligence"}


def delegate(receive=False):
    import msvcrt
    from handoff_status import inspect_run
    from dream_lab import prepare,launch
    lock=(BASE/".delegate.lock").open("a+b")
    msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    def git(*args):
        return subprocess.check_output(["git","-c","safe.directory="+BASE.as_posix(),"-C",str(BASE),*args])
    revision=git("rev-parse","HEAD").decode().strip()
    if git("status","--porcelain"):
        raise RuntimeError("review and commit local changes before staging")
    code,status=inspect_run()
    root=prepare("dev",secondary=True)
    if root!=ROOT:
        raise ValueError("unexpected profile")
    batch=uuid.uuid4().hex
    folder=root/("brief-"+batch)
    folder.mkdir()
    archive=folder/"Jarvis-Patch.zip"
    archive.write_bytes(git("archive","--format=zip","--prefix=Jarvis/",revision))
    with zipfile.ZipFile(archive) as bundle:
        for entry in bundle.namelist():
            if entry=="Jarvis/":
                continue
            name=entry.removeprefix("Jarvis/")
            if entry!="Jarvis/"+name or Path(name).name!=name or name=="assignment.json":
                raise ValueError("unexpected archive path")
            (folder/name).write_bytes(bundle.read(entry))
    digest=hashlib.sha256(archive.read_bytes()).hexdigest()
    (folder/"assignment.json").write_text(json.dumps(dict(revision=revision,endurance=status,code=code,
                                                        receive=receive,sha256=digest)))
    print("Staged",revision,batch,flush=True)
    launch(root,root/"python.exe",["-I","-B","-S",str(folder/"jarvis_delegate.py"),batch],timeout=300)
    print((root/"state"/batch/"receipt.json").read_text())


def worker(batch):
    if Path.cwd()!=ROOT or BASE!=ROOT/("brief-"+batch) or not __debug__:
        raise RuntimeError("wrong profile")
    sys.path.insert(0,str(BASE))
    from dream_worker import check_boundary,temporary_storage,Model
    check_boundary(ROOT)
    temporary_storage(ROOT)
    assignment=json.loads((BASE/"assignment.json").read_text())
    work=ROOT/"state"/batch
    shutil.copytree(BASE,work)
    sys.path[0]=str(work)
    handoff=(work/"JARVIS_HANDOFF.md").read_text(encoding="utf-8-sig")
    if "## Mission and authority" not in handoff or "## Report back" not in handoff:
        raise ValueError("incomplete instructions")
    if assignment["receive"]:
        archive=work/"Jarvis-Patch.zip"
        if hashlib.sha256(archive.read_bytes()).hexdigest()!=assignment["sha256"]:
            raise ValueError("archive digest mismatch")
        with zipfile.ZipFile(archive) as bundle:
            entries=[name for name in bundle.namelist() if not name.endswith("/")]
            if any(bundle.read(name)!=(work/Path(name).name).read_bytes() for name in entries):
                raise ValueError("workspace mismatch")
        receipt=dict(**assignment,files=len(entries),handoff_read=True,tests_started=False)
        (work/"receipt.json").write_text(json.dumps(receipt,indent=2))
        return
    model=Model(ROOT)
    prompt=("You are the isolated Jarvis test worker. Select which regression to run first. "
            "Delivery checks interrupted queue replay, recovery checks SQLite backups, learning checks cross-task memory. "
            "Do not launch another endurance run. State one remaining risk. Evidence: "+assignment["endurance"]+
            "\n"+handoff[:1050]+"\n"+handoff.split("## Code map and remaining work in order")[1][:850])
    grammar=r'root ::= "{\"first\":\"" ("delivery" | "recovery" | "learning") "\",\"risk\":\"" [a-zA-Z0-9 ,.-]{8,130} "\"}"'
    plan=model(prompt,grammar,37)
    first=plan["first"]
    if first not in SUITES:
        raise ValueError("invalid suite")
    os.chdir(work)
    import unittest
    tests=unittest.defaultTestLoader.loadTestsFromNames([SUITES[k] for k in [first]+[k for k in SUITES if k!=first]])
    with (work/"tests.log").open("w",encoding="utf8") as log:
        result=unittest.TextTestRunner(stream=log,verbosity=2).run(tests)
    receipt=dict(**assignment,plan=plan,tests=result.testsRun,passed=result.wasSuccessful() and result.testsRun>0,
                 production_access=False,scope=list(SUITES))
    (work/"receipt.json").write_text(json.dumps(receipt,indent=2))
    if not receipt["passed"]:
        raise RuntimeError("inspect tests.log")


if __name__=="__main__":
    if sys.argv[1:] in ([],["--receive"]) and BASE.drive=="C:":
        sys.path.insert(0,str(BASE))
        delegate("--receive" in sys.argv)
    elif len(sys.argv)==2 and uuid.UUID(sys.argv[1]).hex==sys.argv[1]:
        try:
            worker(sys.argv[1])
        except Exception:
            import traceback
            (ROOT/"state"/(sys.argv[1]+".error")).write_text(traceback.format_exc(),encoding="utf8")
            raise
    else:
        raise ValueError("invalid invocation")
