# Single-repository Project Contract migration

Use this explicit repair operation from the current installed Workflow package for an existing Setup that still has `.agents/project-contract.md`. A compatible AGENTS-only repository has no migration work. This procedure changes one selected, authorized repository; it creates no Run and grants no new execution, Commit, Push or PR authority.

For a Root Home or Project Home with multiple selected repositories, use [Home migration coordination](home-migration.md) to discover scope, collect previews and apply independently approved migrations.

## Review the legacy policy

Confirm the exact checkout, tracker identity, the user's authorized workspace and actual write permissions. Read AGENTS.md, CLAUDE.md, the complete legacy Contract, tracker and domain instructions, project documentation, build tools and CI. Use shared policy discovery to cross-check the complete and focused verification commands and restrictions. Resolve genuine contradictions with the user. Inspect known active and paused Runs in linked worktrees and any managing Home checkpoints before proceeding. Include every relevant authorized Home checkpoint root. Verify with the user that there are no other affected active or paused Runs (including uncheckpointed Runs); unknown or inaccessible dependency evidence defers retirement. A live Run's pinned policy may be incompatible even when its version understands the new format. Wait for a verified completion or cancellation before retiring the policy that the Run depends on. Never change its checkpoint or version binding.

AI prepares an exact complete AGENTS.md draft outside the repository. Copy the existing managed tracker/domain block, including any Home navigation, from AGENTS.md or compatible CLAUDE.md if AGENTS.md does not yet exist. Preserve project-specific commands, restrictions, knowledge references and any custom policy. Rewrite the project policy in natural language consistent with existing project style. Keep the complete verification command and all focused commands. Remove duplicated global instructions only when the current installed Skills establish the same policy. Preserve ambiguous content and ask the user about its purpose before proposing its removal. Preserve CLAUDE.md byte-for-byte, domain configuration, domain documents, ADRs and permissions. Resolve any remaining CLAUDE.md reference requiring the retiring file as a separate reviewed repair before proceeding.

If the tracker contains old global workflow instructions, optionally prepare a complete reviewed tracker draft preserving its repository identity, remote, custom restrictions and any project-specific practice. Use the current [policy-only tracker template](../../setup-matt-pocock-skills/issue-tracker-github-policy.md) and [global GitHub flow](github-flow.md) for comparison. This is the only optional secondary edit. Do not rewrite other project files as part of this procedure.

Create an exact JSON review file outside the repository. It accounts for every nonblank removed or replaced line of AGENTS.md, the tracker and the retired Contract, except known generated Contract headings and the complete status marker. Key each entry using the original relative path and one-based line number. Include the exact original line, a policy destination (`AGENTS.md`, `docs/agents/issue-tracker.md`, or a Markdown path relative to the installed Skills directory beneath `ai-workflow/` or `fast-workflow/`), an exact replacement excerpt from that destination, and the AI's rationale for equivalence or duplication. For example, if the original Contract line 6 is:

```json
{
  ".agents/project-contract.md:6": {
    "original": "- Complete verification: `make verify`",
    "target": "AGENTS.md",
    "excerpt": "Run `make verify` for complete verification.",
    "reason": "Transfers the same complete verification command into the project policy."
  }
}
```

Review the semantic equivalence of every disposition; a matching excerpt alone cannot establish equivalence. When the project rule must remain, its destination must retain the rule. The helper validates this coverage, exact excerpts, projected AGENTS-only discovery, and preservation of both verification scopes but does not infer policy equivalence from arbitrary prose.

## Preview and apply

Run the read-only helper. Supply `--tracker-file` only for an intentional tracker rewrite. Repeat `--run-root` for each authorized external Home where a relevant checkpoint may reside. The `--dependency-review` value references the current reviewed inventory and user decision that the selected repository has no unaccounted dependencies. It is evidence, never permission or an override for a live checkpoint.

```bash
python3 -B <ai-workflow-skill>/scripts/project_migration.py <repository-root> \
  --agents-file <draft-agents> --review-file <review-json> \
  --dependency-review <review-reference> [--tracker-file <draft-tracker>] [--run-root <home>]
```

Display the entire diff, policy comparison and reviewed dispositions; explicitly confirm the exact repository, proposed file changes, removal of the old Contract and dependency evidence. If the user approves, reissue the same command with `--apply --confirmed --plan-token <approved-token>`. The token binds exact before and proposed contents, policy evidence, repository/Git identity, reviewed global excerpts and checkpoint inventory. Changes require a fresh preview and approval. Recheck write authority immediately before apply. Avoid concurrent Run starts or repository edits during the approved migration. The helper cannot establish Session authority, detect unreported tasks or lock other Controllers.

Recoverable originals and a manifest are saved before the first edit in the private global `<CODEX_HOME>/workflow-versions/migration-backups` directory (default `~/.codex`). The successful migration retains its exact before/after files, approved plan and completion evidence outside the checkout; record the printed backup path for future reverse Migration. The helper writes the reviewed policy, verifies the projected post-retirement discovery, rechecks dependencies, then removes the Contract. Final shared Setup and policy validation must pass; failure restores original contents. If the process is interrupted or restoration is incomplete, keep the reported backup; inspect the old and proposed bytes, and reconcile only the affected files using the manifest after verifying current workspace state. Do not overwrite intervening user edits. The migration leaves historical Setup receipts as evidence; validate their current scope separately and report any stale receipt.

After a successful migration, verify both controllers can consume the shared AGENTS-only policy. Use the project's complete verification command under its normal permissions and the applicable workflow checks. Record actual results before offering delivery. Stop before staging or committing unless separately authorized. A repeated migration preview for a validated AGENTS-only Setup is a no-op.

After a verified global rollback, only use these completed backups through [reverse Migration](reverse-migration.md). Older or incomplete backups, a missing record, and ambiguous policy drift require a separately reviewed repair.
