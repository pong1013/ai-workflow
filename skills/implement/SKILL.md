---
name: implement
description: Implement one approved Execution Plan, specification or ticket with test-driven slices inside assigned ownership, run focused checks, and return evidence without committing. Use explicitly or as the Implementation Agent method for $fast-workflow.
---

# Implement

Implement only the approved Execution Plan, specification or current ticket. Read repository instructions, the [verified project policy](../ai-workflow/references/harness.md#contract) from AGENTS.md and any compatible historical Project Contract, configured domain docs, agreed testing seams, workspace baseline, and assigned file ownership before writing.

Use [$tdd](../tdd/SKILL.md) where a pre-agreed seam and implementation-owned test surface exist. Work in thin behavior slices and run relevant typechecking and focused tests regularly. In Fast Workflow, run focused checks only, including for repairs. Return their results to the controller, which owns complete verification after both workers finish. For independent use, follow the project's verification requirements. Do not weaken tests, change the specification, or add speculative scope to make the work pass.

Respect concurrent ownership. Production code and any implementation-owned unit tests may be assigned here; never edit Quality Agent paths or hunks. If a necessary change overlaps another writer, changes a shared public interface, reveals missing architecture, or exceeds approved scope, stop and return the evidence.

Do not invoke `$code-review` as self-approval. The separate Quality Agent owns independent tests and read-only review after writes join.

Never stage, commit, push, publish tracker changes, close issues, or deliver. Return changed paths/hunks, TDD and verification evidence, permitted implementation decisions, blockers, and `complete` or `blocked`. The controller alone decides ticket acceptance and commit. The same restriction applies to Execution Plan acceptance and commit.

## Provenance

Adapted from Matt Pocock's `implement` at the commit recorded in [UPSTREAM.md](UPSTREAM.md). TDD and verification remain; self-review and automatic commit move to the independent Quality Agent and controller.
