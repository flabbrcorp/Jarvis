"""Read-only endurance triage. Exit 0 evidence complete, 2 pending, 3 stopped by request, 1 investigate."""
import json
import math
from pathlib import Path
import time

BASE = Path(__file__).resolve().parent
ROOT = Path("D:/Jarvis-Stability-Dev")


def read(path):
    if path.resolve() != path or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("missing or linked file")
    with path.open("rb") as stream:
        data = stream.read(262145)
    if len(data) > 262144:
        raise ValueError("oversize status file")
    return data.decode("utf8")


def inspect_run(root=ROOT):
    if read(root/".jarvis-dev") != str(BASE):
        raise ValueError("wrong checkout")
    state = root/"state"
    result = state/"result.txt"
    message = read(result)
    if (state/"stop").is_file() and message.rstrip().endswith("InterruptedError: endurance run stopped"):
        return 3, "Stopped by owner. Partial evidence only. Do not restart."
    if message.startswith("Traceback") or (state/"stop").exists():
        return 1, "Failed or stop requested. Inspect result.txt locally."
    path = state/"soak.json"
    stamp = path.stat().st_mtime_ns
    rows = json.loads(read(path))
    if not rows or not isinstance(rows, list):
        raise ValueError("empty sample series")
    seconds = count = 0
    for row in rows:
        if row["target_seconds"] != 28800 or any(
            type(row[k]) not in (int,float) or not math.isfinite(row[k]) or row[k] <= 0
            for k in ("seconds","requests","handles","node_bytes","working_set")
        ):
            raise ValueError("invalid sample")
        if row["seconds"] < seconds or row["requests"] < count:
            raise ValueError("nonmonotonic samples")
        seconds, count = row["seconds"], row["requests"]
    age = int(time.time()-stamp/1e9)
    info = f"{seconds:.0f}/28800 seconds, {count} requests, sample age {age}s"
    if path.stat().st_mtime_ns != stamp:
        return 2, "Sample changed during read. Retry."
    if not message.startswith("PASS:"):
        if age > 300 or age < -60:
            return 1, "Stale or clock mismatch. Check worker. "+info
        return 2, "Pending. "+info
    report = state/"soak-summary.json"
    summary = json.loads(read(report))
    if not (stamp <= report.stat().st_mtime_ns <= result.stat().st_mtime_ns
            and "isolated backup restore" in message
            and seconds >= 28800 and count >= 8192
            and summary["target_seconds"] == 28800 and summary["seconds"] == seconds
            and summary["calls"] == count == 16*summary["batches"]
            and summary["initial_handles"] == rows[0]["handles"]
            and summary["final_handles"] == rows[-1]["handles"] <= rows[0]["handles"]+32
            and all(summary[key] == max(r[field] for r in rows) < rows[0][field]+limit*1024**2
                    for key,field,limit in (("peak_python","working_set",64),("peak_node","node_bytes",128)))):
        return 1, "Inconsistent completion evidence. "+info
    return 0, "Worker evidence complete. Confirm launcher exit separately. "+info


if __name__ == "__main__":
    try:
        code, status = inspect_run()
    except (OSError,ValueError,KeyError,TypeError,OverflowError) as exc:
        code, status = 1, "Unavailable or invalid evidence. Check profile and files. "+type(exc).__name__
    print(status)
    raise SystemExit(code)
