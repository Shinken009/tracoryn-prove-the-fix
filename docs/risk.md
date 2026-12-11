# Runtime boundary

- Scope: the exact Relate v1.5.0 Linux AMD64 artifact, the pinned acquisition inputs, and the fixed synthetic fixtures. A signature establishes provenance, not safety. An inventory review found advisory associations in eight versions of dependencies (18 entries, including maintenance notices); reachability and general mitigation were not established.
- The acquisition step does not run Relate. Verification uses a disposable Docker worker with network disabled, non-root user, no extra capabilities, read-only root and mounts, capped resources, and a private temporary filesystem. The browser relay, if opened, binds to loopback only. Do not expose it, pass arbitrary input, mount live data, or use the fixture on a production host.
- Official download or image unavailability is a hard stop. Use only exact pinned inputs. Windows on x64 with a Linux AMD64 Docker backend is the tested host path; Docker isolation does not replace a dedicated, appropriately trusted test host. Use the local Linux engine in Docker Desktop, not a remote or shared Docker daemon. If the Linux engine is unavailable, stop rather than switching to an unreviewed endpoint.
- No store, raw evidence or release executable is distributed. Competition
  presentation material, if present, is separate from the workbench. The
  checked-in Relate lab-review record describes the earlier private
  qualification; it is not a general redistribution or runtime safety
  approval. Use only the pinned official acquisition and fixed synthetic
  competition replay. This does not approve any different release,
  input, host or production use.
