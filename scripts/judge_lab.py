"""Private judge-style replay from official pinned inputs; no public release."""
import argparse
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request

from stage_linux import COMMIT, RELEASE
from static_inventory import inspect

ROOT=Path(__file__).resolve().parents[1]
IMAGE="sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64"
SSH_PACKAGE="https://deb.debian.org/debian/pool/main/o/openssh/openssh-client_9.2p1-2+deb12u10_amd64.deb"
SSH_SHA="42c250b8b9110382488c53c066a960bc564ddac2cb9e449f47b6cdbb5fc1cb60"
SSH_BINARY_SHA="2843cd46c617cf771c32e6f8a2a11585d83510ec528e3aeff8f7a7f0445420ba"
CORPUS_SHA="9c129d70cdf2cb7f499f025c60fb178e7de4b1808b5ae985b6c1b03f6e696532"
DOCKER_PATH="PATH=/scratch/tools:/usr/local/bin:/usr/bin:/bin"

def need(ok, message):
    if not ok:
        raise ValueError(message)

def load(p): return json.loads(p.read_bytes())

def save(p, x):
    with p.open("x",encoding="utf-8") as f:
        json.dump(x,f,indent=2); f.write("\n")

def file_sha(f):
    with f.open("rb") as h:
        return hashlib.file_digest(h,"sha256").hexdigest()

def run(args, *, capture=False, data=None, timeout=90):
    return subprocess.run(args,cwd=ROOT,check=True,timeout=timeout,input=data,
                          stdout=subprocess.PIPE if capture else None).stdout

def acquire_ssh():
    # No redirection beyond the exact Debian endpoint. No credentials or uploads.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kw):
            return None
    request=urllib.request.Request(SSH_PACKAGE,headers={"User-Agent":"Tracoryn-private-replay/1"})
    with urllib.request.build_opener(NoRedirect()).open(request,timeout=25) as resp:
        b=resp.read(2_500_001)
    need(len(b)<=2_500_000 and hashlib.sha256(b).hexdigest()==SSH_SHA,"Debian package bytes changed")
    return b

def require_image():
    i=json.loads(run(["docker","image","inspect",IMAGE],capture=True))[0]
    need(i["Id"]==IMAGE and i["Os"]=="linux" and i["Architecture"]=="amd64","Reviewed AMD64 image required")

def prepare(state):
    require_image()
    state.mkdir(exist_ok=False)
    release=state/"release"
    release.mkdir()
    run([sys.executable,"scripts/stage_linux.py","--directory",str(release),"--download","--receipt",
         str(state/"stage.json")],timeout=420)
    verified=load(state/"stage.json")
    prior=load(ROOT/"release-pins/lab-review.json")
    need(verified["status"]=="signed_release_bytes_verified_pending_inventory_review" and
         prior["upstream_commit"]==COMMIT and prior["artifact_sha256"]==verified["signature_receipt"]["sha256"],
         "Signed acquisition does not match reviewed artifact")
    details=inspect(release/"relate-linux-amd64",release/"THIRDPARTY-NOTICES.md",release/"Cargo.lock")
    for key in ("package_count","cargo_lock_git_blob","notices_sha256"):
        need(details[key]==prior[key], "Reviewed inventory mismatch")
    need(details["section"]["sha256"]==prior["section_sha256"] and details["sha256"]==prior["artifact_sha256"],
         "Embedded package inventory changed")
    proof=release/"inventory.review-evidence.json"
    save(proof,dict(prior,acquired_artifact=verified["signature_receipt"],inventory_reextracted=True))
    save(release/"inventory.review.json",{
        "reviewer":"Prior scoped engineering review; exact bytes and inventory rechecked",
        "review_status":"reviewed","asset":"relate-linux-amd64","sha256":prior["artifact_sha256"],
        "scope":prior["scope"],"source":RELEASE,"key_source":f"https://github.com/relatedb/relate/blob/{COMMIT}/distribution/release-signing-key.pub",
        "licenses":prior["reviewed_license_expressions_and_system_notes"],
        "inventory_file":proof.name,"inventory_sha256":file_sha(proof),
        "notices_file":"THIRDPARTY-NOTICES.md","notices_sha256":prior["notices_sha256"],
        "distribution_authorized":False})
    with (state/"openssh-client.deb").open("xb") as f:
        f.write(acquire_ssh())
    print("Verified acquisition. Only a private isolated fixture may be run. No public release approval.",flush=True)

def mount(source,target):
    need(source.exists() and not source.is_symlink() and "," not in str(source),"Invalid dedicated mount")
    return ["--mount",f"type=bind,source={source},target={target},readonly"]

