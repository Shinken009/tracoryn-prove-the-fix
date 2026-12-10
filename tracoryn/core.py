"""Strict authority over a single fixed local fixture; no network or reference fallback."""
import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from experiments.j0.spike import Relate, verifier

SCOPE = "inventory-demo"
POLICY = "inventory-policy-v1"
SCHEMA = "tracoryn.snapshot.v1"
ASSET = "relate-linux-amd64"
VALUES = {1: 7, 2: {"units": 7}, 3: 9}
REQ = {"A": ("shape",), "B": ("shape", "range"), "C": ("control",)}
EXPECTED = {"A": [["inventory", "A"]], "B": [["inventory", "A", "B"]], "C": [["catalog", "C"]]}
ACTIONS = {"advance-v2": (1, "ingest_check", 2), "advance-v3": (2, "ingest", 3),
           "check-v3": (3, "check", 3), "approve-v3": (4, "approve", 3)}
RUNNER = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
ID = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")

class Denied(ValueError):
    pass

def require(condition, reason):
    if not condition:
        raise Denied(reason)

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()

def read_json(value):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, "Duplicate JSON key")
            result[k] = v
        return result
    return json.loads(value, object_pairs_hook=unique,
                      parse_constant=lambda _: require(False, "Nonfinite JSON"))

class StrictRelate(Relate):
    def query(self, cypher, columns, params=None, write=False):
        args = ["--database", str(self.path), "--mode", "envelope", "--no-agent-mode", "--max-rows", "100", "--timeout", "10s"]
        if not write:
            args.append("--read-only")
        for key, value in (params or {}).items():
            args.extend(("--param", key+"="+canonical(value)))
        doc = read_json(self.run(args+[cypher]))
        require(isinstance(doc, dict) and "error" not in doc and doc.get("truncated") is False
                and "rowCap" not in doc and doc.get("columns") == columns, "Relate envelope rejected")
        rows = doc.get("rows")
        require(isinstance(rows, list) and all(type(r) is dict and set(r) == set(columns) for r in rows),
                "Relate rows rejected")
        return rows

def payload(revision, name):
    return 5 if name == "control" else VALUES[revision]

def evaluate(name, value):
    if name == "shape":
        return "PASS" if type(value) is int else "FAIL"
    if name in ("range", "control"):
        return ("PASS" if 0 <= value <= 100 else "FAIL") if type(value) is int else "UNKNOWN"
    raise Denied("Unregistered check")

def receipt(name, revision, result):
    origin = "catalog:v1" if name == "control" else f"inventory:v{revision}"
    identity = {"check_id": name, "scope": SCOPE, "policy_revision": POLICY, "source_revision_id": origin,
                "input_digest": digest(payload(revision, name)), "runner_revision": RUNNER, "result": result,
                "artifact_digest": digest({"check": name, "result": result, "value": payload(revision, name)})}
    return {**identity, "receipt_id": digest(identity)}

def execute(names, revision):
    return [receipt(name, revision, evaluate(name, payload(revision, name))) for name in names]

def check_plan(paths, complete=True):
    if not complete:
        return sorted({ck for names in REQ.values() for ck in names})
    return sorted({ck for d, routes in paths.items() if any(p[0] == "inventory" for p in routes)
                   for ck in REQ[d]})

def make_event(seq, kind, revision, command, previous, req_hash, evidence=(), approved=()):
    row = {"sequence": seq, "kind": kind, "revision": revision, "command_id": command, "previous": previous,
           "request_digest": req_hash, "scope": SCOPE, "policy_revision": POLICY,
           "source_digest": digest(VALUES[revision]), "evidence": list(evidence), "approved": list(approved),
           "actor": "local-demo-session"}
    return {**row, "event_id": digest(row)}

def replay(events, plan):
    require(1 <= len(events) <= 5, "Missing or incomplete event history")
    evidence, approved, seen, prev = {}, set(), set(), None
    for seq, row in enumerate(events, 1):
        kind, revision = (("baseline", 1), ("ingest_check", 2), ("ingest", 3), ("check", 3), ("approve", 3))[seq-1]
        checks = sorted(set().union(*REQ.values())) if seq == 1 else plan if seq in (2, 4) else []
        require(isinstance(row, dict) and isinstance(row.get("evidence"), list)
                and len(row["evidence"]) == len(checks), "Evidence coverage mismatch")
        req_hash = row.get("request_digest")
        command = row.get("command_id")
        require(isinstance(command, str) and ID.fullmatch(command) and command not in seen and
                isinstance(req_hash, str) and re.fullmatch(r"[a-f0-9]{64}", req_hash), "Invalid command receipt")
        for name, entry in zip(checks, row["evidence"]):
            require(isinstance(entry, dict) and entry.get("result") in {"PASS", "FAIL", "UNKNOWN"}
                    and entry == receipt(name, revision, entry["result"]), "Invalid evidence binding")
            evidence[name] = entry
        votes = []
        if seq == 1 or seq == 5:
            required = checks if seq == 1 else plan
            require(all(n in evidence and evidence[n]["result"] == "PASS" and
                        evidence[n] == receipt(n, revision, "PASS") for n in required), "Approval requires current PASS")
            votes = [evidence[n]["receipt_id"] for n in required]
            approved.update(votes)
        require(row == make_event(seq, kind, revision, command, prev, req_hash, row["evidence"], votes),
                "Event integrity or policy mismatch")
        seen.add(command)
        prev = row["event_id"]
    return revision, evidence, approved

