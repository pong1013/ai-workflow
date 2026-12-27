# AI Workflow product release

## One Final PR Gate

Only a verified `pong1013/ai-workflow` feature targeting its own default branch
`main` can include publication. Before presenting the Final PR Gate, inspect the
product's `docs/release-management.md`, pending Changesets, current release and
applicable repository rules. Confirm the authenticated maintainer can perform
the displayed steps. Prepare the verified feature tip in a clean disposable
checkout with full history. Record `git rev-parse HEAD^{tree}`, run
`npm ci --ignore-scripts` and `npm run release:prepare`, and inspect every
resulting change. Require a next stable version, matching metadata and lock,
only the generated files and consumed Changesets, and no unexpected paths.
In this disposable checkout alone stage those changes and record `git write-tree`.
Use the exact new version section of CHANGELOG.md as rendered by the publisher,
excluding the heading and surrounding whitespace.

Include `plan.productRelease` with `version` (no v), `changelog` (that full
section), `featureTree` and `preparedTree` (the two Git tree IDs). Display the
version, complete notes, eligible Feature PR, release strategy, verification
requirements and effects below. Obtain explicit release authorization as part
of the same manual or automatic batch choice. Manual means the user merges
the **Feature PR**. If publication is declined, omit this field and regenerate the choices.
If publication was requested but the feature has no releasable Changeset,
return to [product Changeset drafting](release-management.md), verify the
updated candidate and regenerate the preview before delivery. A successful
Prepare Release PR run with no generated PR does not prove publication. Defer has no effects.
Any policy conflict, changed version, new pending note, different generated
commit citation after squash/rebase, unexpected main change or tree drift
blocks the release and invalidates the affected approval. Prefer a permitted
history-preserving feature merge when the prepared notes embed commit IDs.
Never ignore generated metadata differences or release another service.

## Same-conversation continuation

Stay in `delivery-approved` while this release is pending. Wait for a confirmed
Feature PR merge and run the merged issue audit. In manual mode retain the
approved ready observation, including verified PR number. In auto mode use the
completed batch with verified merge receipts. Recheck original human authority,
the approved graph and live identities on Resume. Do not infer permission from
the checkpoint or a helper result.

Run `python3 -B <ai-workflow-skill>/scripts/product_release.py <observation.json>`
before every operation, including retries. Require the registered
[helper](../scripts/product_release.py) and retain the approval reference, all
readbacks, hashes, failures, attempts and next action in the checkpoint. Only a
verified next step and original batch approval resolve
`product-release-verified-step`. Check `advance-product-release` with the Full
[permission guard](home-permissions.md), `gh`, `api.github.com`, current host
capabilities and any additional required network domains before each remote
effect. Use a permitted maintainer account. Never enable GitHub auto-merge,
use a merge queue or admin bypass, or grant arbitrary bot release authority.

Construct the following observation from independent live sources. Require
successful, complete queries. Null means proven absent, never an API error.

1. `gate` is the complete Final PR Gate input described above. It must produce
   a `releaseGrant` from the exact approved decision. `feature` records the
   canonical `repository`, `number`, `base`, approved head `tip`, `state: "MERGED"`,
   `mergeCommit` and its Git `tree`. Verify the actual head repository, branch
   and merge result even when the feature branch has been deleted.
2. `releasePR` starts null. For `wait-for-release-pr`, observe the existing
   release-pr.yml run on that merge, which creates or refreshes one draft.
   Use `gh pr list --repo pong1013/ai-workflow --state all --head changeset-release/main --base main`
   and `gh api "repos/pong1013/ai-workflow/pulls/$number"` to resolve the unique
   generated candidate. Stop on failed generation or ambiguous matches.
   Supply its `number`, `title`, verified bot `author`, `repository`,
   `headRepository`, `branch`, `base`, `baseCommit` (verified starting main SHA),
   `tip`, `tree`, `draft`, `state` and `generatedFilesVerified: true` only after
   comparing the approved generated paths, all bytes and the whole tree.
   For `mark-release-ready` run `gh pr ready "$number" --repo pong1013/ai-workflow`.
   On `wait-for-release-checks` observe required checks, protections and reviews
   until `checks: "passed"` and `reviews: "approved"` or `"not-required"`.
   Failures block. Reconfirm main and head immediately before `merge-release-pr`.
   Use the approved maintainer identity to run
   `gh api -X PUT "repos/pong1013/ai-workflow/pulls/$number/merge" -f sha="$tip" -f merge_method=merge`
   only where allowed. Require an actual regular merge. Read back `MERGED`,
   `maintainerMerge: true`, `mergeCommit`, `mergedTree`, exact first parent
   and pre-merge checks. An uncertain response requires read-back before retry.
