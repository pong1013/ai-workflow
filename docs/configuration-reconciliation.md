# Configuration reconciliation lifecycle

`$ai-workflow` accounts for durable configuration as part of the requesting feature. Configuration reconciliation is an automatic state before feature review, not a new approval Gate. The controller owns transitions, ticket commits, and external operations; workers return changes and evidence without committing.

## From setup to a Feature Run

1. Explicitly invoke `$setup-matt-pocock-skills`. Its preview binds the exact outputs, options, remote identity, and preserved content to a plan token. Setup Confirmation approves that exact preview. Apply refuses drift and validates effective ignore coverage before writing.
2. A successful mutating apply writes ignored `.agents/setup/receipt.json`. Preview, apply, and setup validation share an isolated Git check of effective receipt ignore coverage, preserving compatible broader rules such as `.agents/` and rejecting ineffective or negated coverage. Ignore validation is independent of index tracking; a tracked receipt remains observable to reconciliation. A no-op apply leaves any existing receipt untouched. Setup validates and reports changes but never commits or pushes.
3. `$ai-workflow` checks repository instructions, tracker identity, live remotes, tools/access, and the complete project policy from AGENTS.md and any compatible historical Project Contract. Missing setup stops before a Feature Run. Unsupported tracker execution or conflicts enter pre-run Exception. Explicit legacy Contract persistence and branch/worktree mutation retain their own explicit authorities.
4. Establish workspace ownership and capture the resolved base commit, path/hunk/hash baseline, and independent pending Git surface hashes before the first run write. A baseline records unrelated work without authorizing changes to it.
5. Validate any setup receipt before importing it. Mechanical, preview-approved setup required by the feature becomes its first blocker ticket. Semantic workflow changes, product-scope expansion, or project policy conflicts enter Exception for an explicit inclusion or separate-run decision. Grill project-knowledge writes also need approved ticket ownership or an explicit Exception disposition before commit/reconciliation.
6. Publish the canonical GitHub parent only after Specification approval, and the blocker graph only after Ticket Breakdown approval. Implement and independently verify/review dependency-ready tickets with disjoint ownership and approved worktrees, within available agent capacity. Append mutation events after meaningful actions; retain failed quality rounds separately. Commit and integrate each changed ticket only after ticket-quality passes. After the first independently accepted integrated ticket in each changed repository, a separately approved Draft PR Gate authorizes an exact initial push and draft creation. Continue later work locally.
7. After the final ticket commit, enter `configuration-reconciliation`. Resolve all live mutations and hash chains before complete feature verification and fresh Standards/Spec review. A new owned fix repeats ticket work, quality, commit, and reconciliation.
8. Verify the combined integration against pinned revisions and independent review evidence across every selected repository. Validate each changed repository’s final Delivery against live index/worktree surfaces, disclose exact residual baseline work in its existing Delivery Gate, then obtain its separate approval of final push and update/ready operations on the existing draft. Complete only after all required effects and pinned no-change scopes are verified. A final PR may include a closing reference only for an issue completely covered by that one PR. Drafts, commit messages and shared multi-PR issues use qualified non-closing references. The controller never merges or directly closes issues.

## Baseline and observable Git views

Run from the repository root, substituting its resolved feature base SHA:

```sh
python3 scripts/validate_state_machine.py skills/ai-workflow/references/state-machine.json \
  --repository-root . --baseline <base-sha> --emit-reconciliation-view
python3 scripts/validate_state_machine.py skills/ai-workflow/references/state-machine.json \
  --repository-root . --emit-delivery-view
```

Copy the first output into `workspaceBaseline`; also retain the second output's `pendingDiffHashes` there before writes. Reconciliation combines committed base-to-HEAD changes, index, unstaged, and non-ignored untracked changes into one final view. Delivery uses HEAD as its comparison base and additionally hashes staged and unstaged raw patches independently, plus a length-delimited untracked path/mode/content stream. Thus base=A, index=B, worktree=A is dirty even though its final worktree diff is empty. Ignored disposable runtime files are outside the observable durable scope; tracked files remain observable regardless of ignore rules.

