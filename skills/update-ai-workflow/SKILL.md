---
name: update-ai-workflow
description: Check stable Workflow releases, review compatibility, and activate one complete USER installation after explicit approval. Use only when the user explicitly invokes $update-ai-workflow.
---

# Update AI Workflow

Keep the current complete Workflow usable throughout discovery and preparation. This Skill is a separate lifecycle entry point. Resolve the actual Codex USER home and verify the active installation from the trusted installed update helper:

```bash
python3 -B <update-skill>/scripts/update_workflow.py --codex-home <home> --status
```

Proceed only after an `active` result, retaining its exact package identity. Read [complete installation and recovery](../ai-workflow/references/version-lifecycle.md). Stop and resolve an unmanaged, missing, drifted or interrupted installation using that procedure.

## Discover and review the release

1. Run the installed [release discovery helper](../ai-workflow/scripts/release_discovery.py) with the exact USER home and `--manual`. Supply `--allow-network` only when the current Session already authorizes the official GitHub API lookup and any applicable Home network policy permits it. Inspect the reported current and stable versions regardless of whether an advisory message was emitted. On denial, offline or unavailable discovery, distinguish any cached release from freshly verified evidence. Keep the current installation usable. A cache alone cannot establish an exact published release commit. If no newer stable release is available, report the current status and stop.
2. Under existing network and workspace authority, independently establish the selected published stable release at `pong1013/ai-workflow`, its exact tag, peeled Git commit, release notes, and whether it is a draft or prerelease. Accept only a published stable release matching the discovered version. Obtain a reviewed local checkout of that exact commit and tag outside the Codex USER home and affected repositories. If an authorized checkout or reliable release identity is unavailable, stop before installation. Never install from a floating ref, a local modified package, a draft, or a prerelease. Review the exact source, including its compatibility rules, release notes and relevant changes since the active version.
3. Using the bundled [update helper](scripts/update_workflow.py) from the trusted installed package, preview the complete local package:

   ```bash
   python3 -B <update-skill>/scripts/update_workflow.py \
     --codex-home <home> --source <reviewed-release-checkout> \
     --release-tag <published-tag> --release-commit <reviewed-commit>
   ```

   Compare the returned target version, source commit, package ID and local tag with the published release. Review the committed changelog alongside official release notes. Explain added features, fixes, breaking changes and migration guidance since the installed version. Identify missing or ambiguous notes explicitly and resolve material compatibility questions before requesting approval.

## Assess repository and Run compatibility

Ask the user which authorized repository or Home scope to assess. Global installation can proceed independently when there is no repository in scope. Classify uninspected scope as unknown and require its own normal preflight when a new Run starts there. Follow the read-only inventory in [Home migration coordination](../ai-workflow/references/home-migration.md), using `.` for a standalone checkout or the selected launch Home and explicit authorized aliases for its children. For each selected repository review the target release's actual requirements against observed policy, Setup, navigation, effective authority and current dependencies. Use the reviewed target's read-only shared policy and migration checks for the target format, using the existing trusted procedures and permitted access. Do not enter denied or unselected children. Present each repository's compatibility, required Setup or Migration, conflicts, delays, and any remaining unknowns.

Account for active and paused Runs and their exact recorded version bindings, including relevant uncheckpointed tasks and separately authorized linked worktrees or external Home checkpoints. Use the dependency review procedure in Home migration coordination and the [Run version helper](../ai-workflow/scripts/run_version.py) to verify known bindings. Report known required packages, unavailable or unresolved bindings, and unknown dependencies. Do not broaden repository access to complete an inventory. Keep every retained package, including the current version, and all existing Run envelopes and checkpoints. Delayed or unknown Run dependencies defer any incompatible repository migration. Other repositories can continue independently where their policy and approvals permit it.

## Approve and activate

Present the current and target versions, exact release identity, installation paths and conflicts, `updatePlanHash`, What's New, per-repository compatibility and required repair, active/paused Run retention needs, and recovery/rollback availability. The current verified retained package is a recovery candidate. A backup is created and verified before replacing the live Skills. Establish separately whether the current or an older retained package matches an official published stable release tag and exact commit. Report stable rollback availability only with that provenance, otherwise report it as unverified.

Request explicit approval of this displayed update plan. If denied, leave the installed version and all repository and Run state intact. An update approval authorizes only the exact global package activation. Do not use it to change Setup, permissions, Repository Migration, checkpoints, branches, or delivery state.

After approval repeat the exact preview command with `--apply --plan-hash <approved-update-plan-hash>`. A changed plan or blocked validation requires a fresh preview and approval. The helper delegates transactional activation, verification and recovery to the complete installer. Read the returned activation and backup evidence. On failure, determine whether the prior version was restored or incomplete recovery requires preserving artifacts and stopping further activation. Do not silently retry an interrupted install or remove its lock.

On success, repeat the read-only status command using the trusted retained helper. Require an active installation with the exact approved target package ID, version and commit before reporting success. Explain the old and new versions, verified package identity, backup, retained packages, What's New, authorized project compatibility, unresolved or required Setup/Migration, and restart requirement. A changed activation needs a Codex restart before new tasks load the new live package. Existing Runs continue using their original retained package, including after restarting; never rebind them. New Runs must use the current package's ordinary repository preflight and require compatible Setup and policy. Block new development in affected repositories until required repairs are separately reviewed and verified. Compatible repositories continue normally. If the user wants Migration, start the separate per-repository procedure with its own exact previews and approval decisions. Do not include any repository writes in the global update.
