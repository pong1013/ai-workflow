# Workspace and Project Contract

## Contract authority

The Project Contract controls verification, knowledge, work artifacts, workspace policy, and delivery. `docs/agents/issue-tracker.md` controls tracker identity and operations; `docs/agents/domain.md` controls domain-document discovery. A disagreement enters the Exception Gate instead of being resolved silently.

When the Contract is missing, use [shared Contract discovery](harness.md#contract) to prepare a draft. Show the complete draft and obtain both the bootstrap Workspace Gate and Contract Persistence Gate before writing `.agents/project-contract.md`. Neither authority is sufficient alone.

A bootstrap Contract may support Grill and specification drafting, but cannot authorize GitHub ticket publication, implementation, ticket commits, push, or pull-request creation. Complete verification must be real and must agree with emitted `HARNESS_VERIFICATION_STATUS` evidence.

## Workspace Gate

Before the first repository write or branch mutation:

1. Apply [shared workspace capture](harness.md#workspace) and retain its baseline.
2. Obtain Workspace Gate approval before creating or switching a branch or worktree, or when ownership is ambiguous.
3. Use the approved checkout procedure below and confirm the same workspace evidence before the first write.

### Branch naming

Apply `branchNamingPolicy` before proposing a branch, including one created with a worktree. Preserve a user-provided name verbatim, including an explicitly requested `codex/`. Otherwise follow the repository's naming convention, for example `bugfix/SEARCH-2005-cloud-disconnect` or `feature/user-login`. Never automatically prepend the Codex default `codex/`. Resolve invalid names or policy conflicts with the user before mutation.

Show the exact branch name at the Workspace Gate. Pass the approved name unchanged to Git. After creation or switching, run `git branch --show-current` in the target worktree and require an exact match before entering Intake. On mismatch, stop at the Exception Gate and report both names. Never rename existing branches or change global settings to enforce this policy.

### Bootstrap and provenance

Contract Discovery itself may need to write before a normal feature workspace exists. In that case, present a bootstrap workspace bundle covering only the Contract path and any exact instruction/config updates. Reinspect status after approval and before writing, then record bootstrap workspace evidence so the state machine's composite Contract-write authority can be satisfied.

Every repository mutation after baseline capture must append an action-level event with the exact provenance category and before/after hashes. A workspace approval permits preservation of baseline work; it does not reclassify that work or authorize a workflow action to modify its hunks. If a baseline hunk changes, stop treating it as `pre-existing unrelated` and resolve it through reconciliation or Exception.
