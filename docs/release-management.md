# AI Workflow release management

The product uses [Changesets](https://changesets.dev/) to collect
maintainer-reviewed release notes and Semantic Versioning recommendations.
The private `ai-workflow` package represents the whole Codex Workflow product,
with its version matching `.codex-plugin/plugin.json`. Service repositories
do not require Node, Changesets, or a release package.

## Draft a Changeset for a Feature PR

After implementation, inspect the actual Git diff from the approved feature
base and its verification evidence. Draft a concise user-facing summary
describing the new behavior or fixes, compatibility, migration, and actions
the user must take. State whether the actual change includes a new compatible
feature or a breaking change. The recommendation follows the accepted SemVer
policy: fixes are patch, compatible features are minor, breaking changes are
major. The maintainer may adjust the recommendation or prose during review.

Save the reviewed draft as JSON outside the product checkout, for example
`/tmp/reviewed-workflow-change.json`:

```json
{
  "name": "setup-notification",
  "feature": true,
  "breaking": false,
  "summary": "Notify users when a compatible workflow update is available.",
  "compatibility": "Existing installed workflow versions continue to run.",
  "migration": "None required.",
  "actions": "Review the update preview before installing."
}
```

Use the exact full commit of the approved feature baseline for `--base`:

```bash
python3 scripts/changeset_release.py . --base <feature-base-commit> \
  --draft-file /tmp/reviewed-workflow-change.json
```

The preview contains the recommendation, rendered Changeset, file list, exact
feature evidence and plan hash. Review the actual feature diff separately.
Optionally set `"bump": "patch"`, `"minor"`, or `"major"` in the reviewed
draft to express a maintainer's chosen recommendation. Re-preview after an
edit or a change to the feature worktree. After explicit approval, repeat
the command with `--apply --plan-hash <approved-plan-hash>`. The helper creates
only the designated file in `.changeset/` and rejects conflicting existing
names. The file remains editable and reviewable in the Feature PR.

Independent features use distinct filenames; all pending Changesets can
be collected for the same future release. Verify the current pending
Changesets with the pinned real CLI:

```bash
npm ci --ignore-scripts
npm run changeset:status
```

The CLI is a development dependency, never part of Service Repo Setup.
The package is private; versioning is enabled but automatic Git commits,
tags and npm publication are disabled. Drafting does not select the final
release version, update the product version or changelog, publish a release,
or merge a PR. A maintainer decides the release version after reviewing
pending Changesets; release orchestration is handled separately.

## Final PR Gate authorization

For the product only, a maintainer can authorize the exact version, prepared tree, release notes, generated PR operations and evidence publication together at the [Final PR Gate](../skills/ai-workflow/references/product-release.md). The controller then drives the regular maintainer-authenticated steps below in the same conversation. The human merge requirement identifies the authorized GitHub maintainer and a regular merge method. The controller may perform this exact approved merge on that person's behalf. GitHub auto-merge, merge queues and bot mergers remain excluded. Existing candidate-specific reviews, protection rules and verification gates still apply.

## Maintainer-reviewed Release PR

After a Feature PR carrying reviewed Changesets is merged to `main`,
[the Release PR workflow](../.github/workflows/release-pr.yml) runs the
official pinned Changesets action. Multiple pending changes accumulate in
one Release PR from `changeset-release/main` to `main`. Successive pushes
refresh that PR from the latest merged changes, and the action reuses its
open branch and PR. Concurrent runs are serialized for the same branch.
A run without releasable Changesets does not create a version PR.

The action uses the pinned CLI from `npm ci --ignore-scripts` and invokes
`npm run release:prepare` in its temporary checkout. The script checks the
product identity and existing package, lock and Plugin versions, executes
`changeset version`, checks the new release changelog and synchronizes
the same version into `package-lock.json` and
`.codex-plugin/plugin.json`. Changesets aggregates the reviewed user-facing
summaries, breaking-change details, compatibility, migration instructions
and user actions in `CHANGELOG.md`. An incomplete or failed preparation
stops the job before the action creates or updates a PR.

The workflow uses the repository-provided GitHub token and grants only
content and pull-request write access within the Release PR job. The
repository must permit GitHub Actions to create pull requests in Settings
→ Actions → General. If changes made by that token require approval of
subsequent checks, a maintainer approves those checks before merge.

A newly created Release PR is a draft. The maintainer reviews the proposed
version, changelog, compatibility and migration notes, package lock and
Plugin metadata, and decides whether to mark it ready and merge it.
The workflow has no publish command, creates no GitHub releases or
tags, and performs no automatic merge. Formal release verification and
publication are separate steps after a maintainer merges the Release PR.

References:
[Changesets GitHub action v1.9.0](https://github.com/changesets/action/tree/v1.9.0)
and [GitHub Actions repository settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository).

## Verify and publish a stable Release

The [stable Release workflow](../.github/workflows/release.yml) accepts only a
closed, human-merged Changesets Release PR made by `github-actions[bot]` from
`changeset-release/main` of `pong1013/ai-workflow` into its own `main`. GitHub
repository, PR, merger, generated file changes and exact merge commit must
match. Ordinary Feature PRs and direct pushes never start publication. Use a
normal maintainer merge for the Release PR, with automatic merge and merge queue
disabled for that PR.

### Before merging

The Verify job for a same-repository Release PR prints a readiness summary.
Review it before merging. This job also exercises installation, migration and
rollback in a disposable fixture before the merge. Repeat the exercise at the
exact release commit during publication. To regenerate it from a complete checkout with a
read-only GitHub token in `GH_TOKEN`, run `python3 -B scripts/publish_release.py . report`.
The report lists requirements. A preview grants no permission to publish.

* Required for every release: human merge, validated PR files, a stable version
  bump, matching lockfile, Plugin metadata and changelog, the pinned official
  OpenAI Skill validator, `make verify` (including the repository Plugin validator),
  staged installation, update and rollback fixtures, tag conflict checks and
  readback. A failed automated check blocks publication.
* Review the [scenario catalog](../evals/integration-matrix.md) for each affected
  area. Compare the previous published stable tag's commit to the entire candidate,
  including deletions. The first release, shared or unknown inputs and dependency
  changes select all six areas. The [impact map](../scripts/release_readiness.py)
  identifies narrower changes. Ordinary documentation and generated version-only
  fields do not invalidate product behavior. Review previous evidence for unchanged
  areas. If it no longer applies, stop and refresh it before approving.
* Keep the actual outcome of limited live exercises and unavailable tools.
  Mitigations require explicit human acceptance on that candidate. An observed
  test failure, skipped required automation or an unexamined area cannot be
  reported as a platform limitation.

### After the human merge

Recompute the requirements at the exact merge SHA. For an already merged PR,
use the trusted script from the current main checkout with the clean candidate
checkout as its first argument. For example, for PR 77 use
`python3 -B scripts/publish_release.py /path/to/clean-candidate report` at
`621a9f77b79eb3a0bb516fc414ef97ba66d2250f` in the candidate directory.
The workflow loads authorization and publication code from the **same**
main event SHA. Only the original candidate supplies the test tree, tag target,
version and release notes. No new version commit is needed to apply policy fixes.

A maintainer with write access must post a new comment on the merged PR. Use
the following plain-text shape. Replace all placeholders before submission.

```text
AI Workflow release evidence
{"commit":"<40-character merge SHA>","baseline":null,"gates":{"official-plugin":{"status":"passed","evidence":"<HTTPS artifact>"}}}
```

Set `baseline` to the exact previous stable SHA, or JSON null for the first
release. Include `official-plugin` and **every** area named by the report. Each
record needs a reviewed HTTPS link to the candidate, commands, results and any
limitations. A single report may cover several areas if individually traceable.
The maintainer verifies artifact contents. The workflow validates the comment
author, PR, candidate, baseline, structure and URLs, then rechecks the comment
digest and main Verify result before publishing.

| Area | Required observations |
| --- | --- |
| setup | Initial setup, policy and migration behavior |
| full | Grill, issues, workers, recovery, cross-repository and delivery gates |
| fast | Plan approval, focused checks, review and local-only commit |
| home | Permissions, sandbox and session probes, including remaining limitations |
| lifecycle | Installation, restart, active and paused Runs, upgrade, rollback and cleanup |
| release | Changesets, reviewed PR, isolated publication, discovery and retry |
| official-plugin | Official Plugin validator result or documented tool unavailability |

Use a passed record as above for an observed success. For a genuine live
limitation use `{"status":"limited","reason":"<unobserved behavior and risk>","mitigation":"<alternative checks and follow-up>","evidence":"<HTTPS artifact>","acceptRisk":true}`.
For an unavailable official Plugin validator use the same fields with
`"status":"unavailable"`. The repository validator must still pass.

Wait for the main push Verify run on the exact release SHA. Publication uses
that run's Ubuntu and macOS monitor results. The Ubuntu job can reuse the prior
PR's full verification when the recorded base and tested tree match the merge.
The monitor accepts
a macOS pass or records a skip if the job was still waiting for a runner after
three minutes. Publication runs the pinned OpenAI Skill validator and the
staging, upgrade and rollback checks on a fresh Ubuntu checkout.

For release commits verified by the older Ubuntu/macOS matrix, a GitHub
runner capacity failure still needs a reviewed `macos` record with status
`unavailable`, the risk fields above, the numeric `job` ID and
`"localVerify":"passed"`. Link the reviewed local macOS log for the exact SHA.
The workflow checks the job identity, empty steps, absent runner and GitHub
capacity annotation.

The comment triggers the workflow. To retry on main use **Publish stable
Release → Run workflow** with the merged PR number and comment ID. Review
the previous outcome first. A fresh comment is required for new evidence.
Only the final job receives write access after the selected checks succeed.

Publication creates an exact `v<version>` Git tag at the verified commit and a
non-draft, non-prerelease GitHub Release with that tag and notes. The release is
registered as latest stable so the updater's release-discovery endpoint can
recognize it. The job reads back the tag (including the peeled commit for an
existing annotated tag), release identity and exact body and reports its URL,
ID and commit SHA. A matching existing release is accepted without modification
only after the stable discovery endpoint returns that release or a separately
verified, newer stable release. A matching tag without a release can resume
publication. Any conflicting tag,
draft, prerelease or release body stops the workflow; it never deletes or
rewrites existing release artifacts. If an API operation fails after tag creation,
retry with the same evidence only after inspecting the resulting tag/release.

References:
[GitHub workflow events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows),
[GitHub Git references API](https://docs.github.com/en/rest/git/refs), and
[GitHub Releases API](https://docs.github.com/en/rest/releases/releases).
