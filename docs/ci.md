# Verification on GitHub

Pull requests use one Ubuntu runner. A newer update cancels older verification
for the same pull request. Feature pushes alone do not start verification.
Main pushes run the full suite on Ubuntu and macOS independently. Stable
publication retains its own checks on both platforms.

For a pull request, compare the base commit with GitHub's test merge commit.
Only additions or edits to ordinary non-executable Changeset notes matching
the product slug convention qualify for a preview. Mixed edits, configuration,
README changes, deletions, renames, empty or unavailable diffs take the full path.

The preview runs the pinned Changesets release preparation in the disposable
runner checkout. It never pushes or publishes. A failed preview fails the job.
