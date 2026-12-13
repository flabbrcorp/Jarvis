"""Read-only local viewer for dated Jarvis lab runs."""
from pathlib import Path
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re

BASE=Path(__file__).resolve().parent
PORT=18746
TOPICS=["csv_export","json_record","sqlite_restore","export_bundle"]


def read(path):
    if path.resolve()!=path or not path.is_file() or path.stat().st_nlink!=1:
        return ""
    with path.open("rb") as f:
        return f.read(64000).decode("utf8","replace")


def snapshot(day):
    days=sorted([p.name[7:17] for p in BASE.glob(".night-*.json")
                 if re.fullmatch(r"\.night-\d{4}-\d{2}-\d{2}\.json",p.name)],reverse=True)
    if not days:
        return {"days":[]}
    day=day if day in days else days[0]
    name="night-"+day
    state=json.loads(read(BASE/("."+name+".json")))
    folder=BASE/".contained-lab"/"state"/name
    now=datetime.now()
    return dict(days=days,day=day,status=state["status"],updated=state["updated"],
                age=int((now-datetime.fromisoformat(state["updated"])).total_seconds()),
                ended=now>=datetime.fromisoformat(state["end"]),start=state["start"],end=state["end"],
                primary=state.get("primary","Local"),fallback=state.get("fallback","—"),
                routes=state.get("last_route",{}),ready=read(folder/"ready.txt"),
                reports={t:read(folder/(t+".md")) for t in TOPICS})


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


if __name__=="__main__":
    ThreadingHTTPServer(("127.0.0.1",PORT),Viewer).serve_forever()
