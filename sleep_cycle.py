"""Evidence-driven sleep. Only checklist data can be learned, never executable code."""
from contextlib import closing
from datetime import datetime, timezone
import json
import re
import sqlite3
import time

LABEL = re.compile(r"[a-z][a-z0-9_-]{0,63}")
STAGES = ("light", "deep", "dream")


def label(value):
    if not isinstance(value, str) or not LABEL.fullmatch(value):
        raise ValueError("expected a short lowercase identifier")
    return value


def decision(steps, observed):
    if any(observed.get(k) is False for k in steps):
        return "reject"
    if not steps or any(observed.get(k) is not True for k in steps):
        return "review"
    return "pass"


def evaluate(training, holdout):
    """Infer a minimal set of checks from paired attempts, then score unseen receipts."""
    steps = set()
    for failed, corrected in training:
        steps.update(k for k, v in failed.items() if not v and corrected.get(k) is True)
    steps = sorted(steps)
    if not steps:
        return steps, "pending", 0, 0
    hits = 0
    for observed, expected in holdout:
        if decision(steps, observed) == expected:
            hits += 1
    # A check must stand on its own in a negative example, and never reject a success.
    supported = all(any(expected == "reject" and observed.get(k) is False
                        and all(observed.get(j) is True for j in steps if j != k)
                        for observed, expected in holdout) for k in steps)
    complete = dict.fromkeys(steps, True)
    trials = [(complete, "pass")]
    for k in steps:
        trials.append(({**complete, k: False}, "reject"))
        trials.append(({j: True for j in steps if j != k}, "review"))
    contradicted = any(decision(steps, fixed) != "pass" or decision(steps, failed) != "reject"
                       for failed, fixed in training)
    if contradicted or hits != len(holdout) or any(decision(steps, x) != y for x, y in trials):
        state = "conflict"
    elif not supported or not any(y == "pass" for _, y in holdout):
        state = "pending"
    else:
        state = "validated"
    return steps, state, hits, len(trials)


