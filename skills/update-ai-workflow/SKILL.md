---
name: update-ai-workflow
description: Check stable Workflow releases, review compatibility, and update or roll back one complete USER installation after explicit approval. Use only when the user explicitly invokes $update-ai-workflow.
---

# Update AI Workflow

Keep the current complete Workflow usable throughout discovery and preparation. This Skill is a separate lifecycle entry point. An AI Workflow product Run with [approved same-session activation](../ai-workflow/references/product-release.md#same-session-activation) uses the shared updater directly without invoking this Skill. Resolve the actual Codex USER home and verify the active installation from the trusted installed update helper:

```bash
python3 -B <update-skill>/scripts/update_workflow.py --codex-home <home> --status
```

Proceed only after an `active` result, retaining its exact package identity. Read [complete installation and recovery](../ai-workflow/references/version-lifecycle.md). Stop and resolve an unmanaged, missing, drifted or interrupted installation using that procedure.

Select the update procedure below when the user requests a newer version. For an explicit request to restore the previous stable release, use [rollback](#roll-back-to-the-previous-stable-release) directly. An explicit request to review or remove unused historical versions uses [retention review](#review-retained-versions) independently of activation.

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

Preserve [repository version bindings](../ai-workflow/references/home-migration.md#local-recovery) through activation, rollback and retention. Check all pinned targets for compatibility independently. Account for active and paused Runs and their exact recorded version bindings, including relevant uncheckpointed tasks and separately authorized linked worktrees or external Home checkpoints. Use the dependency review procedure in Home migration coordination and the [Run version helper](../ai-workflow/scripts/run_version.py) to verify known bindings. Report known required packages, unavailable or unresolved bindings, and unknown dependencies. Do not broaden repository access to complete an inventory. Keep all existing Run envelopes and checkpoints and preserve every retained package during activation and compatibility review. Delayed or unknown Run dependencies defer any incompatible repository migration. Other repositories can continue independently where their policy and approvals permit it.

## Review inactive Runs during an update

Only in the explicit update procedure, after the authorized repository and Run inventory, collect inactive Runs together. Do not run this review during rollback, SessionStart, routine release checks or ordinary workflow execution. Include only exact canonical checkout and Home checkpoint roots independently authorized and verified during dependency review, including authorized linked worktrees. Never search the entire filesystem, follow unselected Home pointers or infer permission from a checkpoint. If no roots are authorized, disclose that scope as unknown. Run the trusted installed helper with one `--root` for each selected checkpoint source:

```bash
python3 -B <ai-workflow-skill>/scripts/run_lifecycle.py --codex-home <home> inventory \
  --root <verified-absolute-checkout> --root <verified-absolute-home>
```

Present a single list of the returned `reminders`, showing each exact checkpoint, selected repository identities, recorded version, state and last activity time. The helper uses UTC activity recorded by the controller, verifies the immutable version and recognizes strictly more than 30 days of inactivity for nonterminal Runs. Terminal and unresolved dependencies still receive their normal retention review. An unknown, unavailable or malformed timestamp or binding remains unresolved; disclose it without classifying it as inactive. Independently check live task and worker evidence and verify that disclosing selected identities is permitted before offering decisions; if a Run is executing or exclusivity is uncertain, keep it unchanged and report the issue. File modification time and checkpoint age alone do not establish activity. No Run choice leaves that checkpoint untouched.

Offer Resume, Keep paused or Cancel independently for each eligible Run:

- **Resume** — enter the existing Full Resume or Fast Resume Gate using the exact original checkpoint and retained controller. Reverify identity, workspace, ownership, current permissions, policy, attempts and authority under that procedure. Resume selection provides no development approval. Do not edit the saved stage or rebind the Run. Pause this update procedure while resolving the requested Resume; review any resulting changed dependencies before activation.
- **Keep paused** — independently preview and obtain approval for an inactivity review record, preserving the existing state, activity, version and work. Suppress subsequent reminders for 30 days from the recorded review decision.
- **Cancel** — independently preview and obtain explicit user approval for cancellation of that exact Run. Preserve its checkpoint and all work, approval history, version bindings and remote artifacts. Cancel is terminal and cannot resume as the same Run. Other work requires its ordinary fresh workflow and gates.

For Keep paused or Cancel, verify the checkpoint's actual repository/route, original workspace identity and ignored runtime location without changing any ignore or permission settings. Use the applicable existing Full or Fast `write-run-checkpoint` operation guard for that exact location and current selection, and recheck actual host write permission including atomic replacement in its existing directory. Confirm that no active Session, worker or other writer can modify that Run while the decision is reviewed and applied. Neither an old checkpoint nor a plan hash establishes exclusivity or authority. If exclusive access, identity, permission or approval cannot be established, stop that individual action. Preview read-only using the installed helper:

```bash
python3 -B <ai-workflow-skill>/scripts/run_lifecycle.py --codex-home <home> decision \
  --checkpoint <absolute-checkpoint> --choice <keep-paused-or-cancel>
```

Display the exact checkpoint, known repositories, version, prior state, last activity, selected action and `planHash`. Obtain explicit choice approval of this exact plan and independently resolve its message reference. Recheck the observed task/worker state and operation permissions immediately before applying. Repeat the command with `--apply --plan-hash <approved-plan-hash> --approval-reference <actual-approval-reference>`. The helper checks the exact checkpoint identity and digest, the decision and current eligibility, then atomically replaces only the existing checkpoint. It performs no installation, repository configuration or Git/GitHub action. Any changed plan or observed state requires a fresh review. A denied or failed action does not block unrelated Runs. If a failure occurs after replacement, inspect the saved state before considering another action.

Report the verified action results and recheck all authorized version dependency evidence, including dependencies of other Runs after any cancellation. Keep retained packages while any dependency or inventory scope is unresolved. An independent [retention review](#review-retained-versions) can reconsider historical dependencies after these decisions. Reassess repository migration and activation plans against the resulting dependency evidence; activation and repair approvals remain separate.

## Approve and activate

Present the current and target versions, exact release identity, installation paths and conflicts, `updatePlanHash`, What's New, per-repository compatibility and required repair, active/paused Run retention needs, and recovery/rollback availability. The current verified retained package is a recovery candidate. A backup is created and verified before replacing the live Skills. Establish separately whether the current or an older retained package matches an official published stable release tag and exact commit. Report stable rollback availability only with that provenance, otherwise report it as unverified.

Request explicit approval of this displayed update plan. If denied, keep the installed version and preserve repository and Run state as it stands after any independently approved inactivity choices. An update approval authorizes only the exact global package activation. Separate previously approved inactivity choices do not extend activation or development authority. Do not use update approval to change Setup, permissions, Repository Migration, checkpoints, branches, or delivery state.

After approval repeat the exact preview command with `--apply --plan-hash <approved-update-plan-hash>`. A changed plan or blocked validation requires a fresh preview and approval. The helper delegates transactional activation, verification and recovery to the complete installer. Read the returned activation and backup evidence. On failure, determine whether the prior version was restored or incomplete recovery requires preserving artifacts and stopping further activation. Do not silently retry an interrupted install or remove its lock.

On success, repeat the read-only status command using the trusted retained helper. Require an active installation with the exact approved target package ID, version and commit before reporting success. Explain the old and new versions, verified package identity, backup, retained packages, What's New, authorized project compatibility, unresolved or required Setup/Migration, and restart requirement. A changed activation needs a Codex restart before new tasks load the new live package. Existing nonterminal Runs continue using their original retained package, including after restarting; never rebind them. Before any historic-controller continuation use the current trusted cancellation-aware entry procedure on the exact checkpoint. New Runs must use the current package's ordinary repository preflight and require compatible Setup and policy. Block new development in affected repositories until required repairs are separately reviewed and verified. Compatible repositories continue normally. If the user wants Migration, start the separate per-repository procedure with its own exact previews and approval decisions. Do not include any repository writes in the global update.

## Roll back to the previous stable release

Use the trusted helper from the currently active package's retained directory (`workflow-versions/versions/<packageId>/skills/update-ai-workflow`). Retain that exact path for post-activation status and recovery, even if the restored release predates this Skill or Run version binding. Rollback changes the global activation only.

1. Under existing network authority, independently inspect the official `pong1013/ai-workflow` GitHub Releases history, including all pages that can contain the preceding stable version. Select the highest published stable semantic version strictly below the active version. Exclude drafts and prereleases. Resolve its exact official tag to the peeled Git commit, including annotated tags, and independently review the exact checkout outside USER home and all affected repositories. Review the target's actual compatibility requirements and complete resource set. If release history, exact official commit, or reviewed source cannot be established, report rollback blocked with the missing evidence. A cached version number, a retained directory name or a local tag alone cannot establish a published stable release. Do not silently select a different older release if the selected package is unavailable.
2. Record the independently reviewed release history as a temporary JSON evidence file outside the affected repositories. Use `repository: "pong1013/ai-workflow"`, `complete: true` only after establishing the relevant complete history, and `releases`, an array of objects with `tag`, `draft` and `prerelease` from those official release records. Include `commit` for the selected release with its independently verified peeled commit. The helper consumes these observations as external review evidence, so never fabricate them or treat the file alone as authentication. Preview using the matching local checkout:

   ```bash
   python3 -B <retained-update-skill>/scripts/update_workflow.py \
     --codex-home <home> --rollback --source <reviewed-release-checkout> \
     --release-history <reviewed-history.json> \
     --release-tag <published-tag> --release-commit <peeled-commit>
   ```

   Confirm that the returned current and target identities match the reviewed release. If the target package is retained, the helper compares its manifest and every byte against the exact reviewed checkout. If no target package was retained, preview the complete verified source inventory and its planned materialization. A corrupt or conflicting retained package blocks activation pending explicit repair. Missing complete resources also block activation. Do not substitute another release or a partial backup.
3. The first preview is `review-required`. Apply the same [repository and Run compatibility review](#assess-repository-and-run-compatibility) to the actual previous release, including older Setup formats, legacy policy expectations, and the possibility of reverse Migration. Classify the authorized repositories as compatible, repair-required or unknown, provide observed details and proposed repair for each, report affected Run bindings and any unavailable or unknown dependencies. Record the reviewed impact as a temporary JSON object with `currentPackageId`, `targetPackageId` from the preview, `repositoryScope` describing the authorized selection (including no selected repositories if applicable), `repositories` (objects with `repository`, `status` (`compatible`, `repair-required`, or `unknown`), observed `details` and required `repair`, including `"none"` if compatible), `runs` (known binding evidence and dependencies), and `unknowns` (uninspected or unresolved scope). A repository needing reverse Migration remains blocked for new development until separately repaired and verified. Never claim an older release can automatically enforce newer gates if the reviewed release lacks them. Preserve explicit retained-version paths for existing Runs. Retain the verified cancellation-aware Run version helper from the newer package and use it for every initial checkpoint Resume check before transferring into an older controller, including after restart. If the restored package predates version-aware entry, use the original verified retained controller and helper only after this cancellation check. Never resume a cancelled checkpoint through a legacy entry or reconstructed artifact.
4. Repeat the preview with `--impact <reviewed-impact.json>` and require `ready`. Present the `rollbackPlanHash`, exact release and target package, current recovery package, install and backup scope, compatibility impact, affected repositories, required reverse Migration, unknowns and retained Run bindings. Obtain explicit user approval of this exact plan. On denial, stop without mutation. Recheck the reviewed official provenance and impact immediately before activation. If any selected repository, Run dependency, installation or evidence changes, repeat preview and approval. Approval covers only the global activation.
5. After approval, repeat the exact second preview command with `--apply --plan-hash <approved-rollback-plan-hash>`. The complete installer verifies or materializes the selected exact package under its activation lock, creates and verifies a backup of the live version, and restores the complete target Skill set through the existing recoverable activation procedure. Require success and verify `--status` using the same trusted retained helper. Report the resulting exact version, commit, package ID and backup and require a Codex restart before new tasks load the restored version. On failure, report whether the previous live version was restored, the repair information and any retained recovery paths or lock. Do not continue activation if restoration is incomplete.
6. Recheck authorized repository compatibility against the actual restored version and report required repair or reverse Migration explicitly. Save the successful apply report JSON outside affected repositories and preserve the currently executing retained package path. Follow the [reverse Migration procedure](../ai-workflow/references/reverse-migration.md) from that retained package, even if the restored Skill set predates it. Reverse Migration requires its own preview and per-repository approval. Preserve all retained package resources, existing checkpoints, Run version bindings, worktrees, branches, commits and user changes throughout; no repository writes or Git mutations are part of rollback. The rollback report must include the retained cancellation-aware version-helper path for initial checkpoint Resume checks even when the active restored package predates this protection.

## Review retained versions

Only on an explicit request or a separately reviewed follow-up to an update,
use the [retention procedure](../ai-workflow/references/version-lifecycle.md#review-and-prune-retained-packages).
Review every possible installation dependency without expanding authorized
repository access. Preserve the current and independently verified preceding
published stable packages, every active or paused Run binding, and any other
required package. Reassess completed or cancelled Runs without changing
their checkpoints. Unknown or incomplete scope, live writers, unresolved
bindings, or missing previous stable provenance leave all packages retained.

Preview an exact prune plan with the trusted installed retention helper and
show the protected packages, evidence, unknowns, and candidate package IDs
and paths. When a ready plan contains candidates, obtain explicit approval
of its exact `planHash` and recheck the complete review and permissions before
applying. Update and rollback approval alone provide no deletion authority.
Report the verified result or retained recovery lock. No repository or Git
mutation is part of this procedure.
