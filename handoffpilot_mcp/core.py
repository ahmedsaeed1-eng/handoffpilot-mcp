"""Pure, deterministic handoff snapshots. All inputs are caller-supplied data."""
from copy import deepcopy
import hashlib
import json
import re

MAX_JSON = 256 * 1024
MAX_ITEMS = 80
MAX_HISTORY = 100
MAX_TEXT = 1600
SCALARS = {"goal", "scope", "status"}
CATEGORIES = {
    "files": ("path", "change", "digest", "evidence"),
    "decisions": ("decision", "reason"),
    "tests": ("check", "result", "evidence"),
    "attempts": ("attempt", "symptom", "avoid"),
    "blockers": ("blocker", "resolution"),
    "next_steps": ("step", "acceptance"),
}
STATUSES = {"planned","in_progress","blocked","complete"}
RESULTS = {"passed","failed","not_run"}
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")
HEX = re.compile(r"[a-f0-9]{64}")

def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)

def size(value):
    try:
        n=len(canonical(value).encode("utf-8"))
    except (TypeError,ValueError,UnicodeError):
        raise ValueError("Invalid JSON-compatible input") from None
    if n>MAX_JSON: raise ValueError("Input exceeds 256 KiB")
    return n

def string(value,label,limit=MAX_TEXT,empty=False):
    if not isinstance(value,str) or len(value)>limit or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError(f"{label} must be bounded text without control characters")
    value=value.strip()
    if not value and not empty: raise ValueError(f"{label} required")
    return value

def keys(value,allowed,label):
    if not isinstance(value,dict) or set(value)-set(allowed):
        raise ValueError(f"Invalid fields in {label}")

def hex_digest(value):
    if not isinstance(value,str) or not HEX.fullmatch(value):
        raise ValueError("Digest must be lowercase SHA-256 hex")
    return value

def record(category,value):
    names=CATEGORIES[category]
    keys(value,("id",*names),category)
    ident=string(value.get("id"),"id",64)
    if not ID.fullmatch(ident): raise ValueError("Invalid record id")
    optional={"digest","evidence","resolution"} 
    out={"id":ident}
    for name in names:
        out[name]=string(value.get(name,""),name,empty=name in optional)
    if category=="files":
        path=out["path"]
        if "\\" in path or path.startswith("/") or re.match(r"^[a-zA-Z]:",path) or any(p in ("",".","..") for p in path.split("/")):
            raise ValueError("File path must be a portable relative path, with no traversal")
        if out["digest"]: hex_digest(out["digest"])
    if category=="tests" and out["result"] not in RESULTS: raise ValueError("Test result must be passed, failed, or not_run")
    if category=="tests" and out["result"]!="not_run" and not out["evidence"]: raise ValueError("Observed test result requires evidence")
    return out

def snapshot(value):
    size(value)
    keys(value,SCALARS|set(CATEGORIES),"snapshot")
    out={name:string(value.get(name),name) for name in sorted(SCALARS)}
    if out["status"] not in STATUSES: raise ValueError("Unknown status")
    for category in CATEGORIES:
        items=value.get(category,[])
        if not isinstance(items,list) or len(items)>MAX_ITEMS: raise ValueError(f"{category} accepts at most {MAX_ITEMS} records")
        parsed=[record(category,i) for i in items]
        if len({i["id"] for i in parsed}) != len(parsed): raise ValueError(f"Duplicate {category} record ids")
        if category=="files" and len({i["path"] for i in parsed})!=len(parsed): raise ValueError("Duplicate file paths")
        out[category]=sorted(parsed,key=lambda i:i["id"])
    return out

def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()

def revision_hash(index,parent,snapshot_hash,note):
    return digest({"index":index,"parent":parent,"snapshot_hash":snapshot_hash,"note":note})

def make_revision(index,parent,snapshot_hash,note):
    return {"index":index,"parent":parent,"snapshot_hash":snapshot_hash,"note":note,"revision":revision_hash(index,parent,snapshot_hash,note)}

def create(value,note="Initial handoff"):
    snap=snapshot(value)
    note=string(note,"revision note",300)
    rev=make_revision(0,"",digest(snap),note)
    result={"schema":1,"snapshot":snap,"history":[rev],"head":rev["revision"]}
    size(result)
    return result

