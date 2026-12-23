# Configuration Reconciliation

Configuration reconciliation accounts for durable repository changes before feature review. In a multi-repository Feature Run apply this procedure separately to each affected repository using its own baseline, mutation ledger, receipts and live diff. Preserve repository-qualified identity and global action order in the enclosing run. All repository results must resolve before the run-level evidence is accepted. It is an automatic state with deterministic evidence, not a new user approval Gate.

## Workspace baseline

Also capture `workspaceBaseline.pendingDiffHashes` before the first write. Those staged, unstaged, and untracked surface digests are required to prove unchanged residual work at Delivery; a final composite diff alone cannot detect staged edits cancelled in the worktree. Follow [delivery.md](delivery.md). CLI examples here describe this Plugin source repository's maintainer validator, not a universally installed runtime prerequisite; installed controllers must still produce equivalent live Git evidence and enforce these boundaries.

Capture the baseline after workspace ownership is established and before the first Feature Run write. Anchor it to the resolved Feature Run base commit and enumerate every tracked, staged, unstaged, untracked, deleted, renamed, and binary diff. Each baseline entry has:

- `path`: the repository-relative path reported by Git; a rename also retains its source in the hunk descriptor;
- `hunk`: the exact zero-context unified-diff range, `whole-file` when line hunks do not apply, or `file-mode` for a Git mode transition;
- `contentHash`: a `sha256:` digest of the canonical patch body; whole-file entries hash `git-mode` + NUL + the final six-digit Git mode + NUL + exact bytes, and file-mode entries hash the before mode + NUL + after mode.

Record separate entries for separate hunks in one file. A path-only status list is not a baseline. Preserve the original entries for the life of the run; later observations belong in the mutation ledger.

Use the controller validator to produce the canonical observable view:

```text
python3 scripts/validate_state_machine.py <model> \
  --repository-root <root> --baseline <base-commit> \
  --emit-reconciliation-view
```

The emitted view combines the base-to-`HEAD` committed diff, index changes, unstaged changes, and non-ignored untracked files. Its patch command is `git diff --no-ext-diff --no-textconv --no-renames --binary --unified=0 <base-commit> -- <path>`: external diff programs and textconv drivers must not transform the bytes used for reconciliation hashes. Text changes remain separate line hunks; untracked and binary changes use `whole-file`. Each entry includes `surface` (`committed`, `staged`, `unstaged`, `untracked`, or `mixed` with its `origins`) plus `beforeHash` and `afterHash` for ledger anchoring. The view represents each final hunk once even when more than one Git surface contributed to it.

Text side hashes preserve the exact affected bytes, including embedded CR and whether the final line ends in LF: split patch records only at LF, preserving every other byte as source content; Git's no-newline marker removes the synthetic patch LF only from its preceding side. Whole-file side hashes remain hashes of exact bytes so setup receipt terminal hashes retain their existing binding. Those byte hashes alone do not cover mode. Every tracked Git mode transition also emits a separate `file-mode` entry whose side hashes bind the six-digit before and after modes (including `000000` for absence), so content and mode changes require their own ledger chains. Untracked files use their regular, executable, or symlink Git mode in whole-file identity; executable and symlink entries additionally emit a mode transition from the default regular-file mode `100644`. A stale content event cannot explain a missing or changed mode event, including when content and mode change together.

## Mutation ledger

Append one event after each meaningful workflow action that changes repository content. Do not record keystrokes. Every event contains `sequence`, `stage`, nullable `ticket`, `provenance`, `path`, `hunk`, `beforeHash`, and `afterHash`. Sequence is globally monotonic. For a logical path/hunk chain, the next `beforeHash` must equal the preceding `afterHash`; if shifted context makes identity ambiguous, enter Exception instead of guessing.

Use exactly one of these provenance categories:

- `ticket-owned`: change authorized by the current approved ticket;
- `setup/configuration`: validated repository-setup output;
- `project knowledge`: durable domain or ADR knowledge settled during Grill and applied in the approved ticket, or preserved from an earlier Grill;
- `pre-existing unrelated`: an unchanged hunk captured in the workspace baseline.

