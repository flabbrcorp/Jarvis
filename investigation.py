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
import subprocess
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


def library(task="export_bundle"):
    objects={
        "csv_export":(csv.reader,csv.writer,csv.DictReader),
        "json_record":(json.loads,json.dumps,json.load),
        "sqlite_restore":(sqlite3.Connection.backup,sqlite3.Connection.iterdump,sqlite3.Connection.execute),
        "export_bundle":(zipfile.ZipFile.testzip,zipfile.ZipFile.namelist,zipfile.ZipFile.read,
                         zipfile.ZipFile.infolist,hashlib.sha256,hashlib.file_digest,Path.read_bytes)
    }.get(task,())
    docs = {obj.__module__+"."+obj.__qualname__: " ".join(obj.__doc__.split())[:280]
            for obj in objects if obj.__doc__ and getattr(obj,"__module__",None)}
    contracts={
        "csv_export":"A CSV export requires the expected header, row count and ordered cell values. A header-only file can pass a header check while missing every requested data row.",
        "json_record":"A JSON record requires exactly the requested keys and matching typed values. A number encoded as text or a boolean in place of an integer violates the contract.",
        "sqlite_restore":"A SQLite restore requires matching row count, IDs and values. Counting records alone misses changed identifiers or changed column values."
    }
    if task in contracts:
        docs["lab/"+task]=contracts[task]
    if task=="export_bundle":
        docs.update({
        "lab/delivery-contract":"An export_bundle ZIP must contain exactly one member, delivery.txt. Its extracted bytes must equal the requested payload. Extra members violate this contract.",
        "lab/checksum_matches":"The checksum check compares SHA256 of delivery.txt against the expected bytes. Other members are not examined by this check."})
    docs["lab/evidence"]="A passed check is limited to its observations. Missing observations require review. Do not treat a model prediction as a verifier outcome."
    return docs


def terms(text):
    tokens=set(re.findall("[a-z0-9]{3,}",text.lower()))
    tokens-=set("the and was did does are that this what how can from for will may without with into true false correction failure observations workflow which where when could should would might other there than any contain contains include includes".split())
    return {t.removesuffix("s") if len(t)>4 else t for t in tokens}


def research(question, context, docs):
    # In-memory verifier trials cannot establish service outcomes.
    if terms(question) & {"downstream","upstream","production","service","deployment","customer"}:
        return []
    scores=[]
    for ref,source in docs.items():
        words=terms(ref+" "+source)
        related=words & terms(context)
        if not related or not words & terms(question):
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


def rename_probe():
    """Separate the member bytes, archive bytes and required delivery name."""
    archives=[]
    payloads=[]
    accepted=[]
    for name in ("delivery.txt","renamed.txt"):
        buf=BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr(zipfile.ZipInfo(name),b"same payload")
        archives.append(sha256(buf.getvalue()).digest())
        with zipfile.ZipFile(buf) as z:
            payloads.append(sha256(z.read(name)).digest())
            accepted.append(z.namelist()==["delivery.txt"] and z.read(name)==b"same payload")
    return dict(same_payload=payloads[0]==payloads[1],same_archive=archives[0]==archives[1],
                original_valid=accepted[0],renamed_valid=accepted[1])


def zip_probes():
    """Vary only extra member naming and order, keeping requested bytes fixed."""
    results=[]
    for extra in ("notes","notes.txt"):
        for first in (True,False):
            members=[("delivery.txt",b"verified"),(extra,b"other")]
            buf=BytesIO()
            with zipfile.ZipFile(buf,"w") as z:
                for name,data in (members if first else reversed(members)):
                    z.writestr(name,data)
            with zipfile.ZipFile(BytesIO(buf.getvalue())) as z:
                files=[(item.filename,z.read(item)) for item in z.infolist()]
                results.append(dict(extra=extra,payload_first=first,readable=z.testzip() is None,
                    digest_matches=sha256(z.read("delivery.txt")).digest()==sha256(b"verified").digest(),
                    valid=files==members[:1]))
    return results


