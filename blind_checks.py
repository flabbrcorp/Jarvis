"""Blind checks of candidate checklists. Results never authorize deployment."""
from contextlib import closing
import csv
from hashlib import sha256
from io import StringIO,BytesIO
import json
import sqlite3
from zipfile import ZipFile
from sleep_cycle import decision


def samples(topic):
    # Different records, serialization and compound errors from the model's controls.
    for i in range(8):
        if topic=="csv_export":
            expected=[["id","city"],["17","New\nYork"],["20",'A "quoted", city'],["33","東京"]]
            rows=[r[:] for r in expected]
            if i&1:
                rows.append(rows[-1])
            if i&2:
                rows[0].reverse()
            if i&4:
                rows[1],rows[2]=rows[2],rows[1]
            buf=StringIO(newline="")
            csv.writer(buf,quoting=csv.QUOTE_ALL).writerows(rows)
            buf.seek(0)
            actual=list(csv.reader(buf))
            obs=dict(row_count=len(expected)==len(actual),header=expected[0]==actual[0],
                     cell_values=all(a==b for a,b in zip(actual[1:],expected[1:])))
        elif topic=="json_record":
            expected=dict(label="雪",count=1)
            record=dict(count=1,label="雪")
            if i&1:
                del record["label"]
            if i&2:
                record["unused"]=None
            if i&4:
                record["count"]=True
            actual=json.loads(json.dumps(record))
            obs=dict(required_keys=expected.keys()<=actual.keys(),known_keys=actual.keys()<=expected.keys(),
                     typed_values=all(type(v)==type(expected[k]) and v==expected[k]
                                      for k,v in actual.items() if k in expected))
        elif topic=="sqlite_restore":
            expected=[(6,"café"),(11,""),(42,"archive")]
            with closing(sqlite3.connect(":memory:")) as db:
                db.execute("CREATE TABLE t(id INTEGER PRIMARY KEY, v TEXT)")
                db.executemany("INSERT INTO t VALUES(?,?)",expected)
                if i&1:
                    db.execute("DELETE FROM t WHERE id=42")
                if i&2:
                    db.execute("UPDATE t SET id=99 WHERE id=11")
                if i&4:
                    db.execute("UPDATE t SET v=NULL WHERE id=6")
                actual=db.execute("SELECT * FROM t ORDER BY id").fetchall()
            obs=dict(row_count=len(expected)==len(actual),known_ids=all(k in dict(expected) for k,_ in actual),
                     restored_values=all(v==dict(expected)[k] for k,v in actual if k in dict(expected)))
        elif topic=="export_bundle":
            expected=[("delivery.txt",bytes(range(128)))]
            buf=BytesIO()
            with ZipFile(buf,"w") as z:
                if i&1:
                    z.writestr("notes",b"")
                z.writestr("delivery.txt",b"" if i&2 else expected[0][1])
                if i&4:
                    z.writestr("summary.csv",b"extra")
            with ZipFile(buf) as z:
                actual=[(n,z.read(n)) for n in z.namelist()]
                obs=dict(readable=z.testzip() is None,exact_members=z.namelist()==["delivery.txt"],
                    checksum_matches=sha256(z.read("delivery.txt")).digest()==sha256(expected[0][1]).digest())
            yield obs,"pass" if expected==actual else "reject"
            continue
        else:
            raise ValueError("unsupported workflow")
        yield obs,"pass" if json.dumps(expected,sort_keys=True)==json.dumps(actual,sort_keys=True) else "reject"


def challenge(report):
    candidate=report.get("trial",{}).get("proposal")
    if not candidate:
        return
    baseline=report["checks"]
    trials=list(samples(report["workflow"]))
    def score(fields):
        return sum(decision(fields,x)==answer for x,answer in trials)
    before,after=score(baseline),score(candidate)
    missing=all(decision(candidate,{k:v for k,v in trials[0][0].items() if k!=field})=="review"
                for field in candidate)
    report["challenge"]=dict(before=before,after=after,total=len(trials),missing_review=missing,
        eligible=bool(set(baseline)<set(candidate) and missing and after==len(trials)>before))