class Sleep:
    def __init__(self, path, flags):
        self.path, self.flags = path, flags
        with closing(self.connect()) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS experience(
              owner TEXT, workflow TEXT, case_id TEXT, role TEXT, observations TEXT,
              outcome TEXT, recorded TEXT, PRIMARY KEY(owner,workflow,case_id,role));
            CREATE TABLE IF NOT EXISTS reflection(
              owner TEXT, workflow TEXT, phase TEXT, steps TEXT DEFAULT '[]',
              verdict TEXT DEFAULT 'pending', hits INTEGER DEFAULT 0,
              total INTEGER DEFAULT 0, trials INTEGER DEFAULT 0,
              PRIMARY KEY(owner,workflow));
            CREATE TABLE IF NOT EXISTS sleep_log(
              recorded TEXT, owner TEXT, workflow TEXT, phase TEXT, note TEXT);
            """)

        self.skills=None
        if flags.get("synthesize"):
            from learned_skills import Skills
            self.skills=Skills(self)

    def connect(self):
        return sqlite3.connect(self.path,timeout=5)

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def record(self, owner, workflow, case_id, role, observations, outcome):
        """Called by the verifier, never a model tool. Replays are idempotent."""
        if not self.flags["memory"]:
            return False
        key = (label(owner),label(workflow),label(case_id))
        if role not in ("failure","correction","holdout") or outcome not in ("pass","reject"):
            raise ValueError("invalid receipt")
        if role != "holdout" and (role == "failure") != (outcome == "reject"):
            raise ValueError("inconsistent outcome")
        if not isinstance(observations,dict) or not 0 < len(observations) <= 32:
            raise ValueError("expected 1 to 32 observations")
        for k,v in observations.items():
            label(k)
            if type(v) is not bool:
                raise ValueError("only boolean evidence is accepted")
        data = json.dumps(observations,sort_keys=True)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            prior = db.execute("SELECT role,observations,outcome FROM experience WHERE owner=? AND workflow=? AND case_id=?",key).fetchall()
            if (role,data,outcome) in prior:
                return False
            if prior and (role == "holdout" or any(r in (role,"holdout") for r,_,_ in prior)):
                raise ValueError("conflicting or reused receipt")
            db.execute("INSERT INTO experience VALUES(?,?,?,?,?,?,?)",(*key,role,data,outcome,self.now()))
            # Suspend recommendations immediately until the new evidence has been reviewed.
            db.execute("INSERT OR REPLACE INTO reflection(owner,workflow,phase) VALUES(?,?,'light')",key[:2])
        return True

    def cycle(self, depth="dream", awake=lambda: False, limit=100):
        f = self.flags
        if not all(f[k] for k in ("memory","learning","consolidation")):
            return 0
        count = 0
        for index, phase in enumerate(STAGES[:STAGES.index(depth)+1]):
            if (index and not f["reflection"]) or (index == 2 and not f["skills"]):
                break
            for _ in range(limit):
                if awake():
                    return count
                with closing(self.connect()) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    key = db.execute("SELECT owner,workflow FROM reflection WHERE phase=? ORDER BY rowid LIMIT 1",(phase,)).fetchone()
                    if not key:
                        break
                    rows = db.execute("SELECT case_id,role,observations,outcome FROM experience WHERE owner=? AND workflow=?",key).fetchall()
                    pairs, validation = {}, []
                    for cid,role,raw,outcome in rows:
                        if role == "holdout":
                            validation.append((json.loads(raw),outcome))
                        else:
                            pairs.setdefault(cid,{})[role] = json.loads(raw)
                    training = [(p["failure"],p["correction"]) for p in pairs.values() if len(p)==2]
                    if phase == "light":
                        note = f"{len(rows)} receipts, {len(training)} corrected cases"
                    else:
                        steps,status,hits,trials = evaluate(training, validation if index==2 else [])
                        if phase == "deep":
                            note = "Candidate checks: " + (", ".join(steps) or "none")
                        else:
                            db.execute("""UPDATE reflection SET steps=?, verdict=?, hits=?, total=?, trials=?
                                          WHERE owner=? AND workflow=?""",
                                       (json.dumps(steps),status,hits,len(validation),trials,*key))
                            note = f"{status}, {hits}/{len(validation)} held-out decisions, {trials} simulations"
                    if awake():
                        db.rollback()
                        return count
                    next_phase = ("deep","dream","done")[index]
                    db.execute("UPDATE reflection SET phase=? WHERE owner=? AND workflow=?",(next_phase,*key))
                    db.execute("INSERT INTO sleep_log VALUES(?,?,?,?,?)",(self.now(),*key,phase,note))
                    count += 1
        if depth=="dream" and self.skills:
            count+=self.skills.learn(awake,limit)
        return count

    def checklist(self, worker, workflow):
        if not all(self.flags[k] for k in ("memory","learning","reflection","skills","improvement")):
            return []
        with closing(self.connect()) as db:
            rows = db.execute("""SELECT verdict,steps FROM reflection WHERE workflow=?
                              AND (owner=? OR ?)""",(label(workflow),label(worker),self.flags["sharing"])).fetchall()
        if not rows or any(status != "validated" for status,_ in rows):
            return []
        choices = {steps for _,steps in rows}
        return json.loads(choices.pop()) if len(choices)==1 else []

    def suggest_checks(self,worker,target,related,available):
        """Preview a common checklist before the first attempt. Never score or persist it."""
        if not all(self.flags.get(k,False) for k in
                   ("memory","learning","reflection","skills","improvement","transfer","apply_skills")):
            return []
        worker,target=label(worker),label(target)
        if not 2<=len(related)<=16 or not 1<=len(available)<=32:
            return []
        sources={label(name) for name in related}
        allowed={label(name) for name in available}
        if target in sources or len(sources)<2:
            return []
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            def records(name):
                return db.execute("""SELECT verdict,steps FROM reflection WHERE workflow=?
                                     AND (owner=? OR ?)""",(name,worker,self.flags["sharing"])).fetchall()
            if records(target):
                return []
            common=None
            for name in sources:
                rows=records(name)
                if not rows or any(verdict!="validated" for verdict,_ in rows):
                    return []
                choices={raw for _,raw in rows}
                if len(choices)!=1:
                    return []
                steps=set(json.loads(choices.pop()))
                common=steps if common is None else common & steps
            return sorted(common & allowed)

    def advise(self, worker, workflow, observed):
        if not isinstance(observed,dict) or any(type(v) is not bool for v in observed.values()):
            raise ValueError("expected observed booleans")
        steps = self.checklist(worker,workflow)
        return {"checks":steps,"recommendation":decision(steps,observed),
                "missing":[s for s in steps if s not in observed]}

    def report(self):
        lines = ["# Jarvis morning report", "", "Offline evidence only. Recommendations require fresh checks.", ""]
        with closing(self.connect()) as db:
            for owner,task,phase,steps,status,hits,total,trials in db.execute("SELECT * FROM reflection ORDER BY workflow,owner"):
                advice = self.checklist(owner,task)
                next_step = ("Verify " + ", ".join(advice) + " before accepting a result.") if advice else (
                    "Withhold advice. Review conflicting evidence." if status=="conflict" else
                    "Withhold advice until review, validation and feature gates pass.")
                lines.extend([f"## {task} · {owner}", "", next_step, "",f"Review: {status} ({phase})  ",
                              "Checks: "+(", ".join(json.loads(steps)) or "none")+"  ",
                              f"Held-out decisions: {hits}/{total} | Simulations: {trials}", ""])
            lines.append("## Recent sleep activity")
            if self.skills:
                for task,status,hits,total in db.execute("SELECT task,status,hits,total FROM programs"):
                    lines.append(f"- Learned transformation {task} · {status} · {hits}/{total} unseen records")
            for stamp,owner,task,phase,note in db.execute("SELECT * FROM sleep_log ORDER BY rowid DESC LIMIT 30"):
                lines.append(f"- {stamp} · {phase} · {owner}/{task} · {note}")
        return "\n".join(lines)+"\n"


def archive_receipt(expected, actual):
    """Measure the ZIP and independently check the recipient's extracted bytes."""
    from hashlib import sha256
    from io import BytesIO
    from zipfile import ZipFile
    data = BytesIO()
    with ZipFile(data,"w") as z:
        z.writestr("delivery.txt",actual)
    with ZipFile(data) as z:
        observed = {"readable":z.testzip() is None,
                    "checksum_matches":sha256(z.read("delivery.txt")).digest()==sha256(expected).digest()}
    with ZipFile(BytesIO(data.getvalue())) as recipient:
        outcome = "pass" if recipient.read("delivery.txt")==expected else "reject"
    return observed,outcome


