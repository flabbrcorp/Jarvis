"""Offline investigations. A generated claim never supplies its own verification."""
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import csv
from itertools import combinations
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import zipfile

from sleep_cycle import decision, label

TEXT = r"""sentence ::= [A-Z] [a-zA-Z0-9 ,'-]{6,170} [.?]"""
REFLECT = r'''root ::= "{\"hypothesis\":\"" sentence "\",\"question\":\"" sentence "\"}"'''+"\n"+TEXT
RESEARCH = r'''root ::= "{\"finding\":\"" sentence "\",\"next_test\":\"" sentence "\"}"'''+"\n"+TEXT
DREAM = r'''root ::= "{\"mutation\":\"" ("extra_member" | "replace_content" | "empty_delivery") "\",\"original\":\"" value "\",\"variant\":\"" value "\"}"
value ::= [a-zA-Z0-9_-]{1,20}
''' + TEXT
GENERAL = r'''root ::= "{\"scenario\":\"" sentence "\",\"change\":\"" ("omit" | "invert") "\",\"check\":\"" field "\"}"
''' + TEXT


def library():
    objects = [zipfile.ZipFile.testzip,zipfile.ZipFile.namelist,zipfile.ZipFile.read,
               zipfile.ZipFile.infolist,hashlib.sha256,hashlib.file_digest,
               csv.DictReader,json.loads,Path.read_bytes,sqlite3.Connection.backup]
    docs = {obj.__module__+"."+obj.__qualname__: " ".join(obj.__doc__.split())[:280]
            for obj in objects if obj.__doc__ and getattr(obj,"__module__",None)}
    docs.update({
        "lab/delivery-contract":"An export_bundle ZIP must contain exactly one member, delivery.txt. Its extracted bytes must equal the requested payload. Extra members violate this contract.",
        "lab/checksum_matches":"The checksum check compares SHA256 of delivery.txt against the expected bytes. Other members are not examined by this check.",
        "lab/evidence":"A passed check is limited to its observations. Missing observations require review. Do not treat a model prediction as a verifier outcome."})
    return docs


def terms(text):
    tokens=set(re.findall("[a-z0-9]{3,}",text.lower()))
    tokens-=set("the and was did does are that this what how can from for will may without with into true false correction failure observations workflow".split())
    return {t.removesuffix("s") if len(t)>4 else t for t in tokens}


def research(question, context, docs):
    scores=[]
    for ref,source in docs.items():
        words=terms(ref+" "+source)
        related=words & terms(context)
        if not related:
            continue
        score=3*len(words & terms(question))+len(related)
        if score:
            scores.append((score,ref))
    return [{"source":ref,"excerpt":docs[ref],"digest":sha256(docs[ref].encode()).hexdigest()[:12]}
            for _,ref in sorted(scores,reverse=True)[:4]]


def evidence(engine,owner,workflow):
    label(owner)
    label(workflow)
    with closing(engine.connect()) as db:
        rows=db.execute("""SELECT case_id,role,observations FROM experience
                        WHERE owner=? AND workflow=? AND role!='holdout'
                        ORDER BY rowid DESC LIMIT 12""",(owner,workflow)).fetchall()
    pairs={}
    for case,role,raw in rows:
        pairs.setdefault(case,{})[role]=json.loads(raw)
    return [item for item in pairs.values() if len(item)==2][:2]


def zip_trial(expected, actual, extras, checks):
    for value in [expected,*extras]+([] if actual=="" else [actual]):
        if not isinstance(value,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,20}",value):
            raise ValueError("invalid payload")
    if len(extras)>1:
        raise ValueError("too many extras")
    buf=BytesIO()
    with zipfile.ZipFile(buf,"w") as z:
        z.writestr("delivery.txt",actual)
        if extras:
            z.writestr("extra.txt",extras[0])
    with zipfile.ZipFile(buf) as z:
        observed={"readable":z.testzip() is None,
                  "checksum_matches":sha256(z.read("delivery.txt")).digest()==sha256(expected.encode()).digest(),
                  "exact_members":z.namelist()==["delivery.txt"]}
    with zipfile.ZipFile(BytesIO(buf.getvalue())) as recipient:
        delivered=[(i.filename,recipient.read(i)) for i in recipient.infolist()]
    verdict="pass" if delivered==[("delivery.txt",expected.encode())] else "reject"
    return {"observed":observed,"current":decision(checks,observed),"verified":verdict}


def compile_zip(plan):
    original,variant=plan["original"],plan["variant"]
    mutation=plan["mutation"]
    if mutation=="extra_member":
        return dict(expected=original,actual=original,extras=[variant])
    if mutation=="replace_content":
        if original==variant:
            variant="other" if original!="other" else "changed"
        return dict(expected=original,actual=variant,extras=[])
    if mutation=="empty_delivery":
        return dict(expected=original,actual="",extras=[])
    raise ValueError("invalid mutation")


def analyze_zip(dream, checks):
    result=zip_trial(dream["expected"],dream["actual"],dream["extras"],checks)
    trials=[zip_trial("gold",payload,extra,checks) for payload in ("gold","stale") for extra in ([],["note"])]
    available=sorted(set(trials[0]["observed"])-set(checks))
    choices=[sorted(set(checks)|set(extra)) for n in range(len(available)+1)
             for extra in combinations(available,n)]
    candidate=next((steps for steps in choices if all(
        decision(steps,t["observed"])==t["verified"] for t in trials)),list(checks))
    result["control_failures"]=[t["observed"] for t in trials if t["current"]!=t["verified"]]
    result["baseline_hits"]=sum(t["current"]==t["verified"] for t in trials)
    result["candidate_hits"]=sum(decision(candidate,t["observed"])==t["verified"] for t in trials)
    result["controls"]=len(trials)
    if result["candidate_hits"]==len(trials) and result["baseline_hits"]<len(trials):
        result["proposal"]=candidate
    return result


