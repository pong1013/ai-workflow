# Product Changeset drafting

When an approved Feature Run changes AI Workflow itself, use the actual
verified feature diff and user-visible acceptance evidence to prepare a
Changeset proposal for the maintainer. Read the
product release management guide (`docs/release-management.md`)
from the source checkout when available. The product-local tool is
`scripts/changeset_release.py`.

The draft contains the AI-authored user-visible summary, explicit feature
and breaking flags, compatibility, migration, and required user actions.
Use patch for fixes, minor for compatible new capabilities, and major
for breaking changes. Maintainers may revise the recommendation and
notes. Preview the exact draft against the approved feature base and
present it for approval before applying the plan hash. Use an independent
name for each feature.

This product release process must not impose Changesets on a managed
project or modify its package configuration. Drafting a Changeset
does not grant authority to publish, push, create or merge a PR, or
choose a final release version.

## Release PR review

Merged product Changesets trigger the product's pinned Changesets action on
`main`. It collects pending changes in one draft Release PR, using
`npm run release:prepare` to update the changelog and synchronize package,
lock and Plugin versions. The installed Workflow does not execute that
maintainer automation itself. Keep compatibility, breaking-change impact,
migration instructions and user actions visible in the submitted notes.
A maintainer reviews and manually merges the Release PR. The formal publication
workflow uses the exact merge SHA and requires candidate-specific evidence for
all applicable external release gates plus successful Ubuntu and macOS
verification. The maintainer records the actual reviewed evidence on that merged
PR using the product release guide. Unverified requirements block publication.
The product workflow checks the stable version, lock, Plugin metadata and
changelog, creates the exact stable tag and GitHub Release, and reads them back.
Retries accept matching results and stop on conflicts. Installed Skills do not
publish releases or merge PRs.
