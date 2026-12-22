---
name: setup-matt-pocock-skills
description: Configure one repository's issue tracker, domain-document layout and natural-language AGENTS.md project policy for the Matt Pocock-derived engineering Skills; delegate Home Repo permissions after compatible core setup. Use explicitly once per repository before $ai-workflow or the tracker-aware Skills.
---

# Setup Matt Pocock Skills

Configure the repository-specific values consumed by `$to-spec`, `$to-tickets`, `$code-review`, `$grill-with-docs`, and `$ai-workflow`. This Skill is installed in USER scope but writes only to the current repository after explicit confirmation. In Home Repo mode, delegate permissions to the registered standalone Skill after core setup succeeds. It never creates a Feature Run.

## Explore

Read existing evidence rather than guessing:

- repository root, `git remote -v`, and `.git/config`;
- root `AGENTS.md` and `CLAUDE.md`, including an existing bounded Agent-skills block;
- `CONTEXT.md`, `CONTEXT-MAP.md`, `docs/adr/`, and context-scoped ADRs;
- `docs/agents/` and `.scratch/`;
- genuine monorepo signals such as workspace manifests and multiple populated packages.

## Upgrade checks

When upgrading an existing GitHub project, first run
`python3 <skill-root>/scripts/validate_setup.py <root> --require-github --remote-name <configured-name> --require-project-policy`.
Confirm the current instructions, verification capabilities and policy still agree with that evidence. If compatible, skip core writes without refreshing a receipt or repeating settled setup questions. A new Skill alone does not invalidate core setup. For a confirmed Home Repo, continue directly to the Home permission handoff below; for a standalone repository, stop. Resolve conflicting identities, instructions or policies with the user before changing anything.

When explicitly asked to retire an existing Project Contract, follow the [single-repository migration procedure](../ai-workflow/references/project-migration.md). This independently reviewed operation handles AGENTS-only policy conversion, duplicate global rule cleanup, dependency deferral and recoverable retirement.

A compatible historical Project Contract remains usable during the migration period. If such a checkout needs legacy Setup repair, use the explicit compatibility path below, preserving existing custom tracker, domain, instruction and Contract contents. A fresh repository uses the AGENTS.md policy path. Never create a legacy Contract to repair a new AGENTS-only setup. If a policy source or existing document conflicts, show the evidence and resolve it before previewing any changes.
## Confirm the configuration

Take one section at a time and lead with the evidence-backed recommendation.

### Home Repo or standalone

Default to standalone when there is no navigation section and no request for a Home Repo. A Home Repo is an independent GitHub checkout with its own tracker, AGENTS.md policy and shared domain documentation. For a Home Repo, confirm the project list and local paths against the user's intent. Keep code, project-specific instructions, tracker, policy and documentation in each target. Setup acts on one repository only. Run this same Skill separately in each unconfigured target.

Use `AGENTS.md` for navigation. If only CLAUDE.md exists, pause for a decision on creating AGENTS.md before configuring Home mode. For new managed pointers add one `--home-project api ../api example/api` per alias to the GitHub command for preview and apply. Repeat the full list on later updates. This adds a bounded `## Other Repos` section just before the end marker below. Review pointer changes with the rest of the plan. Do not add managed pointers over an existing user-owned list. Preserve a user-owned section outside the managed block, following the same syntax:

```text
## Other Repos

- api (payments service) — ../api — https://github.com/example/api.git
```

Use one unique alias, optional parenthesized purpose, local path relative to Home or absolute, and a credential-free GitHub clone URL ending in .git (HTTPS or git@github.com:). Keep each Home's registered aliases limited to its own direct projects. For nested navigation, explicitly select each registered hop with a slash-separated alias path such as project/api; the slash separates aliases and is not a filesystem path. Each intermediate Home has its own independent approved permission decisions. Do not duplicate its Service pointers or permission levels in an outer Home. After core Setup, delegate Home permissions before resolving any target checkout. Use the Home's registered aliases, paths and clone identities to discuss permission decisions; do not inspect denied or undecided targets. The dedicated permission Skill verifies identities only for targets the user allows it to inspect. Any later selected target Setup is a separate explicitly authorized operation.

