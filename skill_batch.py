"""Bounded table adaptation. Only the caller supplies column maps and references."""
import csv
import json
from io import StringIO

from learned_skills import record
from sleep_cycle import label


def unique(pairs):
    row=dict(pairs)
    if len(row)!=len(pairs):
        raise ValueError("duplicate field")
    return row


def rows(text,kind):
    if type(text)!=str or len(text)>65536:
        raise ValueError("table too large")
    if kind=="json":
        data=json.loads(text,object_pairs_hook=unique)
    elif kind=="csv":
        reader=csv.reader(StringIO(text,newline=""),strict=True)
        names=next(reader,[])
        if not names or len(set(names))!=len(names):
            raise ValueError("invalid headers")
        data=[dict(zip(names,values,strict=True)) for values in reader]
    else:
        raise ValueError("unknown format")
    if not isinstance(data,list) or not 1<=len(data)<=128:
        raise ValueError("invalid row count")
    return [record(item) for item in data]


def rename(row,mapping):
    if set(row)!=set(mapping) or len(set(mapping.values()))!=len(mapping):
        raise ValueError("mapping must be one to one")
    return record({label(mapping[k]):v for k,v in row.items()})


def verified_batch(invoke,workflow,source,kind,inputs,outputs,references):
    """Return a complete verified batch or abstain without publishing partial results."""
    data=rows(source,kind)
    if type(references)!=list or len(references)!=len(data):
        raise ValueError("expected one reference per row")
    result=[]
    for item,expected in zip(data,references):
        request=dict(workflow=label(workflow),record=rename(item,inputs))
        reply=json.loads(invoke("jarvis_transform",request),object_pairs_hook=unique)
        if not isinstance(reply,dict) or reply.get("verified") is not False or not reply.get("proposal"):
            return None
        proposed=rename(record(reply["proposal"]),outputs)
        if proposed!=record(expected):
            return None
        result.append(proposed)
    return result
