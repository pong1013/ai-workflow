---
name: fast-workflow
description: Run a single-repository change through Grill, one Execution Plan Gate, parallel implementation and quality, verification, review and one local commit. Use only when the user explicitly invokes $fast-workflow.
---

# Fast Workflow

Read the [state machine](references/state-machine.json). Follow the ordered success path through `complete`. From any active state, enter `exception` on a blocker. Only this controller evaluates evidence, holds approvals and changes state. Never create or change issues, push, open a PR, merge or deliver remotely. Stop at one local commit.

Resolve mappings relative to this Skill. Require the exact [shared harness](../ai-workflow/references/harness.md), [preflight](../ai-workflow/references/preflight.md), [project resolver](../setup-matt-pocock-skills/scripts/resolve_project.py) and registered stage Skills. Require the registered [checkpoint procedure](../ai-workflow/references/checkpoints.md) and [retry helper](../ai-workflow/scripts/retry_state.py). Stop before mutation on missing or substituted resources. Load each method by name at its stage. Report current state, evidence and next action in each reply.

## Preflight and Grill (read-only)

1. Apply the shared preflight, including Setup compatibility, standalone or Home resolution and harness Contract discovery. Record launch and target identities separately. Use the resolved target root for all work. Other repositories are read-only context. If writes across repositories or cross-project execution are required, stop and ask whether to switch to `$ai-workflow`. Carry no authority across workflows.
2. Invoke the full [$grill-with-docs](../grill-with-docs/SKILL.md) with read-only authority. Apply both `$grilling` and `$domain-modeling`. Resolve facts from evidence, ask one consequential question per reply until the frontier is empty, and allow zero questions. Preview settled glossary or ADR changes for inclusion in the plan. Defer every write, including knowledge, checkpoints and branch changes. Answers never authorize execution.

## Execution Plan Gate

Use harness Workspace inspection. Present one exact plan containing

- target root and repository identity, base SHA, baseline, branch name, worktree path and precise create, switch or reuse operations compliant with project restrictions
- behavior, exclusions, affected paths or hunks, previewed knowledge changes, acceptance criteria, agreed test seams, focused checks and complete Contract verification command
- disjoint worker assignments, parallel launch, in-scope fixes and rechecks, independent review and one controller-only local commit conditional on success.

Wait for explicit approval of the entire displayed plan. Record its version and approval source. A refusal, partial answer or edited plan grants no execution. Remain read-only until the exact plan is approved. No separate workspace or commit approval is needed within that grant.

## Execute the approved plan

1. **Workspace.** Re-resolve identity and check policy, baseline and approval before writes. Perform only the approved operations. Confirm the actual branch, worktree, setup and starting commit and capture the working baseline. Preserve unrelated work. Record each owned mutation with source, path, hunk and before/after hashes. Once the approved workspace is established, save the Fast Workflow checkpoint under the shared procedure. Record the approved plan and live baseline, not credentials.
2. **Parallel work.** Apply harness Workers. Apply the shared bounded retry procedure in the fast scope, including recording the active round before dispatch. Launch a fresh Implementation Agent and Quality Agent concurrently before waiting for either. Wait for two available slots if needed. Implementation loads [$implement](../implement/SKILL.md) then [$tdd](../tdd/SKILL.md) using the plan as the approved specification. Quality derives independent acceptance tests. Use design-only handoff for overlaps. Workers never stage or commit.
3. **Verification.** Join both reports and reconcile the combined live diff against ownership, baseline and mutation history. Apply harness Verification on the final combined work. Require the complete Contract command to pass. Preserve commands, results and diff identity.
4. **Review.** Have Quality invoke read-only [$code-review](../code-review/SKILL.md) in pre-commit mode on that same diff. Supply the approved Execution Plan directly as the originating specification and the baseline SHA as fixed point. Include owned untracked files. Require independent Standards and Spec passes, including independent reviewers for Quality-authored tests. Missing, skipped or self-approved evidence blocks acceptance.
5. **Local commit.** Recheck target, plan approval, policy, baseline and verified diff. Apply harness Git as controller only. Confirm HEAD advanced by one commit with the expected parent and reviewed changes. Report SHA, scope, checks, both review outcomes and preserved unrelated changes. Finish immediately.

Close and persist each round with its separate exact checks, both review outcomes, mutation evidence and next action. Return actionable in-scope failures to their assigned owners only when the shared retry helper permits it. Record findings and fixes, invalidate stale passes and repeat combined verification and review. Never repeat an uncertain commit. At the Exception Gate stop on scope expansion, new decisions, unsafe drift, missing evidence or repeated failure without progress or exhaustion of three automatic retries. Explain the blocker and options. Require a newly approved plan for changed scope. Any second writable repository requires stopping this workflow.

## Pause and resume

On a natural-language pause or interruption, preserve the checkpoint, active round and all verified evidence. On explicit resume, read the shared checkpoint procedure before any write; recover the same approved execution plan, one target, branch, exact baseline, ownership and mutations. Revalidate every item and the retry history against live evidence. A resume can reuse current-task approval only when it covers the unchanged exact plan and workspace. Otherwise enter `resume-gate` and present the exact remaining local execution scope and commit authority for approval. Changed scope requires a fresh Execution Plan Gate; missing evidence or unresolved drift enters Exception. Never turn a missing checkpoint into permission to start or recommit. Fast Workflow reconstructs only from independently recoverable local plan and Git evidence, without consulting an issue tracker. A commit whose result is uncertain must be verified against the intended reviewed diff and original parent before resuming. A successfully delivered local commit ends the run.
