import unittest
from blind_checks import challenge,samples
from night_cases import TOPICS


class BlindChecks(unittest.TestCase):
    def test_every_mutation_is_independently_rejected(self):
        for topic in TOPICS:
            rows=list(samples(topic))
            self.assertEqual([y for x,y in rows],["pass"]+["reject"]*7)
            fields=list(rows[0][0])
            report=dict(workflow=topic,checks=[fields[0]],trial=dict(proposal=fields))
            challenge(report)
            self.assertTrue(report["challenge"]["eligible"])
            self.assertEqual(report["challenge"]["after"],8)
            report["trial"]["proposal"]=["unknown"]
            challenge(report)
            self.assertFalse(report["challenge"]["eligible"])

    def test_nightly_proposals_on_disjoint_controls(self):
        from night_cases import experiment,seed_cases,SolarPlan
        from sleep_cycle import Sleep
        from sandbox import FLAGS
        from investigation import render,review_trial
        from solar_gateway import SCENARIOS
        from evolution import results
        from pathlib import Path
        import tempfile
        reports={}
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
            engine=Sleep(Path(tmp)/"night.sqlite",dict.fromkeys(FLAGS,True))
            seed_cases(engine)
            for task in TOPICS:
                model=SolarPlan(dict(hypothesis="Possible omission.",question="Why did this happen?",
                    finding="Missing evidence.",next_test="Check again.",
                    order=list(SCENARIOS[task][1]),original="test",variant="new"))
                flags=dict(ai_reflection=True,research=False,dreaming=True)
                current=engine.checklist("forge",task)
                report=experiment(engine,task,model,flags,23)
                review_trial(engine,report,model,flags)
                reports[task]=render(report)
                self.assertTrue(report["challenge"]["eligible"])
                self.assertEqual(engine.checklist("forge",task),current)
        self.assertEqual(sum(r["total"] for r in results(reports)),16)
        self.assertEqual(sum(r["after"] for r in results(reports,unseen=True)),32)
