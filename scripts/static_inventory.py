"""Offline static inspection of the pinned Linux AMD64 Relate CLI, never execution.
Extract .dep-v0, cross-reference exact notices and lockfile, keep human review pending.
Supports only ordinary ELF64 little-endian x86-64 section tables, not extended tables.
"""
import argparse, hashlib, json, re, struct, sys, tomllib, zlib
from collections import Counter, defaultdict, deque
from pathlib import Path

ASSET='fc4eec69a6bd1d6ece7a08fb058171d932aeee0ab4c53b6b8be194263a59dd1c'
NOTICES='e98fee08c8eaa2769d37debf670ed544c99bcea34cc8bbd1b9d44e2b02c685ea'
LOCK_BLOB='263f0cf61ba94652d52585034e99f5ba3d73bd63'
MAX_COMP=1024*1024
MAX_JSON=8*1024*1024

def require(c,msg):
    if not c: raise ValueError(msg)

def sha(b): return hashlib.sha256(b).hexdigest()
def git_blob(b): return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def pinned_read(path,cap,digest,hasher=sha):
    require(path.is_file() and not path.is_symlink(),'Missing or linked file')
    with path.open('rb') as f: data=f.read(cap+1)
    require(0<len(data)<=cap,'Invalid input length')
    require(hasher(data)==digest,'Pinned digest mismatch')
    return data

def section(data):
    require(len(data)>=64 and data[:7]==b'\x7fELF\x02\x01\x01','Not ELF64 LE')
    et,em,ev=struct.unpack_from('<HHI',data,16)
    require(et in (2,3) and em==62 and ev==1,'Not x86-64 executable/shared object')
    off=struct.unpack_from('<Q',data,40)[0]
    eh,_,_,ents,n,idx=struct.unpack_from('<6H',data,52)
    require(eh==64 and ents==64 and 0<n<=8192 and 0<idx<n and off>=64 and off+n*ents<=len(data),'Unsupported or invalid section table')
    def sh(i): return struct.unpack_from('<IIQQQQIIQQ',data,off+i*ents)
    def body(h,cap):
        _,typ,flags,_,start,length,*_=h
        require(typ!=8 and not flags&0x800 and 0<length<=cap and start+length<=len(data),'Invalid or compressed section')
        return data[start:start+length]
    names=body(sh(idx),MAX_COMP)
    found=[]
    for i in range(n):
        h=sh(i); pos=h[0]
        require(pos<len(names),'Invalid section name index')
        end=names.find(b'\0',pos)
        require(end>=0,'Unterminated section name')
        if names[pos:end]==b'.dep-v0': found.append(h)
    require(len(found)==1,'Expected exactly one .dep-v0 section')
    h=found[0]; require(h[1]==1,'Invalid .dep-v0 type')
    return body(h,MAX_COMP),h[4]

def unique_object(pairs):
    d={}
    for k,v in pairs:
        require(k not in d,'Duplicate JSON key');d[k]=v
    return d

def unpack_record(compressed):
    require(0<len(compressed)<=MAX_COMP,'Invalid compressed record length')
    z=zlib.decompressobj(); data=z.decompress(compressed,MAX_JSON+1)
    require(len(data)<=MAX_JSON and z.eof and not z.unconsumed_tail and not z.unused_data,'Truncated, trailing or oversized Zlib data')
    record=json.loads(data.decode('utf-8'),object_pairs_hook=unique_object,parse_constant=lambda v: (_ for _ in ()).throw(ValueError('Nonfinite JSON')))
    require(isinstance(record,dict) and set(record)<={'packages','format'},'Unsupported record fields')
    fmt=record.get('format',0);require(type(fmt) is int and fmt in (0,1,8),'Unsupported format revision')
    ps=record.get('packages');require(isinstance(ps,list) and 0<len(ps)<=10000,'Invalid package list')
    roots=[]; identities=set(); degrees=[0]*len(ps); edges=0
    for i,p in enumerate(ps):
        require(isinstance(p,dict) and set(p)<={'name','version','source','kind','dependencies','root'},'Unsupported package fields')
        for k in ('name','version','source'):
            require(isinstance(p.get(k),str) and 0<len(p[k])<=256 and not any(ord(c)<32 for c in p[k]),'Invalid package identity')
        require(re.fullmatch(r'[A-Za-z0-9_-]+',p['name']) is not None,'Invalid crate name')
        ident=(p['name'],p['version'],p['source']);require(ident not in identities,'Duplicate package identity');identities.add(ident)
        require(p.get('kind','runtime') in ('runtime','build'),'Invalid dependency kind')
        require(type(p.get('root',False)) is bool,'Invalid root flag')
        if p.get('root'): roots.append(i)
        deps=p.get('dependencies',[]);require(isinstance(deps,list),'Invalid dependency list')
        require(all(type(x) is int and 0<=x<len(ps) for x in deps),'Dependency index out of bounds')
        require(len(set(deps))==len(deps),'Duplicate dependency edge')
        edges+=len(deps); require(edges<=200000,'Too many edges')
        for x in deps: degrees[x]+=1
    require(len(roots)==1,'Expected exactly one root')
    q=deque(i for i,d in enumerate(degrees) if d==0);seen=0
    while q:
        i=q.popleft();seen+=1
        for x in ps[i].get('dependencies',[]):
            degrees[x]-=1
            if degrees[x]==0:q.append(x)
    require(seen==len(ps),'Cyclic dependency record')
    return record,roots[0],len(data)

