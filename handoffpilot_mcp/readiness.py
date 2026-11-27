"""Review caller-supplied handoff evidence, without reading files or taking actions."""
from . import core

REF_TYPES = {"files", "decisions", "tests", "attempts", "blockers"}

def index(state):
    return {cat:{item["id"]:item for item in items}
            for cat,items in state["snapshot"].items() if cat in core.CATEGORIES}

def references(raw, records, label):
    if not isinstance(raw,list) or len(raw)>core.MAX_ITEMS:
        raise ValueError(f"{label} must be a bounded reference list")
    if any(not isinstance(ref,str) or ":" not in ref for ref in raw):
        raise ValueError(f"Invalid {label} reference")
    if len(set(raw))!=len(raw): raise ValueError(f"Duplicate {label} reference")
    for ref in raw:
        cat,ident=ref.split(":",1)
        if cat not in REF_TYPES or ident not in records[cat]:
            raise ValueError(f"Unknown {label} reference: {ref}")
    return sorted(raw)

def review_info(state, review):
    if review is None: return {"file_tests":{},"resolved":{},"steps":{}}
    core.size(review)
    core.keys(review,("head","file_tests","resolved","steps"),"review")
    if review.get("head")!=state["head"]:
        raise ValueError("Review head does not match current handoff")
    records=index(state)
    file_tests=review.get("file_tests",{})
    core.keys(file_tests,records["files"],"file_tests")
    links={}
    for file_id,ids in file_tests.items():
        if not isinstance(ids,list) or any(not isinstance(v,str) for v in ids):
            raise ValueError("File test link must contain test ids")
        links[file_id]=[v.split(":",1)[1] for v in references(["tests:"+i for i in ids],records,"file_tests")]
    raw_resolved=review.get("resolved",{})
    core.keys(raw_resolved,("tests","attempts","blockers"),"resolved")
    resolved={}
    for cat,items in raw_resolved.items():
        core.keys(items,records[cat],f"resolved {cat}")
        resolved[cat]={}
        for ident,refs in items.items():
            parsed=references(refs,records,"resolution")
            if not parsed or f"{cat}:{ident}" in parsed:
                raise ValueError("Resolution requires independent evidence references")
            # Evidence must be an observed passing test or recorded file evidence.
            if not any((ref.startswith("tests:") and records["tests"][ref.split(":",1)[1]]["result"]=="passed") or
                       (ref.startswith("files:") and bool(records["files"][ref.split(":",1)[1]]["evidence"]))
                       for ref in parsed):
                raise ValueError("Resolution requires a passing test or recorded file evidence")
            resolved[cat][ident]=parsed
    steps=review.get("steps",{})
    core.keys(steps,records["next_steps"],"steps")
    normalized={}
    for ident,item in steps.items():
        core.keys(item,("priority","completed","evidence"),"step review")
        priority=item.get("priority",3); complete=item.get("completed",False)
        if type(priority) is not int or not 1<=priority<=5 or type(complete) is not bool:
            raise ValueError("Priority must be 1–5 and completed must be boolean")
        refs=references(item.get("evidence",[]),records,"step evidence")
        if complete and not any((ref.startswith("tests:") and records["tests"][ref.split(":",1)[1]]["result"]=="passed") or
                                (ref.startswith("files:") and bool(records["files"][ref.split(":",1)[1]]["evidence"]))
                                for ref in refs):
            raise ValueError("Completed step requires a passing test or recorded file evidence")
        normalized[ident]={"priority":priority,"completed":complete,"evidence":refs}
    return {"file_tests":links,"resolved":resolved,"steps":normalized}

