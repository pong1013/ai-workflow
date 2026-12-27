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
migration, selection or approval arguments. It enumerates each declared direct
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

After recursive inventory, prepare the selection for all eligible descendants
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
repair assets can be updated automatically. A custom file, stale branch,
unknown history or missing draft blocks that repository. Resolve any further
project-specific policy requirements separately before including it.

Disclose `groups` and `blocked`, collect missing permissions together and never
enter denied paths. For `no-pr`, report unresolved items and skip the Gate.
For `approval-required`, present every proposed checkout, base and SHA, branch,
exact diff and file hashes, policy review, verification command, PR title/body,
method and operation list. Independently check applicable Home guards and live
capabilities. Request **one explicit approval** for the entire displayed batch.
Repeat the same command with `--approval <approval.json>` containing `planHash`
and `reference` to that exact user message. Require `approved` and independently
verify the reference. A digest alone grants no authority. Any pre-execution
drift requires a new preview. Record the bound batch for later per-repository
read-back. The standalone migration flow below retains its own narrower grants.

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
