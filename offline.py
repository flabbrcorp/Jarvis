"""Secondary guard for trusted simulator code, not an OS sandbox."""
import os
import sys


def restrict(event, args):
    if event in {"socket.connect","socket.bind","socket.getaddrinfo","subprocess.Popen","os.system"}:
        raise PermissionError(event)
    if event in {"open","sqlite3.connect","os.listdir","os.scandir","os.remove","os.mkdir","os.rename"}:
        for path in args[:2 if event == "os.rename" else 1]:
            if isinstance(path,(str,bytes)):
                name = os.path.abspath(os.fsdecode(path)).lower()
                if not name.startswith("c:\\"):
                    raise PermissionError("non-development volume")


sys.addaudithook(restrict)
import runpy
if sys.argv[1] == "test":
    sys.argv = ["unittest","discover"]
    runpy.run_module("unittest",run_name="__main__")
else:
    sys.argv = ["sandbox.py",*sys.argv[1:]]
    runpy.run_module("sandbox",run_name="__main__")