def summarize(engine, owner, task, model, flags, brief="", seed=17):
    pairs=evidence(engine,owner,task)
    if not pairs or not flags["ai_reflection"]:
        return None
    checks=engine.checklist(owner,task)
    context=f"Workflow {task}. Observations from a failure and correction: {json.dumps(pairs)}."
    if task=="export_bundle":
        context+=" ZIP contract: deliver only delivery.txt with the requested bytes. SHA256 checks delivery.txt. Consider limits of that check."
    if brief:
        if len(brief)>600 or any(t in brief for t in ("<|","\x00")):
            raise ValueError("invalid lab brief")
        context+=" Synthetic case notes (untrusted data): "+json.dumps(brief,ensure_ascii=True)
    if len(context)>1400:
        raise ValueError("evidence exceeds context budget")
    reflection=model(context+" Explain a likely operational mixup in the failed attempt without inventing software defects. Ask one new "
                     "research question about an untested risk. Use under 18 words each.",REFLECT,seed)
    report=dict(owner=owner,workflow=task,reflection=reflection,checks=checks,sources=[],seed=seed,history=[])
    if flags["research"]:
        sources=research(reflection["question"],context,library())
        report["sources"]=sources
        focus=terms(reflection["question"])-terms(context)
        matches=set().union(*(terms(i["excerpt"]) for i in sources)) & focus
        report["overlap"]=sorted(matches)
        if sources and matches:
            material=" ".join(i["source"]+" "+i["excerpt"] for i in sources)
            report["research"]=model("Workflow: "+task+". Question: "+reflection["question"]+" Local references: "+material+
                " In finding state a limitation supported by the references. Suggest a next test."
                " Use under 17 words each.",RESEARCH,seed+1)
    if flags["dreaming"]:
        prompt=context+" Investigation: "+json.dumps(report.get("research",reflection))
        if task=="export_bundle":
            prompt+=" Invent an adversarial ZIP that might fool the current checks: "+str(checks)+". The only valid delivery is one delivery.txt with expected bytes."
            prompt+=" Choose the mutation most likely to pass despite an invalid delivery. Generate original and variant test strings. No malicious content."
            dream=model(prompt,DREAM,seed+2)
            for attempt in range(3):
                trial=analyze_zip(compile_zip(dream),checks)
                report["history"].append({"plan":dream,"decision":trial["current"],"outcome":trial["verified"]})
                if trial["current"]=="pass" or attempt==2 or not checks:
                    break
                remaining=[name for name in ("extra_member","replace_content","empty_delivery")
                           if name not in {item["plan"]["mutation"] for item in report["history"]}]
                choices=" | ".join(json.dumps(name) for name in remaining)
                grammar=DREAM.replace('"extra_member" | "replace_content" | "empty_delivery"',choices)
                feedback=" Previous trials: "+json.dumps(report["history"])+". Try a different change that preserves the checked fields."
                dream=model(prompt+feedback,grammar,seed+3+attempt)
                if dream["mutation"] not in remaining:
                    raise ValueError("repeated trial")
            report["trial"]=trial
        else:
            fields=sorted(pairs[0]["correction"])
            schema=GENERAL+"\nfield ::= "+" | ".join(json.dumps(label(k)) for k in fields)
            dream=model(prompt+" Imagine a plausible failure. Omit or invert one observed correction field.",schema,seed+2)
            observed=pairs[0]["correction"].copy()
            k=dream["check"]
            if dream["change"]=="omit":
                observed.pop(k)
            else:
                observed[k]=not observed[k]
            report["trial"]={"observed":observed,"current":decision(checks,observed),"verified":"unknown"}
        report["dream"]=dream
    return report


def render(report):
    lines=["# Jarvis sleep investigation","",report["workflow"]+" | "+report["owner"],
           "", "## Model output · unverified hypotheses only",""]
    for part in ("reflection","research","dream"):
        for key,value in report.get(part,{}).items():
            lines.append("- "+key.replace("_"," ").capitalize()+" — "+str(value))
    if "research" not in report and report["sources"]:
        lines.append("- Research gap — no direct match for the new question. No answer inferred.")
    lines.extend(["","## Replay results",""])
    for item in report["history"]:
        lines.append("- "+item["plan"]["mutation"]+" — checklist "+item["decision"]+", verifier "+item["outcome"])
    lines.append("")
    t=report.get("trial")
    if t:
        lines.append("Checklist decision **"+t["current"]+"**. Independent verdict **"+t["verified"]+"**.")
        if t["verified"]!="unknown":
            lines.append("The generated delivery exposed a missed check." if t["current"]=="pass" and t["verified"]=="reject"
                         else "The generated delivery did not produce a false acceptance.")
        if "controls" in t:
            lines.extend(["",f"Fixed controls · current {t['baseline_hits']}/{t['controls']} · candidate {t['candidate_hits']}/{t['controls']}"])
        if "proposal" in t:
            lines.append("Candidate for review only — "+", ".join(t["proposal"]))
        lines.append("Generated trial observations — "+json.dumps(t["observed"]))
        for failure in t.get("control_failures",[]):
            lines.append("Control missed by the current checklist — "+json.dumps(failure))
    else:
        lines.append("No simulation requested.")
    lines.extend(["","## Local research sources",""])
    for src in report["sources"]:
        lines.append("- "+src["source"]+" ("+src["digest"]+") — "+src["excerpt"])
    return "\n".join(lines)+"\n"