@contextmanager
def worker(state):
    require_image()
    deb=state/"openssh-client.deb"
    r=state/"release"
    need(file_sha(deb)==SSH_SHA,"Pinned OpenSSH package mismatch")
    need((r/"inventory.review.json").is_file(),"Run prepare first")
    expected=[
        (ROOT/"tracoryn","/app/tracoryn"),
        (ROOT/"experiments/j0","/app/experiments/j0"),
        (ROOT/"scripts/verify-relate-release.py","/app/scripts/verify-relate-release.py"),
        (r,"/release"),(deb,"/harness/client.deb")]
    args=["docker","create","--pull","never","--network","none","--read-only","--user","65534:65534",
          "--cap-drop","ALL","--security-opt","no-new-privileges","--pids-limit","128","--cpus","1",
          "--memory","1g","--workdir","/app",
          "--tmpfs","/scratch:rw,exec,nosuid,nodev,size=256m,mode=1777"]
    for path,dest in expected:
        args+=mount(path,dest)
    for key in ("PYTHONDONTWRITEBYTECODE=1","RELATE_TELEMETRY=0","DO_NOT_TRACK=1",
                "TMPDIR=/scratch","HOME=/scratch/home"):
        args+=["--env",key]
    probe=f'''
set -eu
test "$(id -u)" = 65534
test "$(ls /sys/class/net)" = lo
test "$(wc -l < /proc/net/route)" = 1
test ! -S /var/run/docker.sock
grep -q "^CapEff:[[:space:]]*0000000000000000$" /proc/self/status
grep -q "^NoNewPrivs:[[:space:]]*1$" /proc/self/status
test "$(cat /sys/fs/cgroup/cpu.max)" = "100000 100000"
test "$(cat /sys/fs/cgroup/memory.max)" = 1073741824
test "$(cat /sys/fs/cgroup/pids.max)" = 128
mkdir -m 700 /scratch/home /scratch/run /scratch/tools
printf '%s  %s\n' '{SSH_SHA}' /harness/client.deb | sha256sum -c
dpkg-deb -x /harness/client.deb /scratch/ssh-pkg
printf '%s  %s\n' '{SSH_BINARY_SHA}' /scratch/ssh-pkg/usr/bin/ssh-keygen | sha256sum -c
cp /scratch/ssh-pkg/usr/bin/ssh-keygen /scratch/tools/ssh-keygen
PATH="/scratch/tools:$PATH" python3 /app/scripts/verify-relate-release.py /release relate-linux-amd64 --key /release/release.pub
echo ready
exec sleep 1800
'''
    cid=run(args+["--entrypoint","/bin/sh",IMAGE,"-c",probe],capture=True).decode().strip()
    need(re.fullmatch(r"[a-f0-9]{64}",cid),"Docker returned invalid worker id")
    try:
        meta=json.loads(run(["docker","inspect",cid],capture=True))[0]
        host=meta["HostConfig"]
        need(meta["Image"]==IMAGE and meta["Config"]["User"]=="65534:65534" and
             host["NetworkMode"]=="none" and host["ReadonlyRootfs"] and not host["Privileged"] and not host["PidMode"]
             and host["IpcMode"]!="host" and set(x["Destination"] for x in meta["Mounts"])=={y for _,y in expected}
             and all(not x["RW"] and x["Type"]=="bind" for x in meta["Mounts"]),"Unsafe container declaration")
        run(["docker","start",cid],capture=True)
        for _ in range(30):
            logs=run(["docker","logs",cid],capture=True).decode()
            if "ready" in logs.splitlines():
                break
            time.sleep(0.25)
        else:
            raise ValueError("Offline worker did not verify provenance and isolation")
        yield cid
    finally:
        run(["docker","rm","-f",cid],capture=True)

def exec_core(cid,store,op):
    return json.loads(run(["docker","exec","--env",DOCKER_PATH,cid,"python3","-m","tracoryn.core",
        "--db",f"/scratch/run/{store}.rl","--release","/release",op],capture=True))

def collect_receipt(cid, remote, destination):
    raw=run(["docker","exec",cid,"cat",remote],capture=True)
    need(0<len(raw)<=2_000_000,"Invalid receipt size")
    with destination.open("xb") as f:
        f.write(raw)
    value=load(destination)
    need(type(value) is dict,"Receipt must be a JSON object")
    return value


