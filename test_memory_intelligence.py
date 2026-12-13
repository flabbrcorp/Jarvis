import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from test_letta_provider import letta_provider
from experience import Recorder
from sleep_cycle import Sleep


class RecallTests(unittest.TestCase):
    def setUp(self):
        self.files = {}
        self.p = letta_provider.LettaMemory()
        self.p.call = self.backend

    def backend(self, kind, **args):
        if kind == "write_memory_file":
            self.files[args["path"]] = args["content"]
            return {}
        if kind == "read_memory_file":
            return {"content":self.files[args["path"]]}
        return {"entries":[dict(relative_path=k, content=v) for k,v in self.files.items()]}

    def remember(self, value):
        return json.loads(self.p.handle_tool_call("letta_remember",dict(name="habit",content=value)))

    def test_revision(self):
        old = self.remember("padding " * 5000 + "Inspect the bundle digest.")
        self.assertIn("digest", self.p.prefetch("archive checksum"))
        self.remember("Check the spreadsheet")
        self.assertFalse(self.p.prefetch("digest"))
        self.assertIn("spreadsheet",self.p.prefetch("csv"))
        self.p.restore_fact("habit",old["revision"])
        self.assertIn("digest",self.p.prefetch("checksum"))
        self.assertFalse(self.p.prefetch("Supervised task digest"))
        self.files[old["paths"][0]] += "corrupt"
        self.p.refresh()
        self.assertFalse(self.p.prefetch("digest"))
        with self.assertRaises(ValueError):
            self.p.restore_fact("habit",old["revision"])

    def test_failed_write(self):
        self.remember("original")
        self.p.call = lambda kind,**kw: {} if kind=="read_memory_file" else self.backend(kind,**kw)
        with self.assertRaises(RuntimeError):
            self.remember("scratch")
        self.p.refresh()
        self.assertIn("original",self.p.prefetch("original"))
        self.assertFalse(self.p.prefetch("scratch"))


class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.engine = Sleep(Path(tmp.name)/"db",json.loads(Path("features.json").read_text()))
        self.r = Recorder(self.engine)
        self.args = ("forge","deliver","alpha","first",{"valid":False},"reject")

    def test_replay_after_interrupted_delivery(self):
        with patch.object(self.engine,"record",side_effect=OSError):
            with self.assertRaises(OSError):
                self.r.complete(*self.args)
        self.r = Recorder(self.engine)
        self.assertFalse(self.r.complete(*self.args))
        with self.assertRaises(ValueError):
            self.r.complete(*self.args,holdout=True)
        self.r.execute("forge","deliver","alpha","second",lambda:b"private-data",
                       lambda x:({"valid":True},"pass"))
        with closing(self.engine.connect()) as db:
            self.assertEqual(db.execute("SELECT role FROM experience ORDER BY rowid").fetchall(),
                             [("failure",),("correction",)])
            self.assertNotIn("private-data","".join(db.iterdump()))
        self.engine.cycle()
        self.assertFalse(self.engine.checklist("argus","deliver"))

    def test_disabled_and_invalid(self):
        with self.assertRaises(ValueError):
            self.r.complete(*self.args[:4],{"valid":"text"},"pass")
        self.engine.flags["memory"]=False
        self.assertFalse(self.r.complete(*self.args))
        with closing(self.engine.connect()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM attempts").fetchone()[0],0)

    def test_dashboard_reports_pending_and_recovered_attempts(self):
        from evolution import baseline
        folder = self.engine.path.parent
        engine = Sleep(folder/"evidence.sqlite",self.engine.flags)
        self.assertIsNone(baseline(folder)["capture"])
        recorder = Recorder(engine)
        with patch.object(engine,"record",side_effect=OSError):
            with self.assertRaises(OSError):
                recorder.complete(*self.args)
        self.assertEqual(baseline(folder)["capture"]["pending"],1)
        Recorder(engine).complete("forge","deliver","alpha","second",{"valid":True},"pass")
        self.assertEqual(baseline(folder)["capture"],dict(attempts=2,corrected=1,pending=0))
