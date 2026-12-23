# Shared execution harness

Internal reference for controllers. Use only the requested operation on the controller's target repository. Return observed evidence and blockers to the caller. The controller owns state, approvals, assignments, acceptance, commits and delivery. No operation creates authority or advances a run.

## Contract

For Full Workflow, this historical section name refers to read-only discovery of project policy. It does not require a standalone Contract file. A valid legacy Contract remains a supported source during migration.

Read applicable repository instructions, executable tooling, CI, docs and Git configuration. Interpret natural-language project policy in AGENTS.md regardless of heading names, layout or wording. Cross-check the actual command definitions, repository documentation, CI jobs and Git identity and workspace evidence. Do not infer complete verification from a focused test, an unexplained CI step, or a familiar build tool. Record observed commands separately from project policy, including the complete verification entry point, focused checks, workspace restrictions and delivery constraints.

Run the read-only [project policy discovery helper](../../setup-matt-pocock-skills/scripts/discover_project_policy.py) with the exact checkout root. It reports explicit command declarations, restrictions and the inspected sources, and detects concrete competing verification declarations or missing build targets. It supports a valid legacy Project Contract during migration; if both sources specify conflicting complete checks, stop. The helper does not interpret arbitrary Markdown semantics, execute commands, or establish effective permissions. Interpret context and source evidence yourself; do not force a fixed file template or disregard project-specific restrictions that the helper cannot classify. If necessary information or executable evidence is uncertain, missing or contradictory, report the affected sources and request clarification before continuing. Do not silently select a weaker verification command. Discovery is read-only. The Full resolver returns per-repository policy evidence from the same helper. Record all applicable sources and interpret safety restrictions, then bind the verified declared commands and restrictions to the intended root and approved workspace. Do not copy the policy from the launch Home into a selected Service. Re-discover on the actual authorized checkout before dispatch, tests, review and delivery, and on Resume. A changed source hash requires reconciliation against approved mutations; unexpected conflicting or missing evidence invalidates earlier verification and blocks the affected operation until resolved.

## Workspace

Inspect branch, status, diff, worktrees, default branch and naming policy. Resolve the base commit. Before the first write, follow [baseline capture](configuration-reconciliation.md) to enumerate every pre-existing path, hunk and hash. Record separate staged, unstaged and untracked digests in `workspaceBaseline.pendingDiffHashes` using the delivery view. Use equivalent live Git evidence where maintainer tooling is unavailable.

A clean dedicated branch or managed worktree can be reused with its baseline. Report ambiguous ownership or a needed checkout change to the controller. Never stash, discard, stage or overwrite unrelated work. Report drift before further writes.

## Workers

Use a fresh Implementation Agent and Quality Agent for the approved unit of work. Give both the approved behavior and seams, project instructions, verified project policy, baseline, current mutation evidence and disjoint path or hunk assignments. Launch concurrently and join both before final checks.

- Implementation owns production code and assigned unit tests.
- Quality independently derives acceptance or integration tests and reviews product changes read-only. If writes overlap, launch Quality concurrently in patch/design-only mode. It returns a patch or test design for the owner to apply.

Workers return changed paths and hunks with before/after hashes, checks, findings and blockers. They never stage, commit, push, publish tracker changes or approve their own work.

## Verification

Compare reported mutations with the live diff and ownership. Run affected focused checks. When complete verification is required, both controllers use this procedure before executing it, including after fixes, on Resume and at handoff. Never skip permissions, live policy discovery, ownership checks, independent reviews, combined integration acceptance or delivery gates.

1. Resolve the registered `verificationEvidence.helper` from the retained Full controller. Run `python3 -B <controller>/scripts/verification_evidence.py <snapshot.json>` using the [read-only helper](../scripts/verification_evidence.py). The controller constructs the snapshot independently of worker claims. Missing helper, malformed output, uncertainty or stricter project policy requires fresh verification.
2. Supply exactly `current`, `evidence` and booleans `trusted`, `release` (formal release), `changesetOnly`. Build `current` from nonblank strings `runId` (unique per Run, stable across Resume), `repository` (canonical identity), `scope` (check coverage and exact checkout), `command` (complete project command), `inputsHash` and `environmentHash`. Hash canonical sorted, length-delimited records as `sha256:` followed by 64 lowercase hex digits. Include effective file paths, modes and bytes across code, tests, dependencies, policy and configuration, including relevant pending and generated inputs. Bind OS, architecture, runtime, installed tool and dependency versions and relevant settings. Include Git metadata if observed by the command. Omit secrets and disable reuse if any input cannot be safely established.
3. Use the latest applicable recorded complete attempt as `evidence` (or null). A pass stores its original current fields plus `outcome: "pass"` and `complete: true`. Set `trusted` only after independently checking Run provenance, original revision, diff, successful exit, output, any `HARNESS_VERIFICATION_STATUS`, unchanged inputs during execution and absence of later invalidation. Never trust a checkpoint flag alone or fall back past a failed check.
4. Set `changesetOnly` only after proving the entire delta consists of ordinary note additions or edits under `.changeset/` and the project separates release metadata from product inputs. Exclude only these approved note inputs from the product digest consistently. Keep README, configuration, mixed or uncertain changes subject to normal verification. Track the complete diff separately for review and delivery.
5. For `full`, run the complete command. For `reuse`, cite the validated original evidence. For `preview`, also run the project release preview in a disposable checkout of the candidate. For `full-and-preview`, run both fresh checks. Preview failure blocks acceptance. A preview never substitutes for missing product evidence. Formal Release always requires fresh complete checks on the final version. Record the decision, exact checks, results, checked diff identity and limitations. Recompute after any change.

## Git

Only the controller may perform a local commit after the required approvals, verification and independent review. Recheck status, diff, ownership and the verified revision immediately before staging. Stage only the approved paths or hunks. Compare the index against the approved change set before committing. If the index contains unrelated work or isolation fails, stop without committing or disturbing that work. Otherwise create one local commit using the approved scope and return its identity. Never infer authorization to push, open a PR, merge or close issues.