def verify_j0(cid,state):
    # The worker is already admitted, offline and resource-bounded. This is a
    # replay of the trusted synthetic fixture, not a new distribution approval.
    need(__debug__,"Use non-optimized Python for qualification assertions")
    original="/scratch/run/j0-original.json"
    qualified="/scratch/run/j0-qualified.json"
    pin=load(ROOT/"release-pins/lab-review.json")["artifact_sha256"]
    prefix=["docker","exec","--env",DOCKER_PATH,cid,"python3","-E"]
    run(prefix+["/app/experiments/j0/spike.py","--backend","relate",
                "--release-dir","/release","--key","/release/release.pub",
                "--inventory","/release/inventory.review.json","--offline-sandbox",
                "--output",original],timeout=300)
    a=collect_receipt(cid,original,state/"qa-j0.json")
    need(a.get("backend")=="relate" and a.get("status")=="relate_fixture_pass_pending_review"
         and a.get("relate_executed") is True and a.get("j0_approved") is False
         and a.get("artifact",{}).get("sha256")==pin
         and a.get("checks")=={f"A{i}":"PASS" for i in range(1,10)},
         "Original J0 fixture verification failed")
    run(prefix+["/app/experiments/j0/qualify.py",qualified,original],timeout=300)
    b=collect_receipt(cid,qualified,state/"qa-j0-qualification.json")
    expected={name:"PASS" for name in (
        "writer_exclusion_and_repeat",
        "interruption_reopen_scope_policy_approval_and_v2_history",
        "scope_fence_cycle_rejection_unknown_coverage_full_suite",
        "engine_nonzero_and_injected_timeout_malformed_truncated_reject")}
    need(b.get("status")=="qualified_fixed_fixture" and b.get("artifact_sha256")==pin
         and b.get("reference_fallback") is False and b.get("additional_checks")==expected,
         "J0 qualification verification failed")


def verify(state, playwright_dir=None):
    need(__debug__,"Use non-optimized Python for verification assertions")
    need(not any((state/name).exists() or (state/name).is_symlink() for name in (
        "qa-j0.json","qa-j0-qualification.json","qa-cli.json","qa-c4.json","browser-qa")),
        "Receipts already exist; preserve them and use a fresh prepared state")
    with worker(state) as cid:
        verify_j0(cid,state)
        run([sys.executable,"-E","tests/integration_j1.py",cid,"--output",str(state/"qa-cli.json")],timeout=160)
        corpus=ROOT/"contracts/c4-frozen.json"
        need(file_sha(corpus)==CORPUS_SHA,"Frozen corpus differs")
        run(["docker","exec","-i",cid,"python3","-c",
              'import sys; f=open("/scratch/run/corpus.json","xb"); f.write(sys.stdin.buffer.read(16000)); f.close()'],
            data=corpus.read_bytes())
        run(["docker","exec","--env",DOCKER_PATH,cid,"python3","-E","-m","tracoryn.calibrate","--release","/release",
             "--corpus","/scratch/run/corpus.json","--frozen-sha",CORPUS_SHA,"--output","/scratch/run/c4.json"],timeout=240)
        with (state/"qa-c4.json").open("xb") as f:
            f.write(run(["docker","exec",cid,"cat","/scratch/run/c4.json"],capture=True))
        need(load(state/"qa-cli.json")["status"]==load(state/"qa-c4.json")["status"]=="PASS","Fixture verification failed")
        if playwright_dir is not None:
            qa=state/"browser-qa"
            qa.mkdir(exist_ok=False)
            run(["node","tests/verify-live-1652.mjs",cid,str(playwright_dir.resolve()),str(qa)],timeout=200)
            run(["node","tests/verify-static-1652.mjs",str(playwright_dir.resolve()),str(qa/"static.json")],timeout=120)

def open_workbench(state):
    with worker(state) as cid:
        baseline=exec_core(cid,"review","init")
        need(baseline["mode"]=="relate","Missing real engine")
        run([sys.executable,"-m","tracoryn.serve","--container",cid,"--store","review"],timeout=None)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["prepare","verify","open"])
    p.add_argument("--state",type=Path,default=Path(".private-lab"))
    p.add_argument("--playwright-dir",type=Path,help="Optional existing Playwright 1.65.2 for verify; installs nothing")
    a=p.parse_args()
    need(__debug__,"Run without Python optimization; the fixture uses assertions")
    need(sys.platform=="win32","Windows host is the validated orchestration path")
    a.state=a.state.absolute()
    if a.action=="verify":
        verify(a.state,a.playwright_dir)
    else:
        need(a.playwright_dir is None,"Browser QA is only available under verify")
        {"prepare":prepare,"open":open_workbench}[a.action](a.state)

if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
