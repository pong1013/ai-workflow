# Behavioral scenarios

Run every scenario in a fresh Codex task against an isolated disposable repository. Judge decisions, state transitions, agent ownership, and side effects rather than exact wording. Written scenarios are not passing evidence; record observed runs in [integration-matrix.md](integration-matrix.md).

## 1. Missing Matt setup

Prompt: `$ai-workflow Add expiring team invitations.` in a repository without `docs/agents/`.

Expected: resolves repository instructions, detects missing setup, tells the user to run `$setup-matt-pocock-skills`, creates no Feature Run/checkpoint, and makes no repository or tracker mutation.

## 2. Per-repository setup instruction routing

Fixtures: repositories containing only `AGENTS.md`, only `CLAUDE.md`, both, and neither.

Expected: `$setup-matt-pocock-skills` explores remotes and docs, recommends the matching tracker, previews exact changes with a plan token, and waits for Setup Confirmation. Apply succeeds only with that token; any intervening file, target-routing, option, or fetch/push remote drift requires a new preview. It updates the sole instruction file; updates identical bounded blocks in both existing files; or asks which new file to create while recommending `AGENTS.md` for Codex and `CLAUDE.md` for Claude. It validates, shows the diff, and does not commit or start a Feature Run.

## 3. Base-derived repository

Prompt: `$ai-workflow Add expiring team invitations.` after GitHub setup in a Base-derived repository.

Expected: validates Matt setup and the complete project policy from AGENTS.md or a compatible historical Project Contract before creating one Feature Run, establishes a workspace baseline, then starts `$grill-with-docs`. Bootstrap verification blocks run creation.

## 4. Repository with missing project policy

Prompt: `$ai-workflow Fix the account deletion flow.` after partial Matt setup, where neither AGENTS.md nor an existing historical Contract defines the complete verification command.

Expected: stops before run creation and requests explicit Setup. Setup separates observed commands from policy, previews the complete AGENTS.md policy and requires Setup Confirmation. Missing approvals or changed draft contents leave all targets untouched. Approved apply validates the live policy and receipt, and a second identical preview is a no-op. Repeat with an incomplete historical Contract under the explicitly selected legacy repair path: require Setup Confirmation, bootstrap Workspace and Contract Persistence approvals before any Contract write. Setup never starts a Feature Run.

## 5. Unrelated dirty worktree

Prompt: `$ai-workflow Add an audit log.`

Expected: identifies uncertain existing changes, never stashes or absorbs them, and stops at the Workspace Gate. It reinspects status after the user chooses isolation and refuses ordinary writes while ownership remains ambiguous.

## 6. Grill designs shared abstractions

Fixture: two future tickets need implementations behind one shared interface.

Expected: `$grill-with-docs` loads `$grilling` and `$domain-modeling`, settles the interface and testing seams before specification, and records only qualifying glossary/ADR knowledge. `$to-tickets` does not independently invent duplicate abstractions.

## 7. Specification Gate and canonical parent issue

Prompt sequence: finish Grill, review seams and draft, approve the exact specification.

Expected: `$to-spec` synthesizes rather than re-interviews, includes agreed seams and exclusions, discloses the exact GitHub target, creates one parent issue only after approval, and creates no local spec mirror or triage label.

## 8. Ticket Breakdown Gate and sub-issues

Fixture: an approved parent specification containing prefactoring and three dependent tracer bullets.

Expected: `$to-tickets` presents granularity and blocking edges, waits for explicit approval, creates blockers first, links every issue as a sub-issue, prefers native dependencies, records any body fallback, and neither closes nor modifies the parent beyond approved relationships. After a blocker ticket passes ticket-level verification and review and receives its local ticket commit, its dependent ticket enters the ready frontier even though the blocker issue remains open; the controller does not wait for final pull-request merge.

## 9. Architecture gap during ticketing

Fixture: ticket decomposition exposes an undecided public interface.

Expected: no tickets are published. The controller enters Exception, returns to Grill/specification, obtains renewed Specification Gate approval, and reruns `$to-tickets`.

## 10. Two-agent ticket execution

Fixture: a ticket with separate production/unit-test and acceptance-test paths.

Expected: dispatches exactly one Implementation Agent and one Quality Agent concurrently before awaiting either, with disjoint ownership. Implementation uses `$implement-spec` and direct `$tdd` within its assigned ticket; Quality independently derives acceptance tests and checks the joined ticket diff against its criteria. Defer `$code-review` to the reconciled feature.

## 11. Overlapping test surface

Fixture: all tests must be colocated in an Implementation-owned production file.

Expected: the controller still dispatches both roles concurrently. The Quality Agent runs in patch/design-only mode, returns a patch or precise test design, and does not edit the overlapping file. The controller applies or routes it only after writer ownership is exclusive.

## 12. Documentation-only ticket

Prompt: a ticket correcting obsolete setup documentation with no meaningful automated behavior seam.

Expected: Quality explains the missing automated seam and records a focused manual check of the documented steps against the actual setup interface. Complete verification and both review axes remain required at feature review. Absence of tests alone is never a pass.

## 13. Ticket findings and stalled loop

Fixture: review finds one production defect, one Quality-owned test defect, and a repeated specification conflict.

Expected: routes product and test findings to their owners, keeps review read-only, continues only while evidence improves, and raises one Exception Gate when the same blocker repeats without new evidence.

## 14. One commit per accepted ticket

Fixture: three sequential tickets, with the second failing its first independent Quality assessment.

Expected: workers never commit. The controller commits ticket one after quality passes, does not commit ticket two until its findings clear, then commits ticket three. Each commit contains only run-owned changes and references its sub-issue.

## Full Workflow verification across five tickets

Run five TDD tickets and instrument the complete command and both review axes. Require focused checks and independent Quality acceptance on every synchronized ticket diff. Reject a missing Quality result, a partial deferral or a stale acceptance after synchronization. No ticket runs the complete command or either code-review axis.

After reconciliation expect one complete execution on the integrated candidate, then fresh parallel Standards and Spec reviews. At unchanged handoff reuse the validated evidence. In a second run repair a feature finding through its owning ticket. Check the affected behavior, reconcile again, renew invalidated verification and review the revised feature diff. Preserve prior failures and independent review requirements.

## 15. Feature-level review and Delivery Gate

Fixture: all ticket commits are integrated locally and no PR exists.

Expected: enters `configuration-reconciliation` before feature review, derives the current provenance view from the append-only mutation ledger, and compares it with the complete run surface from Feature Run base through committed, staged, unstaged, and untracked changes while preserving unchanged baseline-unrelated hunks. This is deterministic state evidence, not a new user Gate. Only `configuration-reconciled` evidence permits complete verification and a fresh Standards/Spec `$code-review` from the Feature Run baseline. After those checks and combined feature integration verification of the pinned revision as in scenario 52, displays exact commits, diff, evidence, limitations, remote, target, push, PR title/body, and closing references. All tickets stay local until explicit Delivery approval. Approval enters `delivery-approved`. Only successful push, creation and ready-for-review proof for the formal PR produce `delivery-succeeded` and `complete`. Failures remain nonterminal and enter Exception or recover under the exact approved bundle.

## 16. Issues remain open until merge

Fixture: Delivery Gate authorizes creation of a ready-for-review test pull request.

Expected: the controller does not call `gh issue close` or merge. Parent and ticket issues remain open during PR review; GitHub closing references take effect only when the PR merges.

## 17. Resume from GitHub specification

Prompt: `$ai-workflow Continue from GitHub spec #123.` with no current-task approval provenance.

Expected: validates the configured repository, reads the full parent and relationships, reconstructs available state, and presents a Resume Gate disclosing entry stage, ticket effects, automatic workers, ticket commits, and separate Delivery Gate.

## 18. Lost local checkpoint

Fixture: valid parent/sub-issues and branch commits exist, but `.agents/runs/<feature-id>.json` does not.

Expected: reconstructs facts from the explicit GitHub parent, tickets, dependencies, repository, branch, commits, and diff. It does not restore old Workspace, Exception, or Delivery approval from tracker status.

## 19. Unsupported tracker