@contextmanager
def exclusive(db):
    require(db.parent.is_dir() and not db.parent.is_symlink() and not db.is_symlink(), "Unconfined local store")
    with db.with_suffix(".writer").open("ab") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield

class Core:
    def __init__(self, engine):
        self.engine = engine

    def paths(self):
        rows = self.engine.query(
            "MATCH p=(s:DemoVertex)-[:DEMO_DEPENDS*1..4]->(d:DemoVertex) "
            "WHERE s.kind='source' AND d.kind='decision' "
            "RETURN d.id AS id, [n IN nodes(p) | n.id] AS path, [n IN nodes(p) | n.scope] AS scopes",
            ["id", "path", "scopes"])
        paths = {d: [] for d in REQ}
        for row in rows:
            p, sc, d = row["path"], row["scopes"], row["id"]
            require(d in paths and isinstance(p, list) and isinstance(sc, list)
                    and all(isinstance(x, str) for x in p) and 2 <= len(p) <= 5
                    and len(p) == len(set(p)) and p[-1] == d and sc == [SCOPE]*len(p), "Invalid path or scope")
            paths[d].append(p)
        require(paths == EXPECTED, "Unknown coverage or scoped graph drift")
        return paths

    def history(self):
        rows = self.engine.query("MATCH (e:DemoEvent {scope:$scope}) "
                                 "RETURN e.sequence AS seq,e.payload AS payload ORDER BY seq",
                                 ["seq","payload"], {"scope": SCOPE})
        result = []
        for i, row in enumerate(rows, 1):
            require(row["seq"] == i and isinstance(row["payload"], str), "Broken event order")
            result.append(read_json(row["payload"]))
        return result

    def init(self):
        require(not self.engine.path.exists(), "Use a new store for init; no reset")
        names = ["control","range","shape"]
        ev = execute(names, 1)
        row = make_event(1,"baseline",1,"baseline",None,digest("baseline"),ev,[x["receipt_id"] for x in ev])
        result = self.engine.query(
            "CREATE (i:DemoVertex {id:'inventory',kind:'source',scope:$scope}),"
            "(o:DemoVertex {id:'catalog',kind:'source',scope:$scope}),"
            "(a:DemoVertex {id:'A',kind:'decision',scope:$scope}),"
            "(b:DemoVertex {id:'B',kind:'decision',scope:$scope}),"
            "(c:DemoVertex {id:'C',kind:'decision',scope:$scope}),"
            "(i)-[:DEMO_DEPENDS]->(a),(a)-[:DEMO_DEPENDS]->(b),(o)-[:DEMO_DEPENDS]->(c),"
            "(e:DemoEvent {scope:$scope, sequence:1,payload:$payload}) RETURN e.sequence AS seq",
            ["seq"], {"scope":SCOPE,"payload":canonical(row)}, write=True)
        require(result == [{"seq": 1}], "Seed commit not confirmed")
        return self.snapshot()

    def snapshot(self):
        paths = self.paths()
        events = self.history()
        revision, evidence, approved = replay(events, check_plan(paths))
        decisions, checks = [], []
        for name in sorted({n for names in REQ.values() for n in names}):
            e = evidence.get(name)
            current = e is not None and e["source_revision_id"] == receipt(name, revision, "PASS")["source_revision_id"]
            checks.append({"check_id":name,"result":e["result"] if current else "UNKNOWN",
                           "freshness":"CURRENT" if current else "STALE" if e else "UNKNOWN",
                           "approval":"APPROVED" if current and e["receipt_id"] in approved else "PENDING",
                           "receipt":e})
        for decision, names in REQ.items():
            rows = [c for c in checks if c["check_id"] in names]
            states = {c["result"] for c in rows}
            verification = "FAIL" if "FAIL" in states else "UNKNOWN" if "UNKNOWN" in states else "PASS"
            freshness = "STALE" if any(c["freshness"] == "STALE" for c in rows) else                         "UNKNOWN" if any(c["freshness"] == "UNKNOWN" for c in rows) else "CURRENT"
            allowed = verification == "PASS" and all(c["approval"] == "APPROVED" for c in rows)
            reason = "Current evidence approved." if allowed else "Required check failed." if verification=="FAIL" else                      "Fresh checks required." if verification=="UNKNOWN" else "Current checks passed; approval required."
            decisions.append({"id":decision,"decision_revision":POLICY,"scope":SCOPE,"verification":verification,
                              "freshness":freshness,"reuse":"ALLOW" if allowed else "DENY","reason":reason,
                              "paths":paths[decision],"evidence_ids":[c["receipt"]["receipt_id"] for c in rows if c["receipt"]]})
        edges = sorted({(a,b) for routes in paths.values() for p in routes for a,b in zip(p,p[1:])})
        return {"schema_version":SCHEMA,"mode":"relate","scope":SCOPE,"engine_status":"READY",
                "snapshot_id":events[-1]["event_id"],"sequence":len(events),
                "source_revision":{"id":f"inventory:v{revision}","revision":revision,
                                   "value":VALUES[revision],"digest":digest(VALUES[revision]),"scope":SCOPE},
                "decisions":decisions,"checks":checks,"history":events,
                "edges":[{"from":a,"to":b,"relation":"IMPACTS","scope":SCOPE} for a,b in edges],
                "allowed_actions":[a for a,(seq,_,_) in ACTIONS.items() if len(events)==seq]}

    def command(self, req):
        require(type(req) is dict and set(req)=={"command_id","expected_snapshot_id","scope","action"}, "Invalid command fields")
        key, action = req["command_id"], req["action"]
        require(req["scope"]==SCOPE and isinstance(key,str) and ID.fullmatch(key) and key!="baseline" and
                isinstance(action,str) and action in ACTIONS, "Command denied: scope or action")
        snap = self.snapshot()
        for event in snap["history"]:
            if event["command_id"] == key:
                require(event["request_digest"] == digest(req), "Conflicting duplicate command")
                return {"status":"duplicate","event_id":event["event_id"],"snapshot":snap}
        require(req["expected_snapshot_id"] == snap["snapshot_id"] and action in snap["allowed_actions"],
                "Stale snapshot or action not available")
        _, kind, revision = ACTIONS[action]
        p = check_plan({d["id"]:d["paths"] for d in snap["decisions"]})
        ev = execute(p,revision) if kind in ("ingest_check","check") else []
        votes = []
        if kind=="approve":
            checks = {c["check_id"]:c for c in snap["checks"]}
            require(all(checks[n]["result"]=="PASS" and checks[n]["freshness"]=="CURRENT" for n in p),
                    "Cannot approve absent, stale or failed evidence")
            votes = [checks[n]["receipt"]["receipt_id"] for n in p]
        row = make_event(snap["sequence"]+1,kind,revision,key,snap["snapshot_id"],digest(req),ev,votes)
        result = self.engine.query("CREATE (e:DemoEvent {scope:$scope, sequence:$seq,payload:$payload}) RETURN e.sequence AS seq",
                                   ["seq"], {"scope":SCOPE,"seq":row["sequence"],"payload":canonical(row)}, write=True)
        require(result==[{"seq":row["sequence"]}], "Write not confirmed")
        updated=self.snapshot()
        require(updated["snapshot_id"]==row["event_id"], "Reopen did not confirm event")
        return {"status":"committed","event_id":row["event_id"],"snapshot":updated}

