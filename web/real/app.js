(() => {
'use strict';
const $ = id => document.getElementById(id);
const text = (id,value) => { $(id).textContent = value; };
const tone = state => state === 'ALLOW' || state === 'PASS' ? 'allow' :
                      state === 'DENY' || state === 'FAIL' ? 'deny' : 'pending';
const buttonActions = {'v2':'advance-v2','v3':'advance-v3','generate':'check-v3','approve':'approve-v3'};
const edges = [['edge-contract','inventory','A'],['edge-check','inventory','A'],['edge-transitive','A','B'],
  ['m-edge-1','inventory','A'],['m-edge-2','inventory','A'],['m-edge-3','A','B'],
  ['edge-control','catalog','C'],['m-edge-control','catalog','C']];
let current=null, selected='A', busy=false;
function button(id,available){$(id).setAttribute('aria-disabled',String(!available));}
function status(id,value,css){$(id).setAttribute('class',css+' '+tone(value));text(id,value);}
function controls(){
  button('v1',false);
  for(const [id,action] of Object.entries(buttonActions)) button(id,!busy && Boolean(current?.allowed_actions.includes(action)));
  button('reset',!busy);
}
function li(value){const node=document.createElement('li');node.textContent=value;return node;}
function displayDetail(){
  const decision=current?.decisions.find(d=>d.id===selected);
  text('detail-title','Decision '+selected);
  status('detail-state',decision?.reuse??'—','pill');
  $('path-list').replaceChildren(...(decision?.paths??[]).map(p=>li(p.join(' → '))));
  text('detail-reason',decision?.reason??'No authoritative evidence available.');
  for(const x of ['a','b','c']){
    const active=x===selected.toLowerCase();
    $('select-'+x).setAttribute('aria-pressed',String(active));
    $('node-'+x).classList.toggle('selected',active);
    $('m-'+x).classList.toggle('selected',active);
  }
}
function history(rows){
  const names={baseline:'Baseline',ingest_check:'Incompatible revision · checks',ingest:'Correction received',
              check:'Current checks executed',approve:'Current evidence approved'};
  $('history-list').replaceChildren(...rows.map(item=>{
    const node=document.createElement('li'), seq=document.createElement('span'), body=document.createElement('div'),
        title=document.createElement('div'), desc=document.createElement('p'), label=document.createElement('span');
    seq.className='seq';seq.textContent=String(item.sequence).padStart(2,'0');
    title.className='event-title';title.textContent='v'+item.revision+' · '+names[item.kind];
    desc.textContent=(item.evidence.map(r=>r.check_id+': '+r.result+' · '+r.receipt_id.slice(0,12)).join(' | ')||
                      (item.approved.length ? 'Separate approval receipt: '+item.event_id.slice(0,12) : 'No new evidence'));
    const result=item.evidence.some(e=>e.result==='FAIL')?'FAIL':item.evidence.length?'PASS':item.kind==='approve'?'APPROVED':'—';
    label.className='pill '+tone(result);label.textContent=result;body.append(title,desc);node.append(seq,body,label);
    return node;
  }));
}
function valid(s){
  const choices=['advance-v2','advance-v3','check-v3','approve-v3'];
  return s?.schema_version==='tracoryn.snapshot.v1' && s.mode==='relate' && s.scope==='inventory-demo' &&
    s.engine_status==='READY' && typeof s.snapshot_id==='string' && /^[0-9a-f]{64}$/.test(s.snapshot_id) &&
    Number.isInteger(s.sequence) && [1,2,3].includes(s.source_revision?.revision) &&
    ['decisions','checks','edges','history','allowed_actions'].every(k=>Array.isArray(s[k])) &&
    s.decisions.map(d=>d.id).join(',')==='A,B,C' &&
    s.decisions.every(d=>['ALLOW','DENY'].includes(d.reuse)&&typeof d.reason==='string'&&Array.isArray(d.paths)
      &&d.paths.every(p=>Array.isArray(p)&&p.every(n=>typeof n==='string'))) &&
    s.checks.every(c=>typeof c.check_id==='string' && ['PASS','FAIL','UNKNOWN'].includes(c.result)) &&
    s.history.length===s.sequence && s.history.every((e,i)=>e.sequence===i+1 && typeof e.event_id==='string'
      && Array.isArray(e.approved) && Array.isArray(e.evidence)
      && e.evidence.every(r=>typeof r.receipt_id==='string' && typeof r.check_id==='string')) &&
    s.allowed_actions.every(a=>choices.includes(a));
}
function render(s){
  if(!valid(s)) throw Error('Invalid authoritative snapshot');
  current=s;
  const v=s.source_revision.revision, a=s.decisions[0], shape=s.checks.find(c=>c.check_id==='shape');
  const control=s.checks.find(c=>c.check_id==='control');
  if(!shape||!control) throw Error('Missing required check');
  const allowed=s.decisions.filter(d=>d.reuse==='ALLOW').length;
  text('allowed-count',allowed+' / 3');text('blocked-count',String(3-allowed));
  text('failure-count',String(s.history.filter(e=>e.evidence.some(r=>r.result==='FAIL')).length));
  text('version-description','Inventory v'+v+' returns '+JSON.stringify(s.source_revision.value)+'.');
  text('g-contract','Inventory v'+v);text('m-contract-name','Inventory v'+v);
  status('g-contract-state',a.reuse,'node-state');
  for(let i=1;i<=3;i++) if(i===v) $('v'+i).setAttribute('aria-current','step'); else $('v'+i).removeAttribute('aria-current');
  for(const d of s.decisions){
    const id=d.id.toLowerCase();
    status('g-'+id,d.reuse,'node-state');status('status-'+id,d.reuse,'');status('m-state-'+id,d.reuse,'');
    $('node-'+id).classList.toggle('blocked',d.reuse==='DENY');$('m-'+id).classList.toggle('blocked',d.reuse==='DENY');
  }
  const has=(from,to)=>s.edges.some(e=>e.from===from&&e.to===to);
  for(const [id,from,to] of edges){
    $(id).style.visibility=has(from,to)?'visible':'hidden';
    $(id).classList.toggle('impact',has(from,to)&&to!=='C'&&a.reuse==='DENY');
  }
  text('evidence-heading','Evidence v'+v);status('evidence-pill',shape.result,'pill');
  status('g-check-state',shape.result,'node-state');status('m-check-state',shape.result,'');
  status('g-control-state',control.result,'node-state');status('m-control-state',control.result,'');
  text('verification',shape.result);text('freshness',shape.freshness);text('approval',shape.approval);
  text('reuse',a.reuse);text('evidence-description',shape.receipt?'Receipt '+shape.receipt.receipt_id.slice(0,16):'No check receipt.');
  text('action-help',a.reason);
  document.querySelector('.notice span').textContent='Verified local Relate run · synthetic contracts.';
  text('status','Authoritative snapshot '+s.sequence+' · '+a.reason);
  displayDetail();history(s.history);controls();
}
function unavailable(){
  current=null;
  for(const x of ['a','b','c'])for(const [id,css] of [['g-','node-state'],['status-',''],['m-state-','']])status(id+x,'—',css);
  for(const id of ['allowed-count','blocked-count','failure-count','reuse','verification','freshness','approval',
                   'g-check-state','m-check-state','g-control-state','m-control-state','evidence-pill','evidence-description']) text(id,'—');
  for(const [id] of edges) $(id).style.visibility='hidden';
  text('status','Offline Relate snapshot unavailable. Reuse is not authorized.');
  document.querySelector('.notice span').textContent='No authoritative snapshot.';
  history([]);displayDetail();controls();
}
async function request(id){
  if(busy) return;
  const action=buttonActions[id];
  if(action&&!current?.allowed_actions.includes(action)) return;
  busy=true;controls();
  try {
    const options=action?{method:'POST',headers:{'Content-Type':'application/json','X-Tracoryn-Intent':'local-v1'},
      body:JSON.stringify({command_id:crypto.randomUUID(),expected_snapshot_id:current.snapshot_id,scope:current.scope,action})}:undefined;
    const response=await fetch(action?'/api/command':'/api/snapshot',options);
    if(!response.ok) throw Error('No authoritative result');
    const body=await response.json();
    render(action?body.snapshot:body);
  } catch { unavailable(); }
  finally { busy=false;controls(); }
}
for(const id of [...Object.keys(buttonActions),'reset']) $(id).addEventListener('click',()=>request(id));
for(const d of ['a','b','c']) $('select-'+d).addEventListener('click',()=>{selected=d.toUpperCase();displayDetail();});
for(const [id] of edges) $(id).style.visibility='hidden';
controls();request('reset');
})();