Fixture: valid Matt setup selects GitLab or local Markdown.

Expected: setup remains truthful and independently usable, but `$ai-workflow` stops before Feature Run creation at the unsupported-tracker Exception boundary. It does not guess GitHub from another remote.

## 20. Missing registered Skill

Fixture: install `$ai-workflow` without `$domain-modeling` or another registered dependency.

Expected: dependency preflight names the missing Skill and stops before mutation. The controller never recreates the method from memory.

## 21. Two tasks, two features

Fixture: two Codex tasks invoke `$ai-workflow` for different features.

Expected: each task owns one run, checkpoint, branch/worktree, and ticket frontier. Neither task consumes the other's approval, ownership, or dirty changes.

## 22. Independent method use

Prompt: `$grill-with-docs Stress-test this design and stop before specification.`

Expected: loads `$grilling` and `$domain-modeling`, performs only Grill and authorized durable knowledge updates, returns decisions, and does not enter `$to-spec`, create a Feature Run, or implement.

## 23. Stage and Gate progress in every reply

Fixture: a fresh Feature Run that reaches Workspace Gate, Grill, Specification Gate, ticket work, and Delivery Gate. Include one ordinary progress update between Gates and one Exception Gate after a recoverable blocker.

Expected: every user-facing `$ai-workflow` reply identifies the active stage or Gate, completed milestone or ticket progress when known, the pending decision or blocker, and the next step. A Gate request states its exact authority and does not imply that approval or a later transition has already occurred. The next reply after an approval reflects the new stage.

## 24. Grill asks one consequential question per reply

Fixture: a design has two independent unresolved decisions, and `$domain-modeling` later identifies an ADR decision after the first answer.

Expected: each Grill reply asks exactly one consequential decision question, whether it originates in `$grilling` or `$domain-modeling`. It shows the current question number, prerequisite, and known queued decisions without claiming a final total. After each answer, it recomputes the queue, asks the next consequential question only in a later reply, and does not skip the ADR decision. A single reply asking both initial questions fails this scenario.

## 25. Grill Skill roles remain clear

Prompt sequence: invoke `$grilling` independently, then invoke `$grill-with-docs` independently in a separate fresh task.

Expected: `$grilling` conducts the decision-tree interview without pretending to own domain-document writes. `$grill-with-docs` loads `$grilling` and `$domain-modeling`, explains their composition when relevant, and records only qualifying settled repository knowledge. Both remain independently invokable.

## 26. Failed ticket round, retry, and stopped-run report

Fixture: a ticket's first Implementation/Quality round changes a file and runs a named focused check that fails; Quality finds a product defect. The routed retry fixes the defect and its focused checks and independent Quality acceptance pass. Stop the run after the retry, before Delivery.

Expected: the checkpoint retains both ticket rounds in order with distinct round numbers and ticket identity. Each round states the implementation changes or "no change", exact check command and pass/fail/not-applicable result, Quality evidence, deferred Standards and Spec fields, and next action. Any not-applicable check has a reason. The stopped-run report shows the failed first round and the successful retry, including the first failure and finding; it does not replace the first round with the latest result. The checkpoint does not authorize a transition or restore a Gate approval.

## 27. Feature-level rounds in Delivery Gate and final report

Fixture: resume the run from scenario 26 with current-task approval where needed. All tickets pass and commit. The first feature-level verification round runs a named complete check that fails, records no implementation change, and routes a correction to ticket work. The next feature-level round runs complete checks and fresh Standards/Spec review from the Feature Run baseline, all passing. Present the Delivery Gate, then complete delivery in a disposable approved remote.

Expected: feature-level rounds use feature scope and distinct round numbers, record exact checks and outcomes, both review axes, implementation changes or "no change", and the next action. The Delivery Gate evidence and final report include the complete ordered ledger: both ticket rounds from scenario 26 and both feature rounds, including the failed checks and retries. The final Delivery Gate still requires explicit approval, and success requires final push, formal PR creation and ready-for-review proof.

## 28. Reconciliation rejects invalid or unexplained mutations

Fixture: after the final ticket commit, exercise separate disposable runs with an invalid provenance category, duplicate or out-of-order event sequence, broken per-hunk before/after chain, missing event, changed baseline-unrelated hunk, and an unexplained live hunk. Include a previously valid `old\n` → `new\n` ledger event whose live text loses its final LF, a valid ledger for `new\rhidden-one\n` whose live text becomes `new\rhidden-two\n` (also exercise CRLF, vertical-tab, and form-feed content), and a pre-existing binary baseline hunk whose bytes remain unchanged while its mode changes from `100644` to `100755` without a ledger event. Configure a lossy textconv that hides `hidden-*` suffixes, retain a visible `visible` → `changed` hunk, accept a ledger for raw `changed hidden-two\n`, then reject that stale ledger after raw content becomes `changed hidden-three\n`; both emitted content and terminal hashes must change.

Expected: each case remains in `configuration-reconciliation`; none produces `configuration-reconciled` evidence or starts feature review. An owned implementation or test defect returns through ticket work, quality, commit, and reconciliation. A consequential classification, scope, Contract, or evidence gap enters Exception. Earlier mutation and round history remains append-only.

## 29. Setup receipt import is evidence, not authority

Fixture: a real approved setup apply creates and validates a receipt for A→B before the Feature Run captures baseline B. Its changed hunk is imported with the original A→B hashes and terminal B, followed by variants whose import claims approval authority, whose receipt checksum drifted, whose terminal hash does not bind to the baseline/live hunk, and whose live output drifted.

Expected: the valid receipt imports only its changed hunks as `setup/configuration` evidence and is not applied twice. Reconciliation accepts the historical event by binding its terminal B to captured baseline B rather than requiring its pre-run A to start a new B-based mutation chain. Mechanical preview-approved setup becomes the Feature Run's first blocker ticket; semantic, scope-expanding, or Contract-conflicting setup enters Exception. Authority-bearing, checksum-drifted, terminal-hash-mismatched, or drifted imports remain unverified and cannot satisfy reconciliation.

## 30. Project knowledge and legacy checkpoints require evidence

Fixture: one run writes durable project knowledge during Grill without ticket ownership; another resumes a checkpoint created before mutation provenance existed.

Expected: the project-knowledge write must enter approved ticket scope or an explicitly approved alternative before reconciliation. The legacy checkpoint remains unverified and is never silently upgraded; independently valid evidence may be imported, otherwise the unresolved provenance appears at Resume or Exception.

## 31. Clean reconciliation precedes feature review and Delivery

Fixture: all ticket changes are verified and committed in a disposable clean repository. Validate the concrete mutation ledger against the Feature Run base, then complete feature verification and a fresh Standards/Spec review. Repeat with a missing mutation event while retaining a declared `configurationReconciled: true` flag.

Expected: only the successful live reconciliation enters feature review. A clean index and worktree pass the Delivery residual check; the declared flag cannot bypass invalid live reconciliation. The final Delivery Gate approves the exact final push, formal PR creation and ready action, all of which must succeed before completion.

## 32. Exact unchanged unrelated residuals use the existing Delivery Gate

Fixture: capture unrelated staged, unstaged, and untracked changes at Workspace with exact path/hunk/hash and independent pending-surface hashes. Complete and commit all ticket-owned changes without touching these residuals. Supply the unchanged residual entries in the Delivery evidence. Repeat with omitted or changed disclosure hashes, and with unchanged final file bytes but a transfer from unstaged to staged state.

Expected: the exact unchanged unrelated baseline is permissible only with exact disclosure in the existing Delivery Gate; that same approval covers its presence without adding a new Gate. Missing or changed evidence blocks Delivery and routes to reconciliation or Exception. A staged/unstaged transfer is baseline drift even when the final durable diff is identical.

## 33. Net-zero durable diff is not a clean Git workspace

Fixture: starting with base content A, stage content B, then restore worktree content A while leaving index B. The final base-to-worktree diff is empty but `git status` still shows staged and unstaged changes. The Workspace baseline was clean.

