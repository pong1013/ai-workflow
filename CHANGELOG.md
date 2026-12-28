# Changelog

## 0.4.2

### Patch Changes

- d85c476: Shorten CI and release waits by reusing matching PR and main verification results and skipping macOS after three minutes in the runner queue. This release also includes the v0.4.1 launch Home inventory and migration fix.

  ## Compatibility

  Main CI runs the full Ubuntu suite when earlier PR evidence cannot be verified. Release-specific checks still run during publication.

  ## Breaking Changes

  None identified

  ## Migration

  No migration is needed for the CI changes. Include the launch Home with the existing selector `.` if it needs the update described in v0.4.1.

  ## User actions

  No additional setup is required.

## 0.4.1

### Patch Changes

- fcd2fdc: Include the launch Home in release inventory and approved migration batches alongside its registered projects and services.

  ## Compatibility

  Root Homes and Project Homes use the existing self-managed selector `.`. Child permissions are unchanged.

  ## Breaking Changes

  None identified

  ## Migration

  Review any changes reported for the launch Home. Compatible repositories need no PR.

  ## User actions

  Include `.` in the batch selection when the launch Home needs an update.

## 0.4.0

### Minor Changes

- 2fd010a: Finish all tickets and independent acceptance before one final PR decision. Choose manual or automatic merging, verify issue closure after merge, and recover missed audits with a read-only replay. Coordinate approved releases, local activation and downstream updates in the same conversation.

  ## Compatibility

  Existing runs keep their original workflow version. Updates preserve verified repository-specific version bindings.

  ## Breaking Changes

  None identified

  ## Migration

  Update the installed skills after publication. Review any required downstream configuration and issue-audit assets together before applying them.

  ## User actions

  Select a delivery mode and review release scope. Approve any required downstream changes as a batch. Use the audit replay on the default branch if an initial installation missed a merge.

## 0.3.0

### Minor Changes

- af43348: Add permission-aware Home Repo management. `$setup-home-repo-permissions` previews and applies explicit Deny, Read, Write, Develop and Full policies, including nested Home routes, canonical repository identity checks, shared sensitive-path, network and tool policy, and configuration drift detection. Both `$ai-workflow` and `$fast-workflow` enforce the selected repository's permitted operations alongside the existing approval gates.

  ## Compatibility

  Existing Home repositories must establish the appropriate permission decisions. Fast Workflow requires Develop or Full for its local commit, and managed remote delivery requires Full and separate delivery approval. Effective sandbox restrictions depend on the Codex version and trusted Session. Legacy runtime modes and tool/connector enforcement retain their documented limitations.

  ## Breaking Changes

  Yes

  ## Migration

  Review the Home root, Project Home and registered Service aliases at their actual checkout paths. Preview and independently approve the required permission levels and generated local runtime configuration. Missing permission decisions default to Deny.

  ## User actions

  Invoke `$setup-home-repo-permissions` directly or through Home Setup, review the exact permission preview, and restart into a fresh trusted Codex Session to validate effective capabilities before using the updated workflow.

- af43348: Simplify Repository Setup around a shared, natural-language `AGENTS.md` project policy for Full and Fast Workflow. Introduce recoverable managed version installation, stable-release discovery and a shared daily notification cache, the independently invokable `$update-ai-workflow` Skill, version-pinned active and paused Runs, approved forward and reverse Repository migrations, rollback, inactive Run review and safe pruning of unused versions. Add Changesets and maintainer-reviewed Release PR automation, with stable publication gated on exact candidate verification and live acceptance evidence.

  ## Compatibility

  The current controllers require a complete managed installation. Active and paused Runs retain their original version and new Runs use the activated package. Existing compatible legacy project policies remain readable for migration and historical Runs. New development in a repository requiring migration pauses until the required repair is verified. Ordinary Workflow updates preserve Service Repository files and Git state.

  ## Breaking Changes

  Yes

  ## Migration

  For existing commit-based unmanaged installations, use the reviewed pinned bootstrap with the matching legacy source to adopt the installed Skills and create a recoverable backup. New Setup places project-specific policy in `AGENTS.md`; existing Project Contracts can be retired through previewed, independently approved migrations that preserve project restrictions, tracker identity, custom content and Run dependencies. Rollback provides a separate reverse-migration path for incompatible repositories.

  ## User actions

  Review the installation or `$update-ai-workflow` preview and approve the exact plan before applying. Restart Codex after successful activation. Review required repository migrations individually, and resume historical Runs using their original pinned package.

## Unreleased

- Share the Setup, Project Contract, verification, retry and recovery harness across `$ai-workflow` and the new explicitly invoked `$fast-workflow`.
- Add Home Repo navigation, scope-aware GitHub routing and per-repository evidence within a single Feature Run.
- Introduce pinned `$implement-spec`, capacity-aware dependency scheduling, approved isolated ticket worktrees, verified local fast-forward integration and intent-based conflict recovery.
- Add repository-specific Draft PR and final Delivery Gates, combined integration verification and recovery for partial verified outcomes.
- Extend configuration reconciliation with clean commit-history evidence for coordinate changes and preserved pre-ticket knowledge snapshots.
- Preserve branch naming and existing safety gates. External release verification is tracked separately in the integration matrix.

## 0.2.0

- Rename the Feature Run controller from `$ship-feature` to `$ai-workflow` without an alias.
- Replace the custom lifecycle stage set with independently invokable, pinned Matt Pocock-derived setup, Grill, specification, ticketing, implementation, TDD, domain-modeling, and two-axis review Skills.
- Add per-repository Matt-style tracker/domain setup with confirmed `AGENTS.md` and `CLAUDE.md` generated blocks, preview-bound plan tokens, live fetch/push remote validation, and drift/symlink rejection.
- Make one GitHub parent issue the canonical specification and GitHub sub-issues the canonical tracer-bullet tickets.
- Add sequential dependency-frontier execution with a fresh Implementation Agent and Quality Agent pair per ticket.
- Move commits out of `$implement`; the controller creates one local commit only after ticket-level quality passes.
- Add ignored Feature Run checkpoints, reconstructable GitHub resume behavior, and explicit specification, ticket-breakdown, exception, workspace, and delivery authorities. Delivery approval remains nonterminal until push and pull-request success evidence both exist.
- Keep triage/Wayfinding behavior outside this release; non-GitHub setup records a truthful unsupported boundary without bundling tracker mutations.
- Keep release readiness blocked on behavioral, install, restart, GitHub, and full test-PR evidence beyond deterministic checks.

## 0.1.0

- Add the initial Codex-only `$ship-feature` Workflow Controller.
- Add Project Contract discovery, implementation/testing, review, and gated delivery stages.
