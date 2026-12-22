---
"ai-workflow": minor
---

Add permission-aware Home Repo management. `$setup-home-repo-permissions` previews and applies explicit Deny, Read, Write, Develop and Full policies, including nested Home routes, canonical repository identity checks, shared sensitive-path, network and tool policy, and configuration drift detection. Both `$ai-workflow` and `$fast-workflow` enforce the selected repository's permitted operations alongside the existing approval gates.

## Compatibility

Existing Home repositories must establish the appropriate permission decisions. Fast Workflow requires Develop or Full for its local commit, and managed remote delivery requires Full and separate delivery approval. Effective sandbox restrictions depend on the Codex version and trusted Session. Legacy runtime modes and tool/connector enforcement retain their documented limitations.

## Breaking Changes

Yes

## Migration

Review the Home root, Project Home and registered Service aliases at their actual checkout paths. Preview and independently approve the required permission levels and generated local runtime configuration. Missing permission decisions default to Deny.

## User actions

Invoke `$setup-home-repo-permissions` directly or through Home Setup, review the exact permission preview, and restart into a fresh trusted Codex Session to validate effective capabilities before using the updated workflow.
