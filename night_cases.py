"""Synthetic data only. All experiments execute inside the lab AppContainer."""
from contextlib import closing
from io import StringIO
from itertools import combinations
import csv
import json
from pathlib import Path
import re
import sqlite3
import sys

CASES = {
    "csv_export": ("CSV exports must preserve the exact header, row count and ordered cell values.",
                   ("lost_row","changed_header","changed_cell")),
    "json_record": ("JSON records must contain exactly the requested keys, types and values.",
                    ("missing_field","extra_field","wrong_type")),
    "sqlite_restore": ("A restored SQLite table must contain every original ID with its original value.",
                       ("lost_row","changed_id","changed_value")),
}
TOPICS = (*CASES, "export_bundle")


def measure(task, mutation, value):
    if mutation not in (*CASES[task][1],"clean") or not re.fullmatch("[A-Za-z0-9_-]{1,20}",value):
        raise ValueError("unsupported experiment")
    if task=="csv_export":
        target=[["id","city"],["1",value],["2","Montréal, QC"]]
        rows=[row[:] for row in target]
        if mutation=="lost_row":
            rows.pop()
        if mutation=="changed_header":
            rows[0][1]="region"
        if mutation=="changed_cell":
            rows[1][1]+="!"
        buf=StringIO()
        csv.writer(buf).writerows(rows)
        actual=list(csv.reader(StringIO(buf.getvalue())))
        checks=dict(row_count=len(actual)==len(target),header=actual[0]==target[0],
                    cell_values=all(a==b for a,b in zip(actual[1:],target[1:])))
    elif task=="json_record":
        target={"label":value,"count":7}
        record=target.copy()
        if mutation=="missing_field":
            record.pop("label")
        if mutation=="wrong_type":
            record["count"]="7"
        if mutation=="extra_field":
            record["extra"]=value
        actual=json.loads(json.dumps(record))
        checks=dict(required_keys=target.keys()<=actual.keys(),known_keys=actual.keys()<=target.keys(),
                    typed_values=all(type(v)==type(target[k]) and v==target[k]
                                     for k,v in actual.items() if k in target))
    else:
        target=[(1,value),(2,"saved")]
        with closing(sqlite3.connect(":memory:")) as source, closing(sqlite3.connect(":memory:")) as copy:
            source.execute("CREATE TABLE sample(id INTEGER PRIMARY KEY, value TEXT)")
            source.executemany("INSERT INTO sample VALUES (?,?)",target)
            source.commit()
            source.backup(copy)
            if mutation=="lost_row":
                copy.execute("DELETE FROM sample WHERE id=2")
            if mutation=="changed_id":
                copy.execute("UPDATE sample SET id=3 WHERE id=2")
            if mutation=="changed_value":
                copy.execute("UPDATE sample SET value=value||'!' WHERE id=1")
            actual=copy.execute("SELECT * FROM sample ORDER BY id").fetchall()
        checks=dict(row_count=len(actual)==len(target),known_ids=all(i in dict(target) for i,_ in actual),
                    restored_values=all(v==dict(target)[i] for i,v in actual if i in dict(target)))
    return checks, "pass" if actual==target else "reject"


def seed_cases(engine):
    from sleep_cycle import fixture
    from experience import Recorder
    capture=Recorder(engine)
    if engine.skills:
        from learned_skills import demonstration
        demonstration(engine)
    fixture(engine,capture)
    for topic,(_,choices) in CASES.items():
        for name,role,mutation,value in [
                ("pair","failure",choices[0],"alpha"),("pair","correction","clean","alpha"),
                ("positive","holdout","clean","bravo"),("negative","holdout",choices[0],"delta")]:
            capture.execute("forge",topic,name,role,lambda: (mutation,value),
                            lambda artifact: measure(topic,*artifact),holdout=role=="holdout")
    engine.cycle()


