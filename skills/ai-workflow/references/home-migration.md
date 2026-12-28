# Home repository migration coordination

After a [reviewed Workflow update](../../update-ai-workflow/SKILL.md) identifies required repository migration, explicitly choose the Root Home or Project Home from which to manage the affected repositories. A Project Home can manage its own repository and its selected children without requiring a Root Home session. This is a separate repair procedure, using [single-repository migration](project-migration.md) for each repository. A compatible upgrade needs no repository edits.

## Recursive release inventory

After the approved product release returns `activation-verified`, the retained
controller rechecks `batchHash`, `releaseId` and the activated package against
the verified release checkout. Run the registered read-only comparison from
that exact clean checkout, which supplies both the released Setup rules and
the GitHub Actions file. Do not switch the controlling Run version.

```bash
python3 -B <verified-release>/skills/ai-workflow/scripts/home_migration.py <authorized-launch-home> --inventory
```

Use the registered launch Home and its existing route grants. Without a known
authorized Home, report the inventory as pending. This mode never accepts
migration, selection or approval arguments. It checks the launch Home itself once as `.` (Root Home or Project Home),
then reports each declared direct
child and expands readable Project Homes using their own decisions. Never
search neighboring directories. Denied or locally unenrolled children are
reported by selector without reading their contents. A blocked Home leaves its
subtree uninspected. A matched policy still requires actual host capability.

Keep the report with the release identity. Each verified row binds its exact
selector, canonical checkout, repository, read route and source hashes. Compare
the legacy Contract, recognized tracker migrations, project verification policy,
and both issue-repair assets. A path difference calls for review, never blind
replacement of a customized file. Include the project's own restrictions and
any additional approved policy changes in the later plan. Use `groups` to:

- Skip `compatible` rows with no required change, including Skills-only updates.
- Pass only `needs-migration` selectors and their `differences` to preview.
  Revalidate the route, source hashes, Run dependencies and requested operation
  permissions before preparing or applying changes.
- Collect `permission` requests together, including lower access levels on
  repositories needing delivery. Do not raise permissions automatically.
- Report `conflict` (including cycles, duplicate identities, unsafe paths or
  ambiguous policy) and `unknown` (unresolved checkouts) separately. Do not
  propose writes for either group. Continue independent verified scopes.

The inventory grants no write, PR or merge authority. The default manual
migration flow below continues to require explicit selectors.

## Release batch preview

After recursive inventory, prepare the selection for all eligible repositories,
including `.` when the launch Home needs changes. Do not omit an unselected
Home from the blocked report. A self-managed Home has no parent grant.
Check its own live tool and network policy, actual workspace capabilities
and repository approval rules for delivery and recovery. Keep the same
batch approval requirement for the launch Home and eligible descendants
in this same conversation. Skip the product repository. Use the complete clean
release checkout verified by the controller. The registered
[read-only planner](../scripts/downstream_plan.py) repeats publication and
activation checks, inventory and Run dependency checks without installing,
changing a checkout or calling GitHub.

```bash
python3 -B <verified-release>/skills/ai-workflow/scripts/downstream_plan.py <launch-home> \
  --observation <product-activation-observation.json> --codex-home <approved-user-home> \
  --selection <selection.json>
```

