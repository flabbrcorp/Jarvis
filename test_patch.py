"""Integration checks for packaged dashboard, synthetic routes and lab cases."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

import evolution
from night_cases import TOPICS, SolarPlan, experiment, seed_cases
from sandbox import FLAGS
from sleep_cycle import Sleep
from solar_gateway import SCENARIOS,SOLAR,route


class PatchTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.folder=self.root/".contained-lab/state/night-2026-12-13"
        self.folder.mkdir(parents=True)
        self.engine=Sleep(self.folder/"evidence.sqlite",dict.fromkeys(FLAGS,True))
        seed_cases(self.engine)
        (self.root/".night-2026-12-13.json").write_text(json.dumps(dict(
            status="Waiting",updated="2026-12-13T21:00:00",start="2026-12-13T22:00:00",
            end="2026-12-14T07:00:00",last_route={})))
        ctx=patch.object(evolution,"BASE",self.root)
        ctx.start()
        self.addCleanup(ctx.stop)

    def test_preflight_is_separate_from_real_runs(self):
        state=evolution.snapshot("../../unexpected")
        self.assertEqual(state["day"],"2026-12-13")
        self.assertEqual(state["baseline"],dict(receipts=16,validated=4,hits=8,total=8,simulations=12,
            capture=dict(attempts=16,corrected=4,pending=0)))
        self.assertFalse(any(state["reports"].values()))
        self.assertEqual(state["scores"],[])
        self.assertEqual(set(state["reports"]),set(TOPICS))

    def test_archived_scores_and_model(self):
        (self.folder/"csv_export.md").write_bytes(
            "Model: Qwen\r\nFixed controls · current 2/4 · candidate 4/4\r\n".encode())
        state=evolution.snapshot("")
        self.assertEqual(state["routes"]["csv_export"],"Qwen")
        self.assertEqual(state["scores"],[dict(topic="csv_export",before=2,after=4,total=4)])
        self.assertFalse(evolution.results({"bad":"Fixed controls · current 5/4 · candidate 4/4"}))

    def test_gateway_and_replay(self):
        for task in TOPICS:
            data=dict(hypothesis="Missing data.",question="Was the result valid?",
                      finding="Verify the result.",next_test="Repeat the check.",
                      order=list(SCENARIOS[task][1]),original="sample",variant="different")
            conn=Mock()
            response=conn.return_value.getresponse.return_value
            response.status=200
            response.read.return_value=json.dumps(dict(model=SOLAR,choices=[
                dict(message=dict(content=json.dumps(data)))])).encode()
            plan=route(task,lambda:"test-private-placeholder",conn)
            self.assertEqual(plan,{"solar":data})
            conn.assert_called_once_with("inference-api.nousresearch.com",timeout=12)
            request=json.loads(conn.return_value.request.call_args.kwargs["body"])
            self.assertEqual(request["model"],SOLAR)
            report=experiment(self.engine,task,SolarPlan(plan["solar"]),
                              dict(ai_reflection=True,research=True,dreaming=True),12)
            self.assertEqual(report["trial"]["candidate_hits"],4)

    def test_offline_on_failure(self):
        conn=Mock()
        self.assertIn("reason",route("csv_export",lambda:None,conn))
        conn.assert_not_called()
        response=conn.return_value.getresponse.return_value
        for status in (301,401,429,500,200):
            response.status=status
            response.read.return_value=b'{"choices":[]}'
            self.assertIn("reason",route("csv_export",lambda:"fake-test-only",conn))
        conn.side_effect=TimeoutError()
        self.assertIn("reason",route("csv_export",lambda:"fake-test-only",conn))

    def test_load_panel_ignores_stale_results_and_raw_logs(self):
        folder=self.root/".contained-dev/state"
        folder.mkdir(parents=True)
        sample=dict(seconds=300.1,requests=4096,handles=185,node_bytes=200000000,
                    working_set=300000000,prompt="must stay private")
        (folder/"soak.json").write_text(json.dumps([sample]))
        (folder/"soak-summary.json").write_text(json.dumps(dict(seconds=300.1,calls=128)))
        data=evolution.snapshot("")["development"]
        self.assertNotIn("prompt",data)
        self.assertFalse(data["completed"])
        (folder/"soak-summary.json").write_text(json.dumps(dict(seconds=300.1,calls=4096)))
        self.assertTrue(evolution.development()["completed"])
        (folder/"soak.json").write_text("[")
        self.assertIsNone(evolution.development())

    def test_recall_panel_exports_counts_only(self):
        path=self.root/"retrieval.json"
        row=dict(top_one=9,total=12,unrelated_returns=0,unrelated=4,private="secret")
        path.write_text(json.dumps(dict(hybrid=row,lexical=row)))
        report=evolution.recall_metrics(self.root)
        self.assertEqual(report["hybrid"]["top_one"],9)
        self.assertNotIn("secret",str(report))
        self.assertIsNone(evolution.recall_metrics(self.root,transfer=True))
        path.write_text(json.dumps(dict(transfer=dict(hybrid=row,lexical=row))))
        self.assertEqual(evolution.recall_metrics(self.root,transfer=True),report)
        for invalid in (True,13,-1,"12"):
            row["top_one"]=invalid
            path.write_text(json.dumps(dict(hybrid=row,lexical=row)))
            self.assertIsNone(evolution.recall_metrics(self.root))

    def test_overnight_launcher_only_uses_local_model(self):
        import overnight
        from datetime import datetime
        class Clock(datetime):
            @classmethod
            def now(cls):
                return cls(2026,12,13,23)
        calls=[]
        def invoke(root,exe,args,**kwargs):
            self.assertEqual(len(args),7)
            calls.append(args[5])
            if args[5]!="check":
                (self.folder/(TOPICS[int(args[5])]+".md")).write_text("Synthetic")
        with (patch.object(overnight,"BASE",self.root),
              patch.object(overnight,"prepare",return_value=self.folder.parent.parent),
              patch.object(overnight.shutil,"copyfile"),
              patch.object(overnight,"launch",side_effect=invoke),
              patch.object(overnight,"datetime",Clock),
              patch.object(overnight,"available",return_value=True),
              patch.object(overnight,"WindowsIdle") as idle,
              patch.object(overnight,"time") as timer,
              patch("solar_gateway.lab_key",side_effect=AssertionError("credential access")),
              patch("solar_gateway.route",side_effect=AssertionError("remote route"))):
            idle.return_value.sample.return_value="dream"
            timer.time.side_effect=range(0,400000,4000)
            overnight.main("2026-12-13")
        self.assertEqual(calls,["check","0","1","2","3"])
        data=json.loads((self.root/".night-2026-12-13.json").read_text())
        self.assertEqual(data["last_route"],dict.fromkeys(TOPICS,"Local Qwen 3.5 4B"))
        self.assertFalse((self.folder.parent.parent/"night-plan.json").exists())

    def test_stability_profile_requires_matching_marker_and_separate_recovery(self):
        profile=self.root/"profile"
        state=profile/"state"
        state.mkdir(parents=True)
        sample=dict(seconds=28801.5,target_seconds=28800,requests=22016,handles=200,
                    node_bytes=150000000,working_set=320000000)
        (state/"soak.json").write_text(json.dumps([sample]))
        (state/"soak-summary.json").write_text(json.dumps(dict(seconds=28801.5,calls=22016)))
        marker=profile/".jarvis-dev"
        marker.write_text("other checkout")
        with patch.object(evolution,"STABILITY",profile):
            self.assertIsNone(evolution.development())
            marker.write_text(str(self.root))
            stats=evolution.development()
            self.assertTrue(stats["completed"])
            self.assertFalse(stats["restored"])
            result=state/"result.txt"
            result.write_text("Traceback: private information")
            self.assertTrue(evolution.development()["failed"])
            self.assertNotIn("private",str(evolution.development()))
            result.write_text("PASS: isolated backup restore")
            self.assertTrue(evolution.development()["restored"])