def analyze_zip(dream, checks):
    result=zip_trial(dream["expected"],dream["actual"],dream["extras"],checks)
    result["probes"]=zip_probes()
    result["rename"]=rename_probe()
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
    report=dict(owner=owner,workflow=task,reflection=reflection,checks=checks,research_enabled=flags["research"],sources=[],seed=seed,history=[])
    if flags["research"]:
        sources=research(reflection["question"],context,library(task))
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


def probe_summary(trial):
    rows=trial.get("probes",[])
    hits=sum(r["readable"] and r["digest_matches"] and not r["valid"] for r in rows)
    return (f"Extra ZIP files with and without extensions, in both orders. {hits}/{len(rows)} "
            "archives were readable and had matching payload checksums but failed the delivery contract.")


def render(report):
    lines=["# Jarvis sleep investigation","",report["workflow"]+" | "+report["owner"],
           "", "## Model output · unverified hypotheses only",""]
    for part in ("reflection","research","dream"):
        for key,value in report.get(part,{}).items():
            lines.append("- "+key.replace("_"," ").capitalize()+" — "+str(value))
    if "research" not in report and report.get("research_enabled",bool(report["sources"])):
        lines.append("- Research gap — no direct match for the new question. No answer inferred.")
    lines.extend(["","## Replay results",""])
    for item in report["history"]:
        lines.append("- "+item["plan"]["mutation"]+" — checklist "+item["decision"]+", verifier "+item["outcome"])
    lines.append("")
    t=report.get("trial")
    if t:
        if t.get("probes"):
            lines.append(probe_summary(t))
        if t.get("rename"):
            lines.append("Verified filename replay — "+json.dumps(t["rename"]))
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
    if "challenge" in report:
        score=report["challenge"]
        lines.extend(["","## Independent replay",
                      f"Unseen cases · current {score['before']}/{score['total']} · candidate {score['after']}/{score['total']}",
                      "Eligible for review only." if score["eligible"] else "Withheld after independent replay."])
    if "follow_up" in report:
        follow=report["follow_up"]
        lines.extend(["","## Follow-up · "+follow["status"],""])
        for section in ("revision","interpretation"):
            for key,value in follow.get(section,{}).items():
                lines.append("- "+key.replace("_"," ").capitalize()+" — "+value)
        for ref in follow.get("sources",[]):
            lines.append("- "+ref["source"]+" ("+ref["digest"]+") — "+ref["excerpt"])
    return "\n".join(lines)+"\n"


def review_trial(engine,report,model,flags):
    if engine.flags.get("benchmarks") and report.get("checks") and report.get("trial",{}).get("proposal"):
        from blind_checks import challenge
        challenge(report)
    try:
        follow_up(engine,report,model,flags)
    except (ValueError,RuntimeError,TimeoutError,KeyError,sqlite3.Error,subprocess.TimeoutExpired):
        report["follow_up"]={"status":"incomplete · original replay retained"}


