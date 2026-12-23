---
name: implement-spec
description: Plan execution of an approved specification and ticket graph, or implement an assigned ticket with direct TDD. Use explicitly or as the full AI Workflow engineering method.
---

# Implement Spec

Read the approved specification and its approved tickets. Treat their blocking edges as a task graph. Use the live configured GitHub tracker and controller envelope to verify parent relationships, ticket identities, approved ordering, current-run completion evidence, and dependencies. Resolve missing evidence before proceeding. Prefer context pointers to the relevant specification, ticket, verification evidence and prior commits. Read only the context required for the assigned task.

## Plan execution

Return a read-only plan to the caller. Identify the dependency-ready frontier in the approved order, validate that each ready ticket's blockers have completed in the current run, and report the blocked tickets with their unmet dependencies. A cycle, unknown blocker, inconsistent ticket relationship, changed specification or scope requires a blocker report. A closed issue alone does not establish completion.

For each proposed ready ticket, give the exact qualified ticket and specification references, affected repositories from the approved scope, agreed testing seams, expected behavior, required workspace or integration prerequisites and proposed disjoint implementation and quality ownership for every repository. An issue's tracker repository is not necessarily an affected checkout. Flag overlapping writes, conflicting seams, unavailable capacity or incomplete evidence rather than guessing.

The controller selects the next work from this plan and applies its own execution policy. For each dependency-ready ticket, the controller uses its registered scheduler to select eligible tickets with verified workspace isolation, disjoint ownership and two available worker slots each. Planning never grants approval, creates a branch or worktree, dispatches workers, publishes issues, changes tracker state or performs Git writes.

## Implement an assigned ticket

When called by the controller for implementation, require one approved ticket, the specification, established ticket branch and isolated worktree, current integration-base evidence, verified project policy (including a compatible legacy Project Contract when present), applicable project instructions, agreed seams, exact baseline and assigned ownership for each affected repository. Invoke [$tdd](../tdd/SKILL.md) directly and work through approved behavior slices. Run focused checks and return changed paths/hunks and before/after evidence, TDD results, verification and blockers.

Respect disjoint ownership. A test on another writer's surface needs a patch/design handoff. New design decisions, scope expansion, integration conflicts or missing prerequisites require a blocker report. When the controller provides a verified conflict resolution and newly established replacement workspace, apply the approved repair only within assigned ownership, preserving the original intent and returning fresh verification evidence. Quality derives independent tests, joins the evidence and checks ticket acceptance, focused results and ownership on the synchronized diff. The controller reserves complete verification and [$code-review](../code-review/SKILL.md) for the integrated feature after reconciliation. Independently assess pinned unchanged revisions and acceptance evidence for declared no-change scopes, recording why diff review does not apply. Never self-approve the implementation.

Never stage, commit, push, publish or close issues, merge branches, create or modify PRs, or remove worktrees. Only the controller performs separately authorized workflow operations and decides acceptance. Independent invocation without a bounded approved work envelope returns the plan and missing prerequisites without writing.

Return the plan or implementation evidence with `complete` or `blocked`. A complete plan does not establish ticket completion.

## Provenance

Adapted from Matt Pocock's `implement-spec` at the distinct pinned revision documented in [UPSTREAM.md](UPSTREAM.md). Keep dependency-frontier planning, context pointers and direct TDD. Move dispatch, integration, independent review, commits and delivery into the controller's authority boundaries.
