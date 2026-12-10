"""Build an auditable static-only ZIP for private review; never uploads anything."""
import argparse
import hashlib
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]/"web"
PINS={
 "index.html":"07ffc6929cbf2b9bb86a08f8992de8c0891028482bc60480241c707d59aee869",
 "demo/index.html":"0d2bb9f89eb25c3bc19ed08dcee486fe82d1499a58aa708382c0c2decbb55e1b",
 "assets/favicon.svg":"22a8b3bbf9a4d0231d5bd0886ad5b7abaa492d68a3446879ea3ce60556b744f3",
}

def pinned():
    root=ROOT.resolve()
    files={}
    for name,expected in PINS.items():
        p=ROOT/name
        if p.is_symlink() or not p.resolve().is_relative_to(root):
            raise ValueError(f"Unconfined path: {name}")
        b=p.read_bytes()
        if hashlib.sha256(b).hexdigest()!=expected:
            raise ValueError(f"Artifact differs from approved frontend: {name}")
        files[name]=b
    return files

def package(out):
    files=pinned()
    files["SHA256SUMS.txt"]="".join(f"{PINS[n]}  {n}\n" for n in sorted(PINS)).encode("ascii")
    with zipfile.ZipFile(out,"x",compression=zipfile.ZIP_STORED) as z:
        for n,data in sorted(files.items()):
            i=zipfile.ZipInfo(n)
            i.create_system=3
            i.external_attr=0o100644<<16
            z.writestr(i,data)
    with zipfile.ZipFile(out) as z:
        if z.namelist()!=sorted(files) or z.testzip() is not None or any(z.read(n)!=b for n,b in files.items()):
            raise ValueError("Post-package verification failed")
    return hashlib.sha256(out.read_bytes()).hexdigest()

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    print(package(a.output))