def experiment(engine,task,model,flags,seed):
    from investigation import summarize, DREAM
    from sleep_cycle import decision
    if task=="export_bundle":
        return summarize(engine,"forge",task,model,flags,seed=seed)
    brief,choices=CASES[task]
    report=summarize(engine,"forge",task,model,{**flags,"dreaming":False},brief,seed)
    checks=report["checks"]
    options=list(choices)
    for attempt in range(3):
        grammar=DREAM.replace('"extra_member" | "replace_content" | "empty_delivery"',
                              " | ".join(json.dumps(k) for k in options))
        prompt=(brief+" Existing checks: "+str(checks)+". Choose a change likely to slip past them. "
                "Generate a short example label in original and a second label in variant. "
                "Prior results: "+json.dumps(report["history"]))
        plan=model(prompt,grammar,seed+2+attempt)
        mutation=plan["mutation"]
        options.remove(mutation)
        observed,verified=measure(task,mutation,plan["original"])
        current=decision(checks,observed)
        report["history"].append(dict(plan=plan,decision=current,outcome=verified))
        if current=="pass" and verified=="reject":
            break
    controls=[measure(task,kind,"fixed") for kind in ("clean",*choices)]
    def score(fields):
        return sum(decision(fields,obs)==verdict for obs,verdict in controls)
    candidates=[sorted(fields) for size in range(1,len(observed)+1)
                for fields in combinations(observed,size) if set(checks)<=set(fields)]
    proposal=max(candidates,key=score)
    trial=dict(observed=observed,current=current,verified=verified,controls=len(controls),
               baseline_hits=score(checks),candidate_hits=score(proposal),
               control_failures=[obs for obs,verdict in controls if decision(checks,obs)!=verdict])
    if score(proposal)==len(controls)>score(checks):
        trial["proposal"]=proposal
    report.update(dream=plan,trial=trial)
    return report


class SolarPlan:
    """Precomputed ranked trials. No network, credentials or tools in the guest."""
    def __init__(self,plan):
        self.plan=plan
        self.moves=iter(plan["order"])

    def __call__(self,prompt,grammar,seed):
        from investigation import REFLECT,RESEARCH
        if grammar==REFLECT:
            fields=("hypothesis","question")
        elif grammar==RESEARCH:
            fields=("finding","next_test")
        else:
            choice=next(self.moves)
            if json.dumps(choice) not in grammar:
                raise ValueError("invalid plan for current scenario")
            return dict(mutation=choice,original=self.plan["original"],variant=self.plan["variant"])
        return {k:self.plan[k] for k in fields}


if __name__=="__main__":
    root=Path.cwd()
    if root.name!=".contained-lab" or not __debug__:
        raise RuntimeError("lab only")
    sys.path.insert(0,str(root))
    from dream_worker import Model,check_boundary
    check_boundary(root)
    from investigation import render,review_trial
    from sleep_cycle import Sleep
    folder=root/"state"/sys.argv[1]
    folder.mkdir(exist_ok=True)
    flags=json.loads((root/"dreams.json").read_text())
    features=json.loads((root/"features.json").read_text())
    features.update(json.loads((root/"intelligence.json").read_text()))
    if not all(flags.get(k) is True for k in ("ai_reflection","research","dreaming")):
        raise RuntimeError("night features disabled")
    engine=Sleep(folder/"evidence.sqlite",features)
    seed_cases(engine)
    for topic in TOPICS:
        if not engine.checklist("forge",topic):
            raise RuntimeError("missing baseline")
    if sys.argv[2]=="check":
        (folder/"ready.txt").write_text("AppContainer verified. Four synthetic workflows ready.")
    else:
        topic=TOPICS[int(sys.argv[2])]
        route={"reason":"local run"}
        if sys.argv[4:]==["routed"]:
            route=json.loads((root/"night-plan.json").read_text(encoding="utf8"))
            if route["topic"]!=topic or route["seed"]!=sys.argv[3]:
                raise ValueError("stale inference plan")
        if "solar" in route:
            model=SolarPlan(route["solar"])
            provider="Solar Mini 4.5 (free) via Nous, precomputed synthetic plan"
        else:
            model=Model(root)
            provider="Local Qwen 3.5 4B ("+route["reason"]+")"
        result=experiment(engine,topic,model,flags,int(sys.argv[3]))
        review_trial(engine,result,Model(root),flags)
        if result.get("follow_up",{}).get("revision"):
            result["follow_up"]["status"]+=" · local Qwen"
        draft=folder/(topic+".tmp")
        draft.write_text("Model: "+provider+"\n\n"+render(result),encoding="utf8")
        draft.replace(folder/(topic+".md"))
