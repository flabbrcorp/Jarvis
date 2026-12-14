from pathlib import Path
import tempfile
import unittest
from recovery import CONFIG,save,restore,allowed


class RecoveryTests(unittest.TestCase):
    def test_snapshot_is_scoped_and_restore_never_clobbers(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as work:
            root=Path(work)
            for name in (*CONFIG,"state/sleep.sqlite","state/agent-id","state/hermes/SOUL.md",
                         "state/hermes/skills/one.md","state/letta/notes/a.md","state/hermes/.env"):
                item=root/name
                item.parent.mkdir(parents=True,exist_ok=True)
                item.write_text(name)
            archive=root/"backup.zip"
            digest=save(root,archive)
            target=root/"new"
            restore(archive,target,digest)
            self.assertFalse((target/"state/hermes/.env").exists())
            for name in ("state/hermes/skills/one.md","state/letta/notes/a.md","state/agent-id"):
                self.assertEqual((target/name).read_text(),name)
            with self.assertRaises(ValueError):
                restore(archive,target,digest)
            archive.write_bytes(archive.read_bytes()+b"damaged")
            with self.assertRaises(ValueError):
                restore(archive,root/"damaged",digest)
            self.assertFalse((root/"damaged").exists())

    def test_paths(self):
        for item in ("state/letta/../outside","/state/letta/file","state/hermes/.env",
                     "state/letta/foo:ads","state/letta/a\\b"):
            self.assertFalse(allowed(item))

    def test_snapshot_refuses_pending_wal_and_existing_receipt(self):
        import sqlite3
        from contextlib import closing
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as work:
            root=Path(work)
            state=root/"state"
            state.mkdir()
            for name in CONFIG:
                (root/name).write_text(name)
            (state/"agent-id").write_text("synthetic")
            archive=root/"snapshot.zip"
            with closing(sqlite3.connect(state/"sleep.sqlite")) as db:
                self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone()[0],"wal")
                db.execute("CREATE TABLE evidence(value TEXT)")
                db.execute("INSERT INTO evidence VALUES ('latest')")
                db.commit()
                with self.assertRaisesRegex(ValueError,"journal"):
                    save(root,archive)
                self.assertFalse(archive.exists())
            digest=save(root,archive)
            restore(archive,root/"reopened",digest)
            with closing(sqlite3.connect(root/"reopened/state/sleep.sqlite")) as db:
                self.assertEqual(db.execute("SELECT value FROM evidence").fetchone(),("latest",))
            with self.assertRaisesRegex(ValueError,"receipt"):
                save(root,root/"snapshot.other")
            self.assertEqual(archive.with_suffix(".sha256").read_text(),digest)