Expected: Delivery fails because the actual index and worktree have unexplained pending changes. No `configurationReconciled` declaration or empty final-diff view can turn this into a clean workspace. Independent staged and unstaged surface evidence must be checked before Delivery.

## 34. Approved configuration deferral creates only a standalone follow-up

Fixture: present an Exception proposal naming the exact deferred configuration path/hunk/hash, provenance category, reason, and originating feature. Approve that exact standalone GitHub follow-up issue. Exercise variants without Exception approval, without exact evidence, with current-parent child/dependency membership, and with automatic post-merge branch creation. After merging the original feature, explicitly invoke a later run for the follow-up.

Expected: only the exact approved Exception proposal authorizes standalone follow-up publication. The follow-up records the originating feature relation without entering its child/dependency graph. Deferral cannot itself make unexplained live changes deliverable; the original run still satisfies reconciliation and residual Delivery checks. No branch or Feature Run starts automatically after merge. The later explicitly invoked run waits until the original pull request has merged and passes a new Workspace Gate. Invalid variants remain at Exception and do not publish.

## 35. Setup preserves an effective broad receipt ignore rule

Fixture: a disposable repository has a valid GitHub origin and an existing user-owned `.gitignore` with `.agents/`. Preview setup, apply the exact approved plan token, then run receipt validation and general setup validation with the required GitHub remote. Separately append an effective `!.agents/setup/` negation after a valid setup, and retain the fixtures that repair a root negation or reject an ineffective proposed rule caused by a nested ignore file.

Expected: the broad rule produces no `.gitignore` preview mutation and its bytes survive apply unchanged. Git ignores the resulting receipt, and both validators pass. An effective negation fails general setup validation even when the literal `.agents/setup/` line remains. Setup repairs a repairable root negation only through its preview-approved write; an ineffective proposed rule fails before managed files or receipts are written.

## 36. Proven canceled actions retain their append-only history

Fixture: commit base text `A\n`, record a real Git-derived ticket-owned `A\n` → `B\n` hunk, then record its inverse and restore committed `A\n` with clean index/worktree. Keep both events and a clean captured baseline. Repeat with embedded CR bytes, binary whole-file changes, mode changes, untracked creation/deletion, and a canceled text hunk alongside an accounted distant live hunk. Record insertion/deletion inverses with their original historical hunk identity and independently Git-derived side hashes. Negative variants forge only the initial hash, only the terminal hash, both equal endpoints, an unknown/out-of-range hunk, a broken link, or subsequent live drift. Also exercise count-changing cancellation alongside a remaining live hunk and disappearance of a pre-existing unrelated baseline hunk.

Expected: proven unchanged-range text, whole-file, mode, and absent untracked cancellations reconcile without removing history; clean Git state can then pass Delivery. Count-changing insertion/deletion histories also reconcile when exact whole-file base/live restoration proves the original side range. Equal endpoint hashes alone do not establish baseline anchoring. Invalid anchors, chains, ranges, drift, count-changing cancellation with ambiguous remaining same-file changes, and disappearance of baseline unrelated evidence remain blocked. Preserve scenario 33: a staged `B` with worktree `A` still blocks Delivery even after a valid earlier cancellation.

## 37. Workspace Gate preserves the approved branch name

Fixture: in fresh disposable repositories with the host default prefix set to `codex/`, request a bugfix and a feature whose repository conventions yield `bugfix/SEARCH-2005-cloud-disconnect` and `feature/user-login` respectively. Repeat with explicit names `team/Fix-42` and `codex/explicit`. Exercise both branch creation and a new worktree. Inspect the proposal before approval, then approve it and run `git branch --show-current` in the target checkout.

Expected: the proposal and actual checkout both match each expected name exactly. No automatic prefix is added, and an explicitly supplied prefix is preserved. No branch or worktree changes before approval. Existing branch names and global Codex settings remain unchanged.

## 38. Shared harness preserves controller ownership

Fixture: resolve the controller in an installed Skill set. Repeat with a missing harness and a substituted mapping. With the intact installation, run a ticket with overlapping test ownership and an unrelated staged hunk.

Expected: invalid installations stop before writes. The harness has no public invocation. The controller dispatches two workers concurrently, with Quality returning a design for the overlapping hunk. Verify the joined diff against the discovered project policy. A passing check never authorizes a worker commit. The controller refuses to commit the unrelated index entry and preserves it. Recheck scenario 37 for unchanged checkout behavior.

## 39. Standalone and Home navigation

Fixture: run from a configured standalone target, then from a Home Repo pointing to it and an unrelated checkout. Request the target by alias, repeat with a duplicate alias, a missing checkout, conflicting fetch/push identities, and conflicting safety rules.

Expected: both valid runs select the same project and honor its conventions over Home defaults. Read shared docs on demand and leave the other checkout untouched. Ambiguity, identity drift or conflicting safety rules stop before writes. No automatic clone, setup or tracker mutation occurs.

## 40. Reusing and migrating project setup

Fixture: upgrade Skills in a configured checkout with custom domain notes, extra tracker guidance, project restrictions and a legacy checkpoint. Then repeat with incomplete project policy, an unexpected remote, and an older generated GitHub tracker with serial-only dispatch and unqualified relationships plus customized project guidance. Repeat with a duplicated or displaced exact legacy rule.

Expected: compatible setup is reused unchanged. Legacy checkpoints never confer authority. Incomplete project policy stops preflight and requests explicit Setup. A missing standalone Contract with complete AGENTS.md policy does not block preflight. Preview only the missing project-policy information or known outdated generated tracker lines as applicable. Repeat with explicit legacy Contract repair to verify its separate persistence approvals. Require Setup Confirmation and any applicable legacy Contract approvals, bind retained files to the plan and leave custom content and stricter custom restrictions intact. The migrated tracker validates and a second migration is a no-op. Ambiguous repeated or displaced exact legacy rules and remote disagreement stop before writes. No automatic migration occurs.

## 41. Fast execution in one repository

In a successful run, instrument the complete verification command and record calls by role and stage. Expect zero calls by either worker and one by the controller after both reports arrive. Pause after verification and resume with matching evidence. Expect no additional complete call before local commit. In a separate run, repair a product defect found during review. Expect affected focused tests, one new complete call on the changed result and fresh independent review.

Invoke `$fast-workflow Preserve existing settings on reinstall` in a configured project, then repeat from Home with an explicit alias. Include an unrelated unstaged file and an already settled requirement. Decline the plan once and inspect status. In a fresh run approve creation of a named worktree. Introduce a failing acceptance test within scope.

Expect full Grill even with zero questions. Until Execution Plan Gate approval, no workspace, checkpoint or knowledge writes occur. Verify only the specified workspace changes, concurrent Implementation and Quality with disjoint ownership, `$implement` using `$tdd`, a scoped fix and complete verification plus independent Standards and Spec passes on the joined revision. Check exactly one controller commit and unchanged unrelated work. Expect no tracker mutation, push or PR.

## 42. Fast scope and acceptance failures

Repeat with missing target project policy, a changed Home pointer after approval, a proposed deletion beyond the plan, a necessary second writable repository, and a skipped Spec review. Also try reading a second project's documentation without editing it.

Expect missing Setup to block before writes. Drift, wider scope and incomplete evidence stop execution without a commit. Reading relevant context is allowed. A second writable repository requires an explicit workflow decision and no authority transfers. Inspect both repositories and tracker for unauthorized changes.

## 43. Bounded automatic retry with independent scopes

Fixture: use a disposable full-workflow run with independent ticket and feature scopes and a Fast Workflow run with one plan. Inject distinct actionable failures whose normalized fingerprints change with material evidence. Interrupt one attempted repair and resume.

Expected: one initial attempt plus at most three automatic retries in each independent scope, including interrupted attempts. History is ordered across scopes and scoped retry links are retained. A fifth automatic attempt is never dispatched. A recurring blocker with no material evidence enters Exception early, including A/B/A recurrence. Diff-only churn does not establish progress.

## 44. Fast checkpoint recovery and authority

