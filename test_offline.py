import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from sandbox import BASE, FLAGS, Store, setup
from test_letta_provider import letta_provider
import reliability


class OfflineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mode = Path(sys.prefix).name[1:]
        cls.root = setup(mode)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=self.root / "tmp")
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name),dict.fromkeys(FLAGS,True))

    def test_boundary(self):
        with self.assertRaises(RuntimeError):
            setup("production")
        with self.assertRaises(RuntimeError):
            setup(Path(sys.prefix).name[1:])
        with self.assertRaises(PermissionError):
            sys.audit("open","D:/sentinel","r",0)
        with self.assertRaises(PermissionError):
            sys.audit("socket.connect",None,("localhost",1))
        with self.assertRaises(RuntimeError):
            letta_provider.LettaMemory(self.store).initialize("t",hermes_home=BASE)

    def test_recall_after_restart(self):
        provider = letta_provider.LettaMemory(self.store)
        provider.initialize("t",hermes_home=self.store.home)
        provider.handle_tool_call("letta_remember",dict(name="sample",content="purple comet"))
        second = letta_provider.LettaMemory(Store(self.store.root,self.store.flags))
        second.initialize("next",hermes_home=self.store.home)
        self.assertIn("purple",second.prefetch("comet"))
        self.assertFalse(second.prefetch("Supervised task comet"))
        self.assertFalse(second.prefetch("orange"))

    def test_replay_and_rollback(self):
        s = self.store
        self.assertFalse(s.run("forge","publish"))
        s.snapshot()
        s.consolidate()
        s.consolidate()
        self.assertTrue(s.run("argus","publish"))
        self.assertFalse(s.run("argus","report"))
        s.snapshot(True)
        self.assertFalse(s.run("forge","publish"))

    def test_partial_checklist_stays_inactive(self):
        s = self.store
        s.run("forge","publish",["attachment"])
        s.consolidate()
        self.assertFalse(s.run("forge","publish"))

    def test_switches(self):
        for flag in ["sharing","learning","skills","reflection","improvement"]:
            (self.store.root / flag).mkdir()
            s = Store(self.store.root / flag,dict.fromkeys(FLAGS,True))
            s.flags[flag] = False
            s.run("forge","report")
            s.consolidate()
            self.assertFalse(s.run("argus","report"), flag)
            if flag == "sharing":
                self.assertTrue(s.run("forge","report"))
            s.flags["memory"] = False
            with self.assertRaises(RuntimeError):
                s.call("list_memory")
            s.flags["dashboard"] = False
            with self.assertRaises(RuntimeError):
                s.dashboard()

    def test_background(self):
        s = self.store
        s.run("forge","report")
        stop = threading.Event()
        thread = threading.Thread(target=s.idle,args=(stop,))
        thread.start()
        try:
            for _ in range(20):
                time.sleep(.1)
                if s.run("forge","report"):
                    return
            self.fail("idle review timed out")
        finally:
            stop.set()
            thread.join()

    def test_existing_routing(self):
        self.assertEqual(reliability.stage_role({"status":"qa"}),"argus")
        self.assertEqual(reliability.stage_role({"status":"planning"}),"director")
        self.assertEqual(reliability.stage_role({"status":"building"}),"forge")
