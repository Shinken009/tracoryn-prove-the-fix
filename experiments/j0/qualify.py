"""J0 qualification: synthetic fixed graph, real CLI, no service or arbitrary inputs."""
import fcntl, json, os, pathlib, shutil, subprocess, sys, tempfile
from contextlib import contextmanager
from unittest.mock import patch
import spike as s

RELEASE = pathlib.Path('/release')
ASSET = 'relate-linux-amd64'
SCOPE = 'demo'
POLICY = 'fixture-policy-v1'

@contextmanager
def writer(path):
    with path.open('ab') as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield

def rejected(fn, err):
    try:
        fn()
    except err:
        return
    raise AssertionError('Expected rejection: '+repr(err))

def fixture_paths(engine):
    # All paths are computed by Relate. Scope fence includes intermediate vertices.
    paths=engine.query(
        "MATCH p=(:QNode {id:'inventory',scope:$scope})-[:Q_EDGE*1..4]->(:QNode) "
        "RETURN [n IN nodes(p) | n.id] AS ids, [n IN nodes(p) | n.scope] AS scopes",
        ['ids','scopes'], {'scope':SCOPE})
    valid=[row['ids'] for row in paths if all(x==SCOPE for x in row['scopes'])]
    if any(len(path)!=len(set(path)) for path in valid):
        raise ValueError('Unresolved cycle')
    return sorted(valid), len(paths)-len(valid)

def choose(paths, coverage):
    if not coverage:
        return ['control','range','shape']
    return s.plan([path[-1] for path in paths])

def reuse(ev, approval, revision):
    if s.policy('A', {'shape':ev['receipt']}, revision)!='ALLOW':
        return 'DENY'
    return 'ALLOW' if (ev['scope']==SCOPE and ev['policy']==POLICY and approval==
                       {'scope':SCOPE,'policy':POLICY,'receipt_sha256':s.digest(ev)}) else 'DENY'

