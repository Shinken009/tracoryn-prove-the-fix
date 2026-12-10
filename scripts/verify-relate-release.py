"""Offline gate for Relate v1.5.0 CLI. Never executes the binary or installs anything."""
import argparse, base64, hashlib, json, re, shutil, subprocess, tempfile
from pathlib import Path
VERSION='v1.5.0'
FINGERPRINT='SHA256:BfnIA0YD0h+ldihdq8V1k/xFY91lm8mRCuVS21+3kzA'
ASSETS={'relate-linux-amd64':'fc4eec69a6bd1d6ece7a08fb058171d932aeee0ab4c53b6b8be194263a59dd1c','relate-windows-amd64.exe':'0d4780e20e8cdc4513870bd1d21b9a828ee4a481e3e9f3848c5adaf5a0f2bc8a'}

def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def manifest_entry(data, name):
    lines=data.decode('utf-8').splitlines()
    if not lines or lines[0]!=f'# relate-release-version: {VERSION}': raise ValueError('Wrong signed release header')
    matches=[]
    for line in lines[1:]:
        m=re.fullmatch(r'([0-9a-fA-F]{64}) [ *](\S+)',line)
        if m and m.group(2)==name: matches.append(m.group(1).lower())
    if len(matches)!=1: raise ValueError('Asset missing or duplicated in manifest')
    return matches[0]

def pinned_key(path):
    parts=path.read_text(encoding='utf-8').strip().split()
    if len(parts)<2 or parts[0]!='ssh-ed25519': raise ValueError('Expected Ed25519 public key')
    blob=base64.b64decode(parts[1],validate=True)
    fp='SHA256:'+base64.b64encode(hashlib.sha256(blob).digest()).decode().rstrip('=')
    if fp!=FINGERPRINT: raise ValueError('Signing key fingerprint mismatch')
    return ' '.join(parts[:2])

def verify(folder, name, keyfile):
    key=pinned_key(keyfile)
    manifest=folder/'SHA256SUMS'; sig=folder/'SHA256SUMS.sig'; binary=folder/name
    data=manifest.read_bytes()
    ssh=shutil.which('ssh-keygen')
    if not ssh: raise ValueError('OpenSSH ssh-keygen unavailable')
    with tempfile.TemporaryDirectory(prefix='tracoryn-verify-') as td:
        allowed=Path(td)/'allowed_signers'; allowed.write_text('relate-release '+key+'\n',encoding='ascii')
        checked=subprocess.run([ssh,'-Y','verify','-f',str(allowed),'-I','relate-release','-n','relate-release','-s',str(sig.resolve())],input=data,capture_output=True,timeout=20)
        if checked.returncode: raise ValueError('Manifest signature verification failed')
    expected=manifest_entry(data,name)
    actual=digest(binary)
    if actual!=expected or actual!=ASSETS[name]: raise ValueError('Binary digest differs from signed manifest or release metadata')
    return {'status':'verified_bytes','release':VERSION,'asset':name,'sha256':actual,'key_fingerprint':FINGERPRINT,'manifest_sha256':hashlib.sha256(data).hexdigest(),'signature_sha256':digest(sig),'binary_executed':False,'sbom_verified':False}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('directory',type=Path); p.add_argument('asset',choices=ASSETS); p.add_argument('--key',type=Path,required=True); a=p.parse_args()
    try: print(json.dumps(verify(a.directory,a.asset,a.key),indent=2))
    except (OSError,ValueError,subprocess.SubprocessError) as e: print(json.dumps({'status':'blocked','reason':str(e)})); return 1
    return 0
if __name__=='__main__': raise SystemExit(main())
