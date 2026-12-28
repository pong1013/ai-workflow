---
"ai-workflow": patch
---

Shorten CI and release waits by reusing matching PR and main verification results and skipping macOS after three minutes in the runner queue. This release also includes the v0.4.1 launch Home inventory and migration fix.

## Compatibility

Main CI runs the full Ubuntu suite when earlier PR evidence cannot be verified. Release-specific checks still run during publication.

## Breaking Changes

None identified

## Migration

No migration is needed for the CI changes. Include the launch Home with the existing selector `.` if it needs the update described in v0.4.1.

## User actions

No additional setup is required.
