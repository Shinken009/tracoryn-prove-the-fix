"""C4: compare three strategies over a frozen small synthetic corpus using actual Relate paths."""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path
import platform
import resource
import shutil
from statistics import median
import tempfile
from time import perf_counter_ns
from tracoryn.core import ASSET, SCOPE, StrictRelate, REQ, evaluate, check_plan, canonical, digest, read_json
from experiments.j0.spike import verifier

NODES={"inventory","catalog","A","B","C","OUT"}
DECISIONS=("A","B","C")

def oracle(edges):
    """Independent BFS with visited from declared corpus edges, filtering scope before traversal."""
    seen={"inventory"}
    work=deque(seen)
    while work:
        source=work.popleft()
        for a,b in edges:
            if a==source and b!="OUT" and b not in seen:
                seen.add(b)
                work.append(b)
    return sorted(seen.intersection(DECISIONS))

def seed(engine, edges):
    ids=sorted({p for edge in edges for p in edge})
    assert set(ids)<=NODES
    mapping={n:"x"+str(i) for i,n in enumerate(ids)}
    clauses=[f"({mapping[n]}:CalNode {{id:{json.dumps(n)},scope:{json.dumps('foreign' if n=='OUT' else SCOPE)}}})"
             for n in ids]
    clauses.extend(f"({mapping[a]})-[:CAL_LINK]->({mapping[b]})" for a,b in edges)
    assert engine.query("CREATE "+",".join(clauses)+" RETURN 1 AS ok",["ok"],write=True)==[{"ok":1}]

def observed(engine):
    rows=engine.query("MATCH p=(:CalNode {id:'inventory',scope:$scope})-[:CAL_LINK*1..4]->(n:CalNode) "
                      "RETURN n.id AS id, [v IN nodes(p) | v.id] AS path, [v IN nodes(p) | v.scope] AS scopes",
                      ["id","path","scopes"],{"scope":SCOPE})
    paths={d:[] for d in DECISIONS}
    for r in rows:
        p=r["path"]
        assert type(p) is list and 2<=len(p)<=5 and len(p)==len(set(p)) and set(p)<=NODES and p[-1]==r["id"]
        if r["scopes"]==[SCOPE]*len(p) and r["id"] in paths:
            paths[r["id"]].append(p)
    return {d:sorted(p) for d,p in paths.items()}

def scenario_check(value, affected, mode, tasks):
    receipts={}
    executions={}
    for n in tasks:
        hit=n in affected
        for name in REQ[n]:
            source_value=value if hit else 5
            key=(hit,name)
            if key not in executions:
                executions[key]=evaluate(name,source_value)
            result=executions[key]
            if hit and mode=="missing":
                continue
            r={"result":result,"revision":1 if not hit or mode=="stale" else 2,
               "scope":"foreign" if hit and mode=="foreign" else SCOPE,"approved":result=="PASS"}
            receipts[n,name]=r
    return receipts,len(executions)

def take_policy(evidence, impacted):
    out=[]
    for d in DECISIONS:
        expected_revision=2 if d in impacted else 1
        def valid(c):
            r=evidence.get((d,c))
            return r is not None and r=={"result":"PASS","revision":expected_revision,"scope":SCOPE,"approved":True}
        out.append("ALLOW" if all(valid(c) for c in REQ[d]) else "DENY")
    return out

def record(engine, seq, receipt):
    if read_events(engine).get(seq) is not None:
        assert read_events(engine)[seq]==receipt
        return "duplicate"
    out=engine.query("CREATE (e:CalEvent {seq:$seq,payload:$payload}) RETURN e.seq AS seq",
                     ["seq"],{"seq":seq,"payload":canonical(receipt)},write=True)
    assert out==[{"seq":seq}]
    return "written"

def read_events(engine):
    rows=engine.query("MATCH (e:CalEvent) RETURN e.seq AS seq, e.payload AS payload ORDER BY seq",["seq","payload"])
    assert [r["seq"] for r in rows]==list(range(1,len(rows)+1))
    return {r["seq"]:read_json(r["payload"]) for r in rows}

