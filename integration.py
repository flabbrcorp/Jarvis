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
os.environ["TMP"] = os.environ["TEMP"] = str(base/"state")

import sys
import subprocess
import threading
import json
import uuid
import traceback
import hashlib
import shutil
import zipfile
from contextlib import closing
sys.path.insert(0,str(base))
from letta_provider import LettaMemory
from sleep_cycle import Sleep, fixture, archive_receipt
from experience import Recorder
from learned_skills import demonstration


def check_skill(engine):
    if engine.skills and engine.skills.enabled("apply_skills","improvement","sharing"):
        def unexpected(_):
            raise AssertionError("skill unavailable after restart")
        expected={"name":"Mira Sun","code":"WER"}
        assert Recorder(engine).run_transform("argus","normalize_record",
            {"person":"  Mira    Sun ","ref":" wEr "},unexpected,expected)==(expected,"learned")
        if engine.flags.get("transfer"):
            assert Recorder(engine).run_transform("argus","directory_import",
                {"person":"  Mira    Sun ","ref":" wEr "},unexpected,expected)==(expected,"transferred")


class Agent:
    def __init__(self, workspace=base):
        self.encoder=encoder
        state=workspace/"state"
        self.home = state/"hermes"
        self.home.mkdir(exist_ok=True)
        self.lock = threading.Lock()
        self.request = state/"request.json"
        self.request.unlink(missing_ok=True)
        env=dict(os.environ,LETTA_CONFIG_DIR=str(state/"letta"),
                 LETTA_LOCAL_BACKEND_DIR=str(state/"letta/local"),HERMES_HOME=str(self.home))
        with (state/"node.log").open("w") as log:
            self.proc = subprocess.Popen(
                [str(base/"node.exe"),"--preserve-symlinks","--preserve-symlinks-main",str(base/"transport.mjs")],
                cwd=workspace, env=env,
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


def recovery_drill(marker,flags):
    # The worker and Node backend have stopped. Keep the source profile intact.
    state=base/"state"
    scratch=state/("restore-"+marker)
    scratch.mkdir()
    try:
        target=scratch/"state"
        backup=state/"memory-backup"
        backup.mkdir(exist_ok=True)
        archive=backup/(marker+".zip")
        with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_DEFLATED) as z:
            for item in (state/"sleep.sqlite",state/"agent-id",*(state/"letta").rglob("*")):
                if item.is_file():
                    z.write(item,item.relative_to(state))
        checksum=hashlib.sha256(archive.read_bytes()).hexdigest()
        archive.with_suffix(".sha256").write_text(checksum)
        if hashlib.sha256(archive.read_bytes()).hexdigest()!=archive.with_suffix(".sha256").read_text():
            raise ValueError("backup checksum mismatch")
        shutil.unpack_archive(archive,target)
        engine=Sleep(target/"sleep.sqlite",flags)
        with closing(engine.connect()) as db:
            assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
        assert engine.checklist("argus","deliver")==["checksum_matches"]
        check_skill(engine)
        agent=Agent(scratch)
        try:
            provider=LettaMemory(agent)
            provider.initialize("fixture",hermes_home=agent.home)
            assert marker in provider.prefetch("checksum archive")
            assert "synthetic reply" in provider.prefetch("archive"+marker)
        finally:
            agent.close()
    finally:
        shutil.rmtree(scratch)