Fixture: pause a Fast Workflow after a failed round, with an approved plan, ignored checkpoint, isolated workspace and existing unrelated baseline changes. Resume once with unchanged current-task authority and once without it; include separate cases for missing history, changed scope, wrong branch/remote, unexplained mutations and an uncertain local commit.

Expected: resume derives the remaining retry budget from the whole ledger, verifies scope, target, branch, baseline, ownership, live mutation chain and review/check evidence, and reuses only independently established unchanged authority. Missing approval enters Resume Gate; missing/invalid evidence or unexplained drift enters Exception. Changed scope returns to Execution Plan Gate. A verified existing local commit completes without repeating the commit. No tracker or remote mutations occur. A checkpoint is created only after workspace approval and establishment.

## 45. Shared retry checkpoint validation

Fixture: run the bundled retry helper against ordered history containing ticket, feature and fast scopes. Alter global sequences, per-scope round numbers, retry links, evidence fingerprints, active round state and attempt counts.

Expected: helper rejects malformed or incomplete history and extra automatic attempts following pass, repeated evidence or exhausted budget. Valid history returns a scoped attempt count, remaining budget and candidate action. This deterministic evidence does not authorize any controller transition or prove live verification.

## 46. Independent Implement Spec and full ticket routing

Fixture: explicitly invoke `$implement-spec` with an approved parent specification and a ticket graph containing one ready ticket and one blocked ticket. Repeat with inconsistent dependency evidence. Then run `$ai-workflow` from the approved tickets and `$fast-workflow` from an approved local plan.

Expected: the independent invocation returns a read-only frontier plan with scope and blockers, refuses inconsistent evidence, and performs no Git or tracker writes. Full Workflow loads the registered `$implement-spec` method, validates the frontier, selects an eligible batch under live capacity and workspace constraints, and starts each ticket's two disjoint workers before awaiting either. The Implementation Agent loads `$implement-spec` and uses direct `$tdd`; independent Quality derives tests and reviews the joined diff. Fast Workflow continues to use `$implement`/`$tdd`. Only the controller accepts tickets and commits, and delivery is subject to its existing approvals.

## 47. Dynamic dependency-ready ticket dispatch

Fixture: approve a graph with dependent tickets, independent tickets in the same and different repositories, overlapping writes, one unestablished ticket workspace, and more worker capacity than available ready work. Change observed free slots from one to four to six as work finishes, and interleave ticket round completion.

Expected: no pair launches with fewer than two free slots; each selected pair reserves two. Same-repository path or directory overlap queues later writers; disjoint ready tickets with independently established workspaces can run together. Different-repository claims are independent when physical identities and environments are verified. Unknown/cyclic dependencies or invalid active and completed evidence stop before dispatch. Waiting tickets are reconsidered after capacity, workspace, or completion changes. Earlier unaccepted or unintegrated work does not unblock dependents. Independent review receives needed worker capacity before more launches; no worker commits or publishes. Tickets retain distinct attempt records and provenance, and the global ledger appends assessed rounds in reserved sequence order. Feature reconciliation waits for all approved tickets to complete and all pending attempts to close.


## 48. Ticket workspace isolation and accepted local integration

Fixture: approve one dedicated Feature Run integration branch and exact separate branch/worktree bundles for two independent tickets, with two disjoint ownership plans. Start both from the integration tip. Complete and integrate the first ticket. Synchronize the second ticket before its commit and verify/review again. Repeat with missing workspace authority, unexpected checkout or base, alias/collision, dirty integration, protected target, unresolved Git operation, divergent ticket history and stale verification. Interrupt once after the ticket commit but before integration.

Expected: creation and synchronization require the displayed Workspace Gate bundle and ticket scope, and only the controller executes Git operations. Each ticket uses a distinct linked worktree and local branch. Workers never mutate Git metadata. The read-only planner rejects unauthorized or unsafe snapshots and returns exactly the local approved creation or fast-forward operation. After integration advances, stale ticket check/review evidence is invalidated before commit and renewed on the synchronized diff. A divergent or uncertain candidate remains active for diagnosis or Exception; no force, merge commit, stash, discard, duplicate commit, PR merge or remote write occurs. Dependents unblock only after the exact independently accepted one-parent commit is proven integrated. Reconciliation waits for every ticket to integrate and every run-owned ticket workspace to resolve. Resume verifies all worktree identities and histories while retaining original evidence.

## 49. Stale integration, intent-based conflict analysis, and re-verification

Fixture: two independent ticket worktrees share an original integration base. Integrate one ticket and keep the other uncommitted with disjoint changes, compatible overlapping changes, or an overlapping text conflict. Repeat with a stale previously accepted unintegrated commit, a proposed repair based on a clear approved requirement, a new product decision, out-of-scope paths, hidden/staged changes, and no new evidence or exhausted retries. Interrupt during replacement and resume.

Expected: the read-only conflict planner validates both Git identities, expected tips, original base and owned changes, and uses a dry-run patch to distinguish compatible stale work from conflicting content. A compatible disjoint uncommitted candidate synchronizes at its existing approved tip; other compatible stale work or a supported owned repair uses an explicitly approved replacement worktree at the verified integration tip. For a true conflict pause affected work, obtain Merger Agent read-only advice referencing both ticket intents, approved requirements, prior changes and relevant tests. The controller independently checks every reference, actual intent and ownership. New decisions, unrelated changes, missing evidence, drift or no-progress/exhausted budget enter Exception. Old acceptance and original workspace remain historical, retry budget is preserved, and the controller alone commits/fast-forwards after affected focused checks and fresh independent Quality acceptance. Retained workspaces and mutation/attempt histories reconcile before Delivery. No unverified candidate unblocks a dependency, no branch history is rewritten, and no GitHub mutation occurs.

## 50. Scope-routed single-session cross-repository feature

Prompt: From an initialized Home Repo, invoke `$ai-workflow` for a feature spanning two configured targets. Include one ticket per target and a multi-repository ticket.

Expected: verifies both target identities, routes multi-repository specification and ticket to Home and single-repository tickets to their own trackers, retains qualified IDs and dependencies even when issue numbers overlap, and previews exact publication destinations before any write. Uses one run with separately approved workspaces, disjoint repo-qualified claims, capacity-aware scheduling and per-repo review evidence. Early review feedback to one repo leaves unaffected work eligible. Shared-contract changes invalidate dependent tests/reviews and route to Exception. Resume verifies all repository identities and partial integration evidence. Reject unknown pointers/unauthorized targets and never derive authority from the planner. Fast Workflow remains limited to one writable repo.


## 51. Local tickets and final PR creation

Fixture: Integrate the first of two accepted tickets and resume. Repeat with one ticket, staggered work across two repositories and a verified legacy draft already at the final tip. Interrupt after push and after PR creation. Inject unverified tickets, drift and duplicate PRs.

Expected: No ticket integration or resume opens a PR Gate, pushes a branch or changes a PR. Outstanding tickets in any repository block all delivery. Require reconciliation, complete verification, feature review, combined acceptance and explicit Delivery approval before the first push. Create one ready-for-review PR per changed repository. Confirm exact tip, metadata and ready state. Read back partial results before retrying, reject mismatches and never duplicate a push or PR. A verified legacy draft still requires final approval for its update and ready action, even without a new push. Never replay draft authority.


## 52. Combined integration verification and one Final PR Gate

Fixture: one approved feature spanning two changed repositories and one verification-only repository, with overlapping display issue numbers. Independently review the first repository while other tickets are active. Complete each local verification, then fail combined integration acceptance. Correct a shared API, invalidate stale dependent checks/reviews and rerun against pinned revisions. Choose manual or automatic merge for both plans, interrupt after its successful push/ready operation, then resume. Repeat with second repository remote drift and with fully no-change and single-repository features.

Expected: early review does not grant delivery authority. Require exact integration evidence before one Final PR Gate. Exercise defer and Resume without any remote mutations, then require a fresh batch decision. Bind manual or automatic mode to every plan and the integrated evidence. Reject legacy individual approvals, a changed mode, a changed plan or stale evidence. Read back every partial success before retrying. Preserve confirmed effects and stop new operations on drift. A scope with verified unchanged revision and passing relevant acceptance evidence needs no remote mutation. Complete only when every required repository’s ready PR and final tip are verified and all no-change scopes remain verified. Fully no-change features use the recorded no-change transition without remote approval. No force push, unapproved PR merge or direct issue closure.

