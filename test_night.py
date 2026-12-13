import unittest
from night_cases import CASES, experiment, measure, seed_cases
from sleep_cycle import Sleep
from sandbox import FLAGS
from pathlib import Path
import tempfile


class NightTests(unittest.TestCase):
    def test_synthetic_workflows(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
            engine=Sleep(Path(temp)/"local.sqlite",dict.fromkeys(FLAGS,True))
            seed_cases(engine)
            seed_cases(engine)
            for task,(_,choices) in CASES.items():
                self.assertEqual(measure(task,"clean","ok")[1],"pass")
                for choice in choices:
                    self.assertEqual(measure(task,choice,"ok")[1],"reject")
                original=engine.checklist("forge",task)
                self.assertTrue(original)
                replies=iter([dict(hypothesis="Unclear.",question="How?"),
                              dict(mutation=choices[0],original="one",variant="two"),
                              dict(mutation=choices[1],original="three",variant="four")])
                r=experiment(engine,task,lambda *args:next(replies),
                             dict(ai_reflection=True,research=False,dreaming=True),42)
                self.assertEqual(r["trial"]["candidate_hits"],4)
                self.assertEqual(r["trial"]["current"],"pass")
                self.assertEqual(engine.checklist("forge",task),original)