3. `evidence`, `publication` and `release` start null. For `verify-release`,
   use the trusted product publication policy to run
   `python3 -B scripts/publish_release.py /path/to/clean-candidate report`
   on that exact release merge. Execute fresh formal verification including
   `make verify` and gather every impacted area's reviewed artifact and the
   official validator evidence. Never substitute the feature pass. Require the
   maintainer's actual reviewed evidence and any separately required explicit
   risk acceptance. Missing evidence or new risks pause the affected operation.
   Construct the exact structured comment specified in the product guide. Set
   `commit`, `freshVerification: true`, `reviewed: true`, `commentId: null`
   and `evidenceHash` (sha256: plus lowercase digest of LF-normalized comment).
   For `post-release-evidence` recheck comments for prior success, then post once
   using `gh api -X POST "repos/pong1013/ai-workflow/issues/$number/comments" -F body=@evidence.txt`.
   Read back the exact approved author, body, candidate and positive `commentId`.
4. For `wait-for-publication` follow the matching release.yml execution. Only
   that trusted workflow may publish after its fresh checks. Supply
   `publication` with verified `repository`, `workflow` path, `commit`, PR
   `number`, `commentId`, `evidenceHash` and `status` (pending or success).
   Stop on a failed or untraceable job. For `read-release` query
   `gh api "repos/pong1013/ai-workflow/releases/tags/$tag"`, resolve the
   peeled tag and verify stable discovery, exact body and identity. Record
   `release` with `repository`, `tag`, `commit`, `changelog`, numeric
   `releaseId` and `stable: true` only after confirming published, non-draft,
   non-prerelease status. Only `release-verified` establishes publication.
   Reuse matching observations on restart, never duplicate evidence or
   overwrite conflicting tags or releases.

## Same-session activation

Include local installation in the product Final PR Gate. Verify the managed active
installation with the [retained updater](../../update-ai-workflow/scripts/update_workflow.py)
using `--status --codex-home <home>`. Add `plan.productRelease.localActivation`
with canonical absolute `codexHome` and `previous` containing the exact active
`version`, `sourceCommit` and `packageId`. Show this destination, the reviewed
incoming package tree, version, differences, compatibility, backup and retained
Run impact alongside publication. Obtain explicit authorization for activation
in that batch. A publication-only plan without this field cannot install.
Never retroactively add it to an existing approval.

After `release-verified`, keep the bound controller in this conversation.
Independently refresh the stable GitHub release, tag, peeled SHA and release
observations. Verify a clean checkout of that exact tag from the official
origin, outside the USER home and project workspaces. Use the existing reviewed
source when available. Any new checkout, network or workspace effects need
applicable authority. Check `activate-product-release` for read access to the
product and separately check actual host permission to update the approved USER
home. No repository permission grants USER writes.

Use the retained [activation helper](../scripts/product_activation.py) with
the same complete observation as the release helper. A cached release result
alone is insufficient.

```bash
python3 -B <retained-ai-workflow>/scripts/product_activation.py <observation.json> \
  --source <reviewed-tag-checkout> --codex-home <approved-home>
```

For `activate`, independently match the actual approval, destination, incoming
package and prior identity. Repeat the command immediately with
`--apply --plan-hash <planHash>` under that same approval. It rechecks the
publication and preview before running the recoverable installer. After an
interruption repeat the read-only command first. An exact active package
returns `activation-verified` without reinstalling. Stop on drift, customization,
an unverified prior version or an interrupted install and follow
[installation recovery](version-lifecycle.md). Never overwrite local edits.

Record `batchHash`, `releaseId`, `previous` and `active` separately from the Run
binding. Revalidate each required retained binding. Continue with the authorized
[recursive Home inventory](home-migration.md#recursive-release-inventory) in this conversation using the verified release as
the comparison target. Do not request another Skill invocation. This step makes
no downstream edits or PRs. New Runs can select the new version. Keep this Run
and all other started Runs on their original versions, including after Resume.