def measure(case, edges, store, binary, checksum):
    e=StrictRelate(store,binary,checksum)
    seed(e,edges)
    start=perf_counter_ns(); paths=observed(e); impact_ns=perf_counter_ns()-start
    impacted=sorted(d for d,p in paths.items() if p)
    truth=oracle(edges)
    assert truth==case["impact"], "Frozen impact and BFS disagree"
    selected_tasks=impacted if case["coverage"] else list(DECISIONS)
    # Also verify the J1 registry planner agrees with the decisions selected here.
    assert check_plan(paths,case["coverage"])==sorted({k for d in selected_tasks for k in REQ[d]})
    baseline,_=scenario_check(5,set(),"new",DECISIONS)
    case_mode=case["evidence"]
    start=perf_counter_ns()
    selected_new,chosen_n=scenario_check(case["value"],set(impacted),case_mode,selected_tasks)
    selected={**baseline,**selected_new}
    selected_check_ns=perf_counter_ns()-start
    start=perf_counter_ns()
    full,full_n=scenario_check(case["value"],set(truth),case_mode,DECISIONS)
    full_check_ns=perf_counter_ns()-start
    start=perf_counter_ns()
    reuse=take_policy(selected,set(impacted))
    revalidate_ns=perf_counter_ns()-start
    baseline_no_check=take_policy(baseline,set())
    complete=take_policy(full,set(truth))
    fail={"case":case["id"],"revision":"v2","result":evaluate("shape",{"units":7}),"seq":1}
    fail["id"]=digest(fail)
    fix={"case":case["id"],"revision":"candidate","result":reuse,"seq":2,"previous":fail["id"]}
    fix["id"]=digest(fix)
    retained=None
    if case.get("persistence") in ("duplicate","reopen"):
        assert record(e,1,fail)=="written"
        assert record(e,2,fix)=="written"
        fresh=StrictRelate(store,binary,checksum)
        if case["persistence"]=="duplicate":assert record(fresh,2,fix)=="duplicate"
        retained=read_events(fresh)=={1:fail,2:fix}
    if case.get("persistence")=="scope-and-coverage":
        assert "OUT" not in {n for routes in paths.values() for route in routes for n in route}
        assert not case["coverage"] and set(selected_tasks)==set(DECISIONS)
    expected=case["reuse"]
    counts={"impact_false_negatives":len(set(truth)-set(impacted)),
            "impact_false_positives":len(set(impacted)-set(truth)),
            "selected_unsafe_allow":sum(x=="ALLOW" and y=="DENY" for x,y in zip(reuse,expected)),
            "selected_unnecessary_deny":sum(x=="DENY" and y=="ALLOW" for x,y in zip(reuse,expected)),
            "selected_full_policy_differences":sum(x!=y for x,y in zip(reuse,complete)),
            "full_oracle_differences":sum(x!=y for x,y in zip(complete,expected)),
            "missed_history":int(retained is False),
            "naive_unsafe_allow":sum(x=="ALLOW" and y=="DENY" for x,y in zip(baseline_no_check,expected))}
    semantic={"id":case["id"],"paths":paths,"expected":expected,"reuse_unchecked":baseline_no_check,
              "full":complete,"selected":reuse,"checks_full":full_n,"checks_selected":chosen_n,
              "checks_saved_fraction":1-chosen_n/full_n,"counts":counts,"retained":retained}
    return semantic, {"impact":impact_ns,"checks_selected":selected_check_ns,"checks_full":full_check_ns,
                      "reauthorize":revalidate_ns}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--release",type=Path,required=True);p.add_argument("--corpus",type=Path,required=True)
    p.add_argument("--frozen-sha",required=True);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args(); raw=a.corpus.read_bytes(); sh=hashlib.sha256(raw).hexdigest()
    assert sh==a.frozen_sha,"Frozen corpus mismatch"
    data=read_json(raw); assert data["schema"]=="tracoryn.c4.v1" and len(data["cases"])==12
    signed=verifier().verify(a.release,ASSET,a.release/"release.pub")
    review=read_json((a.release/"inventory.review.json").read_bytes())
    assert review["review_status"]=="reviewed" and review["scope"]=="offline-synthetic-j0-only"
    assert review["sha256"]==signed["sha256"]
    for n in ("inventory","notices"):
        f=review[n+"_file"]; assert Path(f).name==f and f not in (".","..")
        assert hashlib.sha256((a.release/f).read_bytes()).hexdigest()==review[n+"_sha256"]
    results=[]; total={"semantic_mismatch":0}
    with tempfile.TemporaryDirectory(prefix="c4-") as tmp:
        d=Path(tmp); binary=d/ASSET; shutil.copyfile(a.release/ASSET,binary);binary.chmod(0o500)
        for case in data["cases"]:
            series=[]
            for i in range(data["repetitions"]):
                s,t=measure(case,data["graphs"][case["graph"]],d/f'{case["id"]}-{i}.rl',binary,signed["sha256"])
                series.append((s,t))
                for k,v in s["counts"].items():total[k]=total.get(k,0)+v
            total["semantic_mismatch"]+=sum(s!=series[0][0] for s,_ in series)
            results.append({"semantic":series[0][0],"timings_ns":[t for _,t in series],
                            "semantic_hashes":[digest(s) for s,_ in series]})
    pass_=all(total[k]<=max_ for k,max_ in data["assertions"].items()) and total["full_oracle_differences"]==0
    all_times=[t for r in results for t in r["timings_ns"]]
    report={"status":"PASS" if pass_ else "FAIL","corpus_sha256":sh,"artifact_sha256":signed["sha256"],
            "runner_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "cases":len(results),"runs":len(all_times),"totals":total,"results":results,
            "impact_recall":1-total["impact_false_negatives"]/sum(len(c["impact"])*data["repetitions"] for c in data["cases"]),
            "median_ms":{k:median(z[k] for z in all_times)/1_000_000 for k in all_times[0]},
            "max_child_rss_kib":resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
            "environment":{"os":platform.system(),"machine":platform.machine(),"python":platform.python_version()},
            "limits":["Fixed small fixture benchmark; not a generalized graph planner or performance claim.",
                      "C4 reuses the registry and Relate query adapter; alternate graph fixtures run in this harness, not through J1 fixed workbench.",
                      "Independent baseline policy and expected oracle labels were frozen before execution; timings include the real CLI for impact only."]}
    with a.output.open("x",encoding="utf-8") as f:json.dump(report,f,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
    return int(not pass_)

if __name__=="__main__":
    raise SystemExit(main())