def check(store, lock, binary, sha):
    e=s.Relate(store, binary, sha)
    checks={}
    e.seed()
    s.apply(e,1,['control','range','shape'])
    with writer(lock):
        child=subprocess.run([sys.executable,'-c',
            'import fcntl, pathlib, sys; f=pathlib.Path(sys.argv[1]).open("ab"); '
            'fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)',str(lock)],
            capture_output=True,text=True,timeout=10,check=False)
        assert child.returncode!=0 and 'BlockingIOError' in child.stderr
        with patch.object(s,'receipts',wraps=s.receipts) as receipts:
            assert s.apply(e,2,['range','shape'])=='written'
            assert s.apply(e,2,['range','shape'])=='duplicate'
            assert receipts.call_count==1
    with writer(lock):
        assert len(s.state(s.Relate(store,binary,sha))[0])==2
    checks['writer_exclusion_and_repeat']='PASS'
    child_script=(
        'import pathlib,sys,time; import spike as s; from qualify import writer; '
        'p,b,sha,lock=map(str,sys.argv[1:]); '
        'scope=writer(pathlib.Path(lock)); scope.__enter__(); '
        'e=s.Relate(pathlib.Path(p),pathlib.Path(b),sha); '
        's.apply(e,3,["range","shape"]); print("durable-v3-unapproved",flush=True); time.sleep(60)'
    )
    # Child commits a real engine event, then self-terminates on a deterministic
    # boundary before approval; no asynchronous kill of a vendor kernel process.
    child_script=child_script.replace('time.sleep(60)', '__import__("os")._exit(42)')
    result=subprocess.run([sys.executable,'-c',child_script,str(store),str(binary),sha,str(lock)],
        cwd=pathlib.Path(__file__).parent,capture_output=True,text=True,timeout=45,check=False)
    assert (result.returncode,result.stdout.strip())==(42,'durable-v3-unapproved'),result.stderr[:400]
    with writer(lock):
        history,ev=s.state(s.Relate(store,binary,sha))
        assert history[1]['receipts']['shape']['result']=='FAIL'
        v3={'receipt':ev['shape'],'scope':SCOPE,'policy':POLICY}
        approval={'scope':SCOPE,'policy':POLICY,'receipt_sha256':s.digest(v3)}
        assert reuse(v3,None,3)=='DENY'
        assert reuse(v3,{**approval,'policy':'old'},3)=='DENY'
        assert reuse({**v3,'scope':'other'},approval,3)=='DENY'
        assert reuse(v3,{**approval,'receipt_sha256':s.digest(history[0])},3)=='DENY'
        assert s.policy('C',ev,3)=='ALLOW'
        # Persist the explicit approval separately from PASS; read in a fresh CLI.
        assert e.query("CREATE (a:QApproval {payload:$payload}) RETURN a.payload AS payload",
            ['payload'],{'payload':s.canonical(approval)},write=True)==[{'payload':s.canonical(approval)}]
        rows=s.Relate(store,binary,sha).query("MATCH (a:QApproval) RETURN a.payload AS payload",['payload'])
        assert len(rows)==1 and reuse(v3,json.loads(rows[0]['payload']),3)=='ALLOW'
    checks['interruption_reopen_scope_policy_approval_and_v2_history']='PASS'
    e.query("CREATE (i:QNode {id:'inventory',scope:'demo'}),(a:QNode {id:'A',scope:'demo'}),"
        "(b:QNode {id:'B',scope:'demo'}),(o:QNode {id:'outside',scope:'other'}),"
        "(i)-[:Q_EDGE]->(a),(a)-[:Q_EDGE]->(b),(a)-[:Q_EDGE]->(o) RETURN 1 AS ok",['ok'],write=True)
    paths,filtered=fixture_paths(e)
    assert paths==[['inventory','A'],['inventory','A','B']] and filtered==1
    assert choose(paths,True)==['range','shape'] and choose(paths,False)==['control','range','shape']
    e.query("MATCH (a:QNode {id:'A',scope:'demo'}),(b:QNode {id:'B',scope:'demo'}) "
            "CREATE (b)-[:Q_EDGE]->(a) RETURN 1 AS ok",['ok'],write=True)
    rejected(lambda:fixture_paths(e),ValueError)
    checks['scope_fence_cycle_rejection_unknown_coverage_full_suite']='PASS'
    rejected(lambda:e.query("RETURN",['x']),ValueError)
    for payload in ['{','{"columns":["id"],"rows":[],"truncated":true}',
        '{"error":{"code":"probe"},"columns":["id"],"rows":[],"truncated":false}']:
        with patch.object(e,'run',return_value=payload):
            rejected(lambda:e.affected('inventory'),ValueError)
    with patch.object(s.subprocess,'run',side_effect=subprocess.TimeoutExpired('fixed synthetic probe',30)) as run:
        rejected(lambda:e.affected('inventory'),subprocess.TimeoutExpired)
        assert run.call_count==1
    checks['engine_nonzero_and_injected_timeout_malformed_truncated_reject']='PASS'
    return checks

def main():
    output=pathlib.Path(sys.argv[1]); original=json.loads(pathlib.Path(sys.argv[2]).read_bytes())
    assert original['status']=='relate_fixture_pass_pending_review' and original['relate_executed'] is True
    assert original['checks']=={f'A{i}':'PASS' for i in range(1,10)}
    adm=s.verifier().verify(RELEASE,ASSET,RELEASE/'release.pub')
    inventory=json.loads((RELEASE/'inventory.review.json').read_bytes())
    assert inventory['scope']=='offline-synthetic-j0-only' and inventory['sha256']==adm['sha256']
    for name in ('inventory','notices'):
        basename=inventory[name+'_file']
        assert pathlib.Path(basename).name==basename and s.filehash(RELEASE/basename)==inventory[name+'_sha256']
    report={'engine':'relate-cli-v1.5.0','artifact_sha256':adm['sha256'],'runner_sha256':s.filehash(pathlib.Path(__file__)),'reference_fallback':False}
    try:
        with tempfile.TemporaryDirectory(prefix='qualify-') as d:
            d=pathlib.Path(d); b=d/ASSET;shutil.copyfile(RELEASE/ASSET,b);b.chmod(0o500)
            report['additional_checks']=check(d/'qualify.rl',d/'writer.lock',b,adm['sha256'])
        report['status']='qualified_fixed_fixture'
    except Exception as e:
        report['status']='qualification_failed';report['error']=str(e);report['error_type']=type(e).__name__
        with output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
        raise
    with output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    print(json.dumps(report,indent=2))

if __name__=='__main__':
    main()
