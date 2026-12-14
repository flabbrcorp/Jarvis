"""Observe verified team QA without authorizing review, release or deployment."""
import csv
from hashlib import sha256
from pathlib import Path
from experience import Recorder


def validate_artifact(team,engine,task_id,*,holdout=False):
    task=team.get(task_id)
    if task["status"]!="qa" or len(task["acceptance"])!=1:
        raise ValueError("single submitted artifact required")
    rule=task["acceptance"][0]
    kind=rule["type"]
    if kind not in ("csv","md","txt") or not rule.get("contains"):
        raise ValueError("unsupported contract")
    if Path(rule["path"]).name!=rule["path"]:
        raise ValueError("flat artifact required")
    receipt=team.act({"action":"validate","id":task_id},"argus")["evidence"]
    current=team.get(task_id)
    if (receipt["actor"]!="argus" or receipt["task_id"]!=task_id or current["status"]!="qa"
            or current["revision"]!=receipt["revision"] or not team.matches(current,receipt["manifest"])):
        raise ValueError("stale verification")
    path=Path(current["workspace"])/rule["path"]
    if path.resolve()!=path or path.stat().st_nlink!=1 or path.stat().st_size>65536:
        raise ValueError("unsupported input")
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=receipt["manifest"][rule["path"]]:
        raise ValueError("artifact changed")
    import io
    text=raw.decode("utf-8-sig")
    if kind=="csv":
        rows=list(csv.reader(io.StringIO(text),strict=True))
        checks=dict(rectangular=len(rows)>=2 and len(rows[0])>=2 and all(len(r)==len(rows[0]) for r in rows),
                    plain_table="```" not in text and not text.lstrip().startswith("#"))
        values=[cell.casefold() for row in rows[:100] for cell in row]
    else:
        checks=dict(nonempty=bool(text.strip()))
        values=[text[:16000].casefold()]
    checks["required_text"]=all(any(str(term).casefold() in value for value in values)
                                for term in rule["contains"])
    if receipt["passed"]!=all(checks.values()):
        raise ValueError("independent checks disagree with QA")
    job="task-"+sha256(task_id.encode()).hexdigest()[:24]
    Recorder(engine).complete("forge","team_"+kind,job,"check-"+receipt["id"],checks,
                              "pass" if receipt["passed"] else "reject",holdout=holdout)
    return receipt


def exercise(folder,review=None):
    from team import Team
    from sleep_cycle import Sleep
    import json
    team=Team(folder,folder/"projects")
    flags=json.loads(Path("features.json").read_text())
    if review:
        flags.update(json.loads(Path("intelligence.json").read_text()))
    engine=Sleep(folder/"training.sqlite",flags)
    def create():
        task=team.act(dict(action="create",objective="Verify a synthetic artifact",constraints="Offline only",
                       acceptance=[dict(path=filename,type=kind,contains=["confirmed"])]),"director")
        key=task["id"]
        team.act(dict(action="plan",id=key,plan=f"Build {filename} and inspect the required status."),"athena")
        team.act(dict(action="approve_plan",id=key),"human")
        return key
    def submit(key,value,held):
        team.act(dict(action="build",id=key,path=filename,content=prefix+value+"\n"),"forge")
        team.act(dict(action="submit",id=key),"forge")
        receipt=validate_artifact(team,engine,key,holdout=held)
        assert team.get(key)["status"]=="qa"
        return receipt
    for kind in ("csv","md","txt"):
        filename="status."+kind
        prefix="id,status\n1," if kind=="csv" else "Status report: "
        if kind=="txt" and flags.get("transfer") and flags.get("apply_skills"):
            preview=engine.suggest_checks("argus","team_txt",["team_csv","team_md"],
                                          ["nonempty","required_text"])
            assert preview==["required_text"]
            assert engine.advise("argus","team_txt",{"required_text":True})["recommendation"]=="review"
        key=create()
        failed=submit(key,"pending",False)
        assert not failed["passed"]
        team.act(dict(action="review",id=key,evidence_id=failed["id"],verdict="FAIL",
                      notes="Artifact missing required status value."),"argus")
        assert submit(key,"confirmed",False)["passed"]
        assert submit(create(),"confirmed by test",True)["passed"]
        assert not submit(create(),"unknown",True)["passed"]
        engine.cycle()
        reopened=Sleep(engine.path,flags)
        assert reopened.checklist("argus","team_"+kind)==["required_text"]
        if review:
            review(reopened,kind)
            assert team.get(key)["status"]=="qa"
