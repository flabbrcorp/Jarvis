"""Learn bounded record transformations from externally verified examples."""
from contextlib import closing
from hashlib import sha256
from datetime import date
import json
from sleep_cycle import label

OPS = {
    "copy": lambda s:s,
    "trim": str.strip,
    "lower": str.lower,
    "upper": str.upper,
    "trim_lower": lambda s:s.strip().lower(),
    "trim_upper": lambda s:s.strip().upper(),
    "collapse_spaces": lambda s:" ".join(s.split()),
}

def record(row):
    if type(row)!=dict or not 1<=len(row)<=12:
        raise ValueError("expected a small record")
    for field,value in row.items():
        label(field)
        if type(value)!=str or len(value)>512:
            raise ValueError("expected short text values")
    return row


JOIN = {"space":" ","dash":"-","slash":"/","comma":", "}


def expressions(source):
    for field,value in source.items():
        for op,fn in OPS.items():
            yield [field,op],fn(value)
        if len(value)==10 and value[4]==value[7]=="-":
            try:
                stamp=date.fromisoformat(value)
            except ValueError:
                pass
            else:
                if value==stamp.isoformat():
                    yield [field,"iso_compact"],value.replace("-","")
                    yield [field,"iso_slash"],value.replace("-","/")
        for separator in ("|",":",",","/"):
            if value.count(separator)==1:
                left,right=(part.strip() for part in value.split(separator))
                if left and right:
                    yield [field,"left",separator],left
                    yield [field,"right",separator],right
        for other,right in source.items():
            if field==other or not value.strip() or not right.strip():
                continue
            for sep,delimiter in JOIN.items():
                joined=value.strip()+delimiter+right.strip()
                for op in ("copy","upper","lower"):
                    yield [field,op,sep,other],OPS[op](joined)


def candidates(source,target):
    matches={dest:[] for dest in target}
    for expr,value in expressions(source):
        for dest,expected in target.items():
            if value==expected:
                matches[dest].append(expr)
    return {k:sorted(v) for k,v in matches.items()}


def infer(rows):
    training=[json.loads(raw) for held,raw in rows if not held]
    tests=[json.loads(raw) for held,raw in rows if held]
    if len(training)<2:
        return "pending",{},0,len(tests)
    program={}
    for dest in training[0]:
        options=set.intersection(*({tuple(pair) for pair in r[dest]} for r in training))
        if not options:
            return "conflict",{},0,len(tests)
        if len(options)>1:
            return "ambiguous",{},0,len(tests)
        program[dest]=list(options.pop())
    hits=sum(all(pair in test[dest] for dest,pair in program.items()) for test in tests)
    status="conflict" if hits!=len(tests) else "validated" if hits>=2 else "pending"
    return status,program,hits,len(tests)


