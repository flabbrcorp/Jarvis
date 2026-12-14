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

    def test_postmortem_and_question_history(self):
        from investigation import review_trial,render
        self.engine.flags["follow_up"]=True
        prompts=[]
        def ask(prompt,grammar,seed):
            prompts.append(prompt)
            if "finding" in grammar:
                return dict(finding="This requires a check.",next_test="Try a second member.")
            return dict(question="Can a ZIP contain multiple members?",hypothesis="Extra members may escape detection.")
        report=dict(owner="forge",workflow="export_bundle",seed=7,history=[],sources=[],
                    reflection=dict(question="What failed?"),trial=analyze_zip(
                        dict(expected="a",actual="a",extras=["b"]),["checksum_matches"]))
        review_trial(self.engine,report,ask,self.flags)
        self.assertIn("reject",prompts[0])
        self.assertIn("Try a second member",render(report))
        self.assertTrue(report["follow_up"]["sources"])
        review_trial(self.engine,report,ask,self.flags)
        self.assertIn("multiple members",prompts[2])
        self.assertEqual(report["follow_up"]["status"],"duplicate")
        self.assertEqual(self.engine.checklist("forge","export_bundle"),["checksum_matches"])

    def test_postmortem_no_match_and_failure(self):
        from investigation import review_trial
        self.engine.flags["follow_up"]=True
        report=dict(owner="forge",workflow="export_bundle",seed=7,reflection=dict(question="What?"))
        def ask(*args):
            return dict(question="Starlight nebula?",hypothesis="Unclear explanation.")
        review_trial(self.engine,report,ask,self.flags)
        self.assertEqual(report["follow_up"]["sources"],[])
        self.assertNotIn("interpretation",report["follow_up"])
        def fail(*args):
            raise TimeoutError
        review_trial(self.engine,report,fail,self.flags)
        self.assertIn("incomplete",report["follow_up"]["status"])

    def test_extra_files_with_and_without_extensions_in_either_order(self):
        from investigation import zip_probes,probe_summary
        results=zip_probes()
        self.assertEqual({(r["extra"],r["payload_first"]) for r in results},
                         {(name,order) for name in ("notes","notes.txt") for order in (True,False)})
        self.assertTrue(all(r["readable"] and r["digest_matches"] and not r["valid"] for r in results))
        self.assertIn("4/4",probe_summary({"probes":results}))

    def test_secondary_storage_rejects_lab(self):
        from contained import stage
        with self.assertRaises(ValueError):
            stage("lab",secondary=True)

    def test_filename_changes_archive_but_preserves_payload(self):
        from investigation import rename_probe
        self.assertEqual(rename_probe(),dict(same_payload=True,same_archive=False,
                                             original_valid=True,renamed_valid=False))

    def test_local_evidence_cannot_verify_service_outcomes(self):
        from investigation import review_trial
        self.engine.flags["follow_up"]=True
        report=dict(owner="forge",workflow="json_record",seed=3,reflection=dict(question="Why?"),
                    trial=dict(control_failures=[dict(typed_values=False)]))
        calls=[]
        def ask(*a):
            calls.append(a)
            return dict(question="Do missing typed values trigger downstream failures?",
                        hypothesis="Typed values could be missing.")
        review_trial(self.engine,report,ask,self.flags)
        self.assertEqual(len(calls),1)
        self.assertEqual(report["follow_up"]["status"],"no matching local evidence")
        self.assertNotIn("interpretation",report["follow_up"])
        self.assertFalse(research("Do production services use ZIP?", "ZIP",library()))

    def test_night_history_is_time_ordered_scoped_and_optional(self):
        from investigation import review_trial,past_questions
        root=self.engine.path.parent
        def night(day):
            folder=root/("night-2026-12-"+day)
            folder.mkdir()
            return Sleep(folder/"evidence.sqlite",dict(self.engine.flags,history=True,follow_up=True))
        first=night("11")
        second=night("12")
        def report():
            return dict(owner="forge",workflow="export_bundle",seed=5,reflection=dict(question="What failed?"))
        prompts=[]
        def model(prompt,*a):
            prompts.append(prompt)
            return dict(question="Could duplicate entries matter?",hypothesis="Two names could match.")
        flags=dict(self.flags,research=False)
        review_trial(first,report(),model,flags)
        result=report()
        review_trial(second,result,model,flags)
        self.assertIn("could duplicate entries matter",prompts[-1])
        self.assertEqual(result["follow_up"]["status"],"duplicate")
        self.assertFalse(past_questions(first,"forge","export_bundle"))
        self.assertFalse(past_questions(second,"argus","export_bundle"))
        self.assertFalse(past_questions(second,"forge","json_record"))
        second.flags["history"]=False
        self.assertFalse(past_questions(second,"forge","export_bundle"))

    def test_references_follow_the_investigated_workflow(self):
        for task,question in (("csv_export","Are missing rows detected by header checks?"),
                              ("json_record","Do extra keys change a record?"),
                              ("sqlite_restore","Can counting rows detect changed identifiers?")):
            docs=library(task)
            self.assertNotIn("lab/delivery-contract",docs)
            self.assertTrue(research(question,task,docs))
            self.assertEqual(research("Which galaxy contains Andromeda?",task,docs),[])