def exercise():
    from agent.memory_manager import MemoryManager
    cases=[
        ("The physician prescribed antibiotics for the infection.","What medicine did my doctor recommend?"),
        ("The locomotive departs the station at noon.","When is my train leaving?"),
        ("The automobile needs fuel before departure.","Should I put gas in my car?"),
        ("The kitten enjoys chasing yarn.","Which toy makes my cat happy?")]
    marker = "comet" + uuid.uuid4().hex
    for first in [True,False]:
        a = Agent()
        p = LettaMemory(a)
        manager = MemoryManager()
        try:
            manager.add_provider(p)
            manager.initialize_all("fixture",hermes_home=str(a.home))
            assert manager.get_provider("jarvis-letta") is p
            flags=json.loads((base/"features.json").read_text())
            flags.update(json.loads((base/"intelligence.json").read_text()))
            engine = Sleep(base/"state/sleep.sqlite",flags)
            a.sleep = engine
            a.worker_id = "forge" if first else "argus"
            if first:
                if encoder:
                    for i,(fact,_) in enumerate(cases):
                        saved=manager.handle_tool_call("letta_remember",dict(name=f"sample {i}",content=fact))
                        assert json.loads(saved)["readback_verified"]
                recorder=Recorder(engine)
                for assignment,attempt,data,held in [
                    ("primary","initial",b"wrong",False),("primary","retry",b"done",False),
                    ("blind_good","initial",b"done",True),("blind_bad","initial",b"done!",True)]:
                    recorder.execute("forge","deliver",assignment,attempt,lambda:data,
                                     lambda artifact:archive_receipt(b"done",artifact),holdout=held)
                saved = manager.handle_tool_call("letta_remember",dict(name="verification habit",
                                   content="Inspect the digest before publishing a bundle. "+marker))
                assert json.loads(saved)["readback_verified"]
                p.handle_tool_call("letta_remember",dict(name="verification habit",content="Temporary revision"))
                assert "Temporary revision" in p.prefetch("temporary")
                p.restore_fact("verification habit",json.loads(saved)["revision"])
                fixture(engine)
                demonstration(engine)
                engine.cycle()
                checks = engine.checklist("argus","export_bundle")
                assert checks == ["checksum_matches"]
                (base/"state/morning.md").write_text(engine.report(),encoding="utf8")
                p.handle_tool_call("letta_remember",dict(name="sleep demonstration",
                    content="Synthetic sleep exercise "+marker+" export_bundle evidence: "+", ".join(checks)))
                p.handle_tool_call("letta_remember",dict(name="synthetic",content=marker))
                manager.sync_all("archive"+marker,"synthetic reply",session_id="fixture")
                assert manager.flush_pending(timeout=5)
            else:
                check_skill(engine)
                if encoder:
                    from recall import Index
                    lexical=Index(a.call("list_memory")["entries"])
                    results=[]
                    for fact,question in cases:
                        results.append([fact in lookup(question).split("\n\n")[0]
                                        for lookup in (lexical.search,manager.prefetch_all)])
                    (base/"state/semantic.json").write_text(json.dumps(results))
                    assert sum(new for old,new in results)>=3 and sum(old for old,new in results)==0
                assert "Inspect the digest before publishing a bundle. "+marker in manager.prefetch_all("checksum archive")
                assert not p.prefetch("temporary")
                assert p.review_result("deliver",{"checksum_matches":False})["recommendation"]=="reject"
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
            manager.shutdown_all()
            a.close()
    recovery_drill(marker,engine.flags)


try:
    encoder=None
    if json.loads((base/"intelligence.json").read_text())["semantic"]:
        from semantic import Encoder
        encoder=Encoder(base/"encoder")
        from recall_benchmark import evaluate
        (base/"state/retrieval.json").write_text(json.dumps(evaluate(encoder)))
        v=encoder("The physician prescribed antibiotics for the infection.")
        scores=[sum(a*b for a,b in zip(v,encoder(q,True))) for q in
                ("What medicine did my doctor recommend?", "Which train departs tomorrow?", "temporary","comet")]
        (base/"state/scores.txt").write_text(str(scores))
        assert scores[0]>max(scores[1:])
        import time
        started=time.monotonic()
        for i in range(64):
            embedding=encoder(f"Shipment {i} will be collected from the warehouse on Monday.")
            assert abs(sum(x*x for x in embedding)-1)<0.0001
        (base/"state/encoder-benchmark.json").write_text(json.dumps(
            dict(distinct_documents=64,seconds=round(time.monotonic()-started,3))))
    exercise()
    if encoder:
        encoder.close()
    out.write_text("PASS: AppContainer, Hermes MemoryManager, local Letta agent restart, revision rollback, fact and turn recall, sleep checklist replay, traversal rejection, isolated backup restore"
                   + (", semantic recall" if encoder else ""))
except Exception:
    out.write_text(traceback.format_exc())
    raise
