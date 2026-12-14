"""Windows x64 test launcher. No inherited handles, network capabilities or live configuration."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import os
import shutil
import subprocess
import sys
import time
import uuid

P = C.c_void_p
D = W.DWORD
ref = C.byref
kernel = C.WinDLL("kernel32", use_last_error=True)
userenv = C.WinDLL("userenv", use_last_error=True)
advapi = C.WinDLL("advapi32", use_last_error=True)
BASE = Path(__file__).resolve().parent


class Startup(C.Structure):
    _fields_ = [("cb", D), ("reserved", P), ("desktop", P), ("title", P),
                ("values", D*8), ("show", W.WORD), ("size", W.WORD),
                ("data", P), ("stdin", P), ("stdout", P), ("stderr", P), ("attrs", P)]


class Capabilities(C.Structure):
    _fields_ = [("sid", P), ("caps", P), ("count", D), ("reserved", D)]


class Process(C.Structure):
    _fields_ = [("process", P), ("thread", P), ("pid", D), ("tid", D)]


def check(ok):
    if not ok:
        raise C.WinError(C.get_last_error())


def launch(root, exe, args, timeout=24, cancel=None):
    if C.sizeof(Startup) != 112:
        raise RuntimeError("Windows x64 required")
    sid = P()
    ident = "Jarvis.Offline." + uuid.uuid4().hex
    hr = userenv.CreateAppContainerProfile(ident, ident, ident, None, 0, ref(sid))
    if hr:
        raise OSError(hex(hr))
    name = W.LPWSTR()
    check(advapi.ConvertSidToStringSidW(sid, ref(name)))
    principal = "*" + name.value
    kernel.LocalFree(name)
    state = root / "state"
    state.mkdir(exist_ok=True)
    size = C.c_size_t()
    kernel.InitializeProcThreadAttributeList(None, 1, 0, ref(size))
    attrs = C.create_string_buffer(size.value)
    check(kernel.InitializeProcThreadAttributeList(attrs, 1, 0, ref(size)))
    caps = Capabilities(sid)
    check(kernel.UpdateProcThreadAttribute(attrs, 0, 0x20009, ref(caps), C.sizeof(caps), None, None))
    si = Startup(cb=C.sizeof(Startup), attrs=C.addressof(attrs))
    pi = Process()
    kernel.CreateJobObjectW.restype = P
    job = P(kernel.CreateJobObjectW(None,None))
    check(job.value)
    env = dict(SystemRoot=os.environ["SystemRoot"], WINDIR=os.environ["SystemRoot"],
               PATH=str(root), USERPROFILE=state, HOME=state, APPDATA=state, LOCALAPPDATA=state,
               TMP=state, TEMP=state, HERMES_HOME=state/"hermes", LETTA_CONFIG_DIR=state/"letta",
               LETTA_LOCAL_BACKEND_DIR=state/"letta"/"local", LETTA_LOCAL_BACKEND_EXPERIMENTAL="1",
               DO_NOT_TRACK="1", NO_COLOR="1")
    block = C.create_unicode_buffer("".join(f"{k}={v}\0" for k,v in sorted(env.items()))+"\0")
    def acl(path, *options):
        subprocess.run(["icacls",str(path),*options],check=True,stdout=subprocess.DEVNULL)
    try:
        acl(root,"/grant",principal+":(OI)(CI)RX")
        acl(state,"/grant",principal+":(OI)(CI)M")
        cmd = C.create_unicode_buffer(subprocess.list2cmdline([str(exe),*args]))
        check(kernel.CreateProcessW(str(exe),cmd,None,None,False,0x08080404,block,str(root),ref(si),ref(pi)))
        handle = P(pi.process)
        check(kernel.AssignProcessToJobObject(job,handle))
        check(kernel.ResumeThread(P(pi.thread)) != -1)
        deadline=time.monotonic()+timeout
        while True:
            status=kernel.WaitForSingleObject(handle,1000)
            if status == 0:
                break
            if status != 258:
                raise C.WinError(C.get_last_error())
            if cancel and cancel():
                raise InterruptedError("computer no longer idle")
            if time.monotonic() >= deadline:
                raise TimeoutError("contained worker timed out")
        status = D()
        check(kernel.GetExitCodeProcess(handle,ref(status)))
        if status.value:
            raise RuntimeError(f"isolated worker exited {status.value:#x}")
    finally:
        kernel.TerminateJobObject(job,1)
        for h in (pi.thread,pi.process,job.value):
            if h:
                kernel.CloseHandle(P(h))
        kernel.DeleteProcThreadAttributeList(attrs)
        advapi.FreeSid(sid)
        userenv.DeleteAppContainerProfile(ident)
        acl(state,"/remove:g",principal)
        acl(root,"/remove:g",principal)


def stage(mode,*,secondary=False,turn=False,endurance=False):
    if mode not in ("dev","lab") or BASE.drive.upper() != "C:":
        raise ValueError("invalid environment")
    if endurance and (turn or mode!="dev" or not secondary):
        raise ValueError("invalid endurance profile")
    if turn and mode!="dev":
        raise ValueError("turn requires dedicated dev storage")
    root = BASE / (".contained-turn314" if turn else ".contained-"+mode)
    if secondary:
        if mode!="dev":
            raise ValueError("secondary storage is development only")
        root=Path("D:/Jarvis-Stability-Dev" if endurance else "D:/Jarvis-Hermes-Dev314" if turn else "D:/Jarvis-Offline-Dev")
    if root.resolve()!=root or root.is_junction():
        raise RuntimeError("invalid root")
    if secondary:
        marker=root/".jarvis-dev"
        if not root.exists():
            root.mkdir()
            marker.write_text(str(BASE))
        if marker.is_symlink() or marker.read_text()!=str(BASE):
            raise RuntimeError("unrecognized development storage")
    root.mkdir(exist_ok=True)
    for path in root.rglob("*"):
        if path.is_junction() or path.is_symlink() or path.is_file() and path.stat().st_nlink>1:
            raise RuntimeError("linked file")
    py = Path(sys.base_prefix)
    if turn:
        py=Path.home()/"AppData/Roaming/uv/python/cpython-3.14.9-windows-x86_64-none"
        if not (py/"python314.dll").is_file():
            raise RuntimeError("turn requires an isolated copy of Python 3.14.9")
    for pattern in ("python.exe","*.dll"):
        for file in py.glob(pattern):
            shutil.copyfile(file,root/file.name)
    for directory in ("Lib","DLLs"):
        if not (root/directory).exists():
            shutil.copytree(py/directory,root/directory,ignore=shutil.ignore_patterns(
                "site-packages","__pycache__","test","tests","idlelib","tkinter","ensurepip"))
    for filename in ("integration.py","sleep_cycle.py","features.json","recall.py","experience.py",
                     "intelligence.json","learned_skills.py","hermes.lock","recovery.py","dream_worker.py"):
        shutil.copyfile(BASE/filename,root/filename)

    return root


def stage_encoder(root):
    import hashlib, zipfile
    digest="970aa74c0a90ef7482477cf803618e776e173c007bf957f635f1015bfcfef0e6"
    def verify(path,expected):
        with path.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=expected:
                raise ValueError("invalid encoder asset")
    folder=root/"encoder"
    folder.mkdir(exist_ok=True)
    archive=BASE/".inference.zip"
    verify(archive,"5d91f747a77f5418ba825ec7f6b7a51c31fdbada720a51ad6ba3c3982525fbef")
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if name in ("llama.dll","ggml-base.dll","ggml.dll","libomp.dll") or name.startswith("ggml-cpu-"):
                z.extract(name,folder)
    model=folder/"nomic.gguf"
    if not model.exists():
        tmp=model.with_suffix(".part")
        shutil.copyfile(Path("D:/AI_JARVIS/ollama-models/blobs")/("sha256-"+digest),tmp)
        verify(tmp,digest)
        tmp.replace(model)
    verify(model,digest)


def dependencies(root):
    import json
    for name in ("semantic.py","recall_benchmark.py","skill_batch.py","agent_turn.py"):
        shutil.copyfile(BASE/name,root/name)
    if root.name not in (".contained-turn314","Jarvis-Hermes-Dev314") and json.loads((root/"intelligence.json").read_text())["semantic"]:
        stage_encoder(root)
    import hashlib
    src=Path("D:/AI_JARVIS/Integrations")
    letta=src/"letta/node_modules/@letta-ai/letta-code"
    hermes=Path("D:/AI_JARVIS/Hermes/hermes-agent/agent/memory_provider.py")
    code=hermes.read_bytes().replace(b"\r\n",b"\n")
    if hashlib.sha1(b"blob "+str(len(code)).encode()+b"\0"+code).hexdigest()!="467f021981d68f37e4eccf7d3a243d98961f9ab3":
        raise RuntimeError("Hermes interface differs from pinned source")
    (root/"agent").mkdir(exist_ok=True)
    (root/"agent/memory_provider.py").write_bytes(code)
    sys.path.insert(0,str(BASE))
    from hermes_stage import stage_manager
    stage_manager(root,hermes.parents[1],(BASE/"hermes.lock").read_text().strip())
    source = (letta/"letta.js").read_bytes()
    if hashlib.sha256(source).hexdigest()!="0991275b5174beb31c498c95edeca9a178f5427628b82eb1a51a4ab4d9ab9275":
        raise RuntimeError("unexpected Letta Code bundle")
    prefix, marker, _ = source.rpartition(b"// src/standalone-entry.ts")
    if not marker:
        raise RuntimeError("missing CLI entry")
    (root/"transport.mjs").write_bytes(prefix+(BASE/"transport.mjs").read_bytes())
    for f in ("package.json",):
        shutil.copyfile(letta/f,root/f)
    for srcdir, target in [(letta/"dist","dist")]:
        if not (root/target).exists():
            shutil.copytree(srcdir,root/target,ignore=shutil.ignore_patterns("__pycache__","*.map"))
    if hashlib.sha256((root/"dist/memory-constraints.js").read_bytes()).hexdigest() != "b0ca75c92b73f77c8ff4431f66c466bb0ac81fd33514e30047f49c3bb87383e2":
        raise RuntimeError("unexpected Letta memory constraints")
    for name in ("ws","@shikijs/langs"):
        dst=root/"node_modules"/name
        if not dst.exists():
            shutil.copytree(letta/"node_modules"/name,dst)
    shutil.copyfile(shutil.which("node"),root/"node.exe")
    shutil.copyfile(BASE/"letta_provider.py",root/"letta_provider.py")



if __name__ == "__main__":
    endurance=sys.argv[1:]==["dev","endurance"]
    if endurance:
        import msvcrt
        guard=(BASE/".endurance.lock").open("a+b")
        msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        if shutil.disk_usage("D:/").free<4*1024**3:
            raise RuntimeError("insufficient space for endurance profile")
    soak=endurance or sys.argv[1:] in (["dev","soak"],["dev","extended"])
    crew=sys.argv[1:]==["dev","crew"]
    live=crew or sys.argv[1:]==["dev","live"]
    turn=live or sys.argv[1:] in (["dev","turn"],["dev","regress"],["dev","providers"])
    if len(sys.argv)!=2 and not (soak or turn):
        raise ValueError("expected dev, lab, dev turn or dev soak")
    root = stage(sys.argv[1],turn=turn,secondary=live or endurance,endurance=endurance)
    if live:
        sys.path.insert(0,str(BASE))
        from dream_lab import stage_model
        stage_model(root)
    dependencies(root)
    if crew:
        from team_regression import stage_core
        stage_core(root)
    args=["-I","-S","-B","integration.py"]
    launch(root,root/"python.exe",args+sys.argv[2:],timeout=30000 if endurance else 1800 if set(sys.argv)&{"regress","providers"} else 960 if "extended" in sys.argv else 540 if soak else 300 if live else 180)
    print((root/"state/result.txt").read_text())
    if sys.argv[1:]==["dev","regress"]:
        # Plugin-discovery state from earlier tests must not affect recovery scenarios.
        launch(root,root/"python.exe",args+["providers"],timeout=900)
        print((root/"state/result.txt").read_text())
