import importlib.util
import sys
import types
import unittest
from pathlib import Path

stub=types.ModuleType('agent.memory_provider')
stub.MemoryProvider=object
stub.spawn_context_thread=lambda *a,**k:None
sys.modules.setdefault('agent',types.ModuleType('agent'))
sys.modules['agent.memory_provider']=stub
import letta_provider

class MemoryTests(unittest.TestCase):
    def test_large_note_is_archived_without_truncation_or_oversized_files(self):
        provider=letta_provider.LettaMemory()
        stored={}
        def call(kind,**args):
            if kind=='write_memory_file':stored[args['path']]=args['content'];return {'success':True}
            if kind=='read_memory_file':return {'content':stored[args['path']]}
            return {'entries':[]}
        provider.call=call
        content='A'*41000
        provider.write('archives/turn-test.md','Test archive',content)
        self.assertTrue(all(len(v)<=20000 for v in stored.values()))
        self.assertEqual(''.join(v.split('---\n',2)[2].removesuffix('\n') for v in stored.values()),content)
        self.assertTrue(all(p.startswith('archives/') for p in stored))

if __name__=='__main__':unittest.main()