Every baseline entry retains `path`, `hunk`, `contentHash`; retain emitted `beforeHash`, `afterHash`, `surface`, and mixed `origins` too. Text entries hash the exact zero-context patch body; side hashes preserve CR and final LF bytes. Binary/untracked whole-file identities bind Git mode and exact bytes. A tracked mode change gets its own `file-mode` entry. Renames are observed with `--no-renames` as deletion/addition; never infer identity from a filename. External diff and textconv transformations are disabled. Ambiguous shifted hunk identities block instead of being guessed.

For an illustrative tracked file changing `A\n` to `B\n`, the observable entry is shaped as follows. Digest notation in these documentation examples is symbolic; use the full emitted `sha256:` plus 64 lowercase hex digits in executable instances.

```json
{
  "baseCommit": "<resolved-base-sha>",
  "entries": [{
    "path": "config.txt", "hunk": "@@ -1 +1 @@",
    "contentHash": "sha256:<digest of -A\\n+B\\n>",
    "beforeHash": "sha256:<digest of A\\n>",
    "afterHash": "sha256:<digest of B\\n>", "surface": "unstaged"
  }],
  "pendingDiffHashes": {
    "staged": "sha256:<digest of staged patch>",
    "unstaged": "sha256:<digest of unstaged patch>",
    "untracked": "sha256:<digest of untracked stream>"
  }
}
```

