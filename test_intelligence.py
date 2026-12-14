from contextlib import closing
import tempfile
import unittest
from pathlib import Path

from learned_skills import demonstration
from sleep_cycle import Sleep
from sandbox import FLAGS
from recall import Index


class IntelligenceTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(temp.cleanup)
        self.flags=dict.fromkeys(FLAGS | {"synthesize","apply_skills"},True)
        self.engine=Sleep(Path(temp.name)/"evidence.sqlite",self.flags)
        self.skills=self.engine.skills

    def test_replay_and_holdouts(self):
        demonstration(self.engine)
        demonstration(self.engine)
        self.assertEqual(self.engine.cycle("deep"),0)
        self.assertEqual(self.engine.cycle(awake=lambda:True),0)
        self.assertEqual(self.engine.cycle(),1)
        self.assertEqual(self.engine.cycle(),0)
        restored=Sleep(self.engine.path,self.flags)
        for i in range(100):
            source={"person":f"  A{i}   Bee ","ref":f" pQ{i} "}
            self.assertEqual(restored.skills.apply("argus","normalize_record",source),
                             {"name":f"A{i} Bee","code":f"PQ{i}"})
            self.assertEqual(source["person"],f"  A{i}   Bee ")
        with closing(restored.connect()) as db:
            self.assertNotIn("Jo  Li","".join(db.iterdump()))
        for gate in ("sharing","skills","improvement","apply_skills","memory","reflection","synthesize"):
            self.flags[gate]=False
            self.assertIsNone(restored.skills.apply("argus","normalize_record",source))
            self.flags[gate]=True
        self.assertIsNone(restored.skills.apply("argus","normalize_record",{"wrong":"data"}))

    def test_no_holdout_leakage(self):
        for i,name in enumerate(["Bob","Tom"," Cat "," Dog "]):
            self.skills.observe("qa","names",{"person":name},{"name":name.strip()},holdout=i>=2)
        self.engine.cycle()
        self.assertIn("ambiguous",self.engine.report())
        self.assertIsNone(self.skills.apply("qa","names",{"person":" Fox "}))
        with self.assertRaises(ValueError):
            self.skills.observe("qa","names",{"person":"Bob"},{"name":"Bob"},holdout=True)

    def test_failed_candidate_is_not_training_and_dashboard_tracks_validation(self):
        from experience import Recorder
        from evolution import baseline
        engine=Sleep(self.engine.path.parent/"evidence.sqlite",self.flags)
        self.assertFalse(Recorder(engine).verified_transform("forge","rename",{"id":"a"},
                         lambda r:{"code":"wrong"},{"code":"a"}))
        self.assertEqual(baseline(engine.path.parent)["skills"],[])
        demonstration(engine)
        engine.cycle()
        self.assertEqual(baseline(engine.path.parent)["skills"],
                         [dict(task="normalize_record",status="validated",hits=2,total=2)])

    def test_contradiction_suspends_immediately(self):
        demonstration(self.engine)
        self.engine.cycle()
        src={"person":"  Al   Doe ","ref":" bCu "}
        self.assertTrue(self.skills.apply("forge","normalize_record",src))
        self.skills.observe("forge","normalize_record",src,{"name":"Al Doe","code":"bCu"},holdout=True)
        self.assertIsNone(self.skills.apply("forge","normalize_record",src))
        self.engine.cycle()
        self.assertIn("conflict",self.engine.report())
        self.assertIsNone(self.skills.apply("forge","normalize_record",src))

    def test_automatic_selection_and_fallback(self):
        from experience import Recorder
        recorder=Recorder(self.engine)
        def run(name,code,expected):
            return recorder.run_transform("forge","normalize_record",{"person":name,"ref":code},
                                          lambda row:expected,expected)
        demonstration(self.engine)
        self.engine.cycle()
        self.assertEqual(run(" Li  Wu "," miX ",{"name":"Li Wu","code":"MIX"})[1],"learned")
        self.assertEqual(run(" Jo  Doe "," cAsE ",{"name":"Jo Doe","code":"cAsE"})[1],"fallback")
        self.engine.cycle()
        self.assertIsNone(self.skills.apply("forge","normalize_record",{"person":"Q","ref":"A"}))
        with self.assertRaises(ValueError):
            recorder.run_transform("forge","other",{"id":"x"},lambda row:row,{"id":"y"})

    def test_semantic_threshold_and_fallback(self):
        entries=[dict(relative_path="a",content="feline"),dict(relative_path="b",content="railway")]
        def embed(text,query=False):
            return {"feline":(1.,0.,0.),"cat":(1.,0.,0.),"railway":(0.,1.,0.)}.get(text,(0.,0.,1.))
        self.assertFalse(Index(entries).search("cat"))
        index=Index(entries,embed)
        self.assertIn("feline",index.search("cat"))
        self.assertNotIn("railway",index.search("cat"))
        self.assertFalse(index.search("unrelated"))

    def test_join_and_transfer(self):
        from experience import Recorder
        self.flags["transfer"]=True
        for i,text in enumerate(("aB","bC","cD","dE")):
            self.skills.observe("forge","sku",{"zone":" us ","id":text},
                                {"label":"US-"+text.upper()},holdout=i>=2)
        self.engine.cycle()
        row={"zone":" uk ","id":"gH"}
        expected={"label":"UK-GH"}
        self.assertEqual(self.skills.apply("argus","sku",row),expected)
        recorder=Recorder(self.engine)
        self.assertEqual(recorder.run_transform("argus","catalog",row,None,expected),(expected,"transferred"))
        self.assertIsNone(self.skills.transfer("argus","catalog",row,{"label":"wrong"}))
        self.assertIsNone(self.skills.transfer("argus","catalog",{"zone":"","id":"x"},expected))
        self.flags["sharing"]=False
        self.assertIsNone(self.skills.transfer("argus","catalog",row,expected))
        self.flags["transfer"]=False
        self.assertIsNone(self.skills.transfer("forge","catalog",row,expected))

    def test_calendar_and_split_contracts_survive_restart(self):
        examples=[("2024-02-29","North | A"),("1999-12-31","South|B"),
                  ("2000-01-01","East | C"),("2026-06-07","West|D")]
        for i,(stamp,ref) in enumerate(examples):
            region,code=ref.split("|")
            self.skills.observe("qa","shipment",{"stamp":stamp,"ref":ref},
                {"date":stamp.replace("-",""),"region":region.strip(),"code":code.strip()},holdout=i>=2)
        self.engine.cycle()
        skills=Sleep(self.engine.path,self.flags).skills
        apply=lambda stamp,ref:skills.apply("argus","shipment",dict(stamp=stamp,ref=ref))
        self.assertEqual(apply("2032-02-29"," Zürich | Z9 "),dict(date="20320229",region="Zürich",code="Z9"))
        for invalid in ("2031-02-29","2026-13-01","03/04/2026","20261213"):
            self.assertIsNone(apply(invalid,"City|X"))
        for invalid in ("City|","|X","City|X|other","City"):
            self.assertIsNone(apply("2026-12-13",invalid))

    def test_transfer_checklist_requires_consensus_and_cannot_approve(self):
        self.flags["transfer"]=True
        def train(task):
            for case,role,value in [("pair","failure",False),("pair","correction",True),
                                    ("ok","holdout",True),("bad","holdout",False)]:
                self.engine.record("forge",task,case,role,dict(required=value),"pass" if value else "reject")
            self.engine.cycle()
        propose=lambda sources:self.engine.suggest_checks("argus","third",sources,["required"])
        train("first")
        self.assertFalse(propose(["first","first"]))
        self.assertFalse(propose(["first","second"]))
        train("second")
        self.assertEqual(propose(["first","second"]),["required"])
        self.assertEqual(self.engine.advise("argus","third",{"required":True})["recommendation"],"review")
        for gate in ("memory","sharing","apply_skills","transfer"):
            self.flags[gate]=False
            self.assertFalse(propose(["first","second"]))
            self.flags[gate]=True
        self.engine.record("forge","third","job","failure",{"required":False},"reject")
        self.assertFalse(propose(["first","second"]))

    def test_model_cannot_route_to_a_different_team_checklist(self):
        from crew_turn import select_workflow
        for value in ({"workflow":"team_txt"},{"workflow":"team_csv","approve":True},{"workflow":"none"}):
            with self.assertRaises(ValueError):
                select_workflow(lambda *_:value,"csv","status.csv")

    def test_thirty_night_replay_and_late_contradiction(self):
        from datetime import date,timedelta
        from unittest.mock import patch
        from sleep_cycle import Sleep
        path=self.engine.path
        for i in range(30):
            stamp=(date(2026,12,10)+timedelta(days=i)).isoformat()+"T23:00:00+00:00"
            with patch.object(Sleep,"now",return_value=stamp):
                s=Sleep(path,self.flags)
                for role,case,valid in (("failure","pair",False),("correction","pair",True),
                                        ("holdout","ok",True),("holdout","bad",False)):
                    receipt=("forge","daily",case+str(i),role,{"intact":valid},"pass" if valid else "reject")
                    self.assertTrue(s.record(*receipt))
                    self.assertFalse(s.record(*receipt))
                self.assertEqual(s.checklist("argus","daily"),[])
                s.cycle("light")
                s=Sleep(path,self.flags)
                self.assertFalse(s.checklist("argus","daily"))
                s.cycle()
                self.assertEqual(s.checklist("argus","daily"),["intact"])
                self.assertEqual(s.cycle(),0)
        with closing(s.connect()) as db:
            self.assertEqual(db.execute("SELECT COUNT(*),COUNT(DISTINCT recorded) FROM experience").fetchone(),(120,30))
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(),("ok",))
        s.record("forge","daily","contradiction","holdout",{"intact":True},"reject")
        self.assertFalse(s.checklist("argus","daily"))
        s.cycle()
        self.assertFalse(Sleep(path,self.flags).checklist("argus","daily"))