def notice_index(data):
    idx=defaultdict(set); license=None; fenced=False
    for line in data.decode('utf-8').splitlines():
        if line.startswith('```'): fenced=not fenced;continue
        if fenced:continue
        if line.startswith('## '):license=line[3:].strip();continue
        m=re.fullmatch(r'- ([A-Za-z0-9_-]+) ([^ ]+)(?: \(.*\))?',line)
        if m and license: idx[m.groups()].add(license)
    require(bool(idx),'No notice entries parsed')
    return idx

def assess(record,root,notices,lock):
    ps=record['packages']; require(ps[root]['name']=='relate-cli' and ps[root]['version']=='1.5.0','Unexpected root crate/version')
    ni=notice_index(notices); locks=defaultdict(list)
    for p in tomllib.loads(lock.decode('utf-8')).get('package',[]): locks[(p['name'],p['version'])].append(p)
    require(bool(locks),'Empty lockfile'); rows=[]
    for p in ps:
        name,version,source=p['name'],p['version'],p['source']; k=(name,version)
        candidates=locks.get(k,[])
        if source=='local': matches=[c for c in candidates if 'source' not in c]
        elif source=='crates.io': matches=[c for c in candidates if c.get('source')=='registry+https://github.com/rust-lang/crates.io-index']
        elif source=='registry': matches=[c for c in candidates if c.get('source','').startswith('registry+')]
        elif source=='git': matches=[c for c in candidates if c.get('source','').startswith('git+')]
        else:matches=[]
        found=sorted(ni.get(k,[])); kind=p.get('kind','runtime')
        # Local and build-only crates are not auto-approved; record separate review reasons.
        reasons=[]
        if len(matches)!=1:reasons.append('lock_missing_or_ambiguous')
        if source=='local':reasons.append('review_workspace_license')
        elif not found:reasons.append('notice_missing_review_build_scope' if kind=='build' else 'notice_missing_runtime')
        elif len(found)>1:reasons.append('multiple_notice_licenses_review')
        if source not in ('local','crates.io','registry','git'):reasons.append('unknown_source')
        rows.append({'name':name,'version':version,'source':source,'kind':kind,'notice_licenses':found,'lock_match_count':len(matches),'lock_source':matches[0].get('source','local') if len(matches)==1 else None,'review_reasons':reasons})
    return rows

def inspect(binary,notices,lock):
    raw=pinned_read(binary,60_000_000,ASSET); n=pinned_read(notices,131072,NOTICES); l=pinned_read(lock,1_000_000,LOCK_BLOB,git_blob)
    comp,offset=section(raw);record,root,size=unpack_record(comp); rows=assess(record,root,n,l)
    return {'status':'inventory_extracted_pending_review','review_status':'pending','asset':'relate-linux-amd64','release':'v1.5.0','sha256':sha(raw),'bytes':len(raw),'notices_sha256':sha(n),'cargo_lock_git_blob':git_blob(l),'section':{'name':'.dep-v0','offset':offset,'compressed_bytes':len(comp),'uncompressed_bytes':size,'sha256':sha(comp),'format':record.get('format',0)},'package_count':len(rows),'by_kind':dict(Counter(x['kind'] for x in rows)),'root_index':root,'packages':rows,'embedded_record':record,'signature_verified':False,'binary_executed':False,'inventory_approved':False,'limitations':['Embedded Cargo metadata can overinclude dependencies (formats 0/1); no complete native/system component or vulnerability assurance.','Check DT_NEEDED, PT_INTERP, linked native components, Rust toolchain and license terms separately.','Signature verification and reviewer authorization remain required. Missing/ambiguous entries are not waived.']}

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--binary',required=True,type=Path);ap.add_argument('--notices',required=True,type=Path);ap.add_argument('--lock',required=True,type=Path);ap.add_argument('--output',required=True,type=Path);a=ap.parse_args()
    try:
        result=inspect(a.binary,a.notices,a.lock)
        with a.output.open('x',encoding='utf-8') as f: json.dump(result,f,indent=2,sort_keys=True);f.write('\n')
        print(json.dumps({k:result[k] for k in ('status','package_count','by_kind','inventory_approved','binary_executed')}));return 0
    except (OSError,ValueError,TypeError,KeyError,struct.error,zlib.error,RecursionError) as e:
        print(json.dumps({'status':'blocked','reason':str(e),'binary_executed':False,'inventory_approved':False}));return 1

if __name__=='__main__':raise SystemExit(main())
