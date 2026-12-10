# Relate data

No saved database is included. The versioned inputs are the fixed synthetic [workbench fixture](../contracts/live-fixture.json) and [evaluation corpus](../contracts/c4-frozen.json). They do not represent real customer data.

The real workbench creates a single-file Relate store in the offline worker's temporary filesystem; verification uses separate disposable stores. Refreshing the real browser page within the same worker reads history from that session's store. Removing the worker destroys the temporary store. Independent single-file reopening was tested separately on the synthetic fixture; this source candidate intentionally does not distribute that file and makes no crash-recovery guarantee.

See the [evaluation protocol](../docs/evaluation.md) for the five expected states.
