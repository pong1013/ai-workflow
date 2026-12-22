# Shared execution harness

Internal reference for controllers. Use only the requested operation on the controller's target repository. Return observed evidence and blockers to the caller. The controller owns state, approvals, assignments, acceptance, commits and delivery. No operation creates authority or advances a run.

## Contract

For Full Workflow, this historical section name refers to read-only discovery of project policy. It does not require a standalone Contract file. A valid legacy Contract remains a supported source during migration.

Read applicable repository instructions, executable tooling, CI, docs and Git configuration. Interpret natural-language project policy in AGENTS.md regardless of heading names, layout or wording. Cross-check the actual command definitions, repository documentation, CI jobs and Git identity and workspace evidence. Do not infer complete verification from a focused test, an unexplained CI step, or a familiar build tool. Record observed commands separately from project policy, including the complete verification entry point, focused checks, workspace restrictions and delivery constraints.

Run the read-only [project policy discovery helper](../../setup-matt-pocock-skills/scripts/discover_project_policy.py) with the exact checkout root. It reports explicit command declarations, restrictions and the inspected sources, and detects concrete competing verification declarations or missing build targets. It supports a valid legacy Project Contract during migration; if both sources specify conflicting complete checks, stop. The helper does not interpret arbitrary Markdown semantics, execute commands, or establish effective permissions. Interpret context and source evidence yourself; do not force a fixed file template or disregard project-specific restrictions that the helper cannot classify. If necessary information or executable evidence is uncertain, missing or contradictory, report the affected sources and request clarification before continuing. Do not silently select a weaker verification command. Discovery is read-only. The Full resolver returns per-repository policy evidence from the same helper. Record all applicable sources and interpret safety restrictions, then bind the verified declared commands and restrictions to the intended root and approved workspace. Do not copy the policy from the launch Home into a selected Service. Re-discover on the actual authorized checkout before dispatch, tests, review and delivery, and on Resume. A changed source hash requires reconciliation against approved mutations; unexpected conflicting or missing evidence invalidates earlier verification and blocks the affected operation until resolved.

## Workspace

Inspect branch, status, diff, worktrees, default branch and naming policy. Resolve the base commit. Before the first write, follow [baseline capture](configuration-reconciliation.md) to enumerate every pre-existing path, hunk and hash. Record separate staged, unstaged and untracked digests in `workspaceBaseline.pendingDiffHashes` using the delivery view. Use equivalent live Git evidence where maintainer tooling is unavailable.

A clean dedicated branch or managed worktree can be reused with its baseline. Report ambiguous ownership or a needed checkout change to the controller. Never stash, discard, stage or overwrite unrelated work. Report drift before further writes.

## Workers

Use a fresh Implementation Agent and Quality Agent for the approved unit of work. Give both the approved behavior and seams, project instructions, verified project policy, baseline, current mutation evidence and disjoint path or hunk assignments. Launch concurrently and join both before final checks.

- Implementation owns production code and assigned unit tests.
- Quality independently derives acceptance or integration tests and reviews product changes read-only. If writes overlap, launch Quality concurrently in patch/design-only mode. It returns a patch or test design for the owner to apply.

Workers return changed paths and hunks with before/after hashes, checks, findings and blockers. They never stage, commit, push, publish tracker changes or approve their own work.

## Verification

Compare reported mutations with the live diff and ownership. For the combined result, run focused checks where applicable and the complete verification command from the approved and freshly verified project policy. Require real complete verification and agreement with any emitted `HARNESS_VERIFICATION_STATUS`. Preserve the exact command, result, evidence and any reason a check could not run. Return the checked diff identity and independent Standards and Spec findings. Missing evidence, unexplained changes or a changed diff invalidate a pass. Repeat on fixes.

## Git

Only the controller may perform a local commit after the required approvals, verification and independent review. Recheck status, diff, ownership and the verified revision immediately before staging. Stage only the approved paths or hunks. Compare the index against the approved change set before committing. If the index contains unrelated work or isolation fails, stop without committing or disturbing that work. Otherwise create one local commit using the approved scope and return its identity. Never infer authorization to push, open a PR, merge or close issues.