def validate(state):
    size(state)
    keys(state,("schema","snapshot","history","head"),"state")
    if type(state.get("schema")) is not int or state["schema"]!=1: raise ValueError("Unsupported schema")
    snap=snapshot(state.get("snapshot"))
    history=state.get("history")
    if not isinstance(history,list) or not 1<=len(history)<=MAX_HISTORY: raise ValueError("Invalid history length")
    previous=""
    verified=[]
    for index,r in enumerate(history):
        keys(r,("index","parent","snapshot_hash","note","revision"),"revision")
        if type(r.get("index")) is not int or r["index"]!=index or r.get("parent")!=previous: raise ValueError("Broken history chain")
        n=string(r.get("note"),"revision note",300)
        h=hex_digest(r.get("snapshot_hash"))
        expected=make_revision(index,previous,h,n)
        if r.get("revision")!=expected["revision"]: raise ValueError("Revision digest mismatch")
        previous=expected["revision"]
        verified.append(expected)
    if history[-1]["snapshot_hash"]!=digest(snap) or state.get("head")!=previous: raise ValueError("Snapshot/head digest mismatch")
    return {"schema":1,"snapshot":snap,"history":verified,"head":previous}

def update(state,expected_head,patch,note):
    base=validate(state)
    if expected_head!=base["head"]: raise ValueError("Head changed; review caller-supplied revisions")
    size(patch)
    keys(patch,SCALARS|set(CATEGORIES),"patch")
    note=string(note,"revision note",300)
    proposed=deepcopy(base["snapshot"])
    for name in SCALARS:
        if name in patch: proposed[name]=patch[name]
    for category in CATEGORIES:
        if category not in patch: continue
        items=patch[category]
        if not isinstance(items,list) or len(items)>MAX_ITEMS: raise ValueError("Invalid patch records")
        parsed=[record(category,i) for i in items]
        if len({r["id"] for r in parsed})!=len(parsed): raise ValueError("Duplicate patch ids")
        # Explicit upserts only; previously supplied records do not disappear silently.
        old={r["id"]:r for r in proposed[category]}
        old.update({r["id"]:r for r in parsed})
        proposed[category]=list(old.values())
    proposed=snapshot(proposed)
    if proposed==base["snapshot"]: return base
    if len(base["history"])>=MAX_HISTORY: raise ValueError("History limit reached; start an explicitly reviewed new handoff")
    rev=make_revision(len(base["history"]),base["head"],digest(proposed),note)
    result={"schema":1,"snapshot":proposed,"history":base["history"]+[rev],"head":rev["revision"]}
    size(result)
    return result

def diff(before,after):
    a,b=validate(before),validate(after)
    left,right=a["snapshot"],b["snapshot"]
    fields={k:{"before":left[k],"after":right[k]} for k in sorted(SCALARS) if left[k]!=right[k]}
    records={}
    for cat in CATEGORIES:
        x={r["id"]:r for r in left[cat]}; y={r["id"]:r for r in right[cat]}
        records[cat]={"added":[y[k] for k in sorted(y.keys()-x.keys())],"removed":[x[k] for k in sorted(x.keys()-y.keys())],"changed":[{"before":x[k],"after":y[k]} for k in sorted(x.keys()&y.keys()) if x[k]!=y[k]]}
    return {"before":a["head"],"after":b["head"],"fields":fields,"records":records}

def merge(left,right):
    """Fast-forward only; reject divergent states rather than silently merging claims."""
    a,b=validate(left),validate(right)
    if a["history"]==b["history"][:len(a["history"])]: return b
    if b["history"]==a["history"][:len(b["history"])]: return a
    raise ValueError("Divergent histories; compare with diff and explicitly update the selected state")

def md(text):
    return "".join(f"&#{ord(c)};" if c in "&<>|[]()*_!`#\\~" else c for c in text)

def render(state,mode="full",max_chars=50000):
    s=validate(state)
    if mode not in ("compact","full"): raise ValueError("mode must be compact or full")
    if type(max_chars) is not int or not 1000<=max_chars<=100000: raise ValueError("max_chars must be 1000–100000")
    snap=s["snapshot"]
    lines=["# HANDOFF","","Caller-provided observations only. No files inspected or commands executed.","",f"Revision: `{s['head']}`","",f"**Goal:** {md(snap['goal'])}",f"**Scope:** {md(snap['scope'])}",f"**Status:** {md(snap['status'])}"]
    order=("blockers","next_steps","attempts","tests","files","decisions")
    for cat in order:
        lines.extend(["", "## "+cat.replace("_"," ").title()])
        if not snap[cat]: lines.append("Not supplied.")
        for r in snap[cat]:
            fields=[f"{name.replace('_',' ')}: {md(r[name])}" for name in CATEGORIES[cat] if r[name]]
            # Compact still includes all records and substantive facts; omit only digests.
            if mode=="compact" and cat=="files": fields=[f for f in fields if not f.startswith("digest:")]
            lines.append(f"- **{md(r['id'])}** — "+"; ".join(fields))
    if mode=="full":
        lines.extend(["","## Revision history"])
        for r in s["history"]: lines.append(f"- {r['index']}: {md(r['note'])} (`{r['revision'][:12]}`)")
    out="\n".join(lines)+"\n"
    if len(out)>max_chars: raise ValueError(f"Rendered handoff requires {len(out)} characters; use compact mode, raise explicit budget, or reduce input. Nothing silently omitted.")
    return out
