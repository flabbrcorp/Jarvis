import tempfile
import unittest
from pathlib import Path
from threading import Event

from sandbox import FLAGS
from sleep_cycle import Sleep, archive_receipt, fixture, sleep_depth, watch


class SleepTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.flags = dict.fromkeys(FLAGS,True)
        self.engine = Sleep(Path(tmp.name)/"memory.sqlite",self.flags)

    def test_three_stages_and_restart(self):
        s = self.engine
        fixture(s)
        self.assertEqual(s.cycle("light"),1)
        self.assertEqual(s.cycle("deep"),1)
        self.assertFalse(s.checklist("forge","export_bundle"))
        self.assertEqual(s.cycle(),1)
        resumed = Sleep(s.path,self.flags)
        for content in [b"clean",b"",b"clean ",bytes(range(255))]:
            obs, verdict = archive_receipt(b"clean",content)
            self.assertTrue(obs["readable"])
            self.assertEqual(resumed.advise("argus","export_bundle",obs)["recommendation"],verdict)
        self.assertEqual(resumed.advise("argus","export_bundle",{})["recommendation"],"review")
        fixture(resumed)
        self.assertEqual(resumed.cycle(),0)

    def test_new_workflow_and_contradictory_evidence(self):
        s = self.engine
        def submit(cid,role,verified,outcome):
            s.record("qa","restore",cid,role,{"matches_original":verified},outcome)
        submit("pair","failure",False,"reject")
        submit("pair","correction",True,"pass")
        s.cycle()
        self.assertFalse(s.checklist("qa","restore"))
        submit("ok","holdout",True,"pass")
        submit("bad","holdout",False,"reject")
        s.cycle()
        self.assertEqual(s.checklist("qa","restore"),["matches_original"])
        submit("exception","holdout",True,"reject")
        self.assertFalse(s.checklist("qa","restore"))
        s.cycle()
        self.assertIn("conflict",s.report())
        self.assertFalse(s.checklist("qa","restore"))

    def test_invalid_and_duplicate_evidence(self):
        s = self.engine
        fixture(s)
        for key,value in [("a",True),("new",1),("../outside",True)]:
            with self.assertRaises(ValueError):
                s.record("forge","export_bundle",key,"holdout",{"x":value},"pass")

    def test_pause_and_resume(self):
        fixture(self.engine)
        awake = iter([False,True])
        self.assertEqual(self.engine.cycle(awake=lambda:next(awake)),0)
        self.assertEqual(self.engine.cycle(),3)

    def test_monitor(self):
        fixture(self.engine)
        stop = Event()
        def report():
            stop.set()
        watch(self.engine,report,stop,lambda:"light")
        self.assertIn("(deep)",self.engine.report())
        for seconds,cpu,available,stage in [(0,0,True,None),(350,5,True,"light"),
                (950,15,True,"deep"),(1900,10,True,"dream"),(1900,85,True,None),
                (1900,None,True,None),(1900,0,False,None)]:
            self.assertEqual(sleep_depth(seconds,cpu,available),stage)

    def test_monitor_wakes_before_commit(self):
        fixture(self.engine)
        stop = Event()
        samples = iter(["dream","dream",None])
        def sample():
            stage = next(samples)
            if stage is None:
                stop.set()
            return stage
        watch(self.engine,lambda:self.fail("unexpected promotion"),stop,sample)
        self.assertEqual(self.engine.cycle(),3)

    def test_gates(self):
        fixture(self.engine)
        self.flags["consolidation"]=False
        self.assertEqual(self.engine.cycle(),0)
        self.flags["consolidation"]=True
        self.engine.cycle()
        self.flags["sharing"]=False
        self.assertFalse(self.engine.checklist("argus","export_bundle"))
        self.assertTrue(self.engine.checklist("forge","export_bundle"))
        self.flags["improvement"]=False
        self.assertFalse(self.engine.checklist("forge","export_bundle"))