def past_questions(engine,owner,task):
    """Read only bounded prior lab questions. Never import answers or approvals."""
    if not engine.flags.get("history") or not engine.flags.get("memory"):
        return []
    path=Path(engine.path)
    if path.name!="evidence.sqlite" or not re.fullmatch(r"night-\d{4}-\d{2}-\d{2}",path.parent.name):
        return []
    folder=path.parent.parent
    dates=sorted((d for d in folder.glob("night-????-??-??") if d.name<path.parent.name
                  and re.fullmatch(r"night-\d{4}-\d{2}-\d{2}",d.name)),reverse=True)
    history=[]
    for day in dates[:14]:
        src=day/"evidence.sqlite"
        try:
            if src.resolve()!=src or not src.is_file() or src.stat().st_nlink!=1:
                continue
            with closing(sqlite3.connect(src.as_uri()+"?mode=ro",uri=True,timeout=0.1)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("PRAGMA query_only=ON")
                rows=db.execute("""SELECT question FROM inquiries WHERE owner=? AND task=?
                       AND length(question)<=171 ORDER BY seq DESC LIMIT 3""",(owner,task)).fetchall()
            for question, in rows:
                if isinstance(question,str) and re.fullmatch(r"[a-z][a-z0-9 ,'-]{6,170}",question) and question not in history:
                    history.append(question)
                    if len(history)==3:
                        return history
        except (OSError,sqlite3.Error):
            continue
    return history


def follow_up(engine,report,model,flags):
    """One bounded postmortem. Generated text never enters skill or receipt tables."""
    if not engine.flags.get("follow_up") or not flags.get("ai_reflection"):
        return
    owner,task=label(report["owner"]),label(report["workflow"])
    trial=report.get("trial",{})
    facts={k:trial[k] for k in ("current","verified","observed","control_failures") if k in trial}
    if trial.get("probes"):
        facts["additional_tests"]=probe_summary(trial)
    with closing(engine.connect()) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS inquiries(
            seq INTEGER PRIMARY KEY, owner TEXT, task TEXT, question TEXT, data TEXT, created TEXT,
            UNIQUE(owner,task,question))""")
        prior=db.execute("SELECT question FROM inquiries WHERE owner=? AND task=? ORDER BY seq DESC LIMIT 3",
                         (owner,task)).fetchall()
    history=past_questions(engine,owner,task)
    prior=[q for q, in prior]+history
    if history:
        report["prior_questions"]=history
    prompt=("Reconsider this unverified hypothesis about "+task+": "+
            json.dumps(report["reflection"])[:450]+". Independent observations: "+json.dumps(facts)[:800]+
            ". Unknown means no independent verdict. Consider a different cause, a counterexample, or a limitation. "
            "Write a revised tentative hypothesis and a new freely chosen research question. Use at most 13 words each. "
            "Avoid repeating these prior questions: "+json.dumps(prior)[:550])
    revision=model(prompt,REFLECT,report["seed"]+20)
    question=revision["question"].strip()
    if any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9 ,'-]{6,170}[.?]",revision[k])
           for k in ("question","hypothesis")):
        raise ValueError("invalid reflection")
    key=" ".join(question.casefold().rstrip("?.").split())
    with closing(engine.connect()) as db:
        seen=db.execute("SELECT 1 FROM inquiries WHERE owner=? AND task=? AND question=?",
                        (owner,task,key)).fetchone()
    if seen or key in history or key==" ".join(report["reflection"]["question"].casefold().rstrip("?.").split()):
        report["follow_up"]={"status":"duplicate"}
        return
    result=dict(revision=revision,status="reflection only",sources=[])
    if flags.get("research"):
        docs=library(task)
        if trial.get("probes"):
            docs["replay/zip-order-and-extensions"]=probe_summary(trial)
        if trial.get("rename"):
            docs["replay/filename"]="ZIP filename change with identical member bytes. "+json.dumps(trial["rename"])
        for i,miss in enumerate(trial.get("control_failures",[])[:4]):
            docs[f"replay/{task}/{i}"]="Checklist missed a control with observations "+json.dumps(miss)
        focus=terms(question)-terms("why how could should would might which where what when cause affect can there any more than other")
        refs=research(" ".join(focus)," ".join(focus),docs)[:3]
        result["sources"]=refs
        result["status"]="no matching local evidence"
        if refs:
            result["status"]="unverified interpretation"
            result["interpretation"]=model("Question: "+question+" Local excerpts: "+json.dumps(refs)+
                " Explain what the excerpts support and identify one falsifiable next test. "
                "Use at most 13 words per field. Do not invent test results.",RESEARCH,report["seed"]+21)
    with closing(engine.connect()) as db,db:
        inserted=db.execute("INSERT OR IGNORE INTO inquiries(owner,task,question,data,created) VALUES(?,?,?,?,?)",
                         (owner,task,key,json.dumps(result),engine.now())).rowcount
    report["follow_up"]=result if inserted else {"status":"duplicate"}
