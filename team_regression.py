"""Run the local Jarvis team source tests in a separate offline profile."""
from pathlib import Path
import os
import sys
import shutil

ROOT=Path("D:/Jarvis-Team-Dev312")
BASE=Path(__file__).resolve().parent


def checked(path):
    if path.resolve()!=path or path.is_symlink() or path.is_junction() or path.is_file() and path.stat().st_nlink!=1:
        raise ValueError("linked path")
    return path


def copy_source(root,file):
    code=checked(BASE.parent/"jarvis-team"/file).read_text(encoding="utf8")
    for old,new in (("Integrations/codex-collaboration",root/"state/collaboration"),
                    ("Integrations/jarvis-team",root),("Hermes",root/"state/hermes")):
        code=code.replace("D:/AI_JARVIS/"+old,new.as_posix())
    code=code.replace("http://127.0.0.1:8643/control","disabled://development")
    if "AI_JARVIS" in code:
        raise ValueError("unstaged production path")
    (root/file).write_text(code,encoding="utf8")


def stage_core(root):
    if root!=Path("D:/Jarvis-Hermes-Dev314") or checked(root/".jarvis-dev").read_text()!=str(BASE):
        raise ValueError("unexpected crew profile")
    for file in ("team.py","autonomy.py","product_quality.py","reliability.py"):
        copy_source(root,file)
    for file in ("team_capture.py","crew_turn.py"):
        shutil.copyfile(BASE/file,root/file)


def stage():
    from contained import launch
    from hermes_wheels import install
    marker=ROOT/".jarvis-dev"
    if not checked(ROOT).exists():
        ROOT.mkdir()
        marker.write_text(str(BASE))
    if checked(marker).read_text()!=str(BASE):
        raise RuntimeError("unrecognized team staging directory")
    for path in ROOT.rglob("*"):
        checked(path)
    install(ROOT,team=True)
    py=Path.home()/"AppData/Roaming/uv/python/cpython-3.12.9-windows-x86_64-none"
    source=BASE.parent/"jarvis-team"
    for file in [py/"python.exe",*py.glob("*.dll"),BASE/"team_regression.py",BASE/"dream_worker.py",BASE/"experience.py",BASE/"sleep_cycle.py",BASE/"team_capture.py",BASE/"features.json"]:
        shutil.copyfile(file,ROOT/file.name)
    for folder in (py/"Lib",py/"DLLs"):
        if not (ROOT/folder.name).exists():
            shutil.copytree(folder,ROOT/folder.name,ignore=shutil.ignore_patterns(
                "site-packages","test","tests","__pycache__","tkinter","ensurepip","idlelib"))
    for file in ("team.py","autonomy.py","product_quality.py","reliability.py","test_team.py",
                 "test_startup.py","test_budget.py","test_autonomy.py","test_recovery.py",
                 "test_plugin.py","test_isolation.py","plugin.py","recovery_worker.py"):
        copy_source(ROOT,file)
    for package in ("openpyxl","et_xmlfile","PIL","reportlab","pymupdf","charset_normalizer"):
        src=source/"vendor"/package
        dst=ROOT/"vendor"/package
        if not dst.exists():
            shutil.copytree(src,dst,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    launch(ROOT,ROOT/"python.exe",["-I","-S","-B","team_regression.py","worker"],timeout=240)
    print((ROOT/"state/team.txt").read_text()[-220:])


def worker():
    sys.path.insert(0,str(ROOT))
    from dream_worker import check_boundary,temporary_storage
    check_boundary(ROOT)
    temporary_storage(ROOT)
    import unittest,traceback
    os.environ["TEMP"]=os.environ["TMP"]=str(ROOT/"state")
    with (ROOT/"state/team.txt").open("w",encoding="utf8") as log:
        try:
            suite=unittest.defaultTestLoader.loadTestsFromNames([
                "test_team","test_startup","test_budget","test_recovery","test_autonomy","test_isolation","test_plugin"])
            result=unittest.TextTestRunner(stream=log,verbosity=2).run(suite)
            if not result.wasSuccessful() or result.testsRun<28:
                raise RuntimeError("team regression failed")
            from team_capture import exercise
            import tempfile
            with tempfile.TemporaryDirectory(dir=ROOT/"state") as work:
                exercise(Path(work))
            log.write("PASS: captured QA correction and recalled it after restart")
        except Exception:
            traceback.print_exc(file=log)
            raise


if __name__=="__main__":
    if BASE==ROOT and Path.cwd()==ROOT and sys.argv[1:]==["worker"]:
        worker()
    elif BASE.drive=="C:" and len(sys.argv)==1:
        sys.path.insert(0,str(BASE))
        stage()
    else:
        raise RuntimeError("unexpected location")