def assess(state,review=None):
    """Return explicit review findings. This is not an independent truth check."""
    try:
        state=core.validate(state)
    except (ValueError,TypeError,AttributeError,KeyError) as exc:
        findings=[]
        raw=state.get("snapshot",{}) if isinstance(state,dict) else {}
        for field in ("goal","scope"):
            if not isinstance(raw,dict) or not isinstance(raw.get(field),str) or not raw[field].strip():
                findings.append({"severity":"error","code":field+"_missing","reference":field})
        findings.append({"severity":"error","code":"invalid_state","reference":str(exc)})
        return {"status":"invalid","findings":findings,"head":None}
    info=review_info(state,review)
    records=index(state)
    findings=[]
    def add(severity,code,ref): findings.append({"severity":severity,"code":code,"reference":ref})
    status=state["snapshot"]["status"]
    if status=="blocked": add("blocker","blocked_status","status")
    for ident,item in records["files"].items():
        if not item["evidence"]: add("warning","file_evidence_missing","files:"+ident)
        linked=info["file_tests"].get(ident,[])
        if not any(records["tests"][test]["result"]=="passed" for test in linked):
            add("warning","file_passing_test_unlinked","files:"+ident)
    for cat in ("tests","attempts","blockers"):
        for ident,item in records[cat].items():
            if cat=="tests" and item["result"]!="failed": continue
            if ident not in info["resolved"].get(cat,{}):
                add("blocker" if cat=="blockers" else "warning",f"{cat}_unresolved",cat+":"+ident)
    if not records["next_steps"] and status!="complete": add("warning","next_steps_missing","next_steps")
    for ident,item in records["next_steps"].items():
        if not info["steps"].get(ident,{}).get("evidence"):
            add("warning","step_evidence_missing","next_steps:"+ident)
        if status=="complete" and not info["steps"].get(ident,{}).get("completed",False):
            add("warning","complete_status_pending_step","next_steps:"+ident)
    result="blocked" if any(i["severity"]=="blocker" for i in findings) else "needs_review" if findings else "ready_for_review"
    return {"status":result,"head":state["head"],"findings":findings,"note":"Checks only supplied metadata and declared links; no work or claims are independently verified."}

def fingerprints(state,current):
    """Compare caller-provided snapshot and exact-path SHA-256 fingerprints."""
    state=core.validate(state)
    core.size(current)
    core.keys(current,("snapshot_hash","files"),"fingerprints")
    expected=state["history"][-1]["snapshot_hash"]
    observed=current.get("snapshot_hash")
    if observed is not None: core.hex_digest(observed)
    snapshot_status="unknown" if observed is None else "matched" if observed==expected else "changed"
    supplied=current.get("files",[])
    if not isinstance(supplied,list) or len(supplied)>core.MAX_ITEMS: raise ValueError("Invalid fingerprint list")
    actual={}
    for item in supplied:
        core.keys(item,("path","digest"),"fingerprint")
        path=core.record("files",{"id":"fingerprint","path":item.get("path"),"change":"Caller-supplied fingerprint","digest":item.get("digest","")})["path"]
        digest=core.hex_digest(item.get("digest"))
        if path in actual: raise ValueError("Duplicate fingerprint path")
        actual[path]=digest
    expected_files={f["path"]:f["digest"] for f in state["snapshot"]["files"]}
    rows=[]
    for path in sorted(expected_files.keys()|actual.keys()):
        base,now=expected_files.get(path),actual.get(path)
        status="untracked" if path not in expected_files else "unknown" if not base or not now else "matched" if base==now else "changed"
        rows.append({"path":path,"status":status,"expected_digest":base or None,"supplied_digest":now})
    status="stale" if snapshot_status=="changed" or any(row["status"]=="changed" for row in rows) else "unknown" if snapshot_status=="unknown" or any(row["status"]!="matched" for row in rows) else "matched"
    return {"status":status,"snapshot_status":snapshot_status,"head":state["head"],"files":rows,"note":"Only supplied fingerprints were compared; no filesystem access or project-wide guarantee."}

def resume_packet(state, review=None,current=None):
    state=core.validate(state)
    info=review_info(state,review)
    readiness=assess(state,review)
    freshness=fingerprints(state,current) if current is not None else fingerprints(state,{})
    snap=state["snapshot"]
    steps=[]
    for item in snap["next_steps"]:
        meta=info["steps"].get(item["id"],{"priority":3,"completed":False,"evidence":[]})
        if not meta["completed"]:
            steps.append({**item,"priority":meta["priority"],"evidence":meta["evidence"]})
    return {"head":state["head"],"goal":snap["goal"],"boundary":{"scope":snap["scope"],"task_status":snap["status"],"notice":"Review-only candidate actions; no authority to act, no external access or execution."},"readiness":readiness,"freshness":freshness,
            "pending_steps":sorted(steps,key=lambda item:(item["priority"],item["id"])),
            "changed_files":snap["files"],"failed_attempts":snap["attempts"],"decision_records":snap["decisions"],
            "blockers":snap["blockers"],"checks":snap["tests"]}
