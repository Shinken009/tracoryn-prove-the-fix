"""Real Relate integration probes; target is an already verified offline test worker."""
import argparse
import json
import subprocess
import uuid
from pathlib import Path

def run(cid,store,op,body=None,code=0):
    p=subprocess.run(["docker","exec","-i","--env","PATH=/scratch/tools:/usr/local/bin:/usr/bin:/bin",
        cid,"python3","-m","tracoryn.core","--db",f"/scratch/run/{store}.rl","--release","/release",op],
        input=json.dumps(body).encode() if body else b"",capture_output=True,timeout=50)
    assert p.returncode==code, (op,p.returncode,p.stdout[:300],p.stderr[:300])
    return json.loads(p.stdout)

def auth(s):
    return [x["reuse"] for x in s["decisions"]]

def main():
    p=argparse.ArgumentParser()
    p.add_argument("container")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    prefix='cli-'+uuid.uuid4().hex[:10]
    v1=run(a.container,prefix,'init')
    assert auth(v1)==['ALLOW','ALLOW','ALLOW']
    assert [d['paths'] for d in v1['decisions']]==[
        [['inventory','A']],[['inventory','A','B']],[['catalog','C']]]
    c=v1["checks"][0]["receipt"]["receipt_id"]
    seq=[v1]
    def intent(snapshot,action,key,**kw):
        return {**dict(command_id=key,expected_snapshot_id=snapshot["snapshot_id"],scope="inventory-demo",action=action),**kw}
    candidates=[intent(v1,'advance-v2','wrong',scope='other'),
                intent(v1,'advance-v2','spoof',actor='external'),
                intent(v1,'approve-v3','early'),
                intent(v1,'advance-v2','stale',expected_snapshot_id='0'*64)]
    for bad in candidates:
        assert run(a.container,prefix,'command',bad,2)["engine_status"]=="DENIED"
    assert run(a.container,prefix,'snapshot')==v1
    for step,action in enumerate(('advance-v2','advance-v3','check-v3','approve-v3'),2):
        prev=seq[-1]
        req=intent(prev,action,'key-'+str(step))
        resp=run(a.container,prefix,'command',req); snap=resp['snapshot']
        assert resp['event_id']==snap['snapshot_id'] and snap['sequence']==step
        dupe=run(a.container,prefix,'command',req)
        assert dupe['status']=='duplicate' and dupe['snapshot']==snap and dupe['event_id']==resp['event_id']
        assert run(a.container,prefix,'command',{**req,'expected_snapshot_id':'0'*64},2)['engine_status']=='DENIED'
        assert run(a.container,prefix,'snapshot')==snap and snap['checks'][0]['receipt']['receipt_id']==c
        assert auth(snap)==(['ALLOW','ALLOW','ALLOW'] if step==5 else ['DENY','DENY','ALLOW'])
        assert snap['history'][1]['evidence'][1]['result']=='FAIL'
        if step==3:
            assert snap['decisions'][0]['verification']=='UNKNOWN'
            assert run(a.container,prefix,'command',intent(snap,'approve-v3','early-v3'),2)['engine_status']=='DENIED'
        if step==4:
            assert snap['decisions'][0]['verification']=='PASS' and not snap['history'][-1]['approved']
        if step==5:
            assert snap['history'][-1]['approved'] and not snap['history'][-1]['evidence']
        seq.append(snap)
    with a.output.open('x',encoding='utf-8') as f:
        json.dump({"status":"PASS","mode":"relate","coverage":["scope","actor","stale","early approval","idempotency",
            "process reopen","A B C","history","separate approval","actual graph"],"snapshots":seq},f,indent=2)
    print("J1 CLI: 5 transitions, 10 named controls PASS; offline Relate")

if __name__=="__main__":
    main()