### Issue tracker

Explain that the tracker is where specs and tickets live. Recommend the provider matching the configured remote, with GitHub as the default when a GitHub remote exists. This release supports exactly three setup choices: GitHub, GitLab, or Local Markdown. Record exactly one choice in `docs/agents/issue-tracker.md`. If the user requests Jira, Linear, or another provider, stop and explain that its configuration contract is not defined in this release; do not hand-write an unvalidated tracker configuration.

This `ai-workflow` release executes only GitHub tracker operations. If the user chooses GitLab or Local Markdown, record the choice accurately and disclose that `$ai-workflow` will stop at its Exception Gate rather than pretending support.

### Domain docs

Default to one root `CONTEXT.md` and `docs/adr/`. Offer a `CONTEXT-MAP.md` with per-context docs only when existing monorepo evidence warrants it.

### Project policy

Apply [shared discovery](../ai-workflow/references/harness.md#contract) in the current repository. AI interprets the existing instructions, project documentation, build tools, CI and Git evidence and proposes project-specific settings. Confirm missing information or contradictions with the user. Verify the actual complete check safely before declaring the policy ready.

Prepare a credential-free full AGENTS.md draft outside the repository. Keep every existing custom instruction, retaining its structure and order; add the necessary project information in natural language using the project's established style. State the actual complete verification command explicitly, identify focused test commands if applicable, and preserve project-specific restrictions. For example:

```markdown
Before handing off, execute `make verify` for complete verification.
Run `make unit` for focused checks.
Never modify generated schema files.
```

The heading names and document layout are the project's choice. A standalone Contract is unnecessary. The user reviews the complete policy, including its verification commands and specific restrictions, together with the minimal Setup diff. The helper independently cross-checks explicit declarations with project evidence and performs only deterministic validation and file operations. Workflow sequencing, scheduling, review, Gate authority and delivery rules remain in the installed Skills, including the [shared harness](../ai-workflow/references/harness.md) and [GitHub flow](../ai-workflow/references/github-flow.md).

## Preview and write

Show the complete proposed files and instruction blocks before mutation. The plan preserves compatible `.gitignore` content and adds `.agents/setup/` only when existing rules do not effectively ignore the receipt. Obtain the Setup Confirmation Gate, then recheck repository identity and status.

Use these seed files as relevant:

- [issue-tracker-github-policy.md](issue-tracker-github-policy.md) (new Setup)
- [issue-tracker-gitlab.md](issue-tracker-gitlab.md)
- [issue-tracker-local.md](issue-tracker-local.md)
- [domain.md](domain.md)

Write the selected tracker instructions to `docs/agents/issue-tracker.md` and the domain instructions to `docs/agents/domain.md`. Replace template repository identifiers with the confirmed target. Never write credentials, tokens, CLI sessions, or secrets.

Use the bundled deterministic helper for every provided tracker choice. Run it without write flags to produce the preview, substituting the confirmed values:

```bash
python3 <skill-root>/scripts/configure_repository.py <repository-root> \
  --agents-file <draft-path> \
  --tracker github \
  --github-repository <owner/repository> \
  --remote-name <remote-name> \
  [--instruction-file AGENTS.md]

python3 <skill-root>/scripts/configure_repository.py <repository-root> \
  --agents-file <draft-path> \
  --tracker gitlab \
  --tracker-repository <group/repository> \
  --remote-name <remote-name> \
  [--instruction-file AGENTS.md]

python3 <skill-root>/scripts/configure_repository.py <repository-root> \
  --agents-file <draft-path> \
  --tracker local-markdown \
  [--instruction-file AGENTS.md]
```

Use `--agents-file` for a new unified Setup. Confirm the exact workspace and complete policy as part of the Setup Confirmation Gate. The explicit compatibility flag `--contract-file` remains available for historical installs needing repair; it may also require `--migrate` on both calls. Use it only for the separately reviewed legacy Contract path. Bootstrap Workspace and Contract Persistence approvals remain required for a legacy Contract write, expressed using `--workspace-confirmed --contract-confirmed` with apply. Migration and retirement of existing Contracts are independent operations and the AGENTS-only Setup never silently overwrites or removes an existing Contract.

The preview prints a `Setup plan token` bound to the repository, fetch/push remote URLs when applicable, selected options, target-file set, baseline contents, and proposed contents. After the Setup Confirmation Gate, rerun the identical command with `--apply --confirmed --plan-token <approved-token>`. Any intervening file, routing, option, or remote change invalidates the token and requires a new preview and approval. The AGENTS policy path also binds supporting policy evidence, including the relevant Build/CI and documentation files. Backup precedes writes; validation or receipt failures restore original files, retaining recoverable backup if restoration is incomplete. The helper refuses an unconfirmed write, preserves content outside the managed block, rejects symlink targets, and is idempotent. Non-GitHub configuration remains truthful, but `$ai-workflow` cannot execute it in this release.

A successful mutating apply also writes `.agents/setup/receipt.json`. The `.agents/setup/` ignore rule is an ordinary setup-managed `.gitignore` mutation: it appears in the preview, approved target set, plan token, apply drift checks, and receipt evidence, while all compatible existing `.gitignore` content is preserved. Setup uses Git in an isolated temporary repository, mirroring relevant nested `.agents` ignore files, to confirm the proposed final content effectively ignores `.agents/setup/receipt.json`; a later root negation therefore causes an explicit appended rule, while an incompatible lower-level negation stops setup before writes. Apply repeats this validation before writing any setup-managed output. Setup never writes `.git/info/exclude`. The credential-free receipt records repository and approved-plan identity plus setup/configuration provenance and before-and-after hashes for only the managed outputs changed by that apply. Unchanged managed outputs remain bound into the plan token. It is evidence only and explicitly carries no approval authority. A no-op apply neither creates nor replaces a receipt.

The new Setup uses AGENTS.md as the shared project policy source, creating it from the reviewed draft if needed. Keep CLAUDE.md, existing compatible tracker and domain documents, and ADRs unchanged. The helper adds or validates the tracker/domain reference block mechanically. Earlier setups using the explicit legacy flag retain their original managed-block behavior for compatibility.

Bound the managed content exactly:

```markdown
<!-- ai-workflow:agent-skills:start -->
## Agent skills

### Issue tracker

[one-line tracker summary]. See `docs/agents/issue-tracker.md`.

### Domain docs

[one-line domain layout summary]. See `docs/agents/domain.md`.
<!-- ai-workflow:agent-skills:end -->
```

Preserve all surrounding user content; only user-reviewed policy additions and the generated bounded block may change. If an unbounded legacy `## Agent skills` section exists, show the exact migration and obtain confirmation rather than duplicating it. Do not create or update triage configuration in this release, even when another triage Skill is installed.

## Validate and finish

Run the bundled `scripts/validate_setup.py <repository-root> --require-project-policy` after writing. The validator uses the same isolated Git ignore check as preview and apply, accepting effective broader rules such as `.agents/` and rejecting ineffective or negated coverage. This checks ignore rules independently of whether the receipt is tracked; tracked files still remain observable to reconciliation. `$ai-workflow` runs it with `--require-project-policy --require-github --remote-name <name>` so the validator reads that remote from the live Git worktree and compares it with the concrete configuration. Validate the receipt before handing it to another task:

```bash
python3 <skill-root>/scripts/validate_setup_receipt.py <repository-root> \
  --plan-token <approved-token>
```

Receipt validation re-renders every output in the approved setup plan and rejects repository, plan, target-path, live-content, hash-chain, or self-consistency drift. For the AGENTS policy path, the receipt binds the entire reviewed AGENTS.md output and supporting project evidence by hash. Existing legacy Contract receipts remain valid using their original scope. Complete `docs/agents/*.md` outputs must be render-equivalent; only the setup-owned bounded blocks are compared in `AGENTS.md` and `CLAUDE.md`. The receipt's `checksum` is the SHA-256 hash of canonical JSON with sorted keys and compact separators after omitting the `checksum` field. This unkeyed checksum detects accidental corruption and non-self-consistent local edits; it is not a signature and cannot authenticate evidence against a local actor able to rewrite both receipt and checksum. Receipt validation never supplies approval authority. Show the core diff. For standalone repositories, stop without staging, committing, pushing, or starting `$ai-workflow`. For Home mode, continue to the separately approved permission handoff below.

Users may edit `docs/agents/*.md` later. Re-run this Skill only to validate or intentionally change the repository setup.

## Home permission handoff

Use this stage only after the core Repository Setup has passed the existing tracker, domain and complete project-policy validation through AGENTS.md or an existing compatible legacy Contract, including when an existing compatible Home skipped core writes. Standalone Setup follows its existing validation and finish procedure without invoking the permission Skill. If the user requested Home mode but navigation has yet to be registered in AGENTS.md, resolve that missing core setup before continuing.

For a confirmed Home checkout, run the bundled read-only handoff helper:

```bash
python3 -B <skill-root>/scripts/setup_permissions_handoff.py <repository-root> --expect-home
```

For an already configured checkout without a prior Home/standalone decision, omit --expect-home to inspect its AGENTS.md mode. The helper identifies the exact checkout and configured GitHub identity, verifies core Setup compatibility in Home mode, and returns the registered permission Skill and its preview command. It uses AGENTS.md as the canonical Home navigation source and does not inspect child checkouts, execute the permission preview or apply, write configuration, or create a run.

When the returned mode is home, explicitly invoke the bundled [`$setup-home-repo-permissions`](../setup-home-repo-permissions/SKILL.md) in the same verified Home checkout. Follow its own discovery, incremental comparison, confirmation, plan-token preview, independently approved apply and verification instructions. Use the returned previewArgv as the read-only baseline command; pass explicit permission or shared setting changes only after the user has confirmed the intended decisions. Existing unchanged decisions are retained, and an unchanged permission preview stops without writing or refreshing a receipt.

Core Setup approval and the core Setup plan token, plus Contract Persistence approval if a legacy Contract was selected, authorize only core Setup. They do not authorize the permission preview's writes or new access decisions. The permission plan token and explicit approval must match the independently displayed permission plan. If the user declines or a conflict remains, preserve the completed core Setup and existing permission settings, report the pending permission stage, and stop.

The delegated Skill acts only on this Home's tracked policy and ignored local configuration. It cannot authorize changes in another registered repository, recurse into target Setup, alter global Codex configuration, trust the Home, or bypass Workflow Gates. A non-Deny identity probe is limited to the approved repository's Git identity and relevant configured tracker remote. No target project content is explored by the handoff helper.

Validate the two Setup receipts independently when present. The core receipt remains in .agents/setup/receipt.json and permission Setup's durable receipt remains in .agents/setup/home-permissions-receipt.json. If a legitimate permission ignore-rule update invalidates the earlier core receipt, retain its bytes, report its stale status, and treat it as unverified under the existing reconciliation rules. Do not rerun core Setup just to refresh evidence. Present the resulting Home permission status, actual enforcement limitations and any new Session requirement, then stop without staging, committing, pushing, or starting either Workflow.

## Provenance

Adapted from Matt Pocock's `setup-matt-pocock-skills` at the commit recorded in [UPSTREAM.md](UPSTREAM.md).
