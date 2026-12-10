"""Prepare Linux v1.5.0 release without executing Relate or an installer.
Network is opt-in. OpenSSH is mandatory. Outputs never assert J0 or license approval.
"""
import argparse, hashlib, json, ssl, sys, time, urllib.error, urllib.request, urllib.parse
from pathlib import Path
import static_inventory as inv
import importlib.util

COMMIT='2e1b4ad81adb06a7d248f861cfc788a4fb9dfc68'
SOURCE='https://raw.githubusercontent.com/relatedb/relate/'+COMMIT+'/'
RELEASE='https://github.com/relatedb/relate/releases/download/v1.5.0/'
ROOT=Path(__file__).resolve().parents[1]
# Source blobs are verified against exact Git object IDs; release assets against SHA-256.
PINS={
 'SHA256SUMS':('f2694c34bb95b006260e26a1c802b0aeb942f306e8b95f80fe6e461810c1940e',8192,inv.sha),
 'release.pub':('a39da18036e197363269e5374147fbea7bfe8042',4096,inv.git_blob),
 'SHA256SUMS.sig':('6c117f714022903825fde850145a94b52c28139c8f073da978dd6a3ae7de45a9',8192,inv.sha),
 'assets.json':('cc07b4f73dff8cdfc441694c1cdfc9b7553648fed34c7da0ed5676e47b2ad305',131072,inv.sha),
 'THIRDPARTY-NOTICES.md':(inv.NOTICES,131072,inv.sha),
 'relate-linux-amd64':(inv.ASSET,60_000_000,inv.sha),
 'Cargo.lock':(inv.LOCK_BLOB,1_000_000,inv.git_blob),
 'LICENSE':('f11041a00c52b6f85d2324905924fba5106d9a78',131072,inv.git_blob),
}
HOSTS={'github.com','release-assets.githubusercontent.com','objects.githubusercontent.com','raw.githubusercontent.com'}
require=inv.require

def validate_url(url):
    p=urllib.parse.urlsplit(url);require(p.scheme=='https' and p.hostname in HOSTS and p.port in (None,443) and not p.username and not p.password,'Unapproved URL destination')
class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        validate_url(newurl);return super().redirect_request(req,fp,code,msg,headers,newurl)
def verify_data(name,data):
    digest,limit,hasher=PINS[name];require(0<len(data)<=limit and hasher(data)==digest,'Pinned bytes mismatch: '+name);return data

def download_asset(url,name,cap):
    validate_url(url)
    # An incomplete transfer is never saved. Bounded retries use only the same
    # allowed official source and exact content pins, never a mirror or cached binary.
    op=urllib.request.build_opener(Redirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    for attempt in range(3):
        asset_url=url+'?download=1' if attempt and name=='relate-linux-amd64' else url
        try:
            with op.open(urllib.request.Request(asset_url,headers={'User-Agent':'Tracoryn-J0-admission'}),timeout=45) as response:
                validate_url(response.geturl())
                data=bytearray()
                while len(data)<=cap:
                    chunk=response.read(min(262144,cap+1-len(data)))
                    if not chunk:break
                    data.extend(chunk)
            return bytes(data)
        except urllib.error.HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504) or attempt==2:raise
        except urllib.error.URLError as exc:
            if isinstance(exc.reason,ssl.SSLCertVerificationError) or not isinstance(exc.reason,OSError) or attempt==2:raise
        except (TimeoutError,ConnectionError):
            if attempt==2:raise
        print(f'Retrying official transfer for {name} ({attempt+2}/3)',file=sys.stderr,flush=True)
        time.sleep(attempt+1)

def stage(directory,name,download):
    dest=directory/name;digest,cap,hasher=PINS[name]
    if dest.exists() or dest.is_symlink():return inv.pinned_read(dest,cap,digest,hasher)
    if name in ('SHA256SUMS','release.pub'):
        data=inv.pinned_read(ROOT/'release-pins'/name,cap,digest,hasher)
    else:
        require(download,'Missing file: '+name+' (offline mode)')
        url=(SOURCE if name in ('Cargo.lock','LICENSE') else RELEASE)+name
        data=download_asset(url,name,cap)
    verify_data(name,data)
    with dest.open('xb') as f:f.write(data)
    return data

def anchor(manifest,assets,notices,binary):
    parsed=json.loads(assets.decode('utf-8'),object_pairs_hook=inv.unique_object)
    require(isinstance(parsed,dict),'Invalid assets index')
    require(manifest_entry(manifest,'assets.json')==inv.sha(assets),'Asset index is not anchored')
    for name,data in (('THIRDPARTY-NOTICES.md',notices),('relate-linux-amd64',binary)):
        e=parsed.get(name)
        require(isinstance(e,dict) and type(e.get('size')) is int and e['size']==len(data) and e.get('sha256')==inv.sha(data),'Asset index mismatch: '+name)

def verifier():
    spec=importlib.util.spec_from_file_location('release_verifier',ROOT/'scripts'/'verify-relate-release.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def manifest_entry(manifest,name):return verifier().manifest_entry(manifest,name)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--directory',required=True,type=Path);p.add_argument('--download',action='store_true');p.add_argument('--receipt',required=True,type=Path);a=p.parse_args()
    report={'status':'blocked','release':'v1.5.0','asset':'relate-linux-amd64','binary_executed':False,'inventory_approved':False,'j0_approved':False,'files':{}}
    try:
        require(a.directory.is_dir() and not a.directory.is_symlink(),'Dedicated directory required'); require(not a.receipt.exists() and not a.receipt.is_symlink(),'Receipt exists')
        data={}
        for name in PINS:
            b=stage(a.directory,name,a.download);data[name]=b;report['files'][name]={'sha256':inv.sha(b),'bytes':len(b)}
        anchor(data['SHA256SUMS'],data['assets.json'],data['THIRDPARTY-NOTICES.md'],data['relate-linux-amd64'])
        report['signature_receipt']=verifier().verify(a.directory,'relate-linux-amd64',a.directory/'release.pub')
        report['status']='signed_release_bytes_verified_pending_inventory_review'
    except Exception as e: report['reason']=str(e)
    print(json.dumps(report,indent=2,sort_keys=True))
    try:
        with a.receipt.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2,sort_keys=True);f.write('\n')
    except OSError as e: print('Receipt not saved:',e,file=sys.stderr);return 1
    return int(report['status']!='signed_release_bytes_verified_pending_inventory_review')
if __name__=='__main__':raise SystemExit(main())
