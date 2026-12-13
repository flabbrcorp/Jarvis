"""Host-only gateway. Never receives file contents, model prompts or URLs from a worker."""
import ctypes as c
from ctypes import wintypes as w
from http.client import HTTPSConnection
import json
import re

from night_cases import CASES

SOLAR = "upstage/solar-mini-4-5:free"
TARGET = "JarvisLab.Nous"
SCENARIOS = {**CASES, "export_bundle": (
    "A ZIP must contain only delivery.txt with the requested bytes.",
    ("extra_member","replace_content","empty_delivery"))}
BASELINES = {
    "csv_export":"A missing row was restored. Only the number of rows is checked.",
    "json_record":"A missing label was restored. Only the presence of required keys is checked.",
    "sqlite_restore":"A missing row was restored. Only the record count is checked.",
    "export_bundle":"A wrong payload was replaced. Only the checksum of delivery.txt is checked.",
}


class Credential(c.Structure):
    _fields_ = [("flags",w.DWORD),("kind",w.DWORD),("target",w.LPWSTR),
                ("comment",w.LPWSTR),("written",w.FILETIME),("size",w.DWORD),
                ("blob",c.c_void_p),("persist",w.DWORD),("count",w.DWORD),
                ("attrs",c.c_void_p),("alias",w.LPWSTR),("username",w.LPWSTR)]


def lab_key():
    api=c.WinDLL("advapi32",use_last_error=True)
    pointer=c.POINTER(Credential)()
    if not api.CredReadW(TARGET,1,0,c.byref(pointer)):
        return None
    try:
        item=pointer.contents
        if item.username!="JarvisLab" or not 16<=item.size<=5120 or item.size%2:
            return None
        key=c.string_at(item.blob,item.size).decode("utf-16-le").rstrip("\0")
        return key if re.fullmatch(r"[!-~]{8,2560}",key) else None
    finally:
        api.CredFree(pointer)


def request_body(topic):
    brief, choices=SCENARIOS[topic]
    prompt=("Synthetic quality assurance exercise. "+brief+" "+BASELINES[topic]+
            " Suggest a plausible hypothesis for the original error, a question about an untested risk, "
            "a finding limited to the described verification rule, and a next test. "
            "Rank these three changes by likelihood of an invalid result passing the current check: "+
            json.dumps(choices)+". Respond only with one JSON object. "
            "Keys hypothesis, question, finding, next_test must each be one short plain English sentence, "
            "under 150 characters. Key order must be a JSON array containing all three change names, "
            "each exactly once. Keys original and variant must be two different sample strings of "
            "1 to 20 letters or digits. Do not output code or include any other fields.")
    return {"model":SOLAR,"messages":[{"role":"user","content":prompt}],
            "temperature":0.35,"max_tokens":650,"stream":False}


def validate(topic,data):
    _, choices=SCENARIOS[topic]
    prose=("hypothesis","question","finding","next_test")
    if type(data) is not dict or set(data)!={*prose,"order","original","variant"}:
        raise ValueError("schema")
    if type(data["order"]) is not list or sorted(data["order"])!=sorted(choices):
        raise ValueError("order")
    for field in prose:
        if not re.fullmatch(r"""[a-zA-Z0-9 .,:;?!'"_()/-]{5,180}""",data[field]):
            raise ValueError("text")
    if any(not re.fullmatch(r"[a-zA-Z0-9_-]{1,20}",data[f]) for f in ("original","variant")):
        raise ValueError("example")
    if data["original"]==data["variant"]:
        raise ValueError("identical examples")
    return data


def route(topic,credential=lab_key,connect=HTTPSConnection):
    payload=request_body(topic)
    try:
        key=credential()
        if not key:
            return {"reason":"lab credential unavailable"}
        conn=connect("inference-api.nousresearch.com",timeout=12)
        try:
            conn.request("POST","/v1/chat/completions",body=json.dumps(payload).encode(),
                         headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
            response=conn.getresponse()
            if response.status!=200:
                return {"reason":f"Nous HTTP {response.status}"}
            raw=response.read(65537)
            if len(raw)>65536 or key.encode() in raw:
                return {"reason":"unsafe response"}
            result=json.loads(raw)
        finally:
            conn.close()
        if result.get("model") not in (None,SOLAR,SOLAR.removesuffix(":free")):
            return {"reason":"unexpected model"}
        msg=result["choices"][0]["message"]
        if msg.get("tool_calls") or msg.get("function_call"):
            return {"reason":"tool request rejected"}
        content=msg["content"].strip()
        if content.startswith("```json") and content.endswith("```"):
            content=content[7:-3].strip()
        return {"solar":validate(topic,json.loads(content))}
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        return {"reason":"invalid structured response"}
    except Exception:
        return {"reason":"gateway unavailable"}
