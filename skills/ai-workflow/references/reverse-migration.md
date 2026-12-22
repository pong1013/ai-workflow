# Reverse Migration after global rollback

After a successful [global rollback](../../update-ai-workflow/SKILL.md#roll-back-to-the-previous-stable-release), inspect the authorized repositories separately. Keep the rollback apply report JSON and the original retained Workflow package available. Invoke its retained reverse helper, not an older helper that may lack migration coordination. The helper verifies that the report names the actual active, complete restored package. It uses that package's own Setup validator to determine compatibility.

Review the restored release's actual rules and any missing or contradictory policy yourself before approving a repair. A compatible repository needs no changes. The supported automatic reverse path is a completed forward retirement of `.agents/project-contract.md` whose original policy and exact resulting bytes are independently verifiable. Recover the printed completed backup directory under the private global `workflow-versions/migration-backups` location. A missing backup, unsupported target expectation, incomplete backup, altered project policy or ambiguous drift requires separate manual review and repair through the existing Setup and workspace procedures. Do not reconstruct lost settings from guesses or restore an entire repository. The backup is a local recovery record with integrity checks, not an authority grant or signed attestation.

Follow [Home scope selection](home-migration.md#discover-authorized-scope). Use `.` for the launch checkout or an exact authorized child route. Review linked worktrees, active and paused Runs, all relevant Home checkpoints and potentially uncheckpointed tasks. A live Run that may depend on the current project format or an unknown dependency defers reverse Migration. Do not change its binding, checkpoints or worktree. Confirm actual read and write permission for selected repositories and the private backup location. Use each repo independently.

Create a local selection JSON file outside the managed repositories. An empty object for a selected repository requests compatibility assessment. To prepare an exact reverse plan after review, identify its completed migration backup and dependency inventory, for example:

```json
{
  "product/backend": {
    "backup": "/absolute/private/migration-2026-backend",
    "dependencyReview": "reviewed backend Run inventory"
  },
  "product/frontend": {}
}
```

```bash
python3 -B <retained-ai-workflow-skill>/scripts/reverse_migration.py <launch-home> \
  --codex-home <home> --rollback-report <successful-rollback.json> \
  --selection <reviewed-selection.json>
```

Apply results independently. A complete `needs-migration` report provides the full file diff, exact historical and current policy, modes, restored package and approval token. Verify the preview restores only confirmed historical settings, preserving existing work, including any staged state and custom rules. If the repository's migration-target content or supporting policy evidence changed, stop and review the conflicting changes separately; the old backup cannot safely determine a merge. Compatible, denied, delayed, conflict and unselected repositories do not receive writes. Keep the authorized selection limited even when another repository fails.

After independent explicit approval for a repository, repeat the exact command with:

```bash
--apply --confirmed --approve product/backend <approved-backend-token>
```

Avoid concurrent Run starts or repository edits during the approved repair. The helper rechecks the selected route, exact active version, checkpoint inventory, live policy and Git/index evidence. It retains the current and proposed policy bytes, modes and manifest in a new recovery backup before writing. It then validates the restored policy and the restored package's actual Setup rules; if any step fails it restores only the affected files when safe. If recovery is incomplete or interrupted, keep the manifest, compare current bytes with its before/after evidence and reconcile only those files after obtaining appropriate repair authority. Never overwrite intervening user edits.

Retain the exact preview, before/after manifest and validation result as Configuration Reconciliation evidence. The repair does not change historical receipts, create a Run or authorize staging, commit, push or PR. Review the current receipts for stale provenance. Follow the existing workspace, complete project verification, independent review, reconciliation and delivery approvals with the restored package and any retained version bindings. An approved repair does not confer approval on another repository or on later Git operations. Recheck compatibility before starting new development there.
