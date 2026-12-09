# Tracoryn — Prove the Fix

**A fix is not proof.**

Graph-powered selective revalidation for AI agents.

> **Development prototype · Source release pending.** This repository currently provides the project overview. The runnable competition candidate and reproducible database are not yet published here.

## The problem

When an agent's tool or input changes, earlier decisions can become unsafe to reuse. Rechecking everything may also introduce unnecessary work. Tracoryn explores a third approach: trace the affected dependencies, execute targeted checks, and require current approved evidence before restoring authorization.

## How Tracoryn uses Relate

The controlled laboratory uses Relate v1.5.0 in **single-file mode**. Relate stores the dependency graph and event history and executes Cypher queries to identify direct and transitive dependencies. A separate Python authority evaluates the checks and authorization rules.

The fixed synthetic scenario contains two independent sources:

```mermaid
flowchart LR
    I[Inventory] --> A[Decision A]
    A --> B[Decision B]
    C0[Catalog] --> C[Decision C]
```

An incompatible inventory revision blocks reuse of A and B while C remains independent. A subsequent correction does not restore authorization by itself: current checks must pass and the evidence must be approved. The historical failure remains visible.

Single-file mode keeps the graph and recorded evidence together without requiring a dedicated database server. Separate processes in the laboratory reopen the same store. Export and verification of the standalone competition database remain pending.

## Controlled evaluation

A frozen synthetic corpus contains 12 scenarios, evaluated in three repetitions (36 runs). The recorded laboratory results compare selective revalidation against exhaustive checks and reuse without checking.

| Measure | Recorded result |
| --- | ---: |
| Selective checks | 72 |
| Exhaustive checks | 111 |
| Reduction in checks | 35.1% |
| Missed impacts | 0 |
| Unsafe authorizations under selective revalidation | 0 |
| Unsafe authorizations when reusing without checks | 42 |
| Decision differences versus exhaustive revalidation | 0 |

These results apply to the evaluated corpus only. They are not a claim of lower end-to-end latency, general graph coverage, production readiness, or a security guarantee. The interactive workbench uses a fixed graph; the calibration harness evaluates additional synthetic topologies.

## Status

The prototype is under development. The reviewed laboratory has no publicly hosted runtime. Source distribution, third-party dependency review, the verified standalone store, and final competition materials are pending. No executable or saved database is provided by this initial repository overview.

## AI-assisted development

ChatGPT supported research synthesis, product design, and documentation. OpenAI Codex supported implementation, integration, testing, and laboratory reproduction.

Developed by Roberto Pizarro Díaz / R4Logic.
