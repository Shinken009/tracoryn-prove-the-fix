"""J0: synthetic contract revalidation. Reference is not Relate. No network calls.
Run in a disposable, single-user offline sandbox; subprocess env alone is NOT a sandbox.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EDGES = [('inventory', 'A'), ('A', 'B'), ('other', 'C')]
NODES = ['inventory', 'other', 'A', 'B', 'C']
DECISIONS = {'A': ('shape',), 'B': ('shape', 'range'), 'C': ('control',)}
VALUES = {1: 7, 2: {'units': 7}, 3: 9}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def filehash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def oracle(source):
    # independent BFS over declared fixture, not backend results
    seen, queue = {source}, [source]
    for node in queue:
        for a, b in EDGES:
            if a == node and b not in seen:
                seen.add(b)
                queue.append(b)
    return sorted(seen.intersection(DECISIONS))


def plan(affected):
    return sorted({check for decision in affected for check in DECISIONS[decision]})


def check(name, value):
    # closed registry, no generated code, no external commands
    if name == 'shape':
        return 'PASS' if type(value) is int else 'FAIL'
    if name == 'range':
        return ('PASS' if 0 <= value <= 100 else 'FAIL') if type(value) is int else 'UNKNOWN'
    if name == 'control':
        return 'PASS' if type(5) is int and 0 <= 5 <= 100 else 'FAIL'
    raise ValueError('Unknown check')


def receipt_identity(name, revision):
    return {'check': name, 'revision': 1 if name == 'control' else revision,
            'input_sha256': digest(5 if name == 'control' else VALUES[revision]),
            'runner_sha256': filehash(Path(__file__))}


def receipts(names, revision):
    return {name: {**receipt_identity(name, revision), 'result': check(name, VALUES[revision])} for name in names}


def assess(decision, evidence, revision):
    missing=[]
    for name in DECISIONS[decision]:
        row = evidence.get(name)
        expected_revision = 1 if name == 'control' else revision
        expected_input = 5 if name == 'control' else VALUES[revision]
        if not row or row != {'check': name, 'revision': expected_revision,
                              'input_sha256': digest(expected_input),
                              'runner_sha256': filehash(Path(__file__)), 'result': 'PASS'}:
            missing.append(name)
    return {'status':'DENY' if missing else 'ALLOW','checks_required':missing}


def policy(decision, evidence, revision):
    return assess(decision,evidence,revision)['status']


class Reference:
    """SQLite only for independent offline reference. No automatic use from Relate."""
    label = 'sqlite-reference-not-relate'
    def __init__(self, path): self.path = path
    def query(self, sql, params=()):
        from contextlib import closing
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute(sql, params).fetchall()
    def seed(self):
        self.query('CREATE TABLE edges(a TEXT, b TEXT, PRIMARY KEY(a,b))')
        self.query('CREATE TABLE events(seq INTEGER PRIMARY KEY, payload TEXT NOT NULL)')
        for a,b in EDGES: self.query('INSERT INTO edges VALUES (?,?)', (a,b))
    def affected(self, source):
        return sorted(row[0] for row in self.query('WITH RECURSIVE reach(n) AS (SELECT b FROM edges WHERE a=? UNION SELECT b FROM edges JOIN reach ON a=n) SELECT n FROM reach', (source,)) if row[0] in DECISIONS)
    def paths(self, source):
        rows=self.query("WITH RECURSIVE reach(n,path,depth) AS (SELECT b,a||'>'||b,1 FROM edges WHERE a=? UNION ALL SELECT b,path||'>'||b,depth+1 FROM edges JOIN reach ON a=n WHERE depth<4) SELECT path FROM reach ORDER BY path",(source,))
        return [r[0].split('>') for r in rows]
    def history(self): return [json.loads(row[0]) for row in self.query('SELECT payload FROM events ORDER BY seq')]
    def append(self, event): self.query('INSERT INTO events VALUES (?,?)', (event['seq'], canonical(event)))


def parse_envelope(raw, columns):
    result = json.loads(raw)
    require(isinstance(result, dict) and 'error' not in result, 'CLI error object')
    require(result.get('truncated') is False and 'rowCap' not in result, 'Incomplete result')
    require(result.get('columns') == columns, 'Unexpected columns')
    rows = result.get('rows')
    require(isinstance(rows, list) and all(isinstance(row, dict) and set(row) == set(columns) for row in rows), 'Invalid row shape')
    return rows


class Relate:
    """Candidate CLI adapter, untested against the actual binary in this environment."""
    label = 'relate-cli-v1.5.0'
    def __init__(self, path, binary, verified_sha):
        self.path, self.binary, self.sha = path, binary, verified_sha
    def run(self, args):
        require(filehash(self.binary) == self.sha, 'Artifact changed')
        home = self.path.parent / 'home'; home.mkdir(exist_ok=True)
        env = {k:v for k,v in os.environ.items() if k.upper() in {'SYSTEMROOT','WINDIR','SYSTEMDRIVE'}}
        env.update(HOME=str(home), USERPROFILE=str(home), APPDATA=str(home), LOCALAPPDATA=str(home), XDG_CONFIG_HOME=str(home), XDG_CACHE_HOME=str(home), TMP=str(home), TEMP=str(home), TMPDIR=str(home), DO_NOT_TRACK='1', RELATE_TELEMETRY='0')
        out = subprocess.run([str(self.binary), *args], cwd=self.path.parent, env=env, capture_output=True, text=True, encoding='utf-8', timeout=30, shell=False)
        require(out.returncode == 0, f'CLI exit {out.returncode}: {out.stderr[:300]}')
        require(len(out.stdout) < 1_000_000, 'Oversize result')
        return out.stdout
    def query(self, cypher, columns, params=None, write=False):
        args = ['--database', str(self.path), '--mode', 'envelope', '--no-agent-mode', '--max-rows', '100', '--timeout', '10s']
        if not write: args += ['--read-only']
        for name, value in (params or {}).items(): args += ['--param', name+'='+canonical(value)]
        return parse_envelope(self.run(args+[cypher]), columns)
    def seed(self):
        require(re.search(r'\bRelate v1\.5\.0\b', self.run(['--version'])), 'Wrong CLI version')
        # Fixed own fixture; no user-derived query or arbitrary script.
        cypher = "CREATE (s:Source {id:'inventory'}), (o:Source {id:'other'}), (a:Decision {id:'A'}), (b:Decision {id:'B'}), (c:Decision {id:'C'}), (s)-[:IMPACTS]->(a), (a)-[:IMPACTS]->(b), (o)-[:IMPACTS]->(c) RETURN 1 AS ok"
        require(self.query(cypher, ['ok'], write=True) == [{'ok':1}], 'Seed failed')
        require(self.path.is_file(), 'Persistent store missing')
    def affected(self, source):
        require(source in ('inventory','other'), 'Invalid fixture source')
        # Four hops exhaust this fixed graph, no production generalization.
        rows = self.query('MATCH (:Source {id:$source})-[:IMPACTS*1..4]->(d:Decision) RETURN DISTINCT d.id AS id ORDER BY id', ['id'], {'source':source})
        ids = [row['id'] for row in rows]
        require(all(i in DECISIONS for i in ids) and len(ids)==len(set(ids)), 'Invalid impact result')
        return sorted(ids)
    def paths(self, source):
        require(source in ('inventory','other'), 'Invalid fixture source')
        rows=self.query('MATCH p=(:Source {id:$source})-[:IMPACTS*1..4]->(d:Decision) RETURN [n IN nodes(p) | n.id] AS path', ['path'], {'source':source})
        return sorted(row['path'] for row in rows)
    def history(self):
        return [json.loads(row['payload']) for row in self.query('MATCH (e:Event) RETURN e.payload AS payload ORDER BY e.seq', ['payload'])]
    def append(self, event):
        require(self.query('CREATE (e:Event {seq:$seq, payload:$payload}) RETURN e.seq AS seq', ['seq'], {'seq':event['seq'], 'payload':canonical(event)}, True)==[{'seq':event['seq']}], 'Event write failed')


def state(store):
    history = store.history(); evidence = {}
    for pos,event in enumerate(history,1):
        require(event['seq'] == pos and pos in VALUES, 'Broken event sequence')
        require(event['previous'] == (digest(history[pos-2]) if pos>1 else None), 'Broken event chain')
        require(event['source_sha256'] == digest(VALUES[pos]), 'Wrong source digest')
        names = sorted(set().union(*DECISIONS.values())) if pos==1 else plan(oracle('inventory'))
        require(set(event['receipts']) == set(names), 'Incomplete receipt coverage')
        for name, row in event['receipts'].items():
            require(row.get('result') in ('PASS','FAIL','UNKNOWN') and row == {**receipt_identity(name,pos), 'result':row['result']}, 'Invalid receipt identity')
        evidence.update(event['receipts'])
    return history,evidence


def apply(store, revision, selected):
    require(revision in VALUES, 'Unknown revision')
    expected_names = sorted(set().union(*DECISIONS.values())) if revision==1 else plan(store.affected('inventory'))
    require(sorted(selected)==expected_names, 'Incomplete or unexpected plan')
    history,_ = state(store)
    if len(history)>=revision:
        require(set(history[revision-1]['receipts']) == set(selected), 'Conflicting duplicate')
        return 'duplicate'
    require(revision == len(history)+1 and revision in VALUES, 'Revision gap')
    event={'seq':revision, 'previous':digest(history[-1]) if history else None, 'source_sha256':digest(VALUES[revision]), 'receipts':receipts(selected,revision)}
    store.append(event)
    require(store.history() == history+[event], 'Write not durable or unexpected history')
    return 'written'


def exercise(factory):
    store=factory(); store.seed()
    result={}; stages=[]
    impact=store.affected('inventory'); control=store.affected('other')
    require(impact == oracle('inventory') == ['A','B'] and control == oracle('other') == ['C'], 'Impact mismatch')
    paths=store.paths('inventory')
    require(paths==[['inventory','A'],['inventory','A','B']], 'Fixture path mismatch')
    result['A2']=result['A6']='PASS'
    full=sorted(set().union(*DECISIONS.values())); selected=plan(impact)
    for rev in (1,2,3):
        names=full if rev==1 else selected
        before=None
        if rev>1:
            _,old=state(store)
            before={d:assess(d,old,rev) for d in DECISIONS}
            require(before['A']['status']==before['B']['status']=='DENY' and before['C']['status']=='ALLOW', 'Stale evidence reused before recheck')
        apply(store,rev,names)
        store=factory() # close/reopen per operation; no in-memory authorization state retained
        history,evidence=state(store)
        actual={d:policy(d,evidence,rev) for d in DECISIONS}
        expected={'A':'DENY' if rev==2 else 'ALLOW','B':'DENY' if rev==2 else 'ALLOW','C':'ALLOW'}
        require(actual==expected, 'Wrong authorization')
        baseline=receipts(full,rev)
        require(actual=={d:policy(d,baseline,rev) for d in DECISIONS}, 'Selected/full policy mismatch')
        require(all(evidence[n]==baseline[n] for n in full), 'Selected/full evidence mismatch')
        stages.append({'revision':rev,'checks_selected':names,'checks_baseline':full,'decisions':actual,'history_count':len(history),'receipts':history[-1]['receipts'],'before_recheck':before,'authorization':{d:assess(d,evidence,rev) for d in DECISIONS}})
        if rev==1: result['A1']='PASS'
        if rev==2:
            require(evidence['shape']['result']=='FAIL' and evidence['range']['result']=='UNKNOWN', 'Missing real negative evidence')
            require(policy('A',{},rev)=='DENY' and policy('A',stages[0]['receipts'],rev)=='DENY','Missing/stale evidence allowed')
            result['A3']=result['A7']='PASS'
            require(apply(store,rev,names)=='duplicate' and len(factory().history())==2,'Duplicate event')
            result['A4']='PASS'
        if rev==3:
            require(history[1]['receipts']['shape']['result']=='FAIL' and len(history)==3,'Lost negative evidence')
            result['A5']=result['A8']='PASS'
    result['A9']='PASS'
    return {'checks':dict(sorted(result.items())), 'affected':impact, 'paths':paths, 'unaffected':control, 'stages':stages, 'event_history':history,
            'selection_counts':{'selected_per_changed_revision':len(selected),'full_per_revision':len(full)}, 'coverage':'fixed synthetic graph; no performance, industrial or production claim'}


def verifier():
    spec=importlib.util.spec_from_file_location('release_verifier',ROOT/'scripts/verify-relate-release.py')
    mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--backend',required=True,choices=['reference','relate'])
    p.add_argument('--release-dir',type=Path); p.add_argument('--key',type=Path); p.add_argument('--inventory',type=Path)
    p.add_argument('--offline-sandbox',action='store_true',help='Operator attests external sandbox/no network; not enforced by Python')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); report={'backend':a.backend,'python':platform.python_version(),'platform':platform.system(),'machine':platform.machine(),'runner_sha256':filehash(Path(__file__)),'relate_executed':False,'j0_approved':False}
    require(not a.output.exists(), 'Refusing to overwrite report')
    try:
        with tempfile.TemporaryDirectory(prefix='tracoryn-j0-') as td:
            directory=Path(td)
            if a.backend=='reference':
                report.update(exercise(lambda:Reference(directory/'reference.sqlite'))); report['status']='reference_pass_only'
            else:
                require(a.offline_sandbox and a.release_dir and a.key and a.inventory, 'Missing artifact/key/inventory/offline sandbox prerequisite')
                asset={'Linux':'relate-linux-amd64','Windows':'relate-windows-amd64.exe'}.get(platform.system())
                require(asset and platform.machine().lower() in ('amd64','x86_64'),'Unsupported platform')
                inventory=json.loads(a.inventory.read_text(encoding='utf-8'))
                v=verifier(); receipt=v.verify(a.release_dir.resolve(),asset,a.key.resolve()); report['artifact']=receipt
                require(inventory.get('sha256')==receipt['sha256'] and inventory.get('asset')==asset and inventory.get('review_status')=='reviewed' and all(inventory.get(k) for k in ('reviewer','source','licenses','notices_sha256','key_source','inventory_sha256')), 'Artifact inventory review missing or mismatched')
                require(isinstance(inventory['licenses'], list) and all(isinstance(x,str) and x.strip() for x in inventory['licenses']), 'Expected reviewed license list')
                for filename_field, hash_field in [('inventory_file','inventory_sha256'),('notices_file','notices_sha256')]:
                    name=inventory[filename_field]
                    require(isinstance(name,str) and Path(name).name==name and name not in ('.','..') and re.fullmatch(r'[a-f0-9]{64}',inventory[hash_field]), 'Invalid inventory evidence locator')
                    require(filehash(a.release_dir/name)==inventory[hash_field], 'Inventory evidence hash mismatch')
                # Human review attestation, not an automated SBOM/rights verification.
                report['inventory_attestation_sha256']=filehash(a.inventory)
                binary=directory/asset; shutil.copyfile(a.release_dir/asset,binary); binary.chmod(0o500)
                require(filehash(binary)==receipt['sha256'],'Staged artifact mismatch')
                report['relate_execution_attempted']=True
                report.update(exercise(lambda:Relate(directory/'fixture.rl',binary,receipt['sha256'])))
                report['relate_executed']=True; report['status']='relate_fixture_pass_pending_review'
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError, sqlite3.Error) as e:
        report['status']='blocked_or_failed'; report['reason']=str(e)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2,sort_keys=True); f.write('\n')
    print(report['status']); return 0 if report['status'] in ('reference_pass_only','relate_fixture_pass_pending_review') else 1

if __name__=='__main__': raise SystemExit(main())
