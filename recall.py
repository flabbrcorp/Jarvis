"""Compact retrieval for one backend. Version pointers publish complete fact sets."""
from collections import Counter
import hashlib
import json
import math
import re

GROUPS = (
    "checksum checksums hash hashes digest sha256 fingerprint",
    "corrupt damaged corrupted corruption integrity mismatch",
    "archive archives zip bundle compressed compression",
    "backup backups recovery restore restored restoring rollback",
    "database databases sqlite db",
    "column columns field fields header headers",
    "csv spreadsheet spreadsheets tabular",
    "billing bill invoice invoices",
    "email mail inbox messages",
    "schedule scheduled scheduling calendar appointment appointments",
    "proof evidence verification verify verified validate validation",
    "download downloaded downloading retrieve retrieval",
    "upload uploaded uploading publish publishing",
    "preference preferences prefers preferred likes",
    "delete deletion remove removed forget",
    "purchase purchases order orders",
    "duplicate duplicates repeated redundant",
    "directory directories folder folders",
)
CONCEPT = {word:group.split()[0] for group in GROUPS for word in group.split()}
STOP = set("the for that this from how can have what why was are when did does with about into has should please and you our your any who tell remember would".split())
FACT = re.compile(r"^facts/fact-([a-f0-9]{20})(?:-([a-f0-9]{64}))?(?:-([0-9]{3,}))?\.md$")
MARK = "jarvis-version-v1 "


def terms(text):
    return {s for s in re.findall(r"[^\W_]{2,}",text.casefold()) if s not in STOP}


def body(text):
    return text.split("---\n",2)[-1].removesuffix("\n")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def active(entries):
    files={e["relative_path"]:e["content"] for e in entries if e.get("content")}
    for path,text in files.items():
        match=FACT.fullmatch(path)
        if not match:
            yield path,text
            continue
        key,version,part=match.groups()
        if version:
            continue
        if part:
            if "facts/fact-"+key+".md" not in files:
                yield path,text
            continue
        raw=body(text)
        if not raw.startswith(MARK):
            yield path,text
            continue
        try:
            info=json.loads(raw[len(MARK):])
            sha,count=info["sha"],info["count"]
            if not re.fullmatch("[a-f0-9]{64}",sha) or type(count)!=int or not 1<=count<=len(files):
                continue
            chunks=[files[f"facts/fact-{key}-{sha}-{i:03}.md"] for i in range(1,count+1)]
            value="".join(body(chunk) for chunk in chunks)
            if digest(value)==sha:
                yield path,text[:-len(raw)-1]+value+"\n"
        except (KeyError,ValueError,TypeError):
            continue


class Index:
    def __init__(self,entries,encoder=None):
        self.encoder=encoder
        self.rows=[]
        self.frequency=Counter()
        for path,content in active(entries):
            title=content.split("\n",2)[1] if content.startswith("---\n") else ""
            value=body(content)
            for offset in range(0,max(1,len(value)),1500):
                snippet=value[offset:offset+1650]
                tokens=terms(title+" "+snippet)
                concepts={CONCEPT.get(word,word) for word in tokens}
                self.frequency.update(concepts)
                vector=encoder(snippet) if encoder else None
                self.rows.append((path,title,snippet,tokens,concepts,vector))

    def search(self,query,session=""):
        words=terms(query)
        query_concepts={CONCEPT.get(w,w) for w in words}
        best={}
        if not words:
            return ""
        vector=self.encoder(query,True) if self.encoder and self.rows else None
        if vector:
            words-=set("is it my in on at to of be an as or by do we me if he she his her its they their them has had will could which where".split())
            query_concepts={CONCEPT.get(w,w) for w in words}
        similarities=[math.sumprod(vector,row[-1]) if vector else 0 for row in self.rows]
        threshold=0.58
        if vector and len(similarities)>=5:
            # Permit a weaker match only when it clearly stands apart from the rest.
            first,second=sorted(similarities,reverse=True)[:2]
            if first-second>=0.08 or (first>=0.55 and first-second>=0.055):
                threshold=max(0.52,first) if first<0.58 else threshold
        for (path,title,snippet,tokens,concepts,stored),similarity in zip(self.rows,similarities):
            common=concepts & query_concepts
            if not common and similarity<threshold:
                continue
            score=sum(1+math.log((len(self.rows)+1)/(1+self.frequency[k])) for k in common)
            score+=12*max(0,similarity-0.50)
            # A clear semantic lead can outweigh an incidental single-word match.
            if vector and len(similarities)>=5 and similarity==first and first>=0.65 and first-second>=0.15:
                score+=1.5
            score+=0.65*len(words & tokens)+0.35*len(words & terms(title))
            if session and title=="name: "+json.dumps("Conversation "+session[:40]):
                score*=1.15
            if path.startswith("facts/"):
                score*=1.2
            if path not in best or score>best[path][0]:
                best[path]=(score,f"[{path}] {title}\n{snippet}")
        result=[]
        seen=set()
        for _,text in sorted(best.values(),reverse=True):
            key=text.partition("\n")[2].strip().casefold()
            if key not in seen:
                result.append(text)
                seen.add(key)
            if len(result)==3:
                break
        return "\n\n".join(result)[:6000]