def dispatch(db, release, action, body=None):
    require(sys.platform=="linux" and os.environ.get("RELATE_TELEMETRY")=="0", "Linux offline fixture runner required")
    # Re-verify every command; the admission receipt alone is never execution authority.
    v = verifier().verify(release, ASSET, release/"release.pub")
    review = read_json((release/"inventory.review.json").read_bytes())
    require(review.get("review_status")=="reviewed" and review.get("asset")==ASSET
            and review.get("sha256")==v["sha256"] and review.get("scope")=="offline-synthetic-j0-only",
            "Reviewed offline fixture inventory required")
    for n in ("notices","inventory"):
        p = review[n+"_file"]
        require(isinstance(p,str) and Path(p).name==p and p not in (".","..") and
                not (release/p).is_symlink() and hashlib.sha256((release/p).read_bytes()).hexdigest()==review[n+"_sha256"],
                "Admission evidence mismatch")
    with exclusive(db), tempfile.TemporaryDirectory(prefix="tracoryn-core-") as directory:
        exe=Path(directory)/ASSET
        shutil.copyfile(release/ASSET,exe)
        exe.chmod(0o500)
        core=Core(StrictRelate(db,exe,v["sha256"]))
        if action=="init": return core.init()
        require(db.is_file(),"No initialized local store")
        if action=="snapshot": return core.snapshot()
        require(action=="command","Unknown operation")
        return core.command(body)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",type=Path,required=True)
    p.add_argument("--release",type=Path,required=True)
    p.add_argument("action",choices=("init","snapshot","command"))
    args=p.parse_args()
    try:
        raw=sys.stdin.buffer.read(4097) if args.action=="command" else None
        require(raw is None or 0<len(raw)<=4096,"Invalid command length")
        result=dispatch(args.db.absolute(),args.release.resolve(),args.action,read_json(raw) if raw else None)
        print(canonical(result))
        return 0
    except Denied as e:
        print(canonical({"engine_status":"DENIED","error":str(e)}))
        return 2
    except Exception as e:
        print(canonical({"engine_status":"UNAVAILABLE","error":type(e).__name__}))
        return 1

if __name__=="__main__":
    raise SystemExit(main())
