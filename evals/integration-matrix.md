# Workflow suite integration evidence

This catalog preserves historical results and required scenario coverage by area. Apply the [release readiness policy](../docs/release-management.md#before-merging) to select affected areas and document limitations. Historical results alone never establish a new release.

| Scenario | Required when in scope | Status | Evidence or blocker |
| --- | --- | --- | --- |
| `make verify` | yes | passed locally | 148/148 at the feature correction base `e0c4797` (147/147 on the original #35 candidate and 145/145 at accepted #34 commit `31abc32`). See [historical v1 evidence](evidence/full-workflow-v1-local-2026-09-14.md) and [suite local evidence](evidence/workflow-suite-local.md). Repeat at the final committed release candidate. |
| Base Contract tracker-reference compatibility | yes | passed locally | Base `make verify`: 31 tests, 0 failures; configured-reference positive and unsafe/malformed negative fixtures pass. |
| Official Codex Skill validators | yes | passed on candidate locally | All twelve bundled Skills reported `Skill is valid!` in the #35 `make canonical-validate` run. Repeat at release commit. Plugin validator status below is separate. |
| Official Codex Plugin validator | yes | blocked | The 2026-09-14 matrix recorded a historical `make canonical-validate` pass; that record has not been re-established at the current commit. The target expects external `plugin-creator/scripts/validate_plugin.py`, absent from the [checked official public source](https://github.com/openai/skills/tree/e940b8a86138adf03972802b990a1dfc57fcbf09/skills/.system/plugin-creator/scripts) at `e940b8a86138adf03972802b990a1dfc57fcbf09` (whose scripts contain `create_basic_plugin.py`). The #35 command ended with status 2 after all twelve Skill validations because the external Plugin validator is absent at its expected local path. Current official Plugin validation remains blocked. The repository subset validator remains separately covered. |
| Security hardening hosted Ubuntu/macOS CI | no | passed | [Run 40628236681](https://github.com/pong1013/ai-workflow/actions/runs/40628236681), source commit `a71eba82cf030d9f6eaa8d3f2b690f64064bdbe1`: hash-verified dependency installation and `make verify` (131 tests, 0 failures) passed on both platforms. This is security hardening evidence, not official Plugin validation. |
| Temporary clean twelve-Skill USER-scope copy | yes | passed on candidate locally | `bash evals/run-local.sh` passed all five staging, conflict, migration and source-preservation checks. See [suite local evidence](evidence/workflow-suite-local.md). |
| Repeat or partial-install conflict | yes | passed locally | Runner preflights all destinations and leaves a conflicting scope untouched. |
| Migration from legacy `ship-feature` install | yes | passed locally | Synthetic runner stages and validates the complete Skill set, moves the legacy Skill to a recoverable backup, and leaves no live alias. Public installer behavior remains covered by the separate GitHub-install row. |
| Repository setup validator | yes | passed locally | All supplied tracker choices use preview-bound plan tokens; routing, confirmation, drift rejection, idempotency, concrete non-GitHub configuration, and real Git-worktree fetch/push matching pass. Missing/ambiguous/mismatched remotes, split push targets, symlink escapes, placeholders, tracker/instruction conflicts, credentials, and triage fixtures fail. |
| Install complete set from public GitHub commit | yes | not run | Requires a committed and pushed source revision, then an isolated USER-scope install pinned to that SHA. |
| Fresh Codex task loads all Skills | yes | not run | Requires the public pinned install and a restarted/new Codex task. |
| `$setup-matt-pocock-skills` behavior | yes | not run | Run scenarios for `AGENTS.md`, `CLAUDE.md`, both, and neither in disposable repos; confirm preview, gate, idempotency, and no commit. |
| Missing setup stops before Feature Run | yes | not run | Requires a fresh task against an isolated unconfigured fixture. |
| New feature Grill through GitHub parent issue | yes | not run | Requires disposable GitHub Issues and explicit Specification Gate approval. |
| Stage and Gate progress in every reply | yes | not run | Run [scenario 23](scenarios.md) in a fresh task; inspect every reply across Gates, ordinary progress, and Exception. Deterministic state-model policy is separate evidence. |
| One consequential Grill question per reply | yes | not run | Run [scenario 24](scenarios.md) with two initial decisions plus a later ADR decision; reject any reply containing two decision questions. The negative state-model fixture only checks policy integrity. |
| Independent `$grilling` and composed `$grill-with-docs` | yes | not run | Run [scenario 25](scenarios.md) in separate fresh tasks; verify the interview and domain documentation roles. |
| Ordered ticket and feature round reports | yes | not run | Run [scenarios 26 and 27](scenarios.md) in fresh tasks with a failed ticket round, retry, stopped-run report, failed feature check, passing feature retry, Delivery Gate, and final report. Inspect the full ledger for exact checks, independent ticket acceptance, explicit ticket deferrals and both feature review axes. Deterministic policy fixtures are separate evidence. |
| Ticket Breakdown through GitHub sub-issues/dependencies | yes | not run | Requires disposable GitHub Issues and explicit Ticket Breakdown approval; record native/fallback behavior. |
| Two-agent ticket execution and patch-only overlap fallback | yes | not run | Requires a Base-derived fixture with safe disjoint test and product surfaces. |
| One local commit per accepted ticket | yes | not run | Requires behavioral observation of a multi-ticket run; no push is needed for this row. |
| Review finding routing and no-progress stop | yes | not run | Requires injected production, test, and repeated specification findings. |
| Checkpoint loss and GitHub reconstruction | yes | not run | Requires existing disposable parent/tickets/branch and removal of only the test checkpoint. |
| Two concurrent tasks, different features | yes | not run | Requires separate tasks and isolated branches/worktrees. |
| Base-derived full Feature Run | yes | not run | Must run setup/preflight, Grill, spec, tickets, workers, ticket commits, feature review, and Delivery Gate. |
| Draft PR Gate and final Delivery Gate to test pull request | yes | blocked | Requires an approved disposable remote and separate explicit Draft PR and final Delivery authorization ([scenario 51](scenarios.md)). Verify partial-result recovery and issues remain open until merge. |
| Implement Spec planning and route (46) | yes | not run | Verify independent read-only planning and distinct full/fast worker methods in fresh tasks. |
| Fast Workflow (41–42) | yes | not run | Check the approval boundary, parallel work, scope stops and one local commit in fresh tasks. |
| Post-restart controller availability | yes | not run | Restart Codex after public install and explicitly invoke both controllers from clean tasks. |
| Composed staged Home, standalone and Git workspace fixture (54) | yes | passed on candidate locally | `python3 tests/staged_workflow_fixture.py` 2/2. Temporary installed-byte copy, configured repos, one-target selection and repeated-selector rejection, multi-repo resolver/schedule and local Git worktree/integration plan. |
| Commit-relative reconciliation proof (53) | yes | passed on candidate locally | `python3 tests/commit_history_acceptance.py` 7/7 after the pending-knowledge path-history guard. Covers shifted commit hunks and prior Grill evidence without rewriting the ledger. |
| Unified Setup, Home migration and contract validation (38–40) | yes | local fixtures passed; fresh tasks not run | Setup contract, project resolution, migration and safety tests run in `make verify`. Fresh Codex setup and one-time approval behavior require separate tasks. |
| Retry/resume, ticket scheduling, isolated workspace and intent conflict recovery (43–45, 47–49) | yes | local fixtures passed; live behavior not run | `retry_acceptance.py`, `ticket_scheduler_acceptance.py`, `ticket_workspace_acceptance.py`, and `ticket_conflict_acceptance.py` observe CLI/model and disposable Git seams. Need fresh-task concurrency, interruption/resume and human approval evidence. |
| Cross-repo one-session orchestration and individual final delivery (50–52) | yes | local fixtures passed; external behavior blocked | `multi_repository_acceptance.py`, `draft_delivery_acceptance.py`, and `feature_delivery_acceptance.py` verify model/planning/evidence behavior. Actual background agent behavior while awaiting a Gate in one Codex task, real GitHub cross-repo sub-issues/dependencies and early/final PR effects require separately approved disposable repositories and remote operations. |
| GitLab, Linear, Jira, local Markdown execution | no | unsupported | Deliberately outside 0.2. Setup may configure GitLab or Local Markdown truthfully, but `$ai-workflow` stops before a Feature Run. Linear, Jira, and other custom tracker configurations are rejected because this release defines no contract for them. |
| Automatic merge or direct issue closure | no | unsupported | Deliberately prohibited. Delivery ends when approved final tips are pushed and existing drafts are verified ready for review. |

Record task identifiers, commands, outcomes and URLs. Preserve blocked, limited and unobserved results even when a maintainer explicitly accepts the documented risk under the release policy.

## Home permissions v0.3.0 acceptance

The original Spec 1 acceptance scenarios E2E-01 through E2E-20 are reproduced
using the [local Home permission harness](home_permissions_e2e.py). Run it
from the repository root with an installed supported Codex CLI:

```bash
python3 -B evals/home_permissions_e2e.py --output /tmp/home-permissions-evidence.json
```

The runner uses only synthetic disposable Git repositories and a fresh temporary
Codex home, with staged Skills and explicit fixture-only setup approval tokens.
It compares the source tree before and after, and records observed outcomes
by evidence layer. Actual `codex sandbox` checks verify filesystem and local Git
behavior. The optional offline Responses provider drives genuine Codex CLI
sessions, allowing the test to review the exact synthetic hook definition
using the Codex hook inventory and trust configuration on that temporary
profile, then observe SessionStart context and local shell command outcomes.
The scripted provider does not demonstrate a live reasoning model or Workflow
controller's conversation behavior.

Exit 1 means an assertion, invalid report or source tree integrity check failed.
Exit 2 means required local evidence was unavailable, or `--require-live` was
requested and any scenario is still partial, limited or blocked. A normal
successful local run can report pending live or remote evidence and known
platform limitations. No actual remote calls or user configuration writes are
part of this runner.

Observed repaired local candidate result: **11 passed, 7 partial, 2 limited,
0 failed, 0 blocked**, source content/metadata unchanged throughout the
evaluation. Exact canonical Git/Python tool runtime invocation and ignored
target checkpoint creation/write passed under the generated profile; Setup
itself did not write in the target. Canonical-only generated grants also passed
real Git and Python commands through approved symlink navigation. The full
machine-readable results and
limitations are in [the repaired local evidence report](evidence/home-permissions-local.json)
and [record](evidence/home-permissions-local.md). The earlier [initial E2E report](evidence/home-permissions-local-before-runtime-repair.json)
and [runtime/checkpoint repaired report](evidence/home-permissions-local-before-symlink-repair.json)
remain available for comparison. Additional authenticated native model
observations are recorded in [native local evidence](evidence/home-permissions-native-local.md);
live remote effects and any unreached controller stages remain required.

| ID | Local observations | Status | Remaining evidence |
| --- | --- | --- | --- |
| E2E-01 | Root Home reads an approved Read repository (actual-command-sandbox) | passed | None for this scenario. |
| E2E-02 | Read repository rejects writes (actual-command-sandbox, composed-local-guard) | passed | None for this scenario. |
| E2E-03 | Deny repository rejects reads or discloses a runtime limitation (actual-command-sandbox) | passed | None for this scenario. |
| E2E-04 | Write repository permits ordinary modification (actual-command-sandbox) | passed | None for this scenario. |
| E2E-05 | Write repository rejects Git branch creation (actual-command-sandbox, composed-local-guard) | passed | None for this scenario. |
| E2E-06 | Develop repository permits approved worktree operations (actual-command-sandbox, composed-local-guard) | partial | Live controller worktree approval and worker dispatch have not been observed. |
| E2E-07 | Develop repository commits after local gates and review (actual-command-sandbox, composed-local-guard) | partial | Local fixture used explicit synthetic approvals and independent deterministic review; live model review is unverified. |
| E2E-08 | Full push and PR stop until separate delivery approval (composed-local-guard) | partial | Live conversational enforcement of Draft PR and Delivery Gates is unverified. No actual push or PR was attempted; disposable remote and separate Gate authority are required. |
| E2E-09 | Root Home resolves and enrolls Project Home Service (actual-command-sandbox, composed-local-guard) | passed | None for this scenario. |
| E2E-10 | Direct Project Home resolves the same Service decision (actual-command-sandbox, composed-local-guard) | passed | None for this scenario. |
| E2E-11 | New Codex Session loads generated effective configuration (actual-command-sandbox, actual-session-scripted-provider) | partial | Scripted provider or command probes do not establish live model behavior. |
| E2E-12 | Local configuration drift blocks operation (composed-local-guard) | passed | None for this scenario. |
| E2E-13 | One repository permission problem leaves independent scope eligible (composed-local-guard) | passed | None for this scenario. |
| E2E-14 | New repository changes only its new permission delta (composed-local-guard) | passed | None for this scenario. |
| E2E-15 | General Codex Session commands observe scoped restrictions (actual-command-sandbox, actual-session-scripted-provider) | partial | General-command probes use disposable fixtures, not a live model conversation. |
| E2E-16 | Sensitive paths remain protected and exceptions are explicit (actual-command-sandbox, composed-local-guard) | limited | runtime still denies exact exception under protected glob; no weakening |
| E2E-17 | Unapproved network and tools are restricted or disclosed (actual-command-sandbox, composed-local-guard) | limited | tool decision is logical policy; connector enforcement has not been observed |
| E2E-18 | Cross-repository Full Workflow checks each repository (composed-local-guard) | partial | Actual Full Workflow conversation, worker orchestration and combined verification remain unverified. No real GitHub parent, sub-issue, relationship or PR was created. |
| E2E-19 | Home Fast Workflow retains one writable repository (actual-command-sandbox, composed-local-guard) | partial | Actual Fast Workflow conversation, Execution Plan approval and model review remain unverified. |
| E2E-20 | Changing working directory does not expand permission (actual-command-sandbox, actual-session-scripted-provider) | passed | None for this scenario. |

For release readiness, separately observe the live Full and Fast conversations,
actual human approvals and independent review, and approved disposable remote
effects. The local harness never fills those rows with synthetic fixture
approval or an offline model response. Known effective-platform limitations
remain explicitly recorded.

## Spec 2: Workflow lifecycle acceptance

The [composed lifecycle harness](workflow_lifecycle_e2e.py) exercises the complete
local lifecycle in one disposable environment, including nested Home migration.
See [local evidence](evidence/workflow-lifecycle-local.md). Its package sources
and official release metadata are controlled fixtures, and its approvals are
synthetic. Local evidence and hosted/live acceptance remain separate.

Run the whole candidate with `make verify`, `bash evals/run-local.sh`, and
`python3 -B evals/workflow_lifecycle_e2e.py --candidate-ref HEAD` from a complete
checkout containing the historical validator. The release-readiness gate still
requires independently observed live and hosted evidence.

| Spec 2 ID | Local coverage | Remaining evidence |
| --- | --- | --- |
| E2E-01 | Complete fresh managed install | Public stable package installation |
| E2E-02 | Reviewed legacy adoption, recoverable backup and first update | Actual historical user installation |
| E2E-03 | AGENTS-only native Setup, no standalone Contract | Live AI Setup approval |
| E2E-04 | Setup preserves custom files and restrictions in fixtures | Live AI Setup review |
| E2E-05 | Full resolver/preflight and composed staged workflow | Live Full delivery gates and worker execution |
| E2E-06 | Fast resolver/preflight and local execution-plan fixtures | Live Fast approval, worker review and commit |
| E2E-07 | Install/update leaves both fixture repositories and Git surfaces unchanged | Public release update on supported hosts |
| E2E-08 | Shared daily cache and concurrent one-fetch/one-notice tests | Actual multi-session hook behavior |
| E2E-09 | Offline and truncated-response failures remain advisory | Actual host offline session |
| E2E-10 | Read-only preview, unauthorized/stale plan rejection | Live user rejection |
| E2E-11 | Injected filesystem promotion failure restores prior package | Real host interruption recovery |
| E2E-12 | Forward migration retains recovery backup and policy | Live approval and delivery |
| E2E-13 | Root-to-Project-to-Service coordinator with generated permission policy | Live multi-level sandbox enforcement |
| E2E-14 | Approved subset leaves denied, unselected and compatible scope unchanged | Live approval |
| E2E-15 | Stale token fails one Service, another succeeds, fresh subset repairs | Hosted migration delivery |
| E2E-16 | New controller preflight blocks unmigrated legacy project | Live controller behavior |
| E2E-17 | Existing Run binding selects retained original package after update | Live long-running model execution |
| E2E-18 | Paused historical pin resolves after update | Live Resume gate and worker execution |
| E2E-19 | New Run selects active updated package | Live new-session execution |
| E2E-20 | Active historical dependency defers incompatible migration | Live concurrent Run |
| E2E-21 | Verified previous fixture release activates without repository/Run changes | Official stable release and actual restart |
| E2E-22 | Reverse migration restores exact previous policy while preserving unrelated staged work | Actual rollback compatibility repair |
| E2E-23 | Inactive inventory with synthetic timestamps | Live update-time reminder |
| E2E-24 | Keep-paused suppression and preserved active/pinned resources | Live update-time choice |
| E2E-25 | Approved cancellation, stale-token refusal and cancelled Resume blocking | Live approval and user session |
| E2E-26 | Historical shared dependency protected, unused package removed in fixture | Actual managed inventory and cleanup |
| E2E-27 | Existing permission E2E and controlled version-notice hook integration | Live combined trusted hook/session, documented platform limits |
| E2E-28 | Actual pinned Changesets CLI, controlled GitHub API publication and replay regressions | Hosted Release PR, live GitHub API and official external gate evidence |

The local scenario does not establish production release readiness or authorize
external effects. No required live evidence is marked passed by this table.
