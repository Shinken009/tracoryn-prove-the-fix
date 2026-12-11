# Tracoryn — Prove the Fix

**A fix is not proof.** Graph-powered selective revalidation for AI agents.

Development prototype for the Relate by Neo4j Hackathon. This repository includes a fixed synthetic fixture, not a hosted backend, prebuilt executables, or a saved database. Relate is downloaded separately from its official release and a temporary store is generated at runtime.

## Competition demo

[Watch the final narrated demo on YouTube](https://youtu.be/jY_aTUFNU4E) — 107.8 seconds, English narration and captions. Recorded Relate execution on a controlled synthetic scenario.

## What Relate does

Relate v1.5.0 stores the dependency graph and evidence history in single-file mode. Its CLI runs the Cypher queries that trace Inventory → A → B and Catalog → C. Python separately checks evidence scope, freshness and approval. There is no replacement engine in the real workbench.

A breaking change makes A and B ineligible for reuse; independent decision C stays authorized. Correcting the contract does not restore authorization. A new PASS is necessary but is not itself approval. After approval, A and B regain authorization without removing the earlier failure.

## Run the fixed laboratory

**Verified host path:** Windows x64, PowerShell, Python 3.11+ without optimization, Windows OpenSSH client (`ssh-keygen`), and local Docker Desktop with Linux AMD64 and cgroups v2. Use a dedicated test host, the local desktop-linux context and no remote Docker endpoint. No paid AI services, API keys, database server, or browser packages are needed for the default replay. Other hosts are not qualified here.

From the root of the checkout (check the Docker server is running and the context is desktop-linux):

```powershell
docker version
docker context show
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

## Competition presentation

See the [presentation guide](presentation/README.md) or the
[original 98.8-second captioned technical replay (no audio)](presentation/media/Tracoryn-review-en-1080p.mp4).
To use the interactive slides, open `presentation/index.html` from a local
clone or downloaded repository archive; it needs no server or backend.
The video records actual offline Relate execution using synthetic data.
The separate C4 card summarizes a saved result; it is not a live replay.

## License and scope

Tracoryn's original code, scripts, tests and synthetic fixtures use the [MIT License](LICENSE). The name, logos, visual identity, and any competition video and presentation materials are excluded from MIT; see [NOTICE](NOTICE.md). Third-party components retain their original licenses. The Relate v1.5.0 download and offline execution path are supported only for this fixed synthetic competition fixture; no production or hosted use is implied.