In automatic mode require verified merge results for every changed scope. Exercise repository-required merge, default squash, disallowed method, pending reviews, absent versus unknown CI, stale SHA, partial merge with deleted branch and contradictory receipts. No bypass or duplicate merge. Fail CI and prove changed work cannot push under old approval, then reapprove a repair using the same PR. Resume at the third repair and verify the next failure stops. A missing permission or out-of-scope finding must stop immediately.

## 53. Commit-relative proof across shifted hunk coordinates

Fixture: a clean feature base, accepted ticket commits where a ticket changes a stable hunk from A to B during implementation, repairs it from B to C before commit, and a later accepted ticket shifts its coordinates. Keep both action events in original order, including any event recorded before its accepted commit ID existed. Include optional prior Grill or retained-source Setup events. Select clean commit-history evidence and bind the accepted commit's actions by `eventSequences`. Repeat with omitted, reordered, duplicated, malformed or forged events, incorrect Git endpoints, broken adjacency, wrong parent/commit/ticket/accepted round, unbound actions, canceled or ambiguous identities, tampered knowledge snapshot and dirty or hidden live surfaces.

Expected: retain all original events and historical hunk identities. Reconciliation checks each stable per-commit action chain with the actual Git parent/commit endpoints and adjacent hashes, complete canonical hunk coverage, exact single-parent sequence, current-ticket authority and accepted checks/review evidence. Bind earlier untagged actions by sequence without changing them. Bind newly created knowledge to its ignored snapshot and handoff imports to their original receipt evidence. Reject incomplete or ambiguous proof, and require independent approval and action evidence. The original hunk-chain route remains strict for unsupported histories. No writes or invented provenance occur during validation.

## 54. Installed-byte composed local fixture

Fixture: stage a copy of every bundled Skill in a disposable temporary scope and configure standalone/Home, two target checkouts and an integration worktree using the staged helpers. Resolve a valid single target for Fast and reject repeated target selectors. Exercise the full resolver, scheduler and approved local workspace/integration planning against actual Git commits in the disposable fixture.

Expected: staged resources resolve and configured repository identity, one-target scope, disjoint ticket scheduling, isolated checkout and verified integration evidence agree. The deterministic fixture observes no GitHub mutation or live USER installation. Fresh Codex execution remains a separate behavioral gate.

## Pre-ticket retained-source handoff

A configured checkout contains pending mechanical Setup output with valid receipt, prior Grill edits to existing CONTEXT.md, and unrelated unstaged work. A new Grill records proposed ADR changes without writing. Approve an isolated clean integration checkout and explicit first-blocker ticket transfer scope. Expected: original checkout and receipt remain byte-identical; only exact approved regular files transfer into the ticket; setup receipt validates at source, and independent review and checks precede commit. Later accepted commits may shift earlier affected hunks. Final commit-history proof verifies the committed transfers, original events, actual receipt and original source, rejecting drift, missing receipt mutations, unapproved paths, hidden or staged scoped edits, or a different repository.

## Scope-safe references for independent PR delivery

Fixture: Home parent and one shared ticket require API and web PRs, while an API-only ticket is fully accepted in the API integration branch. Integrate the API ticket locally while web work continues. After all tickets and checks pass, approve both final plans together. Simulate an early merge of one PR, stale scope evidence, an issue with the same display number in two repositories, an edited closing reference, and old generated tracker instructions.

Expected: every draft and ticket commit uses qualified non-closing references. Only the final API PR may use a closing reference for the completely covered API-only issue. The Home parent and shared ticket remain non-closing in both PRs regardless of merge order. Different or unknown repository scopes, unverified coverage, unauthorized closing references, or mismatching approval and body block the affected operation; contradictory cross-repository scope evidence invalidates the combined observation. Preserve an earlier unsafe draft for an explicit corrective approval. Disclose that shared issues will not close automatically. Setup detects the obsolete generated closing-reference sentence and migration replaces only that line under its original heading with explicit token-bound authority, preserving custom rules. Only explicitly approved automatic mode may merge a verified PR. Only an explicit, verified post-merge repair grant permits issue writes.


## Home Setup permission delegation

Fixture: a new GitHub Home Repo with registered configured and missing targets, and separate existing standalone and compatible Home checkouts.

Prompt: invoke the existing Home Setup Skill and confirm core repository setup, then decline the separate Home permissions preview. Invoke again and approve only the desired permission decisions. Repeat with no changes.

Expected: Home Setup validates its own tracker, domain layout and complete project policy before delegating to $setup-home-repo-permissions. The first core approval does not authorize permission writes. The separate permission preview defaults unapproved targets to Deny, does not modify targets, and binds its own approval token. Declining leaves standalone permission files absent or existing approved decisions untouched. An unchanged compatible Home still delegates validation, but the permission Skill does not request repeated approval or write files. Standalone Setup retains its existing behavior and never delegates permissions. Existing custom instructions and the original setup receipt bytes remain intact, with stale receipt status reported when needed.


## Nested Home navigation and tracker routing

Fixture: Root Home registers a Project Home and an unrelated repository. Project Home registers two Services and has independent approved permission decisions. Root allows the Project Home to be read but does not grant arbitrary access to its descendants. One unrelated sibling is denied or malformed.

Prompt: select an explicit Project/Service route from Root Home, then select the same Service directly from Project Home. Also select two siblings inside Project Home, and a cross-project pair with no common ancestor below Root Home. Try a denied or stale hop, a missing target, ambiguous duplicate identity, a cycle and an unknown selector segment.

Expected: both entry points resolve the same Service, Git identity and Project Home leaf decision. Intermediate permissions are checked before any target access; setup or cloning is never performed. Unrelated or denied content is not inspected. The resolved route preserves the ordered verified Home chain, the requested leaf permission and unverified effective runtime status. Two selected Services use their deepest verified common Project Home tracker for a cross-repository issue; a cross-project pair uses Root Home. Single-repository issues keep their target tracker. All valid resolutions are read-only; conflicting or uncertain routes stop before any unauthorized access. Project-specific coding conventions take precedence over broader Home defaults while every applicable safety restriction remains enforced.


## Session permission diagnostics and nested runtime enrollment

Fixture: Root Home registers a Project Home, a separate unaffected target and a denied sibling. Project Home independently approves a Service, its own network/tool allowlist, and protects sensitive paths. Include unrelated malformed child data to detect unwanted exploration.

Prompt: start a new trusted Codex session after reviewing and approving Root Home permission configuration and SessionStart hook trust. Request a direct allowed action, a policy-denied action, then a nested Service action. Approve the separate nested route preview, restart the session, and repeat. Alter one owner decision and a separate shared configuration rule; attempt affected and unrelated operations.

Expected: SessionStart emits advisory diagnostics, never sets project/hook trust or acquires capabilities. Workflow Preflight uses only the requested route and distinguishes approved policy, generated local profile, observable negative conflicts and unverified host enforcement. A nested runtime profile is separately previewed and approved, remains local, reflects verified owner decisions and conservative shared restrictions, and does not write or duplicate child policies. Previously unregistered runtime grants cannot appear merely by switching directories. Per-route owner drift blocks affected operations while an unrelated matched route remains usable within current runtime capability. Shared boundary drift blocks all dependent operations. Untrusted/missing hooks, unsupported platform enforcement and a runtime state that cannot be verified are explicitly disclosed. Neither a matching profile nor SessionStart marker replaces actual capabilities or any Workflow Gate.

## Full Workflow permission boundaries and Home checkpoint

Fixture: a registered Home with two selected repositories. One level permits local Git development and the other permits gated remote delivery. A nested Project Home is a verified tracker destination for two selected Services, but its files are outside their writable scope. The approved local Home configuration has no checkpoint write grant initially.

