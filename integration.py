from pathlib import Path
import ctypes as c
import os
base = Path.cwd()
out = base/"state/result.txt"
if __name__ != "__main__" or not __debug__ or base.name not in {".contained-lab", ".contained-dev", ".contained-turn314","Jarvis-Hermes-Dev314","Jarvis-Stability-Dev"}:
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
checkout=Path((base/".jarvis-dev").read_text()) if base.name in ("Jarvis-Hermes-Dev314","Jarvis-Stability-Dev") else base.parent
for probe in [checkout/"hermes.lock",Path("D:/AI_JARVIS/ollama-models/blobs"),Path("D:/AI_JARVIS/Hermes"),Path("D:/AI_JARVIS/Integrations/letta-state")]:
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
from recovery import save,restore
import shutil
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
        self.flags=json.loads((workspace/"features.json").read_text())
        self.flags.update(json.loads((workspace/"intelligence.json").read_text()))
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
        restored=scratch/"restored"
        target=restored/"state"
        backup=state/"memory-backup"
        backup.mkdir(exist_ok=True)
        archive=backup/(marker+".zip")
        digest=save(base,archive)
        restore(archive,restored,digest)
        assert (restored/"hermes.lock").read_bytes()==(base/"hermes.lock").read_bytes()
        recovered=json.loads((restored/"features.json").read_text())
        recovered.update(json.loads((restored/"intelligence.json").read_text()))
        assert recovered==flags
        engine=Sleep(target/"sleep.sqlite",recovered)
        with closing(engine.connect()) as db:
            assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
        assert engine.checklist("argus","deliver")==["checksum_matches"]
        check_skill(engine)
        agent=Agent(restored)
        try:
            provider=LettaMemory(agent)
            provider.initialize("fixture",hermes_home=agent.home)
            assert marker in provider.prefetch("checksum archive")
            assert "synthetic reply" in provider.prefetch("archive"+marker)
        finally:
            agent.close()
    finally:
        shutil.rmtree(scratch)


def endurance(manager,provider,marker):
    import time
    from concurrent.futures import ThreadPoolExecutor
    start=time.monotonic()
    paced=base.name=="Jarvis-Stability-Dev"
    duration=28800 if paced else 600 if "extended" in sys.argv else 300
    samples=[]
    timings=[]
    node=c.c_void_p(int(provider.backend.proc._handle))
    def trial(i):
        row={"person":f" Name   {i} ","ref":f" aB{i} "}
        result=json.loads(manager.handle_tool_call("jarvis_transform",dict(workflow="normalize_record",record=row)))
        assert result==dict(proposal={"name":f"Name {i}","code":f"AB{i}"},verified=False),result
    def sample(n):
        count=c.c_ulong()
        assert c.windll.kernel32.GetProcessHandleCount(c.c_void_p(-1),c.byref(count))
        mem=(c.c_size_t*16)()
        assert c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(-1),c.byref(mem),c.sizeof(mem))
        child=(c.c_size_t*16)()
        assert c.windll.psapi.GetProcessMemoryInfo(node,c.byref(child),c.sizeof(child))
        samples.append(dict(seconds=round(time.monotonic()-start,2),requests=n,node_bytes=child[2],
                            handles=count.value,working_set=mem[2],threads=threading.active_count()))
        samples[-1]["target_seconds"]=duration
        temp=base/"state/soak.tmp"
        temp.write_text(json.dumps(samples))
        temp.replace(base/"state/soak.json")
    assert manager.has_tool("jarvis_transform")
    assert "letta_remember" in manager.build_system_prompt()
    n=0
    with ThreadPoolExecutor(max_workers=4) as pool:
        while time.monotonic()-start<duration:
            if paced:
                if (base/"state/stop").exists():
                    raise InterruptedError("endurance run stopped")
                memory=(c.c_ulonglong*8)()
                memory[0]=64
                if not c.windll.kernel32.GlobalMemoryStatusEx(memory) or memory[2]<2*1024**3:
                    raise RuntimeError("endurance memory reserve reached")
            tick=time.monotonic()
            session=f"replay{n}"
            manager.on_session_switch(session,parent_session_id="fixture")
            assert provider.session_id==session
            manager.on_turn_start(n+1,"Normalize a record")
            list(pool.map(trial,range(n,n+16)))
            manager.on_delegation("normalize","completed",child_session_id=session+"child")
            assert marker in manager.prefetch_all(marker,session_id=session)
            if n%256==0:
                manager.sync_all(session,"batch complete",session_id=session)
                assert manager.flush_pending(timeout=15)
                assert "batch complete" in provider.prefetch(session)
            manager.on_session_end([])
            assert manager.flush_pending(timeout=5)
            n+=16
            timings.append(time.monotonic()-tick)
            if not samples or time.monotonic()-start-samples[-1]["seconds"]>=(120 if paced else 10):
                sample(n)
            time.sleep(min(20,max(0,duration-(time.monotonic()-start))) if paced else 0.1)
    sample(n)
    with closing(provider.backend.sleep.connect()) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()==("ok",)
    assert n>=(8192 if paced else 512) and samples[-1]["handles"]<=samples[0]["handles"]+32
    assert max(s["working_set"] for s in samples)<samples[0]["working_set"]+64*1024**2
    assert max(s["node_bytes"] for s in samples)<samples[0]["node_bytes"]+128*1024**2
    (base/"state/soak-summary.json").write_text(json.dumps(dict(
        seconds=samples[-1]["seconds"],target_seconds=duration,initial_handles=samples[0]["handles"],final_handles=samples[-1]["handles"],calls=n,batches=len(timings),
        p95_batch_seconds=sorted(timings)[int(.95*len(timings))],
        peak_node=max(s["node_bytes"] for s in samples),
        peak_python=max(s["working_set"] for s in samples))))