def fixture(engine, capture=None):
    pairs = [("a","failure",b"v2",b"v1"),("a","correction",b"v2",b"v2"),
             ("b","holdout",b"report",b"report"),("c","holdout",b"invoice",b"invoic")]
    for cid,role,expected,actual in pairs:
        observed,outcome = archive_receipt(expected,actual)
        if capture is None:
            engine.record("forge","export_bundle",cid,role,observed,outcome)
        else:
            capture.complete("forge","export_bundle",cid,role,observed,outcome,holdout=role=="holdout")


def sleep_depth(idle_seconds, cpu, available):
    if not available or cpu is None or cpu >= 40 or idle_seconds < 300:
        return None
    if idle_seconds >= 1800 and cpu < 20:
        return "dream"
    return "deep" if idle_seconds >= 900 and cpu < 30 else "light"


class WindowsIdle:
    def __init__(self):
        self.previous = None
        self.load = None
        self.last = 0

    def sample(self):
        import ctypes as c
        k = c.windll.kernel32
        info = (c.c_uint*2)(8,0)
        state = c.c_int()
        if not c.windll.user32.GetLastInputInfo(info):
            return None
        # Away/locked or accepting notifications. Avoid full-screen and presentation states.
        if c.windll.shell32.SHQueryUserNotificationState(c.byref(state)) or state.value not in (1,5):
            return None
        power = (c.c_ubyte*12)()
        if not k.GetSystemPowerStatus(power) or power[0] != 1:
            return None
        if time.monotonic() - self.last >= 1:
            idle, kernel, user = (c.c_ulonglong() for _ in range(3))
            if not k.GetSystemTimes(c.byref(idle),c.byref(kernel),c.byref(user)):
                return None
            total = kernel.value + user.value
            self.load = None
            if self.previous and total > self.previous[1]:
                self.load = 100*(1-(idle.value-self.previous[0])/(total-self.previous[1]))
            self.previous = idle.value,total
            self.last = time.monotonic()
        elapsed = ((k.GetTickCount()-info[1]) & 0xffffffff)/1000
        return sleep_depth(elapsed,self.load,True)


def watch(engine, write_report, stop, sample=None):
    sample = sample or WindowsIdle().sample
    while not stop.is_set():
        depth = sample()
        if depth:
            if engine.cycle(depth,lambda: stop.is_set() or sample()!=depth,limit=5):
                write_report()
        stop.wait(15)
