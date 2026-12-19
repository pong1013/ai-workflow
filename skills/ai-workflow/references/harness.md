# Shared execution harness

Internal reference for controllers. Use only the requested operation on the controller's target repository. Return observed evidence and blockers to the caller. The controller owns state, approvals, assignments, acceptance, commits and delivery. No operation creates authority or advances a run.

## Contract

Read applicable repository instructions, executable tooling, CI, docs and Git configuration. Record observed commands separately from project policy. Identify the complete verification entry point, focused checks, workspace restrictions and delivery constraints. Return missing or contradictory evidence to the controller. Discovery is read-only.

## Workspace

Inspect branch, status, diff, worktrees, default branch and naming policy. Resolve the base commit. Before the first write, follow [baseline capture](configuration-reconciliation.md) to enumerate every pre-existing path, hunk and hash. Record separate staged, unstaged and untracked digests in `workspaceBaseline.pendingDiffHashes` using the delivery view. Use equivalent live Git evidence where maintainer tooling is unavailable.

A clean dedicated branch or managed worktree can be reused with its baseline. Report ambiguous ownership or a needed checkout change to the controller. Never stash, discard, stage or overwrite unrelated work. Report drift before further writes.

## Workers

Use a fresh Implementation Agent and Quality Agent for the approved unit of work. Give both the approved behavior and seams, project instructions, Contract, baseline, current mutation evidence and disjoint path or hunk assignments. Launch concurrently and join both before final checks.

- Implementation owns production code and assigned unit tests.
- Quality independently derives acceptance or integration tests and reviews product changes read-only. If writes overlap, launch Quality concurrently in patch/design-only mode. It returns a patch or test design for the owner to apply.

Workers return changed paths and hunks with before/after hashes, checks, findings and blockers. They never stage, commit, push, publish tracker changes or approve their own work.

## Verification

Compare reported mutations with the live diff and ownership. For the combined result, run focused checks where applicable and the complete Project Contract command. Require real complete verification and agreement with any emitted `HARNESS_VERIFICATION_STATUS`. Preserve the exact command, result, evidence and any reason a check could not run. Return the checked diff identity and independent Standards and Spec findings. Missing evidence, unexplained changes or a changed diff invalidate a pass. Repeat on fixes.

## Git

Only the controller may perform a local commit after the required approvals, verification and independent review. Recheck status, diff, ownership and the verified revision immediately before staging. Stage only the approved paths or hunks. Compare the index against the approved change set before committing. If the index contains unrelated work or isolation fails, stop without committing or disturbing that work. Otherwise create one local commit using the approved scope and return its identity. Never infer authorization to push, open a PR, merge or close issues.