def dispatch_batch(manager):
    from agent.inline_tool_executors import resolve_invoke_tool_executor,InlineToolContext
    from skill_batch import verified_batch
    from types import SimpleNamespace
    agent=SimpleNamespace(_memory_manager=manager)
    def invoke(name,args):
        handler=resolve_invoke_tool_executor(agent,name)
        assert handler
        return handler(agent,args,InlineToolContext(effective_task_id="synthetic"))
    rows=[dict(display="Mira Sun",key="ABC"),dict(display="Bo Lee",key="DEF")]
    for fmt,text in [("csv","contact,reference\n Mira   Sun, abc \nBo  Lee,def"),
                     ("json",json.dumps([dict(contact="Mira    Sun",reference="abc"),
                                        dict(contact="Bo  Lee",reference=" def ")]))]:
        assert verified_batch(invoke,"normalize_record",text,fmt,
            dict(contact="person",reference="ref"),dict(name="display",code="key"),rows)==rows
    assert resolve_invoke_tool_executor(agent,"jarvis_unregistered") is None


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
            assert manager.initialize_for_agent(session_id="fixture",hermes_home=str(a.home))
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
                assert "synthetic reply" in p.prefetch("archive"+marker)
            else:
                check_skill(engine)
                if engine.skills and engine.skills.enabled("apply_skills","improvement","sharing"):
                    dispatch_batch(manager)
                    preview=manager.handle_tool_call("jarvis_checklist",dict(workflow="deliver"))
                    assert json.loads(preview)==dict(checks=["checksum_matches"],verified=False)
                if sys.argv[1:] in (["soak"],["extended"],["endurance"]):
                    endurance(manager,p,marker)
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
    providers=sys.argv[1:]==["providers"]
    if not providers and sys.argv[1:]!=["regress"] and base.name in (".contained-dev",".contained-turn314","Jarvis-Hermes-Dev314","Jarvis-Stability-Dev"):
        from run_agent import AIAgent
        from agent.conversation_loop import run_conversation
    if (providers or sys.argv[1:]==["regress"]) and base.name==".contained-turn314":
        from dream_worker import temporary_storage
        temporary_storage(base)
        import pytest,contextlib
        log=base/("state/providers.txt" if providers else "state/upstream.txt")
        os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"]="1"
        class Progress:
            @pytest.fixture(autouse=True)
            def isolated_plugins(self,monkeypatch,request):
                if request.module.__name__.endswith("test_memory_provider_unavailable_warning"):
                    home=request.getfixturevalue("tmp_path")/".hermes"
                    home.mkdir()
                    monkeypatch.setenv("HERMES_HOME",str(home))
                from hermes_cli import plugins
                monkeypatch.setattr(plugins,"_plugin_manager",None)
                monkeypatch.setattr(plugins,"_plugin_managers_by_home",{})

            def pytest_runtest_logreport(self,report):
                if report.failed:
                    print(report.longrepr,flush=True)

        warnings_suite="tests/agent/test_memory_provider_unavailable_warning.py"
        targets=[warnings_suite] if providers else ["--ignore="+warnings_suite,"tests/agent"]
        with log.open("w",encoding="utf8",buffering=1) as stream,contextlib.redirect_stdout(stream),contextlib.redirect_stderr(stream):
            status=pytest.main(["-v","-s","--durations=10","--log-file=state/pytest.log","--tb=short","-p","no:cacheprovider","--noconftest",
                                *targets],plugins=[Progress()])
        if status:
            raise RuntimeError("upstream regression failure, see "+log.name)
        out.write_text("PASS: Hermes provider warnings" if providers else "PASS: Hermes memory core")
        sys.exit(0)
    if sys.argv[1:] in (["turn"],["live"],["crew"]):
        from agent.memory_manager import MemoryManager
        from agent_turn import exercise_turn
        encoder=None
        backend=Agent()
        try:
            manager=MemoryManager()
            if sys.argv[1:]==["crew"]:
                from crew_turn import exercise_crew
                exercise_crew(base,backend)
                out.write_text("PASS: CSV, Markdown and text QA recalled through Hermes with Qwen. Tasks stayed in QA.")
                sys.exit(0)
            manager.add_provider(LettaMemory(backend))
            assert manager.initialize_for_agent(session_id="turn",hermes_home=str(backend.home))
            model=None
            if sys.argv[1:]==["live"]:
                from dream_worker import Model
                model=Model(base)
            exercise_turn(manager,model)
            out.write_text("PASS: Hermes agent turn"+(" with local Qwen" if model else ""))
        finally:
            manager.shutdown_all()
            backend.close()
        sys.exit(0)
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
