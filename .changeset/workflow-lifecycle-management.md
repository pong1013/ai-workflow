---
"ai-workflow": minor
---

Simplify Repository Setup around a shared, natural-language `AGENTS.md` project policy for Full and Fast Workflow. Introduce recoverable managed version installation, stable-release discovery and a shared daily notification cache, the independently invokable `$update-ai-workflow` Skill, version-pinned active and paused Runs, approved forward and reverse Repository migrations, rollback, inactive Run review and safe pruning of unused versions. Add Changesets and maintainer-reviewed Release PR automation, with stable publication gated on exact candidate verification and live acceptance evidence.

## Compatibility

The current controllers require a complete managed installation. Active and paused Runs retain their original version and new Runs use the activated package. Existing compatible legacy project policies remain readable for migration and historical Runs. New development in a repository requiring migration pauses until the required repair is verified. Ordinary Workflow updates preserve Service Repository files and Git state.

## Breaking Changes

Yes

## Migration

For existing commit-based unmanaged installations, use the reviewed pinned bootstrap with the matching legacy source to adopt the installed Skills and create a recoverable backup. New Setup places project-specific policy in `AGENTS.md`; existing Project Contracts can be retired through previewed, independently approved migrations that preserve project restrictions, tracker identity, custom content and Run dependencies. Rollback provides a separate reverse-migration path for incompatible repositories.

## User actions

Review the installation or `$update-ai-workflow` preview and approve the exact plan before applying. Restart Codex after successful activation. Review required repository migrations individually, and resume historical Runs using their original pinned package.
