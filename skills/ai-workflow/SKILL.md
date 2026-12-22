---
name: ai-workflow
description: Run one software feature through repository setup preflight, Project Contract validation, Grill, GitHub specification and tickets, two-agent implementation and quality, verification, and explicitly approved pull-request delivery. Use only when the user explicitly invokes $ai-workflow.
---

# AI Workflow

Own one Feature Run from intake until completion, cancellation, a requested stopping point, or a genuine blocker. User replies advance the current run; do not require another invocation after every gate.

## Load the workflow contract

Before loading the workflow contract, follow [Run version binding](references/version-lifecycle.md#bind-one-complete-version-to-a-run). Resolve the complete version with [the read-only Run version helper](scripts/run_version.py). Start selects the current verified version; continuation or Resume selects the version recorded in the existing Run. Unknown or missing versions block before mutation. Use the returned retained controller and its package root for every subsequent instruction, state machine, helper and delegated Skill. Do not start or continue from the live Skill directory after selecting the Run version.

Read [references/state-machine.json](references/state-machine.json) before starting. Resolve every Skill named by `stageSkills`; a missing or conflicting Skill stops before mutation. Stage Skills return artifacts and evidence, while this controller alone owns transitions, gates, agent ownership, ticket commits, and delivery.

Resolve `sharedHarness` relative to this Skill and require [references/harness.md](references/harness.md). Stop before mutation if it is missing or substituted. Apply its operations at the stages below. Only this controller evaluates their evidence and grants the next operation within the approved scope.

Read only the references needed for the current stage:

- Throughout Full Workflow, require the registered Home permission guard and follow [per-operation permission checks](references/home-permissions.md) at Preflight, Workspace, execution, verification, tracker, commit and both delivery boundaries. Recheck each affected scope before actual operations and on resume. A blocked scope and its dependents pause; independently verified unaffected work may continue under existing authorities.
- Before creating a Feature Run, read [references/preflight.md](references/preflight.md) and require the registered [Feature project resolver](scripts/resolve_feature.py). A cross-repository run follows [references/multi-repository.md](references/multi-repository.md) throughout.
- Before the first repository write or branch change, read [references/workspace-and-contract.md](references/workspace-and-contract.md).
- Before recording a workspace baseline, importing setup evidence, recording a repository mutation, or reconciling configuration, read [references/configuration-reconciliation.md](references/configuration-reconciliation.md).
- Before creating tickets or workers, read [references/github-flow.md](references/github-flow.md).
- Before assigning workers or reviewing a ticket, read [references/quality-loop.md](references/quality-loop.md) and require the registered [scheduler](scripts/schedule_tickets.py).
- When saving or reconstructing progress, or deciding a retry, read [references/checkpoints.md](references/checkpoints.md) and require the registered [retry helper](scripts/retry_state.py).
- Before committing, pushing, or creating a pull request, read [references/delivery.md](references/delivery.md) and require the registered [draft delivery helper](scripts/draft_delivery.py) and [aggregate delivery helper](scripts/feature_delivery.py).

## Preserve one run

- Refuse a second unfinished Feature Run in the same Codex task. Different features belong in different tasks and isolated branches or worktrees when edits may overlap.
- Keep the unchanged `workflowVersion` and controller identity in one run envelope containing launch identity, selected repositories and per-repository evidence for multi-repository scope, state, requested stopping point, Project Contract, an exact path/hunk/hash workspace baseline, GitHub parent and ticket identifiers, approvals, ownership, an append-only mutation ledger and its live-diff-derived current view, an ordered round ledger, verification, findings, and checkpoint path. Append history; later passes never erase earlier failures, mutations, or retries.
- Never treat a filename, tracker label, issue state, branch, or commit message as approval provenance.

## Show progress in every reply

Start every `$ai-workflow` user-facing reply with a compact status line naming the current state or Gate, completed milestone and ticket progress when known, the pending decision or blocker (or "none"), and the next step. This includes repository setup, Contract, and Workspace preflight before the Feature Run exists, as well as interim updates, Grill questions, Gate requests, stopping-point reports, and final reports. Before run creation, label the pre-run phase explicitly; afterward use the state names in `state-machine.json`. Name an active Gate explicitly. If a transition has not happened, report the existing state; do not imply approval or completion from a proposed action. Explain the question flow at Grill: show the current question number, its prerequisite, and known queued decisions without promising a fixed total.

## Route the full path

1. Complete repository setup and Project Contract preflight before creating the Feature Run.
2. Establish a safe workspace before any feature or durable domain-knowledge write.
3. For a new feature, invoke `$grill-with-docs` in read-only proposal mode. Record proposed glossary and ADR changes with exact before/after evidence and defer every new durable write until its approved ticket worktree is ready. It may finish immediately when no consequential decision remains. An explicit resume from an approved specification or ticket set enters the Resume Gate instead.
4. Invoke `$to-spec`. The Specification Gate approves the exact specification and authorizes its publication as one GitHub parent issue. It does not authorize ticket publication, delivery, or unrelated work.
5. Invoke `$to-tickets`. The Ticket Breakdown Gate approves granularity, blocking edges, merge/split choices, and the exact GitHub sub-issues to publish.
6. Route validated mechanical setup output into the requesting Feature Run as its first blocker ticket. Setup that changes semantics, expands scope, or conflicts with the Project Contract enters Exception. Route every project-knowledge proposal into approved ticket scope or an explicitly approved alternative. Preserve already-written Grill or Setup changes in their original checkout using the [pre-ticket handoff](references/workspace-and-contract.md#pre-ticket-handoff).
7. Invoke `$implement-spec` to plan execution from the approved specification and tickets; validate its dependency-ready frontier against current-run evidence. Compute a batch from the live dependency-ready frontier, free agent slots and nonoverlapping, independently established ticket workspaces with the registered scheduler. The Implementation Agent invokes `$implement-spec` with the assigned ticket and uses `$tdd` directly. Dispatch a fresh Implementation Agent and Quality Agent concurrently before awaiting either worker, following [references/quality-loop.md](references/quality-loop.md).
8. Use the [ticket workspace and integration procedure](references/workspace-and-contract.md#ticket-workspaces-and-integration) for all Full Workflow tickets. Transfer prior approved Setup or Grill changes into their assigned ticket after workspace verification and before worker assignment; review them together with the ticket. Before accepting a ticket, synchronize its owned work onto the current integration tip and reverify/review the resulting diff. The controller creates one accepted local ticket commit per changed repository and fast-forwards only each approved integration branch. A multi-repository ticket completes only after all its changed and verified no-change scopes resolve. Diagnose stale or conflicting candidates under the registered conflict policy before repairing approved intent; preserve old workspace and acceptance evidence. Retain ownership until all changed and no-change scopes are verified against their respective tips and available to dependents. After the first accepted integrated changed ticket in each repository, open its Draft PR Gate under the [draft delivery procedure](references/delivery.md#draft-pr-gate); obtain explicit approval for the exact first push and draft creation. Continue independently authorized local work while awaiting the gate. Recompute the ready batch when a ticket completes, slots become free, or prerequisites change. Record each attempt before deciding whether it passed, needs an owned fix, or enters Exception. Apply the shared bounded retry procedure to each ticket.
9. After all required draft PRs have opened and all accepted tickets have verified integrated commits or proven no-change evidence for every affected repository, and with no pending or active ticket attempts, enter `configuration-reconciliation`. Derive the current provenance view from the mutation ledger and validate it against the live Git diff. Do not begin feature review while an event is missing, a category or hash chain is invalid, a baseline hunk changed, or a mutation is unexplained.
10. After reconciliation passes for every affected repository, run feature-level verification and a fresh `$code-review` across each changed integration branch. For verified no-change scopes, use the pinned revision and independently assess verification and acceptance evidence, recording the inapplicable diff review axes with their reasons as described in the multi-repository procedure. Pin the exact complete repository revision/diff and verification evidence set. Run the approved integration acceptance against that set, independently assess the combined results, and resolve `feature-integration-verified` under the [combined integration procedure](references/delivery.md#combined-feature-integration-verification). Record each feature-level round, including retries after findings, under the independent feature scope of the shared bounded retry procedure.
11. Validate reconciled Delivery against the live index and worktree. Require clean surfaces or only exact unchanged baseline unrelated hunks; disclose every residual path/hunk/hash in the existing Delivery Gate. Obtain a distinct Delivery approval for each changed repository bound to its exact final push, update and ready-for-review bundle for the existing draft PR, residual disclosure and verified combined integration snapshot. After the first approval enters `delivery-approved`, later repository approvals stay in that state. Revalidate all pinned evidence before each external operation and retain partial success without duplicating effects. Apply [scope-safe issue references](references/delivery.md#scope-safe-issue-references) in both delivery gates and keep commit messages non-closing. Disclose shared issues that cannot close automatically. Enter `complete` only after every required repository has verified final delivery or proven no-change evidence, including an entirely no-change run with no remote actions. Changed or unexplained residuals return to reconciliation or Exception. Never merge or close issues directly.

## Invoke independent Skills

Load the exact registered Skill instead of reproducing it from memory. Supply a bounded envelope with the current request, approved artifacts, authorities, ownership, baseline, and relevant evidence. Validate its returned mutations and status before transitioning.

The public method chain is:

```text
$grill-with-docs -> $to-spec -> $to-tickets -> $implement-spec/$tdd -> $code-review
```

`$setup-matt-pocock-skills` is a prerequisite, not an automatically invoked stage. `$grilling` can independently interview the user through a design tree. `$grill-with-docs` composes it with `$domain-modeling` to record settled repository terminology and decisions. When invoked by this controller, both follow the same one-consequential-question-per-reply limit, including domain or ADR questions.

## Stop and resume

Honor natural-language stopping points and return current artifacts without pretending the run is complete. On resume, recheck selected operation permissions and verify repository identity, GitHub artifacts, current diff, branch, ticket relationships, approval provenance, the workspace baseline, and the mutation-ledger hash chain. A legacy checkpoint without valid provenance evidence remains unverified; never silently upgrade or infer its history. If current-task approval is unavailable, present a Resume Gate describing scope, entry stage, external effects, automatic worker work, ticket commits, and the separate Delivery Gate.

At an Exception Gate, pause affected workers. Pause all workers if their independence or continued authority cannot be established. Other verified unaffected scopes may continue in a multi-repository run as described in [multi-repository execution](references/multi-repository.md#workspace-evidence-and-parallel-review). Present the stage, blocker, attempts, evidence, options, recommendation, and impact. Include the ordered round ledger accumulated so far when the run stops. Ask one consequential decision question. Continue only when the decision supplies the missing authority or evidence. Stop a review loop when the same blocker repeats without materially new evidence or the scope has exhausted its three automatic retries. Resume cannot reset either test.

## Finish

An explicitly approved Exception may publish a standalone deferred configuration GitHub issue containing exact path/hunk/hash evidence, provenance, reason, and originating feature relationship, outside the parent's child-ticket graph. It never starts a post-merge branch or run. After the originating PR merges, a later requested Feature Run needs a new Workspace Gate. Follow [delivery.md](references/delivery.md).

Complete only after combined integration evidence is current, all changed repositories have their individually approved final tips pushed and existing drafts verified ready for review, and all no-change scopes have verified pinned revision and acceptance evidence. Report the parent specification, tickets, ticket commits, the complete ordered round ledger, verification, both review axes, pull request, and accepted limitations. A stopping-point or blocked-run report also includes the ledger accumulated so far. Passing deterministic checks alone never establishes release readiness or external integration success.
