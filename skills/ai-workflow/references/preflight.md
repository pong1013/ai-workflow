# Repository Setup Preflight

Complete this preflight before creating a Feature Run.

## Upgrade compatibility

Check capabilities on each applicable checkout even after a Skills upgrade. Reuse compatible setup regardless of its age. The setup validator checks for known obsolete generated GitHub tracker conventions such as serial ticket dispatch and unqualified issue relationships. An identified legacy rule requires an explicit migration preview; retain any stricter custom project rules and resolve ambiguous or conflicting instructions. Never require a new receipt or rewrite settings simply because a new workflow is installed. If required evidence is missing, identify the affected checkout and missing capability, then stop before mutation and request [explicit migration](../../setup-matt-pocock-skills/SKILL.md#upgrade-checks). Resolve contradictions at the Exception Gate. Compatibility does not verify prior work or confer authority. Apply [checkpoint validation](checkpoints.md) independently, including the Resume Gate for missing approvals.

## Select a project

Resolve `projectResolver` relative to the installed ai-workflow Skill. Require [the bundled Setup resolver](../../setup-matt-pocock-skills/scripts/resolve_project.py) and stop before mutation on a missing or substituted mapping. For single-target Fast Workflow run `python3 <resolver> <launch-root>` from a standalone repository. For Home Repo navigation read its instructions, ask for the intended project if unclear, then add `--target <exact-alias>`. The JSON identifies the mode, absolute target root and GitHub repository. An unknown or ambiguous pointer, duplicate alias, missing checkout or identity mismatch stops resolution. Never silently fall back to another target, clone, or run Setup. Request explicit Setup in the affected repository if required.

For Full Workflow require the registered [Feature project resolver](../scripts/resolve_feature.py) and [multi-repository selection and scope procedure](multi-repository.md#select-projects-and-route-issues). Resolve all intended target aliases in one call, record the launch separately, and route scopes only after Grill. Fast Workflow continues using the single-target Setup resolver.

Run the checks below on the launch root and each selected target. Read each repository's own instructions before acting there. Record the launch and resolved identities separately. Use each applicable target root for commands, Contract and branch operations, and the approved checkpoint location defined in [checkpoints](checkpoints.md). Re-resolve and compare identities before writes and on resume. Require explicit approval for each affected workspace. A pointer does not grant write authority.

Load relevant knowledge only. Follow the target's domain pointers and consult Home's shared glossary, standards or system ADRs only when the task needs them. For ordinary conventions prefer Target Repo over Home Repo over workflow defaults. Enforce all safety restrictions together. On contradictory restrictions, pause at the Exception Gate before changes and explain the conflict.

## Check repository evidence

1. Resolve the current repository root and read applicable `AGENTS.md` and `CLAUDE.md` instructions.
2. Require `docs/agents/issue-tracker.md` and `docs/agents/domain.md`.
3. If either file is missing, stop and ask the user to run `$setup-matt-pocock-skills`. Do not invoke it automatically or create a Feature Run.
4. Require the configured issue tracker to be GitHub for this release. An unsupported tracker enters the Exception Gate from `repository-setup`; it does not create a Feature Run or checkpoint.
5. Compare the configured owner/repository with current Git remotes. A missing, ambiguous, fork/upstream, or conflicting target enters the same pre-run Exception Gate.
6. Check that `gh` is available. Check authentication and repository access before the first GitHub-dependent read or write; never store credentials in repository files or checkpoints.
7. Read `.agents/project-contract.md`. Run the bundled Setup helper `scripts/validate_setup.py <root> --require-github --remote-name <configured-name> --require-contract` from the setup Skill. Check the actual verification command, safety policy and live evidence as described in [workspace-and-contract.md](workspace-and-contract.md). Missing or incomplete Contract blocks run creation. Request explicit `$setup-matt-pocock-skills` and stop without writes. Conflicting evidence enters Exception.

If `.agents/setup/receipt.json` or `.agents/setup/home-permissions-receipt.json` exists, treat each only as a candidate provenance handoff. Validate each applicable receipt independently with the setup receipt validator using its exact source-relative path (`--receipt .agents/setup/home-permissions-receipt.json` for Home permission setup) against the current repository, approved plan, and live outputs before importing it into a Feature Run. A valid receipt supplies `setup/configuration` evidence but no approval authority. Missing, invalid, stale, or mismatched evidence remains unverified and enters Exception when its changes cannot otherwise be explained.

Do not repeat stable setup questions on every run. Revalidate live repository identity, remote, tools, and access, and ask only when evidence is missing, unsafe, unsupported, or contradictory.