The exact empty-byte digest, useful for a clean baseline, is `sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.

## Append-only mutation ledger

Each meaningful action appends one event per affected path/hunk, never a keystroke log. `sequence` starts at 1 and is contiguous globally; `stage` is a registered controller state; `ticket` is an approved issue identifier string or null. Four provenance categories are valid:

| Category | Meaning and ownership |
| --- | --- |
| `ticket-owned` | Approved current ticket work; non-null approved ticket required. |
| `setup/configuration` | Independently validated receipt output; ticket or explicit Exception alternative required, with one receipt import per event. |
| `project knowledge` | Durable domain/ADR knowledge; ticket or explicit Exception alternative required. |
| `pre-existing unrelated` | Exact unchanged baseline hunk; null ticket, unchanged content/terminal hashes, no new work claim. |

```json
{
  "sequence": 1, "stage": "ticket-work", "ticket": "#11",
  "provenance": "setup/configuration", "path": "docs/agents/domain.md",
  "hunk": "@@ -0,0 +1,14 @@",
  "beforeHash": "sha256:<before affected bytes>",
  "afterHash": "sha256:<after affected bytes>"
}
```

The first event anchors to the live before-state or captured baseline after-state; each next `beforeHash` equals the preceding `afterHash`, and the terminal state matches the live view. An independently validated imported setup prefix may predate baseline capture: its terminal state must bind to the baseline before later events continue. Import does not replay setup. Do not relabel history: authorized changes to a baseline hunk append new owned events and lose eligibility as unchanged unrelated residuals.

Historical actions may cancel: tracked `A\n → B\n → A\n` leaves no final hunk, while both ledger events remain. An absent chain needs at least two events, joined hashes, and independently anchored first/terminal hashes against the resolved base commit and restored live bytes or Git mode. Equality of ledger endpoints alone cannot authorize a canceled history. Provenance, ticket/Exception ownership and receipt checks still apply to every event; a disappearing captured baseline hunk still blocks.

The validator anchors original-side text ranges, preserving CR and final-LF bytes. Entirely restored files support insertion/deletion cancellations with differing counts when base/live bytes and mode match exactly, original-side bounds are valid, and old/new boundaries align. Zero-count original sides anchor the insertion boundary; positive sides anchor the affected lines. When other same-file hunks remain, canceled ranges require matching positive before/after start/count, and independent hunks must not overlap or change preceding line counts. Shifted identities, count-changing histories with other live changes, overlap or whole-file ambiguity require independently supported evidence at Exception. Binary/whole-file cancellation binds identical base/live raw bytes and mode; created-then-deleted paths must be absent; canceled mode changes bind the restored Git mode separately. Restored endpoints do not authenticate intermediate historical writes. These historical cancellations are distinct from staged `B`/worktree `A`: Delivery continues checking the separate live Git surfaces and rejects that dirty state.

For a null-ticket setup/project-knowledge disposition, `approvedAlternatives` binds `eventSequence`, `authority: "exception"`, and a nonempty `approvalReference`. The controller resolves that reference against actual user approval; a JSON string never creates authority. The separate round ledger records attempts, exact checks, both review axes, and next actions, preserving failures and retries.

### Commit-relative evidence for integrated tickets

When later commits shift earlier hunk coordinates, preserve their original mutation events. For a clean captured baseline and clean live index/worktree, the controller can use commit-history evidence instead of comparing historical coordinate strings to the final patch. This route requires every intervening commit from the exact base to HEAD to be a contiguous single-parent commit. Record its full parent/commit IDs, all canonical per-parent hunk and file-mode hashes, the approved ticket identity, approval reference and accepted round sequence.

Use the same reconciliation or delivery validator with an additional `commitHistory` array. Each record contains `baseline`, `commit`, `ticket`, `approvalReference`, and `roundSequence`. The referenced `roundLedger` entry must bind the same ticket and parent/commit, passing checks and both passing review axes. Use the original commit-tagged events when their `baseline` and `commit` are already recorded. When earlier worker actions have no commit yet, append an `eventSequences` list to the accepted commit-history record. It contains every event assigned to that commit, including all events already tagged with its ID. It must be sorted, unique and preserve the original order across commit groups. Every event must retain its approved ticket, stage, provenance, path, hunk and before/after hashes. Any recorded parent or commit must agree with the accepted commit, and directly tagged events must retain the exact parent.

For a stable per-parent path/hunk identity, several worker and repair actions can form the complete hash chain. For example, two events with byte hashes `A→B` and `B→C` are acceptable for one Git hunk whose original and committed sides hash to `A` and `C`. The first and last sides must equal the actual parent-to-commit hashes, every adjacent link must match, and the resulting identities must match every canonical committed hunk and mode change exactly. Retain each event in the append-only ledger and bind it by sequence when accepting the commit. Do not add a synthetic `A→C` event or rewrite the earlier events to tag their commit. Endpoint and adjacency validation does not independently authenticate intermediate bytes. Resolve the actual approval and action/round evidence before accepting the proof. This bounded route rejects omitted and duplicated events, histories interleaved across accepted commit groups, canceled keys absent from the accepted commit, and identities that cannot be anchored to the Git hunk within the ticket. Use the existing hunk-chain route where independently provable, or enter Exception for other ambiguous histories. Imported Setup receipts require the retained-source handoff. Unrelated pending writes and Exception alternatives remain outside the clean commit-history route.

For newly created whole-file Grill knowledge recorded before ticket assignment, a `knowledgeBindings` entry names the `path`, ordered `eventSequences`, approved `ticket`, accepted `commit`, `approvalReference` and `snapshotPath`. Keep the exact terminal pre-ticket bytes in a Git-ignored, untracked regular file below `.agents/runs/` before further edits. The validator checks the chain from absence to that snapshot, confirms the path was absent at the feature base and commit parent and was untouched by intervening commits, and requires the accepted commit to add it with complete canonical commit evidence. Keep every original event, including null-ticket history. An approval reference is evidence for controller revalidation and never grants authority by itself. Snapshot hashes verify the recorded chain endpoints and do not authenticate intermediate edits.

The controller resolves every approval and accepted round against actual current-task evidence, and derives the final view from the proven, complete commit sequence against live Git. A missing or unverifiable history, snapshot, dirty surface, replaced Git object or hidden index change blocks this alternative; route through the regular procedure or Exception as applicable. Do not reclassify old entries or change their coordinates to make validation pass.

## Setup receipt schema and trust

The setup renderer emits schema version 1 with `repository` identity (`root`, `remoteName`, `tracker`, `trackerRepository`), `approvedPlan` (token, tracker, repository options, remote name, domain layout, instruction file), matching top-level `planToken`, nonempty `mutations`, `approvalAuthority: false`, and `checksum`. Remote URLs participate in plan-token binding rather than being copied into receipt identity. Each mutation contains `path`, `scope` (`complete-file` for agent docs, `ignore-rule` for `.gitignore`, or `managed-block` for instruction files), `existed`, full-file `beforeHash`/`afterHash`, `provenance: "setup/configuration"`, and changed `hunks`. Each hunk has a sequential `index` and before/after records containing `startLine`, `lineCount`, and `hash`. The checksum hashes canonical JSON excluding the checksum field.

For example, a one-line insertion has `before: {"startLine": 1, "lineCount": 0, "hash": "sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"}` and an `after` record with start line 1, count 1, and the inserted line's digest. Complete `docs/agents/*.md` outputs are render-validated; only bounded managed instruction blocks in `AGENTS.md`/`CLAUDE.md` are render-compared, preserving surrounding user content. Every unchanged output in the plan is also re-rendered. Render equivalence and setup idempotency remain separate checks.

```sh
python3 skills/setup-matt-pocock-skills/scripts/validate_setup_receipt.py . \
  --plan-token <retained-approved-token>
```

Omit the optional token only when unavailable, recording that limitation. This validator checks schema, self-integrity, repository/plan binding, live outputs and changed hunk hashes. Missing, stale, mismatched, or non-self-consistent evidence remains unverified; render-equivalent content alone cannot establish historical provenance.

After independent receipt validation, record one import per setup event:

```json
{
  "eventSequence": 1, "receiptPath": ".agents/setup/receipt.json",
  "receiptChecksum": "sha256:<digest of exact receipt file bytes>",
  "terminalHash": "sha256:<matching event afterHash>",
  "evidenceOnly": true, "approvalAuthority": false
}
```

The import checksum covers the entire receipt file's exact bytes and differs from its internal canonical-JSON checksum. Reconciliation checks the safe repository-local reference, exact-byte checksum, terminal binding, and every event chain; it does not duplicate the setup renderer. Preserve the referenced bytes if later setup would replace a receipt; revalidate any retained local receipt before import.

Receipts and checkpoints are local, non-authoritative evidence, never credentials or signatures. They detect accidental corruption, stale data, and non-self-consistent edits. A local actor who can rewrite both the evidence and its unkeyed checksum can forge self-consistency; defending against that requires an external trust anchor or managed signing key and is outside this release's approved threat model. Valid evidence cannot replace Setup, Workspace, Specification, Ticket Breakdown, Exception, Resume, or Delivery approval.

## Reconciliation outcomes and Delivery proof

```sh
python3 scripts/validate_state_machine.py skills/ai-workflow/references/state-machine.json \
  --repository-root . --reconciliation <instance.json>
```

The instance contains `workspaceBaseline`, complete `mutationLedger`, `setupReceiptImports` (empty when unused), and optional `approvedAlternatives`. Pass requires registered categories/stages, owned dispositions, contiguous sequences, anchored/joined/terminal hash chains, exact baseline identities, non-authoritative receipt imports, and no unexplained live hunks. Success supplies `configuration-reconciled` state evidence, allowing feature review. Missing events, broken chains, drift, invalid receipts, or changed unrelated hunks block. Owned fixes return to ticket work; consequential scope, project policy or provenance gaps enter Exception. Deterministic success does not establish external behavioral/E2E release readiness.

Before Delivery add:

```json
"delivery": {
  "configurationReconciled": true,
  "residualBaselineEntries": [
    {"path": "config.txt", "hunk": "@@ -1 +1 @@",
     "contentHash": "sha256:<exact unchanged baseline patch digest>"}
  ]
}
```

Use an empty list for clean delivery. Run `--delivery <instance.json> --repository-root .` with the same model. It reruns live reconciliation; the cached boolean cannot bypass it. Every pending hunk must match baseline and disclosure and have no owned mutation chain. Dirty surfaces must exactly match captured `workspaceBaseline.pendingDiffHashes`. Missing surface evidence remains unverified, including legacy baselines. Cancellations between index and worktree cannot pass as clean. Conservative raw-surface comparison can block moved hunk coordinates after feature edits; preserve work and resolve the ambiguity through Exception rather than weakening hashes.

The existing Delivery Gate displays all residual path/hunk/hash identities and continued presence alongside ordered ticket commits, complete round ledger, verification/review, limitations, branch/remote/target, exact final push, existing draft identity, final PR body, scope-safe issue reference evidence and ready-for-review action. The earlier Draft PR Gate also requires exact residual disclosure and proven accepted integrated changes for its initial push and draft creation. Each repository approval covers residual presence and only its own displayed operations bound to the current combined integration evidence, with no additional baseline-acceptance Gate. A verified no-change scope has no remote operation to approve. Revalidate live evidence immediately before external operations. Drift routes back to reconciliation/Exception, never silent staging or absorption. Remote failures retain nonterminal evidence and successful partial operations. All final effects require live proof before completion.

## Deferred configuration follow-ups

Intentional deferral requires explicit Exception approval of the exact standalone GitHub issue and target repository. Record exact mutation identities, provenance, reason, and originating feature issue/PR relationship. The issue is outside the current parent's child-ticket/dependency graph, and creates no automatic branch or run. A draft is structurally checkable with `--deferred-follow-up <draft.json>`:

```json
{
  "state": "exception", "authority": "exception",
  "approvalReference": "current task user decision approving this exact issue",
  "artifact": "standalone-github-issue", "inParentChildGraph": false,
  "automaticPostMergeBranch": false,
  "laterRun": "origin-pr-merged-and-new-workspace-gate",
  "originatingFeature": "https://github.com/owner/repo/issues/10",
  "reason": "Semantic configuration change deferred from this feature",
  "mutations": [{"path": "docs/agents/domain.md", "hunk": "@@ -1 +1 @@",
    "contentHash": "sha256:<exact patch digest>", "provenance": "setup/configuration"}]
}
```

Structural validation checks required evidence and declared boundaries, not actual GitHub publication or approval authenticity. The controller must resolve the approval reference and recheck tracker identity/access before publishing. A deferred issue is no excuse to deliver pending run-owned changes: isolate them only under approved ownership and reconcile again, or remain blocked. After confirming the origin PR merged, a later explicit request starts a new Feature Run with a new Workspace Gate before branch/worktree mutation.

## Resume and troubleshooting

Checkpoints at ignored `.agents/runs/<feature-id>.json` cache identities, baseline, full mutation/round history, receipt imports, dispositions, and approval references. Resume revalidates live repository, branch, GitHub relationships, diffs and receipt bytes. Missing historical provenance stays `unverified`; do not fabricate events from commit messages, silently upgrade old checkpoints, or restore approvals from checkpoint text. Use a Resume Gate when current-task approval is unavailable, and Exception for unresolved causality.

| Symptom | Required response |
| --- | --- |
| Receipt checksum, repository, token or rendered output drift | Preserve evidence, validate independent source, mark unverified and enter Exception if unexplained. |
| Missing receipt despite matching managed output | Do not infer setup causality from rendering; obtain independent evidence or an Exception disposition. |
| Missing event, discontinuous sequence, unknown provenance/stage | Resolve owned evidence/fix without rewriting prior history; reconcile again. |
| Baseline content/mode/hunk changed | Stop calling it unrelated; resolve ownership through reconciliation/Exception. |
| Delivery disclosure incomplete or raw index/worktree hashes changed | Block Delivery and inspect both surfaces; do not stash/stage unrelated changes. |
| Legacy checkpoint lacks baseline/ledger/surface proof | Keep it unverified, reconstruct only independently supported facts, use Resume/Exception for gaps. |
| Follow-up proposes a child link or automatic post-merge branch | Correct the exact standalone draft; retain explicit Exception and later Workspace boundaries. |
| Canonical checks pass but integration is untested | Report separate external behavioral evidence and its limitation; do not claim release readiness. |

The canonical repository check is `make verify`; behavioral scenarios in `evals/scenarios.md` describe the separate external gate. State/authority mappings live in `skills/ai-workflow/references/state-machine.json`, with concrete instance checks in `scripts/validate_state_machine.py`.

For existing Setup or Grill changes, the Full Workflow uses the [pre-ticket handoff procedure](../skills/ai-workflow/references/workspace-and-contract.md#pre-ticket-handoff) and [retained-source handoff evidence](../skills/ai-workflow/references/configuration-reconciliation.md#retained-source-handoff-evidence). The clean integration base retains a separate original-source baseline. The proof validates exact transferred bytes/modes against accepted commits and the source receipt while retaining the original events. New Grill knowledge proposals remain read-only until approval. Later commits use exact commit-relative evidence even if hunk coordinates shift.
