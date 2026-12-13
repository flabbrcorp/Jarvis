import tempfile
import unittest
from pathlib import Path
from threading import Event

from dream_lab import watch_idle
from investigation import analyze_zip, compile_zip, evidence, library, research, summarize
from sandbox import FLAGS
from sleep_cycle import Sleep, fixture


class Investigations(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.engine=Sleep(Path(tmp.name)/"test.sqlite",dict.fromkeys(FLAGS,True))
        fixture(self.engine)
        self.engine.cycle()
        self.flags=dict.fromkeys(["ai_reflection","research","dreaming"],True)

    def test_each_mutation(self):
        for mutation in ("extra_member","replace_content","empty_delivery"):
            plan=dict(mutation=mutation,original="a",variant="a")
            t=analyze_zip(compile_zip(plan),["checksum_matches"])
            self.assertEqual(t["verified"],"reject")
            self.assertEqual(t["current"],"pass" if mutation=="extra_member" else "reject")
            self.assertEqual((t["baseline_hits"],t["candidate_hits"]),(3,4))
            self.assertIn("exact_members",t["proposal"])

    def test_invalid_payloads(self):
        with self.assertRaises(ValueError):
            compile_zip(dict(mutation="execute",original="a",variant="b"))
        for payload in ("../outside","$command","z"*21):
            with self.assertRaises(ValueError):
                analyze_zip(dict(expected="a",actual=payload,extras=[]),[])

    def test_no_generated_training_or_holdout_access(self):
        before=evidence(self.engine,"forge","export_bundle")
        self.assertEqual(len(before),1)
        self.assertEqual(set(before[0]),{"correction","failure"})
        replies=iter([dict(hypothesis="Maybe.",question="Are extra ZIP members allowed?"),
                      dict(finding="Ignored.",next_test="Try extras."),
                      dict(mutation="extra_member",original="demo",variant="new")])
        report=summarize(self.engine,"forge","export_bundle",lambda *a:next(replies),self.flags)
        self.assertIn("proposal",report["trial"])
        self.assertEqual(self.engine.checklist("forge","export_bundle"),["checksum_matches"])
        self.assertEqual(evidence(self.engine,"forge","export_bundle"),before)
        self.assertEqual(self.engine.cycle(),0)

    def test_switches_and_irrelevant_sources(self):
        self.assertFalse(research("starlight","cosmos",library()))
        self.flags["dreaming"]=self.flags["research"]=False
        result=summarize(self.engine,"forge","export_bundle",lambda *a:dict(question="Why?"),self.flags)
        self.assertNotIn("dream",result)
        self.assertEqual(result["sources"],[])
        self.flags["ai_reflection"]=False
        self.assertIsNone(summarize(self.engine,"forge","export_bundle",None,self.flags))

    def test_replay_feedback_and_research_gap(self):
        prompts=[]
        replies=iter([dict(hypothesis="Unclear.",question="Starlight?"),
                      dict(mutation="empty_delivery",original="a",variant="b"),
                      dict(mutation="extra_member",original="x",variant="y")])
        def ask(prompt,*args):
            prompts.append(prompt)
            return next(replies)
        r=summarize(self.engine,"forge","export_bundle",ask,self.flags)
        self.assertNotIn("research",r)
        self.assertIn("Previous trials",prompts[-1])
        self.assertEqual([t["decision"] for t in r["history"]],["reject","pass"])

    def test_unfamiliar_task_no_invented_verdict(self):
        for role,ok in [("failure",False),("correction",True)]:
            self.engine.record("reviewer","csv_export","pair",role,{"headers":ok},"pass" if ok else "reject")
        self.engine.cycle()
        self.flags["research"]=False
        replies=iter([dict(hypothesis="Missing.",question="Why?"),
                      dict(scenario="Omit header.",change="omit",check="headers")])
        result=summarize(self.engine,"reviewer","csv_export",lambda *a:next(replies),self.flags)
        self.assertEqual(result["trial"]["verified"],"unknown")
        self.assertNotIn("proposal",result["trial"])

    def test_watch_cancels_on_resume(self):
        calls=[]
        class Stop(Event):
            def wait(self,seconds):
                return self.is_set()
        stop=Stop()
        samples=iter(["light","dream",None])
        def run(root,mode,cancel):
            calls.append(mode)
            self.assertTrue(cancel())
            stop.set()
            raise InterruptedError()
        watch_idle(None,lambda:next(samples),stop,run)
        self.assertEqual(calls,["review"])
