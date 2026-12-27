# Full Workflow operation permissions

Resolve `homePermissionPolicy.helper` and `configurationCheck` from the installed
ai-workflow Skill according to `state-machine.json`. Require the exact helpers.
The controller uses permission decisions, live selected-route evidence and the
existing workflow authority together. A matched configuration, environment
marker, hook message or checkpoint is evidence only. The host's actual Session
restrictions still apply, including filesystem, Git metadata, network and tool
access. Never elevate permissions, change configuration, switch to a different
tool or attempt a different checkout to bypass a denial.

## Check an operation

Retain the canonical JSON from `resolve_feature.py` alongside the run's selection
evidence. Include the routed plan from the resolver once the issue scope is
known. The permission guard accepts that JSON, the exact operation and the
canonical affected owner/repository:

```bash
python3 -B <ai-workflow-skill>/scripts/permission_guard.py <selection.json> \
  --repository example/backend --operation create-ticket-worktree
```

Use the exact names from `homePermissionPolicy.operations`. The registry maps
operations to the required permission capability and scope. For existing
integration and ticket worktrees, provide `--workspace-root <canonical-root>`
when that root differs from the registered checkout. The helper verifies that
the existing workspace belongs to the registered repository after checking its
policy. For worktree creation, the exact proposed destination is checked through
the existing Workspace Gate, workspace planner and current host capability.
Never infer write access to a new path from access to the registered checkout.
A linked worktree's authorized path, branch, common Git directory, current tip
and exact owned scope must still match the Workspace evidence.

Before the first read of a target use the resolver's per-hop authorization.
Use `read-repository` at repository preflight, before reading relevant evidence
and on resume. Recheck the appropriate operation immediately before proposing
its approval Gate and immediately before each actual side effect. A changed
route identity, selected policy or relevant generated configuration invalidates
that scope's permission observation. Record the current operation, canonical
repository, selector, registered root, actual workspace when applicable,
decision, configuration result, effective status, reasons and applicable
existing Gate with the run's per-repository evidence. Existing approval
references are resolved independently; the guard never supplies one.

A result with `operationBlocked: true` pauses only the affected operation and
dependent tickets or combined acceptance. Enter the existing Exception Gate
with the evidence and the appropriate repair scope. Continue unrelated verified
work if current ownership, authority and the host support it. A result with
`operationBlocked: false` and `effectiveStatus: unverified` still requires the
actual host capability and existing Gate. Where a specific capability is
needed, verify it using available non-destructive current evidence within that
authority. If the host denies it or the evidence is unavailable for an operation
that requires it, stop the affected operation. Do not attempt writes in Read or
Deny repositories to test access.

## Repository operations

- During Setup and Contract bootstrap, check `persist-setup-configuration` or
  `persist-project-contract` before any write. When permission Setup itself is
  required to repair missing or drifted evidence, follow its explicit,
  separately preview-approved process; the controller never mutates permission
  files under a stale grant.
- At Workspace, check the exact branch, worktree or checkpoint-ignore
  operation before the corresponding authority. Read-only and no-write scopes
  remain read-only and do not acquire an integration branch merely because
  they are selected. A launch Home explicitly selected for product changes,
  like a standalone root, has no ancestor policy level. It still needs the
  actual host capability and its own Workspace and later Gates; the generated
  Home profile normally reads its product files only.
- Before ticket dispatch check `write-repository` for each changed scope and
  `create-ticket-worktree` for every required workspace. For transferred setup
  or knowledge bytes check `apply-ticket-handoff`; use
  `write-project-knowledge` for newly owned knowledge changes. Require separate
  path ownership, worker authority and actual runtime permissions. Workers
  operate only their assigned paths and never perform controller Git or
  delivery operations.
- Before each verification execution use `test-repository`. A Read decision
  permits reading existing evidence, but it does not permit running tests or
  generating test artifacts. A no-change scope may read pinned evidence; when
  acceptance requires execution, the applicable test capability and authority
  are still required. Review itself uses `read-repository`.
