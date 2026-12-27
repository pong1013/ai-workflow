---
name: fast-workflow
description: Run a single-repository change through Grill, one Execution Plan Gate, parallel implementation and quality, verification, review and one local commit. Use only when the user explicitly invokes $fast-workflow.
---

# Fast Workflow

Before loading the workflow contract, follow the shared [Run version binding](../ai-workflow/references/version-lifecycle.md#bind-one-complete-version-to-a-run). Use [the Run version helper](../ai-workflow/scripts/run_version.py) with controller `fast-workflow`. For a new Run, pass `--repository <owner/repo>` for the single verified target to select its compatible complete package. For continuation or Resume select the exact recorded retained package. Keep the unchanged `workflowVersion` and controller identity in the Run envelope/checkpoint. Unknown, missing or drifted required resources block before mutation. Use the returned retained controller and its package root for all subsequent instructions, helpers and Skills, never the mutable live Skill directory.

Read the [state machine](references/state-machine.json). Follow the ordered success path through `complete`. From any active state, enter `exception` on a blocker. Only this controller evaluates evidence, holds approvals and changes state. Never create or change issues, push, open a PR, merge or deliver remotely. Stop at one local commit.

Resolve mappings relative to this Skill. Require the exact [shared harness](../ai-workflow/references/harness.md), [preflight](../ai-workflow/references/preflight.md), [Fast project resolver](scripts/resolve_fast.py) and registered stage Skills. Require the registered `projectPolicy.helper`, the shared [project policy discovery](../setup-matt-pocock-skills/scripts/discover_project_policy.py), as read-only evidence. Require `homePermissionPolicy.helper`, `sharedGuard` and `configurationCheck` from the selected retained package, and the registered [checkpoint procedure](../ai-workflow/references/checkpoints.md) and [retry helper](../ai-workflow/scripts/retry_state.py). Require the registered `verificationPolicy.helper` to resolve to the [shared evidence helper](../ai-workflow/scripts/verification_evidence.py). Stop before mutation on missing or substituted resources. Load each method by name at its stage. Report current state, evidence and next action in each reply.

## Selected target and permission checks

Retain the exact JSON emitted by the registered Fast project resolver, including
its `projectPolicies` evidence keyed by verified repository identity and its separate
launch identity. The resolver uses the same policy discovery as Full for the
authorized launch, selected ancestry and target. Legacy evidence remains readable for recovery and migration. For a new Run,
apply the shared preflight compatibility gate to its selected development
repository. Retire a legacy Project Contract through separately approved
migration before new development there. Compatible projects need only their
reviewed AGENTS policy and existing shared Setup.
Use the selected target's discovered complete verification, focused checks and
project restrictions. Treat source hashes, observed commands and identity as
read-only evidence; they never authorize operations. Missing, contradictory or
changed policy evidence blocks the affected operation until reviewed. An
existing legacy helper result without the policy map does not supply an
AGENTS-only controller's required policy evidence. For standalone execution omit the target selector. For a Home
launch, use one explicit registered alias or nested alias path and retain it
unchanged throughout the Execution Plan and resume. Read only the relevant
authorized route. The Fast permission guard adapts that single fixed selection
to the same live Home permission evidence as Full Workflow:

```bash
python3 -B <fast-workflow-skill>/scripts/permission_guard.py <launch-root> <resolver-result.json> \
  --target project/api --operation read-repository
```

Omit `--target` for a standalone repository. Use the operation names in
`homePermissionPolicy.operations`. A reference to another registered repository
requires an explicit selector and a separate read-only check:

```bash
python3 -B <fast-workflow-skill>/scripts/permission_guard.py <launch-root> <resolver-result.json> \
  --target project/api --operation read-context --context-selector shared/web
```

A context remains read-only even if its governing decision is Full. Never use
it for tests, a checkpoint, an alternate writable checkout, a branch, a commit
or tracker access. If implementation needs a second writable repository or
cross-project execution, stop and propose a separate `$ai-workflow` run.
Obtain that workflow's own approvals; the Fast Execution Plan does not
transfer authority.

Before presenting the Execution Plan, run `check-execution-plan` and check
the specific planned operations. Fast requires the ability to finish its one
reviewed local commit, so Read and Write cannot start the implementation even
if the underlying Write policy permits ordinary writes and approved tests.
Develop and Full may proceed subject to the existing plan authority and actual
host capability. A blocked decision, drift, missing derived route grant or
unavailable required host capability enters the existing Exception procedure
before the affected operation. Permission repairs require their own explicit
Setup preview and approval. No automatic permission or configuration expansion.

Recheck allowed operations immediately before actual effects and on resume. Recheck the retained project policy against live source evidence and
use the verified actual workspace policy. Approved branch or worktree changes do
not authorize changed policy contents. For an existing linked worktree supply `--workspace-root <canonical-root>` to
verify that it is registered to the selected repository; still validate its
exact branch, approved path, tip, baseline and actual host permission.
For a planned branch or worktree creation verify the exact proposed path
through the existing Execution Plan and current host restrictions. For
`write-run-checkpoint` also supply
`--checkpoint-path .agents/runs/<feature-id>.json` in the approved target
workspace. A managed primary target requires a separately preview-approved
`--allow-target-checkpoint <verified-selector>` local grant for its exact
registered ignored directory; Setup does not write in that target. If needed,
the existing Execution Plan must cover exact directory creation. The grant
does not extend to linked worktree paths. Add `--tool <name>` and `--network-domain <host>` for explicitly
controlled tools or planned network-dependent tests. These checks never permit
remote tracker operations, push or PR creation.

Retain the target and selector, operation, current policy/configuration
diagnostic, registered root, actual workspace, effective status and reasons
with the plan's evidence. A matched configuration with unverified effective
status is a policy/configuration check only. Establish any required current
host capability non-destructively under existing authority; never probe writes
in Read or Deny repositories or infer access to a new worktree. A decision or
configuration observation grants no approval. The same existing Execution Plan
Gate covers the exact workspace, scoped worker work, verification and one local
commit.

## Preflight and Grill (read-only)

1. Apply the shared preflight, including Setup compatibility, standalone or Home resolution and shared harness project policy discovery. Record launch and target identities separately. Use the resolved target root for all work and run `read-repository`. Other repositories are explicit read-only context and require `read-context` checks. If writes across repositories or cross-project execution are required, stop and ask whether to switch to `$ai-workflow`. Carry no authority across workflows.
2. Invoke the full [$grill-with-docs](../grill-with-docs/SKILL.md) with read-only authority. Apply both `$grilling` and `$domain-modeling`. Resolve facts from evidence, ask one consequential question per reply until the frontier is empty, and allow zero questions. Preview settled glossary or ADR changes for inclusion in the plan. Defer every write, including knowledge, checkpoints and branch changes. Answers never authorize execution.

## Execution Plan Gate

Use harness Workspace inspection. Recheck the selected target, `check-execution-plan` and each required planned capability before presenting one exact plan containing

- launch root, exact selected alias path when applicable, target root and repository identity, separately listed read-only context, base SHA, baseline, branch name, worktree path and precise create, switch or reuse operations compliant with project restrictions
- behavior, exclusions, affected paths or hunks, previewed knowledge changes, acceptance criteria, agreed test seams, focused checks, discovered complete verification command, exact project policy evidence and applicable restrictions
- disjoint worker assignments, parallel launch, in-scope fixes and rechecks, independent review and one controller-only local commit conditional on success.

Wait for explicit approval of the entire displayed plan. Record its version and approval source. A refusal, partial answer or edited plan grants no execution. Remain read-only until the exact plan is approved. No separate workspace or commit approval is needed within that grant.

## Execute the approved plan

1. **Workspace.** Re-resolve identity and check policy, baseline and approval before writes. Check `create-or-switch-branch` or `create-or-switch-worktree` as applicable before each operation, and `configure-checkpoint-ignore` before that exact approved ignore rule change. Perform only the approved operations. Confirm the actual branch, worktree, setup and starting commit and capture the working baseline. Preserve unrelated work. Record each owned mutation with source, path, hunk and before/after hashes. Once the approved workspace is established, check `write-run-checkpoint` for the exact ignored path and save the Fast Workflow checkpoint under the shared procedure. Record the exact approved plan, selected policy evidence and live baseline, not credentials.
2. **Parallel work.** Check `write-repository` and `write-project-knowledge` as applicable for the assigned primary checkout, and `test-repository` before test execution. Apply harness Workers. Apply the shared bounded retry procedure in the fast scope, including recording the active round before dispatch. Launch a fresh Implementation Agent and Quality Agent concurrently before waiting for either. Wait for two available slots if needed. Implementation loads [$implement](../implement/SKILL.md) then [$tdd](../tdd/SKILL.md) using the plan as the approved specification. Quality derives independent acceptance tests. Use design-only handoff for overlaps. Both workers run focused checks only and return their evidence. Workers never stage or commit.
3. **Verification.** Join both reports and reconcile the combined live diff against ownership, baseline and mutation history. The controller alone applies [shared verification](../ai-workflow/references/harness.md#verification) to the joined result. Run the discovered complete verification command once on a fresh candidate. Reuse a validated same-Run pass for unchanged inputs and apply the Changeset preview rule when applicable. Recheck `test-repository` against the selected workspace and planned tools/domains before each execution. Record the decision, commands, results and diff identity.
4. **Review.** Recheck `read-repository` against the verified workspace and have Quality invoke read-only [$code-review](../code-review/SKILL.md) in pre-commit mode on that same diff. Supply the approved Execution Plan directly as the originating specification and the baseline SHA as fixed point. Include owned untracked files. Require independent Standards and Spec passes, including independent reviewers for Quality-authored tests. Missing, skipped or self-approved evidence blocks acceptance.
5. **Local commit.** Recheck target, plan approval, policy, baseline and verified diff. Recheck `stage-local-commit` immediately before exact staging and `commit-local` immediately before the one local commit. Apply harness Git as controller only. Confirm HEAD advanced by one commit with the expected parent and reviewed changes. Report SHA, scope, checks, both review outcomes and preserved unrelated changes. Finish immediately.

Recheck affected operation permissions before retries and fixes, and the exact ignored checkpoint path before persisting evidence. Close and persist each round with its separate exact checks, both review outcomes, mutation evidence and next action. Return actionable in-scope failures to their assigned owners only when the shared retry helper permits it. Record findings and fixes. After a repair, join the reports again, rerun affected focused checks and return to Verification and Review. If the complete evidence is invalid, run the required checks on the new candidate. Never repeat an uncertain commit. At the Exception Gate stop on scope expansion, new decisions, unsafe drift, missing evidence or repeated failure without progress or exhaustion of three automatic retries. Explain the blocker and options. Require a newly approved plan for changed scope. Any second writable repository requires stopping this workflow.

## Pause and resume

On a natural-language pause or interruption, preserve the checkpoint, active round and all verified evidence and record actual checkpoint activity under the shared procedure. Refuse continuation or reconstruction of a checkpoint marked `cancelled`, preserving its saved stage and historical evidence. On explicit resume, read the shared checkpoint procedure before any write; recover the same approved execution plan, explicit selected alias and one target, branch, exact baseline, ownership and mutations. Revalidate every item, the retained project policy evidence, the selected route and required remaining operation permissions against live evidence, including `check-execution-plan`, the exact worktree, checkpoint and commit scope. Revalidate the retry history. For pending verification, return to Verification with the original Run identity and live evidence. Handoff and Resume alone do not invalidate a complete pass. An additional read-only reference cannot change the selected target; never silently swap aliases, repositories or worktrees. A resume can reuse current-task approval only when it covers the unchanged exact plan and workspace. Otherwise enter `resume-gate` and present the exact remaining local execution scope and commit authority for approval. Changed scope requires a fresh Execution Plan Gate; missing evidence or unresolved drift enters Exception. Never turn a missing checkpoint into permission to start or recommit. Fast Workflow reconstructs only from independently recoverable local plan and Git evidence, without consulting an issue tracker. A commit whose result is uncertain must be verified against the intended reviewed diff and original parent before resuming. A successfully delivered local commit ends the run.
