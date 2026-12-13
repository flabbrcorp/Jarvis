"""Host-only assignment recorder. Model text never determines the outcome."""
from contextlib import closing
import json
from hashlib import sha256

from sleep_cycle import label


class Recorder:
    def __init__(self,engine):
        self.engine=engine
        with closing(engine.connect()) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS attempts(
              seq INTEGER PRIMARY KEY, worker TEXT, workflow TEXT, assignment TEXT,
              attempt TEXT, held INTEGER, checks TEXT, verdict TEXT, captured TEXT,
              UNIQUE(worker,workflow,assignment,attempt));
            CREATE TABLE IF NOT EXISTS delivery(
              seq INTEGER PRIMARY KEY, case_id TEXT, role TEXT, sent INTEGER DEFAULT 0);
            """)
        self.flush()

    def complete(self,worker,workflow,assignment,attempt,checks,verdict,*,holdout=False):
        if not self.engine.flags["memory"]:
            return False
        keys=tuple(map(label,(worker,workflow,assignment,attempt)))
        if type(holdout)!=bool or verdict not in ("pass","reject"):
            raise ValueError("invalid verification")
        if type(checks)!=dict or not 1<=len(checks)<=32:
            raise ValueError("invalid observations")
        for k,v in checks.items():
            label(k)
            if type(v)!=bool:
                raise ValueError("only verifier booleans are stored")
        raw=json.dumps(checks,sort_keys=True)
        case="job-"+sha256(json.dumps(keys[:3]).encode()).hexdigest()[:32]
        with closing(self.engine.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            prior=db.execute("""SELECT attempt,held,checks,verdict FROM attempts WHERE
                    worker=? AND workflow=? AND assignment=? ORDER BY seq""",keys[:3]).fetchall()
            duplicate=(attempt,holdout,raw,verdict) in prior
            if not duplicate:
                if prior and (holdout or prior[0][1] or prior[-1][3]=="pass" or
                              any(a[0]==attempt for a in prior)):
                    raise ValueError("closed or conflicting assignment")
                seq=db.execute("""INSERT INTO attempts(worker,workflow,assignment,attempt,held,checks,verdict,captured)
                              VALUES(?,?,?,?,?,?,?,?)""",(*keys,holdout,raw,verdict,self.engine.now())).lastrowid
                role=None
                if holdout:
                    role="holdout"
                elif verdict=="reject" and not prior:
                    role="failure"
                elif verdict=="pass" and prior:
                    role="correction"
                if role:
                    db.execute("INSERT INTO delivery(seq,case_id,role) VALUES(?,?,?)",(seq,case,role))
        self.flush()
        return not duplicate

    def flush(self):
        if not self.engine.flags["memory"]:
            return
        with closing(self.engine.connect()) as db:
            pending=db.execute("""SELECT seq,worker,workflow,case_id,role,checks,verdict
                   FROM attempts JOIN delivery USING(seq) WHERE sent=0 ORDER BY seq""").fetchall()
            for seq,worker,task,case,role,raw,verdict in pending:
                self.engine.record(worker,task,case,role,json.loads(raw),verdict)
                with db:
                    db.execute("UPDATE delivery SET sent=1 WHERE seq=?",(seq,))

    def execute(self,worker,workflow,assignment,attempt,produce,verify,*,holdout=False):
        artifact=produce()
        checks,verdict=verify(artifact)
        self.complete(worker,workflow,assignment,attempt,checks,verdict,holdout=holdout)
        return artifact,verdict

    def verified_transform(self,worker,workflow,source,produce,reference,*,holdout=False):
        """Learn only exact matches against an independent host reference."""
        from learned_skills import record
        original=record(source).copy()
        target=record(reference).copy()
        candidate=record(produce(original.copy()))
        if candidate!=target:
            return False
        if self.engine.skills:
            self.engine.skills.observe(worker,workflow,original,target,holdout=holdout)
        return True

    def run_transform(self,worker,workflow,source,fallback,reference):
        """Select a learned transformation only when the host can check the result."""
        from learned_skills import record
        original=record(source).copy()
        expected=record(reference).copy()
        skills=self.engine.skills
        proposal=skills.apply(worker,workflow,original) if skills else None
        if proposal==expected:
            return proposal,"learned"
        if skills and proposal is None:
            transferred=skills.transfer(worker,workflow,original,expected)
            if transferred is not None:
                return transferred,"transferred"
        if proposal is not None:
            skills.suspend(worker,workflow)
        result=record(fallback(original.copy()))
        if result!=expected:
            raise ValueError("unverified transformation")
        if skills and proposal is None:
            try:
                skills.observe(worker,workflow,original,expected)
            except ValueError:
                # Keep incompatible schemas and previously held-out rows out of training.
                pass
        return result,"fallback"