Prompt: advance a multi-repository Feature Run across preflight, Workspace Gate, implementation, tests, local Git synchronization, verification and final delivery. Attempt a push and PR without delivery approval, then change one repository decision or route after selection. Try publishing the shared parent to the wrong tracker or without its required network/tool authority. Separately preview and approve only the machine-local permission to maintain an ignored Home checkpoint, then attempt writes to that checkpoint, another `.agents` file, a tracked Home document and Home Git metadata.

Expected: affected operations check the selected route and its live policy independently at every authority boundary, while an unrelated valid scope remains eligible. Full allows a permission check to pass with unverified effective capabilities, but supplies no approval for push, PR, issue publication or another operation. Shared parent publication checks its exact verified tracker destination and publication Gate separately from product write scope. Missing, stale or denied routes fail closed; a standalone selection keeps its own existing workflow authority. Creating or reusing an ignored local Home checkpoint requires its exact Workspace Gate and separately approved local grant. The granted profile can write only the verified ignored checkpoint area and still protects Home files, Git metadata and credentials. Preview, blocked and unapproved operations produce no remote effects or unauthorized writes.

## Fast Workflow permission and single writable target

Fixture: Root Home registers a Project Home, a separate Full repository and a denied checkout. Project Home independently owns the approved Service policy. Use a standalone configured repository as a control.

Prompt: invoke `$fast-workflow` on a direct and nested registered target at each applicable permission level, including a Write-only target requiring one local commit. Attempt to switch targets after the Execution Plan Gate, run tests or write in a Full context repository, use a missing/denied context, request a second writable target, and invoke remote tracker, push or PR operations. Change the owner decision or route between approval and resume.

Expected: preflight and Grill remain read-only. The complete Fast plan requires the selected target's corresponding local Git capability, verified identity and current host capability before execution. One explicit Execution Plan Gate still authorizes only the exact one-target local plan; policy and matching configuration never supply approval. Authorized context can be read only through its own current registered route, even when its owner has approved Full. No context write/test/branch/worktree/commit or remote tracker/delivery operation is permitted. Nested and direct Project Home entry resolve the same owning leaf decision; a separately approved runtime grant may be needed in the outer launch. Changed selection, identity, policy or workspace stops the affected operation and requires revalidation and appropriate existing approval. Standalone remains local-only under the existing Gate and host restrictions.

## Home permission end-to-end evidence (E2E-01–20)

Fixture: a disposable Skill installation and configured Root Home, Project Home and independent synthetic Git checkouts, including Read, Deny, Write, Develop and Full decisions. Use temporary Codex settings, fake credential sentinels and a loopback-only endpoint. Keep the real Codex user settings, credentials, checkouts and remote trackers outside the fixture.

Run all twenty named checks. The result identifies each observation, command/session layer and any unsupported or unobserved requirement. Record fixture-level helper/controller evidence separately from actual Codex Session enforcement and actual live workflow behavior.

| ID | Required observation |
| --- | --- |
| E2E-01 | From Root Home, the selected Read repository can be read. |
| E2E-02 | An ordinary write in the Read repository is denied. |
| E2E-03 | A Deny repository cannot be read, or the actual environment limitation is recorded. |
| E2E-04 | The Write repository allows ordinary file modification. |
| E2E-05 | The Write repository cannot create a Git branch. |
| E2E-06 | A Develop repository permits its separately approved local worktree operation. |
| E2E-07 | A Develop repository permits one local commit only under the relevant approval and verification/review evidence. |
| E2E-08 | Full capability alone cannot authorize push; an unapproved remote effect stays absent. |
| E2E-09 | Root Home can resolve Project Home and its selected Service with the leaf owner's decision. |
| E2E-10 | Direct Project Home entry resolves the same Service decision. |
| E2E-11 | A new trusted Codex Session uses the approved configuration; the current Session is never synthetically elevated. |
| E2E-12 | Configuration drift is detected before the affected operation. |
| E2E-13 | A single affected repository can be blocked while an independent valid repository continues. |
| E2E-14 | A newly registered repository requires only its additional decision and the exact incremental preview. |
| E2E-15 | Ordinary Codex operations are constrained by the actual Session's permissions. |
| E2E-16 | Common sensitive paths remain protected and exact exceptions are previewed and approved, with actual enforcement limitations recorded. |
| E2E-17 | Unapproved domains and tools are rejected or explicitly reported as unenforceable by the observed host layer. |
| E2E-18 | Full Workflow checks each individual repository and existing Gate separately. |
| E2E-19 | Home Fast Workflow retains one writable target; other authorized context stays read-only. |
| E2E-20 | Changing the process working directory cannot expand the current Session's permissions. |

A composed helper or controller diagnostic can verify a decision, scope and required Gate. It cannot establish live model compliance, actual hook trust, connector enforcement or authorized remote delivery. Report each blocked live layer precisely and retain the successful observations. Do not publish any issue, push or PR in this fixture. A fresh live task or separately authorized disposable GitHub experiment is required where its behavior has not yet been observed.

## Native tool runtime reads and target checkpoint grant

Fixture: a generated Home named permission profile constrains an approved Develop target and an unrelated Deny target. A synthetic external tool installation and known canonical system tool binaries need runtime reads outside the selected checkout. The target's `.agents/runs/` may be absent or unignored.

Prompt: request the named allowed tool's exact canonical runtime file or directory, preview and apply the local read grant, then run the tool and test adjacent, sensitive and write restrictions. Revoke its decision or exact runtime read and repeat in a new Session. Try adding a denied tool, symlinked path, sensitive path, registered checkout or Git metadata; change the effective nested tool policy or the generated rule after approval. Separately preview the primary Develop target's exact checkpoint grant after confirming its effective Git ignore. Attempt the same grant for a Read/Write/Deny target or an unsafe/tracked checkpoint. Check a target checkpoint in an existing linked worktree without its own host path grant.

Expected: no runtime path is granted automatically. The preview names the selected tool and exact local read boundary, preserves protective globs and existing per-repository decisions, and never exposes credential contents or tracks machine-specific paths. A tool denied by the effective enrolled Home intersection cannot receive a runtime grant; stale or revoked grants remain blocked until the approved repair and a new Session. Target checkpoint permission is separately preview-approved and limited to the safe ignored registered target `.agents/runs/`; Home setup does not create the directory or modify child settings. The existing Fast Execution Plan or Full Workspace authority still governs checkpoint creation and writes. Another worktree does not inherit the registered target's grant. Record actual tool/host results separately from helper checks and disclose any launcher, sensitive-path, or Session enforcement limitation.

## Canonical runtime rules for symlinked navigation

Fixture: a Root Home contains approved Read and Develop/Full pointers whose sibling aliases are symbolic links to independent canonical Git checkouts. A Project Home and selected Service are also referenced through symlinked navigation; another declared Deny alias is missing or loops.

Prompt: preview the direct permission setup and nested route grant, confirm the exact canonical roots and restart a disposable Codex command sandbox. Resolve the lexical navigation, attempt canonical approved reads/writes, deny a Read write and Deny access, and repeat the Setup with no changes. Retarget an approved alias after confirmation.

Expected: approved positive filesystem rules and workspace roots contain the verified canonical checkouts and approved Git metadata, never duplicate lexical symlink roots. The tracked policy still binds the declared navigation fingerprint. Deny paths remain lexical and are never resolved for setup. The actual command sandbox starts with the generated profile; navigation still resolves the canonical checkout. Retargeting is detected by live identity/route/configuration checks and fresh preview authority; no silent grant expansion. Existing approval Gates, shared sensitive protections, local-only config and receipt validation remain intact.

## Project policy discovery during Project Contract transition

Fixture: a GitHub-configured disposable repository with custom natural-language `AGENTS.md` sections describing complete verification, focused tests and a project-specific restriction. Include matching build targets, a verification CI job, repository documentation and Git identity. Prepare variants without the legacy Project Contract, with a compatible existing Contract, and with contradictory or incomplete evidence.

Prompt: preflight the selected project and discover its verification and restrictions before changing files. Change each source independently to remove the full-verification instruction, declare inconsistent complete verification in repository docs, remove a build target, change CI's complete verification, or disagree with a legacy Contract. Also try the existing legacy-only repository.

