# Complete Workflow installation and activation

The first version-managed installation can be performed from the reviewed
product checkout with `scripts/install_workflow.py`. This bootstrap is
independent of previously installed Workflow Skills. Use the explicit Codex
USER home and a local Git checkout of the exact approved source revision.

The default operation is read-only preview. It validates the tracked Skill
set, product version, state-machine dependencies and referenced resources
against the source commit, inventories the occupied Workflow destinations and
reports any conflict. The displayed `planHash` binds source identity, the
installation destination, prior provenance and occupied Workflow bytes.
Approval is an external user decision; the token is evidence of the exact
preview. Pass `--apply --plan-hash <approved-plan-hash>` only after approval.
The bootstrap recomputes the plan and rejects drift.

An existing installation with no version manifest needs independently
reviewed legacy provenance. Use `--legacy-source <prior-checkout>` on both
commands. All pre-existing Workflow Skill directories must match their
reviewed prior source. An unrecognized or customized Workflow Skill prevents
activation until its contents have been preserved and the conflict resolved.
Other Skill names remain untouched.

## Retained package and active state

Within the specified USER home:

- `workflow-versions/versions/<packageId>/` retains the complete product
  package, including the source version and commit, a file-hash manifest,
  all Skills and plugin metadata. The package ID binds source identity and
  complete package contents. Existing packages are verified before reuse.
- `workflow-versions/current.json` records the activated package. The live
  `skills/` Workflow directories must match its manifest. A current manifest
  with different live bytes is reported as drifted.
- `workflow-versions/backups/<id>/` preserves the previously occupied
  Workflow Skill directories and prior installation evidence. The apply
  result reports the backup path.
- `workflow-versions/install.lock/` prevents concurrent activation operations.
  An interruption or incomplete restoration leaves the lock and recovery
  artifacts for inspection; do not remove it while another activation runs.

The installer prepares the complete package, verifies all staged bytes,
moves the previously occupied Workflow directories to a recoverable backup,
verifies the backup, promotes the staged set, and compares the complete live
Skill set with the incoming manifest. The current manifest changes only
after successful verification. A caught backup or activation failure restores
the previous occupied directories and leaves the prior active manifest
unchanged. If restoration itself fails, preserve the reported recovery
paths and lock and resolve the failure before further Workflow use. The
installer does not attempt to recover arbitrary interruptions automatically.

Use `--status --codex-home <home>` to report the active version and commit or
an absent, unmanaged, drifted or interrupted installation. A successful
changed activation requires restarting Codex so future Sessions load the
newly installed files. A running Session is not proven to have reloaded
them. The package store retains complete resources for version binding by
later Workflow lifecycle operations.

Installing the Workflow package does not authorize or perform Repository
Setup or Migration. Project compatibility and Run version binding are
separate lifecycle procedures.

## Update a managed installation

Invoke [`$update-ai-workflow`](../../update-ai-workflow/SKILL.md) explicitly to
discover and review a stable published release. Its preview requires a local
checkout of the reviewed official release tag and exact commit. Activation uses
the existing complete installer and a separately reviewed update plan hash.
The helper verifies package provenance, preserves all retained packages and
creates a recoverable backup before replacement. Approval of activation never
covers Setup or Repository Migration. Review compatibility by authorized scope
and delay incompatible migration while an active or paused Run depends on the
repository. A required repair blocks new development in that repository through
the active package’s normal [preflight](preflight.md).