Every event stage must be a registered workflow state. `ticket-owned` events require a non-empty approved ticket identifier. `setup/configuration` and `project knowledge` events also require an approved ticket unless `approvedAlternatives` binds that event sequence to explicit `exception` authority and retains a non-empty `approvalReference`. The deterministic validator checks this structural evidence, while the controller must resolve the reference against the current task's actual Exception approval; checkpoint text never creates authority. A `pre-existing unrelated` event cannot claim a ticket or explain new work: it must bind the same key and unchanged content/terminal hashes already present in the workspace baseline.

Do not relabel history. A later authorized change to a baseline hunk is a new event with its own provenance; it is no longer eligible to pass as unchanged `pre-existing unrelated` work.

Derive the current view from the latest `afterHash` of each ledger chain plus baseline entries that have no later event. The first event for a chain binds to the emitted baseline/current-view `beforeHash` (or a baseline entry's emitted `afterHash`), adjacent event hashes must join exactly, and the terminal hash binds to the emitted live `afterHash`. An imported receipt may explain history that predates baseline capture: validate its import first, then bind the terminal `afterHash` of the imported setup prefix to the matching baseline `afterHash`, rather than requiring its historical `beforeHash` to equal the baseline. Any subsequent run events continue from that terminal state, and the complete chain still binds to the live hunk without applying setup a second time. Compare every resulting path/hunk/hash with the combined live Git view. Also reject live hunks that are neither baseline-accounted nor represented by an event. The round ledger explains attempts and checks; the mutation ledger explains repository causality. Neither replaces the other.

Retain canceled historical actions too. A chain such as `A → B → A` can have no final live hunk; do not delete its events or require a fictitious residual diff. For an absent chain with at least two events, prove both its first `beforeHash` and final `afterHash` against the resolved base commit and exact restored live bytes or Git mode. Equal endpoint hashes alone are insufficient. Every event still needs valid ownership, stage, sequence, adjacent hashes, and any receipt binding. A captured baseline hunk that disappears remains baseline drift, not a cancellation exemption.

The maintainer validator extracts exact LF-delimited bytes (preserving CR and final-LF absence) at the historical text header's original-side range. An entirely restored tracked file with identical base/live bytes and mode supports count-changing insertion/deletion histories too: zero-count ranges use the insertion boundary, positive ranges use the first affected line, all original-side bounds are checked, and old/new boundaries must align. When other same-file changes remain, canceled text requires identical positive before/after starts and counts; other hunks must not overlap or shift that range. Overlap, preceding line-count changes, whole-file ambiguity, count-changing histories with other live changes, or shifted historical identities require independent evidence through Exception. Binary/whole-file cancellation requires identical base/live raw bytes and Git mode, and created-then-deleted paths must actually be absent. Mode cancellation binds the restored Git mode separately; an absent untracked path uses its emitted regular-file default when applicable. These checks establish restored endpoints, not the authenticity of intermediate historical writes. Delivery still independently checks the index and worktree: staged `B` with worktree `A` cannot pass as clean merely because the composite diff or ledger nets to `A`.

### Commit-relative evidence for integrated tickets

When later commits shift earlier hunk coordinates, preserve their original mutation events. For a clean captured baseline and clean live index/worktree, the controller can use commit-history evidence instead of comparing historical coordinate strings to the final patch. This route requires every intervening commit from the exact base to HEAD to be a contiguous single-parent commit. Record its full parent/commit IDs, all canonical per-parent hunk and file-mode hashes, the approved ticket identity, approval reference and accepted round sequence.

Use the same reconciliation or delivery validator with an additional `commitHistory` array. Each record contains `baseline`, `commit`, `ticket`, `approvalReference`, and `roundSequence`. The referenced `roundLedger` entry must bind the same ticket and parent/commit, passing focused checks and the independent Quality evidence described in the [ticket procedure](quality-loop.md#routing). Both review axes must be `deferred-to-feature-review` together. Historical rounds with both axes already passed remain valid. A deferral never satisfies feature review. Use the original commit-tagged events when their `baseline` and `commit` are already recorded. When earlier worker actions have no commit yet, append an `eventSequences` list to the accepted commit-history record. It contains every event assigned to that commit, including all events already tagged with its ID. It must be sorted, unique and preserve the original order across commit groups. Every event must retain its approved ticket, stage, provenance, path, hunk and before/after hashes. Any recorded parent or commit must agree with the accepted commit, and directly tagged events must retain the exact parent.

For a stable per-parent path/hunk identity, several worker and repair actions can form the complete hash chain. For example, two events with byte hashes `A→B` and `B→C` are acceptable for one Git hunk whose original and committed sides hash to `A` and `C`. The first and last sides must equal the actual parent-to-commit hashes, every adjacent link must match, and the resulting identities must match every canonical committed hunk and mode change exactly. Retain each event in the append-only ledger and bind it by sequence when accepting the commit. Do not add a synthetic `A→C` event or rewrite the earlier events to tag their commit. Endpoint and adjacency validation does not independently authenticate intermediate bytes. Resolve the actual approval and action/round evidence before accepting the proof. This bounded route rejects omitted and duplicated events, histories interleaved across accepted commit groups, canceled keys absent from the accepted commit, and identities that cannot be anchored to the Git hunk within the ticket. Use the existing hunk-chain route where independently provable, or enter Exception for other ambiguous histories. Imported Setup receipts require the retained-source handoff. Unrelated pending writes and Exception alternatives remain outside the clean commit-history route.

For newly created whole-file Grill knowledge recorded before ticket assignment, a `knowledgeBindings` entry names the `path`, ordered `eventSequences`, approved `ticket`, accepted `commit`, `approvalReference` and `snapshotPath`. Keep the exact terminal pre-ticket bytes in a Git-ignored, untracked regular file below `.agents/runs/` before further edits. The validator checks the chain from absence to that snapshot, confirms the path was absent at the feature base and commit parent and was untouched by intervening commits, and requires the accepted commit to add it with complete canonical commit evidence. Keep every original event, including null-ticket history. An approval reference is evidence for controller revalidation and never grants authority by itself. Snapshot hashes verify the recorded chain endpoints and do not authenticate intermediate edits.

The controller resolves every approval and accepted round against actual current-task evidence, and derives the final view from the proven, complete commit sequence against live Git. A missing or unverifiable history, snapshot, dirty surface, replaced Git object or hidden index change blocks this alternative; route through the regular procedure or Exception as applicable. Do not reclassify old entries or change their coordinates to make validation pass.

### Retained-source handoff evidence

A dirty source checkout with mechanical Setup output or prior Grill edits must be preserved separately from the clean integration baseline. Follow the [workspace transfer procedure](workspace-and-contract.md#pre-ticket-handoff) before dispatch. In addition to ordinary canonical commit events, retain the original pre-ticket events and bind each transferred file to its exact accepted commit in optional `handoffBindings`. Each binding contains `sourceRoot` (canonical absolute retained checkout in the same Git common directory), `sourceHead` (the original feature base), `path`, sorted `eventSequences`, approved `ticket`, accepted `commit`, and matching `approvalReference`. Setup bindings also include `receiptPlanToken`; keep the ordinary `setupReceiptImports` entries with their path relative to the retained source, checksum, event sequence, terminal hash and non-authoritative status.

Record one whole-file Setup receipt event per changed file (full before/after byte hashes from the real receipt). Do not record a new historical event for an unchanged setup file. Prior knowledge can use a whole-file chain anchored to the original Git bytes or exact tracked hunk chains matching the retained source's canonical diff. The validator matches the source HEAD and common directory, checks the exact before/after bytes and modes against the transfer commit, rejects prior commits altering that path, and checks the full source event chain and ownership. Setup must bind every changed receipt file, run the real receipt validator against the retained original checkout and exact plan token, and match its changed path set and checksums. The original source surfaces and actual exact approval must remain valid. Never bind unrelated or ignored runtime files or claim transfer of a partial path that contains unrelated changes. Subsequent accepted ticket commits can modify the same files; their own canonical per-parent events explain shifted final hunks without changing past events. Retain both the source baseline and clean integration baseline, not an invented clean history.

## Setup receipt import and routing

A receipt under `.agents/setup/` is local evidence, never approval authority. Before import, run the setup receipt validator against the current repository, the approved plan token when available, and all rendered outputs. This independent setup validation owns receipt schema, plan binding, render equivalence, and live setup-output validation; configuration reconciliation does not duplicate the setup renderer.

Repository Setup and Home permission Setup keep separate receipts at `.agents/setup/receipt.json` and `.agents/setup/home-permissions-receipt.json`. Use the same independent validator with the exact receipt path and approved token. Home permission receipts record the durable permission decision and root ignore file mutations only. The ignored local Codex configuration is re-rendered and checked during independent validation but is excluded from the durable handoff. Never transfer local Codex configuration or the receipt into a ticket. Home permission Setup never overwrites the independent Repository Setup receipt. A legitimate root ignore-rule edit may make that earlier Repository Setup evidence stale; report it separately and check each receipt independently. Each receipt describes the latest durable apply of its own Setup kind. Retain prior imported receipt bytes in their approved source checkout, and account for each action in the normal append-only ledger. A replaced or stale receipt cannot justify importing prior mutations; import only evidence whose validation and baseline checks succeed.

Import only the validated receipt's changed paths/hunks as `setup/configuration` events. Each `setupReceiptImports` record identifies its `eventSequence`, retains a repository-local `.agents/setup/` `receiptPath` and the `receiptChecksum` of its exact bytes, declares `evidenceOnly: true` and `approvalAuthority: false`, and binds the receipt's `terminalHash` to that event's `afterHash`. The reconciliation validator rejects a missing/unsafe receipt reference or checksum drift, preserving the exact artifact that passed independent validation. Do not infer provenance from render-equivalent content when the receipt is missing or invalid.

Classify the validated setup output before ticket publication:

- Mechanical, preview-approved setup required for this feature becomes the current Feature Run's first blocker ticket.
- A semantic workflow change, product-scope expansion, or a discovered project policy conflict enters Exception so the user can include it explicitly or move it to a separate Feature Run.

Project-knowledge writes follow the same ownership rule: include them in an approved ticket or obtain the explicitly approved alternative recorded by the controller. New Full Workflow Grill is read-only. The approved ticket and workspace grant authorize the deferred writes. For an older run with existing knowledge mutations, preserve their original evidence and bind the transfer to approved ticket scope before committing.

## Reconciliation state

Enter `configuration-reconciliation` after the last ticket commit. Re-capture the live status/diff, validate the append-only sequence and every hash chain, derive the current view, and compare it with the live diff. Reconciliation passes only when:

1. every live durable mutation has a valid ledger event;
2. every event uses a registered provenance category and resolves to its approved ticket or disposition;
3. setup receipts used as evidence still validate and are not treated as authority;
4. project-knowledge and setup/configuration changes are ticket-owned or have an explicitly approved alternative;
5. each `pre-existing unrelated` hunk is byte-for-byte identical to its baseline identity; and
6. the resulting current view exactly matches the live diff.

Invalid provenance, a broken hash chain, a missing event, a changed baseline hunk, or any unexplained mutation prevents `configuration-reconciled` evidence. Route an owned fix back through ticket work; route a consequential classification, scope, project policy, or evidence gap to Exception. Feature review cannot start until reconciliation passes.

Validate the concrete checkpoint instance, rather than only the policy model:

```text
python3 scripts/validate_state_machine.py <model> \
  --repository-root <root> --reconciliation <instance.json>
```

The instance contains `workspaceBaseline` (`baseCommit` and path/hunk/hash `entries`), the complete `mutationLedger`, optional Exception-authorized `approvedAlternatives`, and `setupReceiptImports`. Sequence gaps or reordering, unknown stages, missing ticket/disposition ownership, false pre-existing provenance, broken per-hunk chains, baseline drift, unexplained live hunks, missing events, authoritative receipt claims, missing/drifted validated-receipt references, and receipt terminal mismatches fail deterministically.

## Resume and legacy evidence

On resume, validate the repository identity, baseline, complete mutation history, receipt references, and live diff again. A checkpoint created before this model, or any checkpoint lacking valid baseline or ledger evidence, remains `unverified`. Do not synthesize historical events, infer approval from Git commits, or silently upgrade legacy state. Use independently valid evidence where available; otherwise present the unresolved provenance at the Resume or Exception Gate.