Use the original [activation observation](product-release.md#same-session-activation).
Build the selector map from the verified routes. Confirm the default branch,
base tip, allowed merge method and remote identity with live evidence. Resolve
branch naming from project policy. For example:

```json
{
  "project/api": {
    "base": "main",
    "branch": "update/workflow-0.4.0",
    "method": "squash",
    "dependencyReview": "current linked worktree and ancestor Run review reference"
  }
}
```

For each legacy Contract supply the existing reviewed `agentsFile`, `reviewFile`
and, when the tracker needs updating, `trackerFile` in that entry. Use the
[single-repository procedure](project-migration.md) for exact dispositions,
approved temporary draft paths and active Run checks. Preserve custom policy,
navigation, identity and verification. The batch may retire a Contract only
with its validated replacement. Native policies keep their own instructions.
Only recognized generated tracker rules and missing or proven prior-release
repair assets can be updated automatically. Compare existing files against
the exact retained package source in the target's verified `previousVersion`.
Use the global previous version only for targets without a repository pin.
An invalid pin, custom file, stale branch,
unknown history or missing draft blocks that repository. Resolve any further
project-specific policy requirements separately before including it.

Disclose `groups` and `blocked`, collect missing permissions together and never
enter denied paths. For `no-pr`, report unresolved items and skip the Gate.
For `approval-required`, present every proposed checkout, base and SHA, branch,
exact diff and file hashes, policy review, verification command, PR title/body,
method and operation list. Include any dependent selector's `requires`
array of prerequisite selectors in its selection entry. Review the verified
USER home, prior binding, restore scope and three-retry limit with this plan. Independently check applicable Home guards and live
capabilities. Request **one explicit approval** for the entire displayed batch.
Repeat the same command with `--approval <approval.json>` containing `planHash`
and `reference` to that exact user message. Require `approved` and independently
verify the reference. A digest alone grants no authority. Any pre-execution
drift requires a new preview. Record the bound batch for later per-repository
read-back. The standalone migration flow below retains its own narrower grants.

## Approved batch delivery

Only the above post-release batch uses this protocol. Keep the original
`approved` output immutable. Resolve its reference and hash independently to
the actual user message and exact disclosed plan. Recheck publication,
activation, source, permissions and the selected repos before execution.
Recompute the preview before the first mutation. Never generate a fresh
approval from a receipt. Keep observations and approval in trusted local
storage outside the descendants. Do not load inputs supplied by PR authors.

Run this [step helper](../scripts/downstream_delivery.py) from the same
verified release checkout before and after each action:

```bash
python3 -B <verified-release>/skills/ai-workflow/scripts/downstream_delivery.py \
  <approved.json> <live.json> --plan-hash <approved-hash>
```

Supply a JSON map keyed by selector. Each observation contains the verified
`repository`, current default branch SHA `baseTip`, remote `branchTip`,
`pullRequest`, `verification` and `complete: true`. Use null for confirmed
absences only. Require live fetch and push identity, account permissions,
default branch and enabled merge policy. Read exact remote refs with
`git ls-remote`, list all PR states for the repository, base and head with
`gh api --paginate` and read each recorded PR by number. Reject ambiguity,
incomplete reads, unknown checks and missing prior successes. Never recreate
an effect whose receipt conflicts with observed state.

For each independent target, compare every action against the pinned row,
its repository instructions, ownership, Session and current operation guard.
Recheck tool and domain decisions before each actual effect, including tools
used by verification. Stop the affected scope on denial, unknown authority
or drift. Keep unrelated work intact. Execute only the exact returned
argument vector in that repo without shell interpolation. No force pushes,
admin bypass or inferred permissions. Save attempted effects, results and
read-back in the Run ledger by plan hash and selector.

1. `create-branch` creates the approved branch at the confirmed tip.
   At `apply`, back up approved original bytes outside the repo, then append
   `--apply-files <selector>` to the same helper command. Only that flag
   permits file changes. Recheck each hash, record exact provenance and
   re-observe after partial writes. No unrelated paths may change.
2. At `verify` run the already reviewed complete verification command from
   the independently discovered project policy. Never execute arbitrary
   observation text. Independently review the resulting exact diff and both
   controllers' Setup compatibility. Record `verification` containing
   `planHash`, `repository`, `command`, `outcome: "pass"`, `reviewed: true` and
   `evidence` referencing that exact run. Recheck it on Resume. Follow
   `stage`, `commit`, `push` and `create-pr` one verified action at a time.
3. Record PR `repository`, `headRepository`, `base`, `branch`, `tip`, `number`,
   `title`, `body`, `draft`, `state` (OPEN or MERGED), `method`, `checks`
   (passed, pending, not-configured or failed), `reviews` (approved, pending
   or not-required) and boolean `mergeable`. Use the same live CI and review
   evidence as [automatic delivery](delivery.md), pinned to the exact head.
   Wait at `wait-for-checks`. Before `merge`, recheck policy, checks and SHA.
   After merge confirm the actual method, integration of the exact approved
   files, `mergeCommit` and `resultVerified: true`. If the base advanced,
   require `onBase: true` proven by ancestry.
4. Keep `blocked` results with reasons, continue independent targets and
   report each verified merge. Preserve completed receipts before switching
   back to the original clean local base. Under existing workspace authority
   fetch the confirmed base and fast-forward only after verifying no local
   drift or unrelated commits. Otherwise leave it for explicit resolution.
   On Resume revalidate completed receipts against GitHub separately and
   skip those selectors. Never create a second branch or PR for a completed
   migration. No batch approval extends to unrelated feature delivery.

## Local recovery

Keep an append-only failure ledger and verified receipts with the checkpoint
outside the target repositories. Start the ledger with the approved
`planHash` and an empty `attempts` object. On failure or Resume, reconcile
the exact approval and all live observations as above. Use the registered
[recovery helper](../scripts/downstream_recovery.py) before any further step.

```bash
python3 -B <verified-release>/skills/ai-workflow/scripts/downstream_recovery.py \
  <approved.json> <live.json> <history.json> --plan-hash <approved-hash>
```

Each `attempts` key is a selector. Append one record per failed attempt,
starting at zero, for example
`{"attempt":0,"outcome":"failed","repairable":true,"evidence":"test-log-1"}`.
Reconcile each reference and consumed attempt against the mutation ledger.
Missing or inconsistent history blocks retry. Never reset the budget on
Resume. Only mark failures repairable inside the approved plan and existing
permissions. Preserve failed verification receipts with `outcome: "fail"`
and their exact command, repository, plan hash and evidence.

- Continue independent selectors. Leave dependents `paused` until prerequisites
  are complete. Revalidate completed PR receipts even on the clean base.
  Never repeat their writes. For `retry` or `repair`, execute only the
  returned step after fresh guards. Re-run verification and review before
  advancing. Allow at most three retries after the initial failure.
- For failed GitHub Actions checks, verify the latest completed failed run
  against the approved PR and head. Supply a top-level `failedRun` in that
  selector's observation with `repository`, `tip`, PR `number`, numeric run
  `id` and `evidence` identifying the exact run attempt. At `failed-checks`,
  record that same evidence in the failure ledger. Allow `repairable: true`
  only for a confirmed transient failure with permission to rerun failed
  jobs. Verify the run, attempt, head, checks, reviews and Actions permission
  again before executing the returned `retry` step `rerun-failed`. Record
  dispatch before waiting for fresh results. On Resume never dispatch again
  for the same attempt. Wait for pending checks and record a new failure
  only after a new attempt fails. Block unknown runs and changed identities.
- On permanent failure or exhaustion, compare the approved original and
  candidate with backups. At `restore`, append `--restore-files <selector>`
  to restore only exact unstaged owned files. At `return-to-base` verify the
  workspace and branch guard, run the returned switch, archive old verification,
  refresh observations and confirm `retained`. Preserve staged or committed
  candidates at `restore-review`. Stop for scoped recovery of blocked states,
  changed files, denied access or uncertain ownership. Never reset or force.
- If a verified merge fails a subsequent check, supply `postMerge` with
  `commit`, `outcome: "failed"` and `evidence`. For `rollback-pr` present a
  separate reviewed revert PR plan referencing the original PR and merge SHA.
  Require explicit approval. From a clean current base verify all affected
  paths still match the approved result. Restore just those paths from
  `restoreFrom` on a new branch. Require verification, review, checks and
  authorized delivery. Preserve history and every other repository.
  After read-back on the clean base, keep the original PR and add `rollback`
  with `repository`, `base`, `number`, `originalPR` (number), `originalCommit`,
  `mergeCommit`, `state: "MERGED"`, `approved: true`, `verified: true` and
  `evidence` for the exact approval, PR, checks, restored diff and integration.
- Before releasing new Runs for a target, verify its compatibility and
  reconcile prior bindings against trusted evidence. Append
  `--save-bindings <approved-codex-home>` to record the verified previous
  package for `retained` targets under the installer lock. This preserves any
  earlier pin and removes only a verified `complete` target's pin. Confirm
  both [Run selectors](version-lifecycle.md#bind-one-complete-version-to-a-run)
  read back the expected package. Preserve the original Run's own binding.
  Leave unresolved targets blocked until separately reconciled.

Report per repository the outcome, attempts, verification, PRs and SHAs,
restored settings, selected version, blockers and next safe step. Preserve
partial status until every requested result is independently verified.

## Discover authorized scope

Start with the exact launch checkout and current Session authority. Run the read-only coordinator from the current Workflow package:

```bash
python3 -B <ai-workflow-skill>/scripts/home_migration.py <launch-home>
```

This lists the launch Home's direct registered selectors, declared repository identities and permission decisions. It reads the launch Home and does not enter its children. Choose the exact aliases to inspect with the user. Use `.` for the launch repository itself. A nested selection such as `product/backend` traverses only its explicit ancestors with the existing Home resolver and runtime permission check. A selected readable Project Home also reports the declarations of its immediate children; select those separately if their migration is in scope. An absent, Deny or mismatched permission decision never permits visiting that repository. The migration route check verifies repository identity, Git metadata and permission evidence independently of obsolete Setup rules, so those rules can be repaired through the normal migration preview. A conflicting permission manifest or local profile blocks affected operations until separately repaired using the existing permission Setup. Never automatically grant access to or traverse unselected children.

Create a local selection JSON file outside affected repositories. For an initial read-only inventory, each chosen selector may have an empty object. To prepare exact previews, follow the per-project AI review and use entries such as these:

```json
{
  "product/backend": {
    "agentsFile": "/tmp/backend-AGENTS.md",
    "reviewFile": "/tmp/backend-review.json",
    "dependencyReview": "reviewed backend dependency inventory"
  },
  "product/frontend": {},
  ".": {
    "agentsFile": "/tmp/home-AGENTS.md",
    "reviewFile": "/tmp/home-review.json",
    "dependencyReview": "reviewed Home dependency inventory"
  }
}
```

Supply `trackerFile` only for an intentional reviewed tracker rewrite. All draft and review paths must reside in authorized local temporary storage outside the managed repositories; never point them at project files to bypass a Home decision. Each draft path identifies a separate local file, and each dependency review refers to a current reviewed inventory for that repository. Include the linked Git worktrees and all potentially relevant Run dependencies, including uncheckpointed tasks, in this review. The coordinator automatically checks the selected repository's linked worktrees and verified route ancestors. Confirm actual read authority for those locations before supplying the reference. If a relevant checkpoint may reside in another Home outside the verified route, leave the migration delayed until its dependency and authority can be established independently. Use the single-repository procedure to include an independently authorized external Home checkpoint root when necessary. A direct Project Home session must also account for potentially relevant Root Home Runs. Never supply a dependency confirmation for incomplete or unknown inventory.

```bash
python3 -B <ai-workflow-skill>/scripts/home_migration.py <launch-home> \
  --selection <reviewed-selection.json>
```

Read each independent result and its reasons:

- `compatible` — shared Setup and AGENTS-only project policy validate. No migration is necessary, even if the repository is read-only.
- `needs-migration` — the repository retains a legacy Contract; prepare and review the exact drafts if absent. A complete result contains the full diff, disposition evidence, old and projected project policy, checkpoint inventory and repository-specific `approvalToken`.
- `delayed` — dependency review is absent, a live or unresolved Run depends on the repository, or relevant dependency evidence is unavailable. The report still indicates migration is needed if the legacy policy was discovered.
- `denied` — the selected route or write operation is disallowed by the recorded permission decision. A readable repository may still have a legacy Contract requiring migration. A denied checkout itself is never opened.
- `conflict` — repository identity, drifted configuration, incompatible Setup, incomplete review or other contradictory evidence blocks that individual migration. Resolve with the appropriate existing repair/permission process.

The report is not proof of effective host permissions. Revalidate actual Session capabilities, protected paths and authorized workspace for every affected repository. The launch Home has no governing ancestor decision in its own Session and still needs actual host access and existing approvals. A generated Home profile normally restricts its tracked files to reads. Selecting the launch repository does not grant local writes. Do not run read or write operations where actual authority is unavailable. Verify that the planned write scope is limited to the exact files and checkout in the per-project preview.

## Preview, approve and apply each repository

Present the complete previews together for convenient comparison, and request an independent decision for each repository. Approval of one diff does not apply to another. Use the same selection file with approval tokens for only the chosen subset:

```bash
python3 -B <ai-workflow-skill>/scripts/home_migration.py <launch-home> \
  --selection <reviewed-selection.json> --apply --confirmed \
  --approve product/backend <approved-backend-token> \
  --approve . <approved-home-token>
```

The coordinator skips entries without tokens and reports them as `unapproved`. The repository's token binds the exact migration plan to the selected route, selector, checkout and repository identity. Rechecked permissions and dependency evidence must still support the changes. A stale token, drift, denied authority or failed migration is reported individually; continue independently authorized work in the other repositories. The single-repository helper provides backup and recovery, validates the migrated shared policy, and reports any restoration failure. Retrying a compatible repository is a no-op. Reassess an unresolved repository and obtain a fresh preview/approval when its evidence changes. Do not automatically change permissions, navigation, checkpoints or Run version bindings.

For each applied repository, independently verify both Workflow controllers can consume the shared AGENTS-only policy, run the project's complete verification under actual test authority and review the exact diff. Record the evidence and any failure per repository. The coordinator does not execute project tests or grant delivery authority. Its `applied` result means the single-repository migration's shared Setup/policy checks passed. Use the existing Workspace and scope approval, independent verification/review and Commit authority before staging or committing. Use the applicable per-repository Push and PR approval flows with the exact repository, branch and diff; existing Home permission levels and remote tool checks still apply. No migration approval authorizes a push, PR creation or merge. Leave all migration PRs to the user for merge. A delayed, denied or failed migration does not require otherwise compatible repositories to suspend unrelated development; keep that individual affected repository on the appropriate repair or deferred path.

For repairs after a verified global rollback, use [reverse Migration](reverse-migration.md) with the same explicit Home scope and per-repository approval.