Only explicit updates collect eligible inactive Run reminders from independently
verified authorized checkpoint roots. The [update review](../../update-ai-workflow/SKILL.md#review-inactive-runs-during-an-update)
requires actual UTC recorded activity older than 30 days and verified version
identity. Keep paused and Cancel use independent checkpoint-only approvals;
Resume enters its existing retained controller's safety gate. A cancelled Run
retains its original binding and historical approval evidence. Check other Run
dependencies again after cancellation; this procedure does not remove versions.
SessionStart and routine release discovery never run the inactivity review. A separate approved retention review may reassess historical dependencies afterward.

## Roll back a managed installation

Invoke the explicit [rollback procedure](../../update-ai-workflow/SKILL.md#roll-back-to-the-previous-stable-release)
through `$update-ai-workflow`. Verify the previous published stable release's
complete official release history, exact tag and peeled commit independently.
Rollback requires the reviewed exact source and complete package resources.
The installer verifies a matching retained package or materializes an absent
package from the approved complete source. A conflicting retained package or
missing provenance or resources blocks activation. Verify the target release's
entire resource layout even if it predates the current installer.

Preview the exact target, installation and repository/Run impact, then obtain
explicit approval of the `rollbackPlanHash`. The installer uses the same lock,
verified prior backup, staged activation and failure recovery as an update.
After successful activation verify the resulting package and restart Codex.
Retain all packages and original Run bindings. If the restored version predates
version-aware lifecycle tooling, use its newer trusted retained helper for status
and the original retained controller and helper for an existing nonterminal bound Run. Preserve the most recent verified cancellation-aware Run version helper for initial checkpoint checks after rollback, before interpreting an older package or reconstructing from an artifact. Report this retained path in rollback guidance.
Repository policy and compatibility repair require independent review and approval;
rollback leaves all repository changes and user work in place.

## Review and prune retained packages

Use the current trusted [retention helper](../scripts/version_retention.py)
only as an explicitly requested lifecycle review or a separately approved
follow-up to an update. Keep all packages when the overall dependency scope
cannot be established. Review the official previous stable release history
and peeled commit using the [rollback provenance procedure](../../update-ai-workflow/SKILL.md#roll-back-to-the-previous-stable-release).
The previous package must be present and byte-for-byte verified against the exact reviewed previous release checkout before any prune is possible.

Independently review every potential dependency in the actual USER installation.
Include authorized canonical checkout and Home checkpoint roots, relevant
linked worktrees, existing tasks and workers, uncheckpointed envelopes, other
sessions using retained packages, and retained helper paths needed for Resume,
cancellation checks, rollback or repair. Obtain authority to read each selected
location. If the full scope cannot be established within that authority, record
the missing scope as unknown. Do not search unauthorized repositories or the
entire filesystem. Review all actual terminal states and cancellation evidence;
completed and cancelled checkpoints remain preserved and no longer independently
protect a package. Every other unresolved or nonterminal reference protects a
package. Several Runs and external references may protect the same package.

Write a temporary JSON review file outside affected repositories and managed
installation resources. Record:

- `roots`: array of exact canonical authorized checkpoint-root paths, including
  any required Home and linked worktree roots.
- `scope`: observed scope and independent verification of all potential sources.
- `otherDependencies`: array of objects with exact `binding` (version,
  sourceCommit, packageId) and nonempty `reference` for each other dependency.
  An empty array requires evidence that none exist.
- `unknowns`: unresolved sources, bindings or dependencies (an empty list only
  after complete verification).
- `complete`: true only after independently establishing the full inventory.
- `quiescent`: true only after establishing that no competing process, Session,
  Run or worker can change dependency evidence or package files throughout
  preview and application. Older controllers do not share the cleanup lock,
  so this must be independently established.

Preview using the official reviewed release-history evidence file in the
rollback format and the dependency-review file:

```bash
python3 -B <trusted-ai-workflow-skill>/scripts/version_retention.py \
  --codex-home <home> --previous-source <reviewed-previous-release-checkout> \
  --release-history <reviewed-history.json> \
  --dependency-review <reviewed-dependencies.json>
```

Show the exact retained and candidate IDs, package paths, all reference reasons,
inventory coverage, and `planHash`. A blocked or empty plan does not delete
anything. For a ready plan, get explicit approval of those exact removal
candidates and independently establish its approval reference. Immediately
before applying, verify the official provenance, dependency scope, task and
worker evidence, current Session permissions and exclusive access again.
Regenerate the review if anything changed. Repeat the command with
`--apply --plan-hash <approved-plan-hash> --approval-reference <actual-approval-reference>`.
The helper rechecks reviewed inputs, all checkpoint snapshots, live installation
and complete package manifests/paths under the common installation lock. It
atomically stages exact direct version-package directories inside the lock,
rechecks the remaining dependencies and package inventories, then deletes only
those staged packages. A changed plan or unexpected package entry, including a
symlink or extra directory, blocks deletion. If staging fails, restore the
quarantined packages before allowing other lifecycle operations. An interrupted
or partial deletion retains the lock for manual inspection; report its contents
and do not silently retry or remove it. Repository, branch, worktree, checkpoint,
backup and user work artifacts are outside the deletion scope. Only subsequent
explicit retention reviews reconsider packages after dependencies end.

## Bind one complete version to a Run

Both controllers use the same read-only [Run version helper](../scripts/run_version.py). It returns the selected controller Skill and absolute retained package and Skill roots, plus the identity to record. Resolve the actual USER home from the current Codex installation, using that same home throughout the Run.

For a new Full Workflow Run, before reading its workflow contract:

```bash
python3 -B <ai-workflow-skill>/scripts/run_version.py start --codex-home <home> --controller ai-workflow --repository <owner/repo>
```

First identify targets read-only from trusted navigation and verified Git
remotes. Use one canonical owner/repository per target, repeated for Full
and exactly once for Fast. Reconcile the selected scope with the retained
project resolver before any mutation. Unknown identities or mixed package
requirements block the affected Run. Split the work or reconcile the
repositories explicitly. Do not omit a target to bypass the check.

The installer store's `workflow-versions/repository-bindings.json` maps
case-folded repository identities to exact retained versions after
[local recovery](home-migration.md#local-recovery). A new Run uses that
verified package where present and the active package elsewhere. The helper
allows omission of repository arguments only for an empty registry. Preserve
this registry across activations. Retention protects its references. Stop
on missing packages, registry drift against recovery evidence or known
unresolved migrations. Never fall back silently to a different version.

Use `--controller fast-workflow` for Fast Workflow. The helper verifies the active installation and the complete retained package against the current manifest, including controller declarations, shared resources, and registered methods. A busy/interrupted activation or an absent, unverified or drifted active installation blocks a new Run. Record the returned `workflowVersion` object (exact `version`, `sourceCommit`, and `packageId`) and `controller` in the Run envelope and every checkpoint. The version number alone is insufficient to identify the package.

For an active or paused Run, resolve the existing checkpoint before reading any version-specific Run policy:

```bash
python3 -B <trusted-version-helper>/run_version.py resolve --codex-home <home> --controller ai-workflow --checkpoint <checkpoint>
```

Use `fast-workflow` for its corresponding checkpoint. Use the current trusted cancellation-aware helper, or the verified retained cancellation-aware helper after rollback to an older package, for initial resolution of the original exact checkpoint. A cancelled Run cannot be resumed or reconstructed through any historical controller. Do not drop `state` or use bare binding evidence to bypass this check. Resolution verifies the recorded exact package and complete file inventory, regardless of the currently active version. Never substitute the current version if the checkpoint binding is absent, unknown or inconsistent. Stop affected operations and recover the independently proven original package or resolve the compatibility issue explicitly. A package without the version-binding protocol cannot be selected by this helper. Do not automatically retrofit a legacy Run.

Re-read the returned controller Skill and follow its own state machine, shared harness, checkpoints and rules. Resolve every registered stage Skill by name under the returned `skillsRoot`. Give all delegated workers this same exact version and root as part of their bounded envelope. Invoke each method from its explicitly selected retained Skill file path. All references to installed Skills or named methods in the retained instructions resolve within this package for this Run; do not use a live global name resolver that can select another installed version. Revalidate the binding before loading additional resources, dispatch, retry, Resume, and before affected writes or external operations. Before the first authorized checkpoint write, retain the initial selection in the session envelope and recheck with the same `resolve` command using `--binding-json` instead of `--checkpoint`. Supply the JSON object containing only its `workflowVersion` and `controller`. Once a checkpoint exists, pass its exact recorded path to the selected retained helper on recheck. After an update or rollback, existing Run bindings stay the same; only unpinned new Runs use the newly active version. If the retained package cannot be read or verified, enter Exception.

Version resolution is read-only and supplies evidence only. Recheck Repository, branch, worktree, applicable setup policy, mutation ledger, exact approval provenance and current Session permissions independently on Resume. Do not transfer authority, restart an exhausted retry budget, or bypass a Resume, Workspace, Execution Plan, Delivery or other applicable Gate because a version resolved successfully.
