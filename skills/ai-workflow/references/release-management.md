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
