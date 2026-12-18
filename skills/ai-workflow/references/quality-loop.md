# Ticket Workers and Quality Loop

Create exactly two top-level worker roles for each ticket. The read-only Merger Agent may advise on an evidenced integration conflict after both workers pause; it may not replace either worker.

## Ownership plan

Before delegation, assign disjoint paths or hunks and record them in the run envelope. Dispatch both top-level workers concurrently before awaiting either one.

Use the [shared worker procedure](harness.md#workers) with the ticket inputs below. Apply [shared verification](harness.md#verification) after both workers return and after each repair.

## Dispatch ready tickets

Resolve `schedulingPolicy.helper` from the installed controller and use this read-only command:

```bash
python3 <ai-workflow-skill>/scripts/schedule_tickets.py <snapshot.json>
```

Supply the approved-order graph from `$implement-spec` as `tickets`. Each entry has a unique canonical string `id` (repository-qualified when using multiple trackers), a canonical GitHub `repository` owner/name, `blockers` as ticket IDs, explicit boolean `workspaceReady` and `ownership` with implementation and quality lists of repository-relative write paths. For a cross-repository ticket replace the single `repository` and `ownership` fields with `ownershipByRepository`, an object keyed by canonical affected repository identity with implementation and quality path lists per repository. Keep `workspaceReady` false until all required ticket worktrees, read-only scopes and approvals are established. A conflict in any claimed repository prevents dispatch. Empty lists express no writes (including Quality patch/design-only). Use whole-file paths or conservative covering directories even if workers own separate hunks. Before providing paths independently verify actual target roots, normalize aliases, resolve symlinks and include generated/shared files or services in ownership planning. If a necessary write scope is unknown or workspace isolation cannot be established, mark the workspace unready and do not dispatch. The same physical checkout cannot serve concurrent independent ticket verification or commits, even with disjoint paths. Apply the [ticket workspace and integration procedure](workspace-and-contract.md#ticket-workspaces-and-integration) to establish each ticket checkout and retain verified Git evidence before setting workspaceReady.

Supply `completed` only for tickets whose passing verification/review and controller commits in changed repositories are proven in the current run and available to dependents. A genuinely verification-only ticket instead requires pinned, independently verified no-change scopes and acceptance evidence as described in the multi-repository procedure. Supply `active` for all tickets with outstanding work, including review, repairs and unintegrated owned changes. Hold their claims until that work is safely completed or explicitly resolved. Supply `availableSlots` from live harness capacity, excluding occupied controller, worker, reviewer and other agent slots. Unknown capacity requires resolving the environment before dispatch. Never infer capacity from a fixed ticket limit.

The result contains `dispatch` in approved order, `waiting` reasons (dependencies, workspace, ownership-conflict or capacity), and `remainingSlots`. Each selected ticket reserves two top-level slots and its write claims. A blocked earlier ticket does not prevent a later independent ticket from running. Before launch, revalidate authority, retry eligibility, identity, workspace and actual capacity, then reserve both roles and record ownership and attempt evidence in the checkpoint. Start each pair before awaiting either worker. A partial launch or changed capacity stops that reservation until live state is reconciled. The planner cannot grant authority, prove safety of an actual workspace, or launch agents.

Recompute the plan after capacity changes, ticket completion or prerequisite changes. Process joined workers, outstanding verification and reviews promptly, prioritizing needed independent review slots before admitting new pairs. If slots are occupied, wait for release and reassess. If no active work can release capacity and no eligible ticket can proceed, surface the missing capability or prerequisite through Exception. Do not count an unlaunched ticket as an attempt. Serialize controller commits and verify each against its own immutable ticket baseline and ownership. Never stage one ticket's changes with another.

Apply the existing ticket-work, ticket-quality and ticket-commit transitions independently to each active ticket, requiring the aggregate per-repository completion evidence described in [multi-repository execution](multi-repository.md#workspace-evidence-and-parallel-review). Keep the run in the execution phase until every approved ticket is accepted and its changed scopes committed/integrated or its declared no-change scopes proven; the all-done transition is unavailable while any ticket remains queued, unaccepted or active. A ticket needing new decisions enters Exception under the existing controller authority.

## Implementation Agent

Give the agent the approved parent specification, current ticket, agreed seams, repository instructions, Project Contract, path/hunk/hash baseline, current mutation-ledger view, and ownership. It invokes the adapted `$implement-spec` with the assigned ticket and uses `$tdd` directly, only within assigned ownership, runs focused checks, and returns mutations with their before/after identity, evidence, and blockers. It never commits, pushes, publishes tracker content, changes the specification, or approves its own work.

## Quality Agent

Give the agent the specification and ticket independently of implementation reasoning. It derives tests from the approved behavior and seams, records pre-implementation failing evidence when timing and isolation permit, and writes only Quality-owned files. After worker writes join, it verifies the combined ticket and invokes `$code-review` read-only against each nonempty owned diff from its ticket baseline. For verified no-change scopes it independently assesses the pinned unchanged revision, Contract checks and acceptance evidence and records the inapplicable diff-based review axes with reasons.

`$code-review` may use parallel Standards and Spec sub-reviewers internally. They are read-only review perspectives, not additional top-level writer roles. The Quality Agent must not claim independent review of tests it authored; report that limitation explicitly.

## Routing

- Maintain one append-only, run-wide round ledger in execution order. Open a ticket round when workers begin an implementation/quality attempt, including a retry, and close it after the joined work, checks, and read-only review are assessed. Open a feature round for each feature-wide verification/review attempt after ticket commits, including a retry after routed findings. Give each entry a monotonic global `sequence`, a `roundNumber` that starts at 1 and increments separately for each ticket or the feature-review scope, scope (`ticket` with issue ID or `feature`), and baseline or commit/diff identity. Never replace an entry with the latest result.
- Keep the round ledger distinct from the append-only mutation ledger. After each worker action, compare the reported paths/hunks with the actual diff and append one action-level mutation event per affected hunk. Require the previous event's `afterHash` to equal the next event's `beforeHash` for the same repository-qualified path/hunk chain. Use `ticket-owned` only for work inside the approved ticket; missing events, invalid categories, broken chains, or unexplained live changes block the round.
- For every round, record the required fields in `state-machine.json`'s `roundLedgerPolicy`: sequence; round number; scope; ticket ID (or `null` for a feature round); implementation changes (owned paths or hunks and a concise summary, or explicitly `no change`); checks; separate Standards and Spec review outcomes; and next action. Each check records its exact command or check name, outcome (`pass`, `fail`, or `not-applicable`), and evidence reference when available. Give every `not-applicable` outcome a reason, including an interrupted check that was not run. Review outcomes include findings or why review was not applicable. A failed or interrupted round is still an entry; never turn an unrun check into a pass by omission.
- Keep the ledger distinct from the latest actionable verification summary. A retry adds a new entry and links back to the failed round; preserve the earlier result. Before a ticket commit or feature pass, require a closed passing round for that scope and current diff. Show the relevant ledger entries when reporting progress, a stopping point, or an Exception, and include all entries at the Delivery Gate and in the final report.
- Production findings return to the Implementation Agent.
- Test defects or coverage gaps return to the Quality Agent.
- New public interfaces, shared abstractions, scope changes, or missing architecture enter the Exception Gate and return to Grill/specification when required. A stale integration candidate or actual conflict follows the [diagnosis and replacement procedure](workspace-and-contract.md#diagnose-stale-work-and-conflicts). Only existing approved intent and ownership may justify a repair; preserve old rounds and reverify the resolved diff.
- Re-run focused and complete verification, ownership checks, and read-only review after fixes.
- Apply the shared [bounded retry and checkpoint procedure](checkpoints.md#bounded-retry) before dispatching an initial or repair attempt. Each ticket has one initial attempt and at most three automatic retries. Stop when evidence does not materially advance or the limit is reached. Preserve attempts on resume.

## Ticket acceptance

A ticket passes only when acceptance criteria are covered, focused checks and complete Contract verification pass, no blocking Standards or Spec finding remains, and post-verification status contains no unexplained mutation. Only then may the controller create the ticket commit in each changed repository. A proven no-change repository needs no commit. If integration has moved during work, synchronize the uncommitted ticket branch to the current tip under its Workspace Gate authority, recheck ownership and rerun complete verification and both review axes before accepting. A locally committed but unintegrated ticket remains active and cannot satisfy a blocker.

After the final ticket acceptance (integrated commits for changed scopes or reviewed pinned no-change evidence), do not start feature review directly. Enter `configuration-reconciliation` and apply [configuration-reconciliation.md](configuration-reconciliation.md). Feature review begins only after the derived ledger view matches the live diff and the `configuration-reconciled` evidence resolves.