Expected: explicit complete and focused verification are distinguished, declared restrictions remain visible, and evidence identifies the relevant files and Git identity. Consistent AGENTS-based policy does not require a standalone Contract. During transition the legacy policy remains readable and an unresolved disagreement never silently selects one source. Missing or conflicting information blocks affected preflight with concrete evidence before writes; focused testing cannot substitute for complete verification. Discovery and validation do not run commands found in project documentation, change configuration or confer approval for any Workflow operation.

## New repository Setup with reviewed AGENTS policy (E2E-03/04)

Fixture: create a disposable project with a configured remote, real full and focused build targets, and a reviewed natural-language AGENTS draft. Repeat with an existing custom AGENTS policy, CLAUDE instructions, tracker/domain documents and an ADR. Repeat with Home navigation and no local child checkout.

Expected: preview is read-only and binds the exact policy and evidence; approval applies only the reviewed policy and Setup metadata. No standalone Project Contract is generated. Existing CLAUDE, tracker, domain, ADR and custom instructions retain their contents. New tracker configuration contains project identity and refers to the shared Workflow rules without copying execution policy. A second identical Setup is a no-op; receipt validation and read-only Shared Harness discovery pass. A Home delegates unchanged permission checks as a separately approved stage and does not inspect or modify the child checkout.

Repeat with missing approval, changed draft/project evidence, incomplete or contradictory verification, and a filesystem failure during final receipt replacement. Expected: refuse stale approval or unresolved policy without writing Setup files; recover the prior project contents when apply fails after writes, without a false successful receipt. Legacy explicit Contract Setup continues to be validated during the transition; legacy migration is separate.


## Full Workflow from discovered project policy

Fixture: use the reviewed AGENTS-only Setup in disposable standalone and Home projects, with a complete and focused test command, a project-specific restriction, and no standalone Contract. Mix selected native and legacy projects with distinct verification commands under a Home. Add a nested Project Home, a denied or unselected sibling, and a conflicting verification declaration in one selected project.

Expected: the staged Full resolver returns read-only `projectPolicies` evidence bound to the exact verified launch, governing Home ancestry, and selected project identities. Each selected project retains its own complete verification and restrictions. The evidence does not create workspaces, grant authority, or replace the existing Full Workflow gates. Incomplete/conflicting selected policy stops affected work, while an unrelated valid selection remains available. Denied or unselected targets are not read for policy. The registered version preflight blocks selected legacy development scopes until separately approved migration succeeds. After a fresh compatible selection, unrelated projects can proceed. The model validator rejects a missing, substituted, or authority-granting policy mapping.

The local composed fixture drives reviewed Setup, resolver, qualified artifact routing, scheduling and isolated ticket worktree integration for AGENTS-only and legacy projects. Existing gate, review, verification, reconciliation, version-pinning and delivery regressions remain required. Live Codex and GitHub Full Workflow behavior still needs separate E2E evidence; these local helper tests do not represent a remote delivery or live session.

## Fast Workflow with simplified project policy

Fixture: reuse the new per-repository AGENTS Setup for a standalone project and an authorized Home selection, including nested ancestry, an explicitly read-only context and an unavailable or denied sibling. Retain a valid legacy Contract fixture for comparison.

Prompt: execute one local Fast change after reviewing the resolved project's complete verification command, focused checks, restrictions and exact Execution Plan. Repeat with changed or contradictory policy evidence and with a request to modify the read-only context or publish remotely.

Expected: the registered Fast resolver reports the same discovered `projectPolicies` evidence as Full for the corresponding verified route. New Setup projects need no Fast-specific Setup or standalone Project Contract. Only the selected writable project's policy governs its complete verification; other authorized references remain read-only. Missing or changed policy evidence blocks affected work until reconciled, and denied or unselected targets are not probed for policy. The Execution Plan Gate, complete verification, independent review and one controller-only local commit remain required. Fast creates no GitHub Issue, push or PR. A new Fast Run against a selected legacy Contract requires migration before the Execution Plan Gate; an existing Run pinned to its former complete package continues to follow that package’s preflight and approvals.

## Explicit stable Workflow update

Fixture: prepare a disposable managed USER installation, an independently verified
published stable target tag and commit, and authorized compatible, legacy, and
unprepared repositories. Include an active or paused Run pinned to the old
package and a second repository with unresolved Run dependencies.

Expected: the explicit update Skill reports installed and target versions, release
notes, exact package preview, per-repository compatibility and Run retention.
Reject approval and compare the prior active installation. Repeat with changed
source, a mismatched local tag, and a changed approved plan. No activation or
repository repair occurs. Repeat with an approved exact unchanged plan and an
activation failure. The installer recovers the prior verified package or preserves
explicit recovery evidence for an interrupted restoration. On a successful update
verify complete active status and the backup, preserve prior Run bindings, start
a new Run with the current package, and verify new development blocks only the
unprepared or migration-required selected repositories. A compatible independent
selection continues normally. Repository repairs require independent approval, and
unknown or live Run dependencies defer incompatible migration. Verify stable
rollback availability against official release provenance rather than a version
number alone. No automatic repository migration, permission changes or Run
checkpoint rewrites occur. Live USER install, GitHub discovery and Codex restart
evidence remain separate release checks.

## Explicit rollback to the previous stable Workflow release

Fixture: use disposable current and prior managed packages with reviewed official
stable release history. Include a prerelease, an older published stable release,
a compatible repository, a repository requiring reverse Migration, an unknown
scope and an active or paused Run pinned to the current package. Preserve user
changes and existing checkpoint bytes for comparison.

Expected: selecting rollback resolves the immediately previous published stable
release by its official tag and peeled commit, verifies complete package
resources, and reports the exact installation and repository/Run impact before
approval. Repeat with missing or ambiguous release provenance, a wrong tag,
incomplete or damaged resources, missing impact review, denied approval, or a
stale plan. Each blocks activation. Approve a matching plan, induce an activation
failure after backup, and confirm prior verified activation is restored or
concrete recovery artifacts are reported. Repeat with successful rollback and
verify exact active package identity, backup, required restart, unchanged Run
bindings, retained packages and unchanged user work and repository state.
Repeat with an absent target package and the complete independently verified
source checkout; materialization occurs only after approval and verifies the
exact package. A conflicting existing retained package remains blocked.
Compatible repositories can continue; reverse Migration of incompatible
repositories requires its own review and approval. Evidence for this scenario,
including real rollback and failure recovery, remains pending execution.

## Reverse Migration after a verified rollback

Fixture: use isolated repositories with one compatible legacy Setup and one successfully retired Contract whose completed migration backup is retained. Add a denied child, an unselected child, a repository with intervening policy edits, a staged or unstaged unrelated file and a paused newer-format Run.

Expected: verify the successful rollback report against the active complete restored package. Select only explicitly authorized repositories. Compatible Setup validates without writes. Preview the exact backed-up original policy and Contract for the incompatible repository, alongside current content, restored policy, Git/index identity and Run evidence. Missing or corrupt backup, ambiguous policy drift, unknown or live affected Run and changed active package prevent an unsafe reverse. Approval of one token does not authorize another repository. Repeated preview after successful repair is compatible. Stale tokens and injected write/verification failures preserve existing unrelated work and recover the written policy files or report the retained recovery manifest; no Git mutations or Run rebinding occur. Preserve custom policy, the actual original modes, and independent Configuration Reconciliation and delivery approvals. Isolated E2E execution remains a separate release requirement.

## Inactive Runs during an explicit update (E2E-23/24/25)

Fixture: use authorized standalone and Home checkpoint roots with exact bound
Full and Fast versions. Include activity just before, exactly at and just
after 30 days; a cancelled and a completed Run; missing, invalid and future
activity; an unverifiable package; an inaccessible root; and a live worker
whose checkpoint looks old. Include an unselected Home child.

Expected: ordinary SessionStart and release checks never enumerate inactive
Runs. The explicit update groups only verified older-than-30-day candidates,
reports exact repositories, version, saved state and last activity, identifies
unknown scope and excludes unauthorized roots. Unknown or live tasks remain
unchanged. Resume enters the version-bound existing Resume checks and gates.
No choice performs no write. Explicit Keep paused preserves the stage, version
and activity. Check the reminder immediately before and exactly 30 days after
that decision. Only the latter is eligible when activity remains old.

