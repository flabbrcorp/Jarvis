"""Launch with only the Windows runtime settings, never user credentials."""
import os
from pathlib import Path
import subprocess
import sys

base = Path(__file__).resolve().parent
mode, action = sys.argv[1:]
if mode not in ("dev","lab"):
    raise SystemExit("choose dev or lab")
if action=="evolution":
    if mode!="lab":
        raise SystemExit("Evolution monitors lab runs only")
    raise SystemExit(subprocess.call([sys.executable,"-I","-B",str(base/"evolution.py")],cwd=base))
exe = base / ("."+mode) / "Scripts/python.exe"
if exe.resolve() != exe or base.drive.lower() != "c:":
    raise SystemExit("invalid environment")
env = {k:os.environ[k] for k in ("SystemRoot","WINDIR") if k in os.environ}
args = ["offline.py",action] if action == "test" else ["offline.py",mode,action]
raise SystemExit(subprocess.call([exe,"-E","-s","-B",*args],env=env,cwd=base))
