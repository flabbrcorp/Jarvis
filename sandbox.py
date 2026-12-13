"""Offline Jarvis development harness. No network services or external tools."""
import argparse
import sys
from sleep_cycle import Sleep, fixture, watch
import html
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import tracemalloc
from contextlib import closing

BASE = Path(__file__).absolute().parent
FLAGS = set("memory learning reflection consolidation skills sharing benchmarks improvement dashboard".split())
CHECKS = {"publish": ["attachment", "download"], "report": ["citations", "totals"]}


def guard(path):
    if path.resolve() != path.absolute() or path.drive.lower() != "c:":
        raise RuntimeError("unapproved storage")
    if path.is_symlink() or path.is_junction() or (path.is_file() and path.stat().st_nlink != 1):
        raise RuntimeError("linked storage")
    return path


def setup(mode):
    if mode not in ("dev", "lab") or Path(sys.prefix) != BASE / ("." + mode):
        raise RuntimeError("use the matching virtual environment")
    guard(BASE)
    for key in os.environ:
        if key.startswith(("HERMES_", "LETTA_", "OLLAMA_")):
            raise RuntimeError("remove inherited service settings: " + key)
    root = guard(BASE / ("." + mode + "-state"))
    root.mkdir(exist_ok=True)
    for p in root.rglob("*"):
        guard(p)
    for name in ["tmp", "logs", "hermes/profiles/forge", "hermes/profiles/argus"]:
        (root / name).mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(root / "tmp")
    os.environ.update(TEMP=tempfile.tempdir, TMP=tempfile.tempdir, HERMES_HOME=str(root / "hermes"))
    config = root / "hermes/config.yaml"
    expected = json.dumps(dict(model={"default": "simulated"}, api_key="dummy-only",
                               gateway={"enabled": False}, memory={"provider": "jarvis-letta"}))
    if config.exists() and config.read_text() != expected:
        raise RuntimeError("unexpected Hermes settings")
    config.write_text(expected)
    return root