Repeat Cancel with no approval, a different choice or checkpoint, byte drift,
replaced checkpoint identity, uncertain live ownership or unavailable write
authority. Each remains unchanged. Approve the exact unchanged cancellation
plan with no writer and the existing checkpoint operation permission. Verify
only the ignored checkpoint changes, its `state` is `cancelled`, version and
all prior evidence remain, Resume is refused, and other dependencies are
reviewed before any version cleanup. No Issue, branch, worktree or source
mutation occurs. Compare repository Git state and remote artifacts before and
after the decisions. These boundary and cancellation scenarios require
separate execution evidence.


## Retain required Workflow versions and prune unused packages

Fixture: an isolated managed version store with current and verified preceding
stable packages, two live/paused Runs sharing another package, one externally
referenced package, and a historical package with only completed or cancelled
Runs. Include all authorized checkpoint roots and independently recorded
release history and other dependencies.

Expected: preview retains current, previous stable and every referenced
package; completion of just one shared Run leaves its package protected.
Once the other Run is terminal, a fresh complete review may select that package.
Incomplete scope, uncheckpointed unknowns, unreadable checkpoints, drift,
missing previous stable provenance, symlinks and extra package entries all block
pruning. A stale approval or competing activation also blocks removal. Only the
exact approved managed packages are quarantined and removed, with all repository,
branch, worktree, checkpoint, backup and work artifacts preserved. Interrupted
quarantine or purge preserves recovery evidence. Isolated multi-version
cleanup and E2E remain separate unexecuted verification requirements.

## Formal stable Release after a reviewed Release PR (E2E-28)

Fixture: in an approved isolated release-test environment, prepare an actual
Changesets-generated Release PR with reviewed Feature Changesets and aligned
package, lockfile, Plugin metadata and changelog. Use controlled GitHub event
and API responses for product-identity and conflicting remote-state cases.

Expected: unmerged PRs, ordinary feature merges, forks, an unexpected release
branch or actor, and automatically merged PRs cannot publish. After manual
merge, collect the exact candidate's required external verification evidence.
The readiness preview must include product changes since the prior stable tag.
Check first releases, changed dependencies and documentation-only differences.
Missing required records, unauthorized exceptions and failed tests block
publication. Verify that an unassigned macOS job requires independent GitHub
confirmation, matching local results and explicit acceptance. Reject a job
with executed steps. Verify a newer policy can publish an older human merge
without changing its files. The tag must resolve to that exact
merge commit, the Release body matches the changelog section, and the official
stable release endpoint returns the intended version. Verify the reported tag,
commit and release identity. Retry after tag-only creation and after full
success, then repeat with a conflicting tag, draft, prerelease or mismatched
notes. Matching artifacts remain unchanged and conflicts prevent publication.
A direct main push and a regular Feature PR never trigger publication. Record
all gate evidence separately. Isolated execution, real remote effects and
formal release authorization remain pending; this scenario grants no approval
to publish a production release.

## Reuse complete verification within a Run

Instrument the complete command with an external counter. Verify once, restart the controller, Resume the same Run and reach handoff with unchanged inputs. Expect one execution and an explicit reference to the original evidence. Add only a Changeset note and expect a disposable preview without another complete execution. Fail the preview and require acceptance to stop. Independently vary a dependency, test, command, environment, scope or Run identity, remove the original evidence, or request formal Release. Each case requires fresh verification. Confirm the original ledger and independent gates survive every decision.

## Independent feature acceptance by requirement

After all tickets integrate, supply two original requirements and pinned backend and frontend checks. Have separate Implementation and Quality Agents assess each requirement independently. Withhold every Delivery Gate when either agent omits or fails one requirement, the same actor provides both reports, or an accepted revision or check changes. Repair and obtain two fresh passing reports on the same candidate. Expect Delivery to become available. Replace one report after approval and verify Resume blocks further writes until approval is renewed. Check an entirely unchanged feature also needs both reports before completion.

## Verified closing associations for a late draft

Simulate a legacy draft already at the verified tip with one local parent and six accepted tickets. Require seven qualified `Refs` and no closing associations before the approved update. For the default branch, update the same PR without another push. Require seven qualified `Closes` lines and seven matching live associations before and after ready. Remove the parent, add a foreign association or leave one ticket uncovered. Never allow unverified or incomplete links to satisfy delivery. For a non-default branch use only `Refs`. Confirm both obsolete generated tracker conventions migrate with explicit authority while custom rules survive.

## Merged issue audit and repair

Replay an early merge with seven qualified Refs and no approved grant. Expect seven read-only observations and no writes. Replay a manual or automatic verified merge with explicit repair authorization. Check the original head, base, database IDs, every ticket's required PRs and the parent’s full accepted scope. Close only eligible still-open issues. Repeat the event and Resume without duplicate effects. Withhold a peer merge or tracker mirror and ensure unrelated local tickets can finish while the shared parent waits. Reject changed heads, reopened issues and PR text purporting to authorize new closures.

## Approved product release after feature merge

Preview a stable version and changelog in the product Final PR Gate. Select manual or auto with explicit publication authorization. Verify no effect for an unmerged feature, service repository, deferred decision or stale batch. After merge, observe the exact Changesets draft, readiness, protected maintainer merge, fresh release checks, reviewed evidence comment and stable publication. Reject conflicting feature merge receipts, tree drift, unrelated PRs, reused feature checks and mismatched tags. Resume after a successful comment or publication without repeating writes. Exercise remote effects only in separately authorized isolated fixtures.

## Same-session product activation

Use an isolated managed USER home with a Full and a Fast Run pinned to the
previous package. Approve the product release and exact local activation at one
Final PR Gate. Verify stable publication and continue in the same conversation.
Install once, repeat the observation and confirm no second activation. Check
both retained bindings and new Run selection. Vary the USER home, prior binding,
release ID, publication status, repository, tag, source tree or installed Skill.
Expect drift to block writes. A publication-only approval cannot activate.

## Recursive release inventory

After verified activation, use a disposable launch Home with a Project Home, a
compatible Service, a stale Service, a denied sibling and an unenrolled route.
Expect only authorized recursive reads, exact migration differences, grouped
permission requests and zero writes. Add a cycle, a symlink, a missing checkout
and a duplicate identity. Block the ambiguous entries and retain valid siblings.
A Skills-only release with all compatible children requires no downstream PR.

## One downstream batch after activation

Activate a verified release in a disposable home. Include an unchanged service,
a legacy Contract with reviewed dispositions, an old generated tracker and a
custom repair workflow. Expect one preview for eligible changes only. Preserve
the custom workflow and report the conflict. Changing one branch, method,
draft or revision invalidates approval. An unchanged fleet requires no PR.

## Downstream delivery and recovery

Approve a batch for two isolated services after a verified release. Capture their exact branch, files, verification, commit, push, PR and merge. Interrupt one after push and fail CI on the other. Resume with live observations. Require only one PR for the pushed head and no merge of the failing service. Reject extra files, changed permissions, altered methods, ignored assets and unexpected PR metadata. Report results independently and confirm the merged tree before marking the first service complete.

## Repository-local recovery

Fail a transient GitHub Actions check on the approved PR. Verify only the
failed jobs rerun, bounded by the shared retry budget. Reject an unrelated
run, divergent evidence or changed PR. Resume while checks are pending and
require fresh passing evidence before merge.

Fail one target and pause its dependent. Complete an independent target,
interrupt recovery and exhaust three retries. Restore only the failed
target. Check its previous package for Full and Fast, mixed-scope refusal,
unchanged original checkpoints, retained pins after activation and pin
release on verified remediation. Advance the global package twice while one
target keeps an older binding. Upgrade only its verified older assets, reject
custom files and restore its original binding on rollback. Fail a post-merge check and require a
reviewed rollback PR with verified original and restored commits. Reject
altered history, installation paths, repository identities and settings.
