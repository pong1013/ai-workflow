# Repository Setup Preflight

Complete this preflight before creating a Full Feature Run or presenting the Fast Execution Plan.

## Upgrade compatibility

Check capabilities on each applicable checkout even after a Skills upgrade. Reuse compatible setup regardless of its age. The setup validator checks for known obsolete generated GitHub tracker conventions such as serial ticket dispatch and unqualified issue relationships. An identified legacy rule requires an explicit migration preview; retain any stricter custom project rules and resolve ambiguous or conflicting instructions. Never require a new receipt or rewrite settings simply because a new workflow is installed. If required evidence is missing, identify the affected checkout and missing capability, then stop before mutation and request [explicit migration](../../setup-matt-pocock-skills/SKILL.md#upgrade-checks). Resolve contradictions at the Exception Gate. For a new Run under this package, require each intended development repository to have complete, consistent AGENTS-only policy. After the trusted Full or Fast resolver succeeds, save its exact selection JSON in authorized temporary storage outside the managed repositories. Use the registered `runVersionPolicy.newRunPreflight` command from the selected package’s [Run version helper](../scripts/run_version.py):

```bash
python3 -B <retained-ai-workflow-skill>/scripts/run_version.py preflight \
  --controller <ai-workflow-or-fast-workflow> --selection <exact-resolver-result.json>
```

This read-only gate reports compatibility per selected development repository and exits unsuccessfully when any selected scope requires repair. Do not proceed with the blocked selection. Compatible repositories may proceed in a separately verified selection under existing authority. Reuse the helper on fresh resolved evidence if the selected development scope changes. A discovered `legacyContract: true` in the resolver’s verified `projectPolicies` means the repository needs the separate [migration procedure](home-migration.md). The policy parser still reads legacy Contracts for migration and evidence, but a successful legacy discovery does not establish compatibility for a new Run. Stop the affected development scope before Grill or workspace mutation until migration is verified. Read-only authorized Home navigation and compatible independent development scopes can continue. Missing Setup or incomplete/conflicting policy follows the same affected-scope repair path. For active or paused Runs use their originally bound package’s preflight and continue to recheck original policy and permissions. Compatibility does not verify prior work or confer authority. Apply [checkpoint validation](checkpoints.md) independently, including the Resume Gate for missing approvals.

## Select a project

Resolve `projectResolver` relative to the installed ai-workflow Skill. Require [the bundled Setup resolver](../../setup-matt-pocock-skills/scripts/resolve_project.py) and stop before mutation on a missing or substituted mapping. For single-target Fast Workflow, require the registered [Fast resolver](../../fast-workflow/scripts/resolve_fast.py) from the retained package. It uses the bundled Setup resolver for the exact single target. Run `python3 <fast-resolver> <launch-root>` from a standalone repository. For Home Repo navigation read the launch Home's navigation, ask for the intended project if unclear, then add `--target <exact-alias>` or an explicit alias path such as `--target project/api` for a nested Home. An alias is a registered name in the current Home, never a filesystem path. On each hop the resolver checks that Home's approved permission decision before inspecting the next checkout. Missing, stale or Deny decisions block that hop; request explicit permission Setup. Known denied paths declared by any authorized ancestor also remain protected against alias or Git metadata overlaps. Denied declaration paths are compared lexically, never probed to resolve their symlinks. Effective host sandbox enforcement still requires verification. A Non-Deny parent decision permits entry into a Project Home, whose own policy decides the leaf Service's permissions. The JSON reports the verified route, absolute target root, GitHub repository, leaf policy level and unverified effective status. Starting directly at the Project Home uses the same Service decision. Current Session authorization still bounds every access; changing directory or resolving a route cannot expand effective permissions. A nested route may need a new explicitly approved Session configuration before it can be used. An unknown or ambiguous pointer, duplicate alias, cycle, missing checkout or identity mismatch stops the affected resolution. Never silently fall back to another target, clone, or run Setup. Request explicit Setup in the affected repository if required.

For Full Workflow require the registered [Feature project resolver](../scripts/resolve_feature.py) and [multi-repository selection and scope procedure](multi-repository.md#select-projects-and-route-issues). Resolve all intended target selectors in one call, record the launch and verified ancestry separately, and route scopes only after Grill. Full Workflow resolution returns `projectPolicies` keyed by canonical GitHub repository for the launch, verified intermediate Homes and selected targets. Preserve the verified root, complete and focused commands, restrictions, source hashes, observed commands and Git evidence for each identity. A Home route neither supplies the selected Service’s verification command nor authorizes writes in the Home. Fast Workflow returns the same `projectPolicies` evidence for its single authorized selection, launch and verified Home ancestry through its registered Fast resolver. Retain that exact evidence with the Execution Plan and checkpoint. No separate setup or standalone Contract is required for a project with complete valid AGENTS policy.

Run the checks below on the launch root, each authorized intermediate Home and each selected target. Intermediate Homes provide navigation and governing policy; they are not selected writable projects unless explicitly included. Read each relevant repository's applicable instructions before acting there. Record the launch and resolved identities separately. Use each applicable target root for commands, project policy discovery and branch operations, and the approved checkpoint location defined in [checkpoints](checkpoints.md). Re-resolve and compare identities and project policy evidence before writes and on resume. Recheck the affected checkout before verification, review and delivery through the shared harness; if observed commands, restrictions or source hashes drift, stop the affected operation until the evidence and approvals are reconciled. Expected workspace or approved policy changes require explicitly reconciled fresh evidence. Require explicit approval for each affected workspace. A pointer does not grant write authority.

Load relevant knowledge only. Follow the target's domain pointers and consult Home's shared glossary, standards or system ADRs only when the task needs them. For ordinary conventions prefer the selected Service Repo, then its nearest Project Home, then outer Homes and workflow defaults. Enforce all safety restrictions together. On contradictory restrictions, pause at the Exception Gate before changes and explain the conflict.

## Check selected Home permissions

Before operating on a resolved Home target, run the bundled
[Session permission check](../../setup-home-repo-permissions/scripts/check_permissions.py):

```bash
python3 -B <skills-root>/setup-home-repo-permissions/scripts/check_permissions.py <launch-home> \
  --target <verified-selector> --action <operation>
```

Check each selected route independently. Use the relevant operation (read,
write, test, branch, worktree, commit, push or pr), and when applicable the
concrete network domain and tool with `--network-domain` and `--tool`.
Compare route identity and policy on resume or before a later authority
boundary. If `operationBlocked` is true, stop the affected operation and resolve
the decision or configuration conflict via the existing Exception and Setup
authority. Unrelated verified scopes may continue. Missing local nested grant
evidence requires a separately approved permission Setup preview, followed by
a new Session. Never regenerate a profile automatically.

The generated SessionStart hook is a diagnostic requiring the user's review and
Codex trust; a hook message cannot establish trust or effective Session access.
A matching local configuration and informational process markers are still
unverified runtime enforcement. Check required current-session capabilities
non-destructively when evidence is available under the existing Workspace,
Execution or Delivery authority. Never probe writes in a real Read or Deny
checkout. If effective access is unavailable, report the limitation and stop
the affected operation. Keep the existing Gates and host restrictions for
every operation.

Fast Workflow uses its own [single-target permission adapter](../../fast-workflow/scripts/permission_guard.py) with the exact retained project resolver output and explicit target selector. Follow [Fast selected target and permission checks](../../fast-workflow/SKILL.md#selected-target-and-permission-checks). An independent context selector is checked for reading only. The complete plan requires local commit capability before implementation; a Read or Write decision does not authorize an incomplete Fast execution. No Fast tracker read or write is performed.

For Full Workflow the controller invokes the registered [per-operation guard](home-permissions.md) using the canonical selection JSON. Check `read-repository` for each selected target and recheck the required operation before each subsequent authority boundary. Tracker-only routing follows the same guard without granting product write scope. Standalone selection keeps its existing host capability and workflow authority checks.

## Check repository evidence

1. Resolve the current repository root and read applicable `AGENTS.md` and `CLAUDE.md` instructions.
2. Require `docs/agents/issue-tracker.md` and `docs/agents/domain.md`.
3. If either file is missing, stop and ask the user to run `$setup-matt-pocock-skills`. Do not invoke it automatically or create a Feature Run.
4. Require the configured issue tracker to be GitHub for this release. An unsupported tracker enters the Exception Gate from `repository-setup`; it does not create a Feature Run or checkpoint.
5. Compare the configured owner/repository with current Git remotes. A missing, ambiguous, fork/upstream, or conflicting target enters the same pre-run Exception Gate.
6. For Full Workflow, check that `gh` is available and check authentication and repository access before the first GitHub-dependent read or write. Fast Workflow preserves local tracker/remote identity validation and performs no tracker call or routine remote authentication check. Never store credentials in repository files or checkpoints.
7. Read the applicable natural-language policy in `AGENTS.md` and any legacy `.agents/project-contract.md`. Run the bundled Setup helper `scripts/validate_setup.py <root> --require-github --remote-name <configured-name> --require-project-policy` from the Setup Skill. This flag requires complete, consistent project policy; valid historical Contracts remain readable for migration and retained historical Run evidence. Apply the new-Run compatibility gate above before accepting any intended development scope. Interpret and cross-check the command and restrictions through [shared discovery](harness.md#contract) and [workspace-and-contract.md](workspace-and-contract.md). In either Workflow, compare the discovery result from the exact checkout with the resolver’s `projectPolicies` entry and record the interpreted policy in the Run envelope. Require complete, consistent policy including executable verification evidence before declaring `contract-established`. This historical event name is retained for transition compatibility. Missing or incomplete project policy blocks run creation. Request the minimum necessary clarification or explicitly approved `$setup-matt-pocock-skills` repair and stop without writes. Conflicting evidence enters Exception; never silently choose one source.

If `.agents/setup/receipt.json` or `.agents/setup/home-permissions-receipt.json` exists, treat each only as a candidate provenance handoff. Validate each applicable receipt independently with the setup receipt validator using its exact source-relative path (`--receipt .agents/setup/home-permissions-receipt.json` for Home permission setup) against the current repository, approved plan, and live outputs before importing it into a Feature Run. A valid receipt supplies `setup/configuration` evidence but no approval authority. Missing, invalid, stale, or mismatched evidence remains unverified and enters Exception when its changes cannot otherwise be explained.

Do not repeat stable setup questions on every run. Revalidate live repository identity, remote, tools, and access, and ask only when evidence is missing, unsafe, unsupported, or contradictory.
