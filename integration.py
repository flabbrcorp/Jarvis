from pathlib import Path
import ctypes as c
import os
base = Path.cwd()
out = base/"state/result.txt"
if __name__ != "__main__" or not __debug__ or base.name not in {".contained-lab", ".contained-dev"}:
    raise RuntimeError("Use contained.py")
token = c.c_void_p()
assert c.windll.advapi32.OpenProcessToken(c.c_void_p(-1),8,c.byref(token))
flag = c.c_uint()
size = c.c_uint()
assert c.windll.advapi32.GetTokenInformation(token,29,c.byref(flag),4,c.byref(size))
assert flag.value == 1
c.windll.kernel32.CloseHandle(token)
assert Path(os.environ["HERMES_HOME"]) == base/"state/hermes"
assert Path(os.environ["LETTA_LOCAL_BACKEND_DIR"]) == base/"state/letta/local"
for probe in [base.parent/"hermes.lock",Path("D:/AI_JARVIS/Hermes"),Path("D:/AI_JARVIS/Integrations/letta-state")]:
    try:
        probe.stat()
    except PermissionError:
        continue
    raise RuntimeError("boundary failure")
out.write_text("AppContainer active, production and checkout denied")

import sys
import subprocess
import threading
import json
import uuid
import traceback
sys.path.insert(0,str(base))
from letta_provider import LettaMemory
from sleep_cycle import Sleep, fixture, archive_receipt


class Agent:
    def __init__(self):
        self.home = base/"state/hermes"
        self.home.mkdir(exist_ok=True)
        self.lock = threading.Lock()
        self.request = base/"state/request.json"
        self.request.unlink(missing_ok=True)
        with (base/"state/node.log").open("w") as log:
            self.proc = subprocess.Popen(
                [str(base/"node.exe"),"--preserve-symlinks","--preserve-symlinks-main","transport.mjs"],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True,encoding="utf8")
        self.receive("JARVIS_READY")

    def receive(self, prefix):
        for line in self.proc.stdout:
            if line.startswith(prefix):
                return line[len(prefix):]
        raise RuntimeError("Letta exited")

    def send(self, message):
        tmp = self.request.with_suffix(".tmp")
        tmp.write_text(message,encoding="utf8")
        tmp.replace(self.request)

    def call(self,kind,**args):
        with self.lock:
            key = uuid.uuid4().hex
            self.send(json.dumps(dict(type=kind,id=key,**args)))
            response = json.loads(self.receive("JARVIS_FRAME "))
            if response.pop("id") != key or "error" in response:
                raise RuntimeError(response.get("error","wrong response"))
            return response

    def close(self):
        self.send("stop")
        if self.proc.wait(timeout=4):
            raise RuntimeError("Letta shutdown failed")


def exercise():
    marker = "comet" + uuid.uuid4().hex
    for first in [True,False]:
        a = Agent()
        p = LettaMemory(a)
        try:
            p.initialize("fixture",hermes_home=a.home)
            engine = Sleep(base/"state/sleep.sqlite", json.loads((base/"features.json").read_text()))
            a.sleep = engine
            a.worker_id = "forge" if first else "argus"
            if first:
                fixture(engine)
                engine.cycle()
                checks = engine.checklist("argus","export_bundle")
                assert checks == ["checksum_matches"]
                (base/"state/morning.md").write_text(engine.report(),encoding="utf8")
                p.handle_tool_call("letta_remember",dict(name="sleep demonstration",
                    content="Synthetic sleep exercise "+marker+" export_bundle evidence: "+", ".join(checks)))
                p.handle_tool_call("letta_remember",dict(name="synthetic",content=marker))
                p.sync_turn("archive"+marker,"synthetic reply",session_id="fixture")
            else:
                assert "checksum_matches" in p.prefetch("export_bundle "+marker)
                expected = marker.encode()
                observed, outcome = archive_receipt(expected,expected+b"!")
                assert observed["readable"] and outcome=="reject"
                assert p.review_result("export_bundle",observed)["recommendation"]==outcome
                assert p.review_result("export_bundle",{})["recommendation"]=="review"
                assert marker in p.prefetch(marker)
                assert "synthetic reply" in p.prefetch("archive"+marker)
                assert not p.prefetch("Supervised task "+marker)
                try:
                    a.call("read_memory_file",path="../outside.md")
                except RuntimeError as err:
                    assert 'Invalid memory path' in str(err)
                else:
                    raise RuntimeError("traversal accepted")
        finally:
            p.shutdown()
            a.close()


try:
    exercise()
    out.write_text("PASS: AppContainer, Hermes provider, local Letta agent restart, fact and turn recall, sleep checklist replay, traversal rejection")
except Exception:
    out.write_text(traceback.format_exc())
    raise
