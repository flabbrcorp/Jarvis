import json
import unittest
from skill_batch import rows,verified_batch


class BatchTests(unittest.TestCase):
    def test_malformed_inputs(self):
        for value,kind in [('a,a\n1,2','csv'),('a,b\n1','csv'),
                           ('[{"a":"x","a":"y"}]','json'),('[]','json'),
                           (json.dumps([{"a":"x"}]*129),'json')]:
            with self.assertRaises(ValueError):
                rows(value,kind)

    def test_whole_batch_requires_independent_match(self):
        def call(tool,args):
            self.assertEqual(tool,"jarvis_transform")
            return json.dumps(dict(proposal={"key":args["record"]["code"].upper()},verified=False))
        def run(expected):
            return verified_batch(call,"example","ref\na\nb","csv",{"ref":"code"},{"key":"id"},expected)
        expected=[{"id":"A"},{"id":"B"}]
        self.assertEqual(run(expected),expected)
        self.assertIsNone(run(expected[::-1]))
        with self.assertRaises(ValueError):
            run(expected[:1])

    def test_bad_mappings_and_self_approval(self):
        def run(mapping):
            return verified_batch(lambda *a:'{"proposal":{"key":"a"},"verified":true}',
                "example","ref,label\na,b","csv",mapping,{"key":"id"},[{"id":"a"}])
        with self.assertRaises(ValueError):
            run({"ref":"code","label":"code"})
        self.assertIsNone(run({"ref":"code","label":"name"}))

class ProviderLifecycleTests(unittest.TestCase):
    def test_completed_sync_is_visible_before_shutdown(self):
        from test_letta_provider import letta_provider
        files={}
        def call(kind,**args):
            if kind=="write_memory_file":
                files[args["path"]]=args["content"]
                return {}
            if kind=="read_memory_file":
                return {"content":files[args["path"]]}
            return {"entries":[dict(relative_path=k,content=v) for k,v in files.items()]}
        provider=letta_provider.LettaMemory()
        provider.call=call
        provider.primary=True
        for i in range(8):
            provider.on_session_switch(f"session{i}")
            provider.sync_turn(f"question{i}",f"answer{i}")
            self.assertIn(f"answer{i}",provider.prefetch(f"question{i}"))
        self.assertEqual(len(files),8)
        provider.shutdown()
        self.assertFalse(provider.prefetch("question7"))

    def test_unavailable_skill_cannot_approve_output(self):
        from test_letta_provider import letta_provider
        p=letta_provider.LettaMemory()
        self.assertEqual(json.loads(p.handle_tool_call("jarvis_transform",{})),
                         dict(proposal=None,verified=False))