class Skills:
    def __init__(self,engine):
        self.engine=engine
        with closing(engine.connect()) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS skill_examples(
                owner TEXT,task TEXT,signature TEXT,fingerprint TEXT,held INTEGER,matches TEXT,
                PRIMARY KEY(owner,task,fingerprint));
            CREATE TABLE IF NOT EXISTS programs(
                owner TEXT,task TEXT,signature TEXT,status TEXT,recipe TEXT,hits INTEGER,total INTEGER,
                PRIMARY KEY(owner,task));
            """)

    def enabled(self,*extra):
        return all(self.engine.flags.get(k,False) for k in ("memory","learning","skills","synthesize",*extra))

    def observe(self,owner,task,source,expected,*,holdout=False):
        """Trusted verifier supplies the reference answer, never the model."""
        if not self.enabled():
            return False
        key=label(owner),label(task)
        record(source)
        record(expected)
        if type(holdout)!=bool:
            raise ValueError("invalid split")
        signature=json.dumps([sorted(source),sorted(expected)])
        fingerprint=sha256(json.dumps(source,sort_keys=True).encode()).hexdigest()
        matches=json.dumps(candidates(source,expected),sort_keys=True)
        with closing(self.engine.connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            existing=db.execute("SELECT signature,status FROM programs WHERE owner=? AND task=?",key).fetchone()
            if existing and existing[1]=="suspended":
                return False
            if existing and existing[0]!=signature:
                raise ValueError("different schema requires a new task")
            old=db.execute("SELECT held,matches FROM skill_examples WHERE owner=? AND task=? AND fingerprint=?",
                           (*key,fingerprint)).fetchone()
            if old:
                if old==(holdout,matches):
                    return False
                if old[0]!=holdout:
                    raise ValueError("example reused across splits")
                # A contradictory verification cannot leave the previous program active.
                matches=json.dumps({k:[] for k in expected})
            db.execute("INSERT OR REPLACE INTO skill_examples VALUES(?,?,?,?,?,?)",
                       (*key,signature,fingerprint,holdout,matches))
            db.execute("INSERT OR REPLACE INTO programs VALUES(?,?,?,'dirty','{}',0,0)",(*key,signature))
        return True

    def learn(self,awake,limit):
        if not self.enabled("reflection","consolidation"):
            return 0
        count=0
        for _ in range(limit):
            with closing(self.engine.connect()) as db,db:
                db.execute("BEGIN IMMEDIATE")
                key=db.execute("SELECT owner,task FROM programs WHERE status='dirty' ORDER BY rowid LIMIT 1").fetchone()
                if not key or awake():
                    break
                rows=db.execute("SELECT held,matches FROM skill_examples WHERE owner=? AND task=? LIMIT 257",key).fetchall()
                status,program,hits,total=infer(rows) if len(rows)<=256 else ("limit",{},0,0)
                if awake():
                    break
                db.execute("UPDATE programs SET status=?,recipe=?,hits=?,total=? WHERE owner=? AND task=?",
                           (status,json.dumps(program,sort_keys=True),hits,total,*key))
                db.execute("INSERT INTO sleep_log VALUES(?,?,?,?,?)",
                           (self.engine.now(),*key,"skill",f"{status}, {hits}/{total} unseen records"))
                count+=1
        return count

    def apply(self,worker,task,source):
        """Return a proposed output only. No file, tool or network operations."""
        if not self.enabled("reflection","improvement","apply_skills"):
            return None
        record(source)
        with closing(self.engine.connect()) as db:
            rows=db.execute("""SELECT DISTINCT status,signature,recipe FROM programs WHERE task=?
                AND (owner=? OR ?)""",(label(task),label(worker),self.engine.flags["sharing"])).fetchall()
        if len(rows)!=1 or rows[0][0]!="validated":
            return None
        _,signature,recipe=rows[0]
        inputs,outputs=json.loads(signature)
        program=json.loads(recipe)
        if sorted(source)!=inputs or sorted(program)!=outputs:
            return None
        values={tuple(expr):value for expr,value in expressions(source)}
        result={dest:values.get(tuple(expr)) for dest,expr in program.items()}
        if any(v is None or len(v)>512 for v in result.values()):
            return None
        return record(result)

    def transfer(self,worker,task,source,expected):
        """Reuse only a unique verified output from another workflow with the same contract."""
        if not self.enabled("reflection","improvement","apply_skills") or not self.engine.flags.get("transfer"):
            return None
        signature=json.dumps([sorted(record(source)),sorted(record(expected))])
        with closing(self.engine.connect()) as db:
            if db.execute("SELECT 1 FROM programs WHERE task=? AND (owner=? OR ?)",
                          (label(task),label(worker),self.engine.flags["sharing"])).fetchone():
                return None
            tasks=db.execute("""SELECT DISTINCT task FROM programs WHERE signature=? AND status='validated'
                          AND (owner=? OR ?) ORDER BY task LIMIT 17""",
                          (signature,worker,self.engine.flags["sharing"])).fetchall()
        if not tasks or len(tasks)>16:
            return None
        outputs=[self.apply(worker,name,source) for name, in tasks]
        return outputs[0] if all(value==expected for value in outputs) else None

    def suspend(self,worker,task):
        with closing(self.engine.connect()) as db,db:
            db.execute("""UPDATE programs SET status='suspended' WHERE task=? AND
                          (owner=? OR ?)""",(label(task),label(worker),self.engine.flags["sharing"]))
            db.execute("INSERT INTO sleep_log VALUES(?,?,?,?,?)",
                       (self.engine.now(),worker,task,"skill","Verification failed. Suspended."))


def demonstration(engine):
    """Synthetic verified transformations, with different training and test values."""
    if not engine.skills:
        return
    from experience import Recorder
    recorder=Recorder(engine)
    for index,(name,code,expected,ref) in enumerate([
            (" Jo  Li "," abC ","Jo Li","ABC"),("Max  Wu"," Xz ","Max Wu","XZ"),
            ("  A  B"," cDy ","A B","CDY"),("Yan    Yu "," mnO ","Yan Yu","MNO")]):
        if not recorder.verified_transform("forge","normalize_record",{"person":name,"ref":code},
                lambda row:{"name":" ".join(row["person"].split()),"code":row["ref"].strip().upper()},
                {"name":expected,"code":ref},holdout=index>=2):
            raise ValueError("incorrect demonstration")