- Check `synchronize-ticket-worktree`, `replace-ticket-worktree`,
  `stage-ticket`, `commit-ticket` and `integrate-ticket-fast-forward`
  independently before those controller Git operations. The selected
  repository requires Develop or Full. Existing workspace, ticket quality,
  current-tip and exact approved-scope requirements remain mandatory.
- During reconciliation and feature review apply the same per-repository read
  and test checks to all affected revisions. For combined verification check
  each participating repository's actual operation. One scope's capability
  does not establish another scope's capability.
- Only at approved Delivery, check
  `create-pull-request`, `push-feature-branch`, `update-pull-request` or
  `mark-pull-request-ready` or `merge-pull-request` exactly as applicable. The latter requires `auto-merge-authority` and live remote checks including explicit project permission. Full is required for each
  managed repository's remote delivery, in addition to the approved batch covering that repository
  at the Final PR Gate and live host access. Verify
  the actual destination and applicable tool/domain policy before every call,
  including after a successful partial operation.

## Tracker-only operations

The affected product repositories and tracker destination are distinct. For
specification, ticket, relationship or deferred follow-up publication, use
the exact tracker operation and routed destination. The common Home can be a
tracker-only destination with no product write selection. Its route must be
verified and its live shared tool/domain decisions must permit the operation.
This does not require Full product access merely to write the tracker.

```bash
python3 -B <ai-workflow-skill>/scripts/permission_guard.py <routed-plan.json> \
  --repository example/project-home --operation create-parent-specification-issue \
  --tool gh --network-domain api.github.com
```

For `create-ticket-sub-issues` and `link-tracker-relationships`, supply
`--ticket-id <exact-draft-id>` from the approved routed plan. Check the parent
and ticket destinations independently for native relationship writes; for
dependencies check both affected ticket trackers using their respective draft
IDs. Check tracker reads with `read-tracker`. Require the exact qualified issue
identities, approved bodies, approved relationship changes, current
authentication and actual GitHub access under the existing Specification,
Ticket Breakdown or Exception authority.

Remote operations require both the concrete requested domain and exact tool
identity. For other repository operations supply `--tool` or
`--network-domain` when using an explicitly controlled tool or network access;
repeat the check for each concrete requested tool and host. For an independently
authorized connector pass `--connector` with the exact tool identity and
destination domain. The tool and domain checks are logical policy boundaries.
The command network proxy does not control connector access; revalidate actual
connector permissions separately. A tracker Gate grants neither a filesystem
write nor push/PR authority. If an approved local tool's executable/runtime is
unavailable, [permission Setup](../../setup-home-repo-permissions/SKILL.md#machine-local-tool-runtime-reads-and-target-checkpoints)
can preview exact canonical machine-local read paths tied to the allowed tool.
This is a local profile change requiring its existing separate approval and a
new Session; no configuration matching proves actual execution.

## Home checkpoint

When the launch Home retains the one ignored run checkpoint, permission Setup
previews a narrow write rule only for `.agents/runs/`, and the exact ignore
rule and directory creation when needed. Apply only after its separate
permission plan approval. The generated root profile stays read-only for Home
product files and Git metadata. Legacy read-only mode cannot supply the narrow
grant. Use the existing Workspace Gate for the exact checkpoint location and
any applicable ignore change, then check the exact file before every write:

```bash
python3 -B <ai-workflow-skill>/scripts/permission_guard.py <selection.json> \
  --repository example/root-home --operation write-run-checkpoint \
  --checkpoint-path .agents/runs/feature-id.json
```

The helper checks the ignored safe path, directory and current generated
boundary without writing a checkpoint or probing a temporary write. In a
single-target feature whose checkpoint is in a managed target, explicitly
preview and approve `$setup-home-repo-permissions` using
`--allow-target-checkpoint <verified-selector>` for its existing ignored
`.agents/runs/` path. Check that exact registered target checkpoint. Setup
changes the local generated profile only; it never creates the child runtime
directory or modifies that target's ignore rules. Use the existing exact
Workspace authority for any required directory creation and verify actual host
capability. A linked worktree does not inherit the registered checkout's narrow
checkpoint rule. Standalone checkpoints retain their existing host/Workspace
checks. If capability is unavailable, stop
that checkpoint operation under the existing authority rather than silently
writing elsewhere or changing the Home configuration.
