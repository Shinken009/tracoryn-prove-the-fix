# Tracoryn — Prove the Fix

**A fix is not proof.** Graph-powered selective revalidation for AI agents.

Development prototype. This source candidate includes a fixed synthetic fixture, not a hosted backend, prebuilt executables, or a saved database. Relate is downloaded separately from its official release and a temporary store is generated at runtime.

## What Relate does

Relate v1.5.0 stores the dependency graph and evidence history in single-file mode. Its CLI runs the Cypher queries that trace Inventory → A → B and Catalog → C. Python separately checks evidence scope, freshness and approval. There is no replacement engine in the real workbench.

A breaking change makes A and B ineligible for reuse; independent decision C stays authorized. Correcting the contract does not restore authorization. A new PASS is necessary but is not itself approval. After approval, A and B regain authorization without removing the earlier failure.

## Run the fixed laboratory

**Verified host path:** Windows x64, PowerShell, Python 3.11+ without optimization, Windows OpenSSH client (`ssh-keygen`), and Docker with Linux AMD64 and cgroups v2. No paid AI services, API keys, database server, or browser packages are needed for the default replay. Other hosts are not qualified here.

From the root of the checkout:

```powershell
docker pull --platform linux/amd64 docker.io/library/python@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
python scripts/judge_lab.py prepare
python scripts/judge_lab.py verify
python scripts/judge_lab.py open
```

- `prepare` fetches the [official Relate v1.5.0 release](https://github.com/relatedb/relate/releases/tag/v1.5.0), selected source files pinned to the upstream commit, and the pinned Debian OpenSSH package. It verifies the official signed checksum manifest (SSHSIG), artifact SHA-256 and matching embedded package inventory. The upstream Git tag is not signed. This step does not execute Relate.
- `verify` replays J0/J1/C4 inside a disposable worker without network, with synthetic inputs only. It saves four local receipts in `.private-lab/`. No runtime files belong in Git.
- `open` prints a loopback URL for the **real** workbench. The default interactive worker lasts at most 30 minutes. Ctrl+C stops the relay and removes the worker and its transient store.
- If acquisition stops or you want another verification, select a new directory, e.g. `--state .private-lab-retry` on all three commands. An unavailable official input or a mismatch must stop the run. Do not replace pins, copy an arbitrary executable into the state folder, expose the relay, or feed it arbitrary or sensitive data.

In the real workbench, select B and trace Inventory → A → B. Apply the incompatible v2, then the corrected v3. Run current checks and observe PASS with approval pending. Approve, then reload within the same worker to confirm the v2 failure is still in history.

For a browser-only illustration, run `python -m http.server 8000 --bind 127.0.0.1 --directory web`. Open `http://127.0.0.1:8000/demo/index.html`. That UI is synthetic: it neither runs Relate nor stores the graph.

## Evidence and limits

In the frozen C4 corpus (12 cases × 3 repetitions), selective revalidation ran 72 checks versus 111 for exhaustive revalidation (35.1% fewer). The two strategies returned the same authorization decisions, with no unsafe authorizations in that corpus. Reuse without checking yielded 42 unsafe authorizations. These are counts, not elapsed time, cost, or a production-safety claim. Coverage marked unknown explicitly uses exhaustive checks. See the [evaluation protocol](docs/evaluation.md), [data handling](data/README.md), [runtime limits](docs/risk.md), and [third-party notice](NOTICE.md).

The Tracoryn source license is pending owner selection. This review candidate does not grant reuse rights, approve distribution or certify the runtime for other inputs or environments.
