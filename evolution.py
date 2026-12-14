"""Read-only local viewer for dated Jarvis lab runs."""
from pathlib import Path
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import sqlite3
import socket
from contextlib import closing

BASE=Path(__file__).resolve().parent
PORT=18746
TOPICS=["csv_export","json_record","sqlite_restore","export_bundle"]


def read(path):
    if path.resolve()!=path or not path.is_file() or path.stat().st_nlink!=1:
        return ""
    with path.open("rb") as f:
        return f.read(64000).decode("utf8","replace")


def baseline(folder):
    path=folder/"evidence.sqlite"
    if path.resolve()!=path or not path.is_file() or path.stat().st_nlink!=1:
        return None
    try:
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=0.2)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            count=db.execute("SELECT COUNT(*) FROM experience").fetchone()[0]
            rows=db.execute("SELECT workflow,verdict,hits,total,trials FROM reflection").fetchall()
            capture=None
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='attempts'").fetchone():
                attempts,corrected,pending=db.execute("""SELECT COUNT(*),
                    COUNT(CASE WHEN role='correction' AND sent=1 THEN 1 END),
                    COUNT(CASE WHEN sent=0 THEN 1 END)
                    FROM attempts LEFT JOIN delivery USING(seq)""").fetchone()
                capture=dict(attempts=attempts,corrected=corrected,pending=pending)
            extra={}
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='programs'").fetchone():
                extra["skills"]=[dict(task=t,status=s,hits=h,total=n) for t,s,h,n in
                    db.execute("SELECT task,status,hits,total FROM programs ORDER BY task LIMIT 32")]
            return dict(**extra,capture=capture, receipts=count,validated=sum(r[1]=="validated" for r in rows),
                        hits=sum(r[2] for r in rows),total=sum(r[3] for r in rows),
                        simulations=sum(r[4] for r in rows))
    except (sqlite3.Error,TypeError):
        return None


def results(reports, *, unseen=False):
    measured=[]
    for name,report in reports.items():
        if not report:
            continue
        prefix="Unseen cases" if unseen else "Fixed controls"
        scores=re.search("^"+prefix+r" · current (\d+)/(\d+) · candidate (\d+)/(\d+)$",report.replace("\r",""),re.M)
        if scores:
            before,total,after,denom=map(int,scores.groups())
            if total==denom and max(before,after)<=total:
                measured.append(dict(topic=name,before=before,after=after,total=total))
    return measured


def recall_metrics(folder, *, transfer=False):
    try:
        data=json.loads(read(folder/"retrieval.json"))
        if transfer:
            data=data["transfer"]
        keys=("top_one","total","unrelated_returns","unrelated")
        result={}
        for model in ("lexical","hybrid"):
            row={k:data[model][k] for k in keys}
            if not all(type(v) is int and 0<=v<=100000 for v in row.values()):
                return None
            if not (0<row["total"] and row["top_one"]<=row["total"] and
                    0<row["unrelated"] and row["unrelated_returns"]<=row["unrelated"]):
                return None
            result[model]=row
        return result
    except (OSError,ValueError,TypeError,KeyError):
        return None


STABILITY=Path("D:/Jarvis-Stability-Dev")


def latest_profile():
    local=BASE/".contained-dev"/"state"
    try:
        if read(STABILITY/".jarvis-dev")!=str(BASE):
            return local
        candidate=STABILITY/"state"
        sample=candidate/"soak.json"
        prior=local/"soak.json"
        if read(sample) and (not prior.is_file() or sample.stat().st_mtime_ns>prior.stat().st_mtime_ns):
            return candidate
    except OSError:
        pass
    return local


def development():
    """Expose aggregate test metrics only. Never return prompts or raw logs."""
    folder=latest_profile()
    try:
        data=json.loads(read(folder/"soak.json"))
        last=data[-1]
        fields=("seconds","requests","handles","node_bytes","working_set")
        if not all(type(last.get(k)) in (float,int) and 0<=last[k]<10**13 for k in fields):
            return None
        stats={k:last[k] for k in fields}
        if last.get("target_seconds")==28800:
            stats["target_seconds"]=28800
        summary=folder/"soak-summary.json"
        stats["recall"]=recall_metrics(folder)
        stats["transfer"]=recall_metrics(folder,transfer=True)
        stats["completed"]=False
        if read(summary) and summary.stat().st_mtime_ns>=(folder/"soak.json").stat().st_mtime_ns:
            check=json.loads(read(summary))
            stats["completed"]=check.get("calls")==last["requests"] and check.get("seconds")==last["seconds"]
        if stats.get("target_seconds")==28800:
            result=read(folder/"result.txt")
            stats["stopped"]=(folder/"stop").is_file() and result.rstrip().endswith("InterruptedError: endurance run stopped")
            stats["failed"]=result.startswith("Traceback") and not stats["stopped"]
            stats["restored"]=stats["completed"] and result.startswith("PASS:") and "backup restore" in result
        stats["updated"]=datetime.fromtimestamp((folder/"soak.json").stat().st_mtime).isoformat(timespec="seconds")
        return stats
    except (OSError,ValueError,TypeError,AttributeError,IndexError,KeyError):
        return None


def snapshot(day):
    days=sorted([p.name[7:17] for p in BASE.glob(".night-*.json")
                 if re.fullmatch(r"\.night-\d{4}-\d{2}-\d{2}\.json",p.name)],reverse=True)
    if not days:
        return {"days":[],"development":development()}
    day=day if day in days else days[0]
    name="night-"+day
    state=json.loads(read(BASE/("."+name+".json")))
    folder=BASE/".contained-lab"/"state"/name
    now=datetime.now()
    reports={t:read(folder/(t+".md")) for t in TOPICS}
    routes=dict(state.get("last_route",{}))
    for topic,report in reports.items():
        if report.startswith("Model: "):
            routes[topic]=report.splitlines()[0][7:160]
    return dict(days=days,day=day,development=development(),status=state["status"],updated=state["updated"],
                age=int((now-datetime.fromisoformat(state["updated"])).total_seconds()),
                ended=now>=datetime.fromisoformat(state["end"]),start=state["start"],end=state["end"],
                primary=state.get("primary","Local"),fallback=state.get("fallback","—"),
                routes=routes,ready=read(folder/"ready.txt"),baseline=baseline(folder),scores=results(reports),unseen=results(reports,unseen=True),
                reports=reports)


class Viewer(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        if self.headers.get("Host") not in (f"127.0.0.1:{PORT}",f"localhost:{PORT}"):
            return self.send_error(403)
        path,_,day=self.path.partition("?")
        if path=="/":
            content=read(BASE/"evolution.html")
            mime="text/html"
        elif path=="/status":
            try:
                content=json.dumps(snapshot(day))
            except (ValueError,OSError,KeyError,TypeError):
                return self.send_error(503)
            mime="application/json"
        else:
            return self.send_error(404)
        body=content.encode()
        self.send_response(200)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class LocalServer(ThreadingHTTPServer):
    # Windows otherwise permits multiple desktop shortcut launches on one port.
    allow_reuse_address=False
    allow_reuse_port=False

    def server_bind(self):
        if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        super().server_bind()


def serve():
    if json.loads(read(BASE/"features.json")).get("dashboard") is not True:
        raise SystemExit("Dashboard disabled")
    try:
        instance=LocalServer(("127.0.0.1",PORT),Viewer)
    except OSError as exc:
        if exc.winerror in (10048,10013):
            return
        raise
    with instance as server:
        server.serve_forever()


if __name__=="__main__":
    serve()
