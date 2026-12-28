# Verification on GitHub

Pull requests use one Ubuntu runner. A newer update cancels older verification
for the same pull request. Feature pushes alone do not start verification.
On a main push, Ubuntu Verify reuses the passing full test from a same-repository
PR when GitHub links that PR to the exact merge commit and the recorded PR base
and tested tree match the push. Ubuntu runs the full suite when the push includes
other changes, the PR ran a Changeset preview, or the evidence is unavailable.
The Verify summary links the PR run when a result is reused.

Verify also monitors the separate Verify macOS workflow for the same commit.
If the macOS job is still waiting for a runner
after three minutes, the monitor cancels that workflow and records the skip
in the Verify summary. A job that has acquired a runner is allowed to finish.
A test failure or an outside cancellation fails the monitor.

Stable publication reuses the main Verify result at the exact release commit.
See the [release checks](release-management.md#after-the-human-merge).
Release PRs include an impact preview in the Verify job summary.

For local CI and release workflow edits, run the relevant focused checks.
For example, use `make focused FILTER='Release PR automation'` and
`make focused FILTER='Release readiness'`. GitHub runs the full suite when
there is no matching prior result.

For a pull request, compare the base commit with GitHub's test merge commit.
Only additions or edits to ordinary non-executable Changeset notes matching
the product slug convention qualify for a preview. Mixed edits, configuration,
README changes, deletions, renames, empty or unavailable diffs take the full path.

The preview runs the pinned Changesets release preparation in the disposable
runner checkout. It never pushes or publishes. A failed preview fails the job.