class Store:
    def __init__(self, root, flags=None):
        self.root = guard(root)
        self.home = root / "hermes"
        self.flags = json.loads(guard(BASE / "features.json").read_text()) if flags is None else flags
        if set(self.flags) != FLAGS or any(type(v) != bool for v in self.flags.values()):
            raise ValueError("invalid feature settings")
        self.path = guard(root / "state.sqlite")
        self.sleep = Sleep(self.path,self.flags)
        with closing(self.connect()) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, content TEXT);
            CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, worker TEXT, task TEXT,
                status TEXT, missing TEXT, applied TEXT, reviewed INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS lessons(owner TEXT, task TEXT, step TEXT, evidence INTEGER,
                PRIMARY KEY(owner,task,step));
            CREATE TABLE IF NOT EXISTS skills(owner TEXT, task TEXT, steps TEXT, active INTEGER,
                PRIMARY KEY(owner, task));
            """)

    def connect(self):
        return sqlite3.connect(guard(self.path), timeout=5)

    def call(self, kind, **args):
        if not self.flags["memory"]:
            raise RuntimeError("memory disabled")
        with closing(self.connect()) as db, db:
            if kind == "list_memory":
                return {"entries": [dict(relative_path=p, content=c)
                                    for p,c in db.execute("SELECT * FROM files")]}
            if kind == "write_memory_file":
                db.execute("INSERT OR REPLACE INTO files VALUES (?,?)", (args["path"], args["content"]))
                return {"success": True}
            if kind == "read_memory_file":
                return {"content": db.execute("SELECT content FROM files WHERE path=?", (args["path"],)).fetchone()[0]}
            raise ValueError(kind)

    def run(self, worker, task, supplied=()):
        required = CHECKS[task]
        f = self.flags
        with closing(self.connect()) as db, db:
            job = db.execute("INSERT INTO jobs(worker,task,status) VALUES(?,?,'queued')",
                             (worker,task)).lastrowid
            applied = set(supplied)
            if f["skills"] and f["improvement"] and f["learning"]:
                for owner, steps in db.execute("SELECT owner,steps FROM skills WHERE task=? AND active=1",(task,)):
                    if owner == worker or f["sharing"]:
                        applied.update(json.loads(steps))
            missing = sorted(set(required) - applied)
            db.execute("UPDATE jobs SET status=?, missing=?, applied=? WHERE id=?",
                       ("failed" if missing else "verified", json.dumps(missing),
                        json.dumps(sorted(applied)),job))
            return not missing

    def consolidate(self):
        f = self.flags
        if not f["reflection"] or not f["learning"]:
            return
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for job,owner,task,missing in db.execute("SELECT id,worker,task,missing FROM jobs WHERE reviewed=0 ORDER BY id").fetchall():
                for step in json.loads(missing):
                    db.execute("""INSERT INTO lessons VALUES(?,?,?,1) ON CONFLICT(owner,task,step)
                        DO UPDATE SET evidence=evidence+1""", (owner,task,step))
                db.execute("UPDATE jobs SET reviewed=1 WHERE id=?", (job,))
            if f["skills"]:
                for owner,task in db.execute("SELECT DISTINCT owner,task FROM lessons"):
                    steps = [r[0] for r in db.execute("SELECT step FROM lessons WHERE owner=? AND task=? ORDER BY step",(owner,task))]
                    valid = set(steps) == set(CHECKS[task])
                    db.execute("INSERT OR REPLACE INTO skills VALUES(?,?,?,?)",
                               (owner,task,json.dumps(steps),int(valid and f["improvement"])))

    def idle(self, stop):
        while not stop.wait(0.5):
            if self.flags["consolidation"]:
                self.consolidate()

    def snapshot(self, restore=False):
        backup = guard(self.root / "backup.sqlite")
        if restore and not backup.is_file():
            raise RuntimeError("no backup")
        src,dst = (backup,self.path) if restore else (self.path,backup)
        with closing(sqlite3.connect(src)) as source, closing(sqlite3.connect(dst)) as target:
            if source.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise RuntimeError("invalid source")
            source.backup(target)

    def dashboard(self):
        if not self.flags["dashboard"]:
            raise RuntimeError("dashboard disabled")
        page = """<!doctype html><meta charset=utf-8><title>Jarvis | Learning</title>
        <style>body{background:#101a26;color:#e2edf6;font:16px Segoe UI;margin:5%}
        h2,small{color:#6de1cd}table{border-collapse:collapse;width:100%}
        td,th{text-align:left;padding:10px;border-bottom:1px solid #37516a;overflow-wrap:anywhere}
        th{color:#a9c4e1}tr:hover{background:#1b3046}</style>"""
        page += f"<small>JARVIS / OFFLINE / {html.escape(self.root.name)}</small><h1>Memory &amp; evolution</h1>"
        with closing(self.connect()) as db:
            for title,query in [("Sleep cycle","SELECT workflow,owner,phase,verdict,steps,hits,total,trials FROM reflection"),
                                ("Recent reviews","SELECT * FROM sleep_log ORDER BY rowid DESC LIMIT 12"),
                                ("Verification by task","SELECT task,count(*) attempts,sum(status='verified') verified FROM jobs GROUP BY task"),
                                ("Learned checklists","SELECT * FROM skills"),("Mistakes","SELECT * FROM lessons"),
                                ("Memory","SELECT path,substr(content,1,400) excerpt FROM files"),
                                ("Recent attempts","SELECT * FROM jobs ORDER BY id DESC LIMIT 30")]:
                cursor = db.execute(query)
                page += "<h2>"+title+"</h2><table><tr>"+''.join(f"<th>{c[0]}</th>" for c in cursor.description)+"</tr>"
                for row in cursor:
                    page += "<tr>"+''.join(f"<td>{html.escape(str(v))}</td>" for v in row)+"</tr>"
                page += "</table>"
        guard(self.root / "dashboard.html").write_text(page,encoding="utf-8")


def benchmark(root):
    with tempfile.TemporaryDirectory(dir=root / "tmp") as temp:
        store = Store(Path(temp))
        if not store.flags["benchmarks"]:
            raise RuntimeError("benchmarks disabled")
        tracemalloc.start()
        start = time.monotonic()
        before = sum(store.run("forge",task) for task in CHECKS)
        store.consolidate()
        after = sum(store.run("argus",task) for task in CHECKS)
        passed = sum(store.run("forge","publish") for _ in range(500))
        result = dict(before=before,after=after,cases=len(CHECKS),repeat_passes=passed,
                      seconds=round(time.monotonic()-start,3),peak_python_bytes=tracemalloc.get_traced_memory()[1],
                      db_bytes=store.path.stat().st_size)
        tracemalloc.stop()
        print(json.dumps(result))
        (root / "logs/benchmark.json").write_text(json.dumps(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode",choices=["dev","lab"])
    parser.add_argument("action",choices=["demo","dashboard","benchmark","backup","restore","idle","review","record","advise","sleep","watch","sleep-demo","morning"])
    args = parser.parse_args()
    root = setup(args.mode)
    store = Store(root)
    def report():
        guard(root/"morning.md").write_text(store.sleep.report(),encoding="utf8")
        if store.flags["dashboard"]:
            store.dashboard()

    if args.action == "record":
        print("recorded" if store.sleep.record(**json.load(sys.stdin)) else "unchanged")
    elif args.action == "advise":
        print(json.dumps(store.sleep.advise(**json.load(sys.stdin))))
    elif args.action == "watch":
        watch(store.sleep,report,threading.Event())
    elif args.action in ("sleep","sleep-demo","morning"):
        if args.action == "sleep-demo":
            fixture(store.sleep)
        if args.action != "morning":
            store.sleep.cycle()
        report()
        print(root/"morning.md")
    elif args.action == "demo":
        if store.flags["memory"]:
            store.call("write_memory_file",path="sample",content="User: Please verify the demo download. Jarvis: Checking the attachment.")
        for task in CHECKS:
            store.run("forge",task)
        store.consolidate()
        for task in CHECKS:
            store.run("argus",task)
        if store.flags["dashboard"]:
            store.dashboard()
    elif args.action == "benchmark":
        benchmark(root)
    elif args.action == "dashboard":
        store.dashboard()
    elif args.action == "idle":
        store.idle(threading.Event())
    elif args.action == "review":
        store.consolidate()
    else:
        store.snapshot(args.action == "restore")
