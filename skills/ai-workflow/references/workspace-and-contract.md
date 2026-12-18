# Workspace and Project Contract

## Contract authority

The Project Contract controls verification, knowledge, work artifacts, workspace policy, and delivery. `docs/agents/issue-tracker.md` controls tracker identity and operations; `docs/agents/domain.md` controls domain-document discovery. A disagreement enters the Exception Gate instead of being resolved silently.

Only explicit `$setup-matt-pocock-skills` can persist the Contract. During Setup use [shared Contract discovery](harness.md#contract) to prepare a draft. Show the complete draft, obtain Setup Confirmation and obtain both the bootstrap Workspace Gate and Contract Persistence Gate before writing `.agents/project-contract.md`. Neither authority is sufficient alone.

An incomplete or bootstrap Contract blocks Feature Run creation. Complete verification must be real and must agree with emitted `HARNESS_VERIFICATION_STATUS` evidence.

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


## Ticket workspaces and integration

For Full Workflow, identify one local integration branch in each changed repository, distinct from the discovered default branch, any protected branch, and the delivery target. Reuse the run's already approved dedicated branch as the integration branch when its identity and authority are clear. Otherwise present its exact name, checkout path, base and creation/switch operations at the Workspace Gate. Inspect the Git common directory and resolve aliases, symlinks, worktree registrations, branch refs and HEADs. The integration checkout must be clean for synchronization and fast-forward. If the current checkout has unrelated changes, preserve them and request an approved separate integration checkout. Do not stash or alter unrelated files merely to make it clean.

Before any ticket workspace or branch mutation, obtain the same Workspace Gate authority for the exact ticket identity, requested branch name and absolute dedicated worktree path, repository identity, integration branch/checkout, and starting integration tip. Display the permitted creation, synchronization of owned ticket work to a live verified integration tip, and controller-only fast-forward of a verified ticket commit into the integration branch. Multiple exact ticket workspace proposals may share an approval; newly introduced paths, names, bases outside the approved synchronization rule, or operations require a new approval. Ticket Breakdown approval authorizes work scope; it alone cannot authorize Git branch mutations.

Resolve the installed `ticketWorkspacePolicy.helper`. Use the read-only planner immediately before creation, before dispatch and immediately before integration:

```bash
python3 <ai-workflow-skill>/scripts/ticket_workspace.py <snapshot.json>
```

The snapshot has exactly these fields:

- `repositoryRoot`: canonical absolute path to the integration checkout; `integrationBranch`: exact approved local name; `integrationHead`: full observed integration commit ID.
- `ticketRoot`: canonical absolute path of the independent linked ticket worktree; `ticketBranch`: exact approved local name; `ticketBase` and `ticketHead`: full commit IDs.
- `protectedBranches`: nonempty list from actual repository policy, including default and delivery target; `approvedOperations`: list containing `create-ticket-worktree` and, for integration, `integrate-ticket-fast-forward`. Resolve each claimed approval to the actual exact Workspace Gate grant and approved ticket scope before supplying it.
- `phase`: `prepare`, `ready` or `integrate`; `verifiedCommit`: null for prepare/ready and the exact independently accepted commit for integrate.

The helper only reads Git metadata. It checks canonical separate checkouts, shared Git identity, exact branch names and commit IDs, no active Git operation, clean state and protected refs. `prepare` requires the ticket branch/path to be unused and all three commit IDs to match current integration HEAD. Its returned `argv` is the exact creation command. Recheck the unchanged approved plan immediately before executing it as controller. In `ready` the helper verifies that the linked ticket checkout is clean and based on the current integration tip. If the tip has advanced since creation, synchronize the clean ticket using the approved procedure below before dispatch, so newly completed prerequisites are present. Work already in progress must synchronize before acceptance. If the initial creation did not produce the exact approved branch, checkout, common directory and base, keep the ticket unready and report drift. Capture its exact clean baseline before worker writes. Use one worktree per ticket; two independent workers belonging to that ticket share it only with disjoint ownership.

### Synchronize and accept a ticket

Serialize synchronization, controller commits and integration so no other ticket advances the same integration ref during acceptance. Re-read both Git checkout identities and tips. If integration has advanced while the workers were active, confirm its tip is a descendant of the ticket's current uncommitted base and contains only verified integrated ticket commits. Inventory the ticket's staged/unstaged/untracked changes and baseline before synchronization, confirm all pending changes are in the ticket's approved scope and require the index to contain no staged changes. Under the exact approved synchronization rule, fast-forward the ticket branch to the new integration tip using `git -C <ticket-root> merge --ff-only --no-overwrite-ignore <integration-tip>`. Never discard, stash, reset or silently rewrite ticket work. Abort on dirty integration, unexpected ancestry, protected refs, unresolved Git operation, unsafe overlap or any unsuccessful synchronization. Enter Exception on conflict; do not perform speculative conflict repair. This procedure is a local fast-forward of the ticket checkout only.

Verify the actual new ticket branch HEAD, pending changes, unaffected baseline, and ownership after synchronization. Retain the original baseline in history and append the new base and exact before/after evidence. Any unexplained change blocks acceptance. Invalidate all prior checks/reviews bound to the old base and rerun complete verification and independent Standards and Spec review on the synchronized diff. Only after these pass may the controller stage and commit the exact ticket-owned changes. Preserve the existing commit authority and append the accepted commit's parent, tree, verification and review evidence. The accepted commit must have exactly one parent, the current integration tip. Never treat an old-base verification as approval of a synchronized candidate.

If the accepted ticket cannot fast-forward because integration has moved unexpectedly, stop and resolve the stale candidate and ownership at the Exception Gate. Do not create an extra merge commit, rebase or discard the accepted ticket. Revalidate and reverify any separately approved remedy before integration. In `integrate`, supply the exact accepted commit as `ticketHead` and `verifiedCommit`, and current integration tip as `ticketBase` and `integrationHead`. The helper rejects divergence and returns only a local `merge --ff-only --no-overwrite-ignore` command pinned to the verified SHA. Revalidate approval, Git evidence, accepted diff and live integration tip immediately before executing that exact command as controller. After execution require integration HEAD to equal the accepted commit, verify both worktrees, clean status and retained baseline, and append the actual tips, commit and diff identity to the run's mutation and round ledgers. Only this evidence establishes `ticket-integrated` and allows the committed transition. Unintegrated tickets hold ownership and do not unblock dependents.

Track each ticket's workspace path and branch, Git common directory, initial and synchronized bases, exact approved operations, accepted commit and integrated tip. Retain action-level provenance for synchronization and integration against the relevant before/after Git identities, with no double-counting of the same ticket-owned mutation when its commit becomes the integration tip. At reconciliation use the integration branch's live diff and account for every ticket workspace. Resume by independently checking all these identities, approval references, actual current diffs and commit ancestry, and recover never by repeating uncertain commits or integrations. Preservation of the linked worktrees is the default; cleanup or removal requires separately disclosed authority and safety checks.

The planner result is evidence only and never grants authority. The controller alone performs the exact approved Git operations; workers do not create, switch, synchronize, stage, commit, integrate or remove branches/worktrees. Never fast-forward a protected/default/delivery-target branch, force-update refs, push, merge a pull request or directly close issues. Final verification and Delivery operate on the approved integration branch only after all ticket results are integrated.
