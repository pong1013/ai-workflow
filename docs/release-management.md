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
