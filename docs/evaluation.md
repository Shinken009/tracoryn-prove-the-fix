# Evaluation protocol and recorded results

Tracoryn — Prove the Fix · development prototype

## Question

Can selective revalidation preserve the authorization decisions of exhaustive revalidation while reducing the number of checks in a controlled graph scenario?

## Design

The laboratory uses the actual Relate engine for dependency traversal and stored events. The interactive workbench follows a fixed synthetic graph: Inventory → A → B and Catalog → C. The calibration harness uses additional frozen synthetic graph topologies and evidence conditions.

The evaluation compares three strategies:

- Reuse without checking: keep baseline authorizations after an input change.
- Exhaustive revalidation: run all applicable checks.
- Selective revalidation: use affected dependency paths to choose checks; fall back to exhaustive checks when coverage is declared unknown.

The harness compares graph reachability with an independent breadth-first traversal of the frozen input graph and compares authorization outcomes with predefined expected labels. The 12 cases were repeated three times. The repeated executions are not 36 independent problem instances.

## Case-level check counts

The following is a summary of the recorded frozen corpus, not a new execution receipt.

| Case | Family | Affected decisions | Selective | Exhaustive |
| --- | --- | --- | ---: | ---: |
| K01 | Compatible revision | A, B | 2 | 3 |
| K02 | Incompatible input type | A, B | 2 | 3 |
| K03 | Out-of-range value | A, B | 2 | 3 |
| G01 | Direct dependency | A | 1 | 4 |
| G02 | Chain | A, B | 2 | 3 |
| G03 | Converging paths | A, B | 2 | 3 |
| E01 | Missing evidence | A, B | 2 | 3 |
| E02 | Stale evidence | A, B | 2 | 3 |
| E03 | Foreign-scope evidence | A, B | 2 | 3 |
| P01 | Duplicate event | A, B | 2 | 3 |
| P02 | Reopen | A, B | 2 | 3 |
| P03 | Unknown coverage / scope fence | A, B | 3 | 3 |
| **Total per repetition** | | | **24** | **37** |
| **Three repetitions** | | | **72** | **111** |

Check-count reduction: (111 − 72) / 111 = 35.1%. Eleven of the twelve cases require fewer checks; the unknown-coverage case uses the exhaustive strategy.

The recorded laboratory results report zero missed impacts, zero unnecessary denials, zero unsafe authorizations under selective revalidation, and zero decision differences versus exhaustive revalidation within this corpus. Reuse without checking produces 42 unsafe authorizations across the repeated evaluations.

## Complementary workbench test

The real interactive laboratory follows five states:

| State | A | B | C |
| --- | --- | --- | --- |
| Initial approved evidence | ALLOW | ALLOW | ALLOW |
| Incompatible revision | DENY | DENY | ALLOW |
| Corrected input, checks not yet run | DENY | DENY | ALLOW |
| Current checks pass, approval pending | DENY | DENY | ALLOW |
| Current evidence approved | ALLOW | ALLOW | ALLOW |

The workbench explicitly separates passing a check from approving current evidence and retains the earlier failed event. The calibration harness evaluates a narrower comparative policy model in which valid newly produced evidence is approved; its results must not be interpreted as a general validation of a human approval workflow.

## Interpretation and limits

The measured reduction concerns check executions, not elapsed time, token cost, or production risk. The corpus is synthetic and bounded. The workbench is a fixed-scenario prototype, not a general-purpose impact planner. The unknown-coverage fallback is evaluated using an explicit coverage condition in the harness, not automatic completeness detection.

The original controlled experiment and the isolated clean-source replay executed Relate. An independent arithmetic recount also matched these counts; the recount itself did not run the engine. See the README for how to reproduce the fixture. A replay pass is not approval to distribute or use this runtime outside the tested boundary.

The source candidate intentionally contains no saved database. The harness creates temporary stores locally.
