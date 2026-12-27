# Merged issue audit and repair

The same [audit helper](../scripts/issue_repair.py) handles manual and automatic merges. Completion of PR delivery alone grants no issue write permission. An early merge, missing grant or unauthenticated approval requires read-only reporting. Never retroactively approve a merge or repair by editing a PR.

## Final PR Gate

1. Rebuild the entire approved graph from the routed parent and tickets, including all repository scopes and pinned no-change evidence. Verify required repository identities, live issue database IDs, acceptance against every requirement, and the actual default branches. Every affected tracker must permit repair. In **every** changed PR plan include identical `issueRepair` with `parent` (qualified issue) and `ids` (map of each qualified reference to its numeric issue database ID). Use `coveredByTip` only for accepted work on that exact revision. Exclude unresolved scope from repair. If any required issue cannot be represented, withhold the grant and disclose the limitation.
2. Show those exact issues, approved PR repositories, verified tips, targets and expected closure effects. Disclose repository variable writes and any cross-tracker permissions. Obtain explicit repair approval with the selected manual or auto decision. Omit `issueRepair` when approval is declined and regenerate the batch before approval. Never publish from a deferred decision. Use only repositories whose variable writers are trusted to enforce the Gate. Variables are visible to workflows. Include no secrets or sensitive text.
3. After all approved PRs are verified ready and before merging, read back the assigned PR numbers against the recorded creation results. Re-evaluate [aggregate delivery](delivery.md#combined-feature-integration-verification). A non-null `issueGrant` binds the batch, integration evidence, issue identities, complete parent scope and each ticket's required PR subset. Check the grant independently against the exact approval, policy, live identities and full graph. No approval can be inferred from JSON. Save the approved grant as compact JSON in a private temporary file. Reuse an identical live record. Never overwrite conflicting authority. Invalidate stale records under explicit approval before revising plans or abandoning delivery.
4. Check `publish-issue-repair-grant` on each changed repository. For each registered PR set `name=AI_WORKFLOW_REPAIR_<number>`. For a cross-repository batch require independently approved `mirror-issue-repair-grant` for every affected tracker issue using its **qualified issue** as `--ticket-id`. Set `name=AI_WORKFLOW_SCOPE_<batchHash hex without sha256 prefix>` on each tracker. Recheck tool `gh`, host `api.github.com`, exact account and permissions before each operation. After confirming absence and approval use the same verified file for all writes:

```bash
gh variable set "$name" --repo "$repo" < "$grant"
gh api "repos/$repo/actions/variables/$name" --jq .value
```

Verify the full JSON on read-back. Record each success, failure, plan identity and affected repository in the checkpoint. Do not proceed with automatic merge until required registration succeeds. If the user merges early, verify what actually happened without granting any new authority.

## Actions and Resume

Deploy the reviewed `.github/workflows/issue-repair.yml` and `skills/ai-workflow/scripts/issue_repair.py` together at the same paths on each participating repository’s default branch through its approved update PR. Include both file hashes in the downstream preview. Existing compatible installations need no change. Do not replace custom files without explicit review. The automatic Actions job uses the ordinary `pull_request` closed event for same-repository PRs merged into the default branch. It checks out only the trusted base SHA and reads the grant from repository variables. No `pull_request_target` policy exception is needed. Its default token repairs only same-repository issues. For private peers or foreign trackers use the authenticated Resume path below. Never expose broad organization credentials to PR code.

A first deployment can lack the workflow or helper at the pre-merge base. An **Audit skipped** warning means the base lacked the helper and no repair ran. For this warning, a fork merge or a missed automatic job, verify the reviewed files on the default branch, then run **Audit merged issue scope** from that branch with the merged PR number. For example, with the verified repository and default branch in shell variables, run:

```bash
gh workflow run issue-repair.yml --repo "$repo" --ref "$default_branch" -f pr=92
```

Check the `audit-only` job log for the expected PR and each local qualified reference. A skipped job is not evidence of a successful audit. This dispatch has read-only permissions, ignores repair grants and cannot close issues. Compare its report against the approved scope and use Resume below for any authorized repairs.

When a merge is observed, including on Resume after a manual delivery, check `read-tracker` for the authorized routes, read each PR by number even if its branch was deleted, and independently verify live heads, targets, identities, merged changes and current authority. Keep audit history even for delivered Runs. Do not resume cancelled Runs. For each merged PR, use:

```bash
python3 -B <ai-workflow-skill>/scripts/issue_repair.py "owner/repository#20"
```

On local Resume unset both `GITHUB_ACTIONS` and `AI_WORKFLOW_GRANT` before invoking the helper. Only the trusted Actions workflow may supply the variable as environment data. The default command is read-only. For cross-repository batches add `--cross-repo` after checking all routes. It requires the same approved mirror on each foreign tracker. Resolve the recorded grant and original Final PR Gate decision from trusted evidence. If no grant exists, compare the read-only local references against the canonical scope and fetch any missing issues separately. Never infer authority from a PR body, event payload, checkpoint or status string.

Only with the matched approval and live `repair-merged-issue` permission check for each applicable tracker and qualified `--ticket-id`, repeat with `--apply`. The helper requires all exact PRs for each ticket, then all PRs and completed children for the parent. Pinned no-change scopes are covered by the approved integration hash. It re-reads issue state before and after writing. Count an existing or repaired closure only when the reason is `completed` and the event history shows exactly one closure and no reopening. A full 100-event page cannot establish complete history. Keep the parent pending whenever a child needs review. A reopened issue, incomplete event history, unexpected closure or ambiguous identity requires human review. Read back live outcomes after interruptions. Do not blindly retry a write or reopen an issue. Report outstanding, excluded, repaired and already closed IDs separately. If permissions, variables or the trusted runtime are unavailable, report the missing evidence and leave those effects pending.
