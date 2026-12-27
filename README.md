# AI Workflow

A Codex-only Plugin with two explicitly invoked engineering controllers, shared project policy safety and pinned Matt Pocock-derived methods. Full Workflow supports one or more repositories with GitHub tracking and approved PR delivery. Fast Workflow completes one reviewed local commit.

## Choose a controller

Use `$fast-workflow` for a change that ends at one local commit in one repository. Use `$ai-workflow` for a feature with GitHub specification, tickets and approved pull-request delivery.

## Full workflow

```mermaid
flowchart LR
    P["Repository setup preflight"] --> C["Project policy"]
    C --> W["Workspace Gate"]
    W --> G["$grill-with-docs"]
    G --> S["$to-spec"]
    S -->|"Specification Gate"| PI["GitHub parent issue"]
    PI --> T["$to-tickets"]
    T -->|"Ticket Breakdown Gate"| TI["GitHub sub-issues"]
    TI --> IS["$implement-spec plan"]
    IS --> I["Implementation Agent + $tdd"]
    IS --> Q["Quality Agent"]
    I --> R["Focused tests + independent Quality acceptance"]
    Q --> R
    R -->|"passed"| K["Controller ticket commit"]
    R -->|"owned findings"| I
    K -->|"more tickets"| I
    K -->|"all tickets integrated locally"| CR["Configuration reconciliation"]
    CR -->|"configuration-reconciled"| F["Complete verification + $code-review"]
    CR -->|"owned findings"| I
    F --> V["Combined integration verification"]
    V --> D["Single Final PR Gate"]
    D -->|"manual or auto"| PR["Push + create ready PRs"]
    D -->|"defer"| HOLD["Save local progress for Resume"]
    PR --> DONE["All required deliveries verified"]
    V -->|"verified no changes"| DONE
```

Invoke either controller explicitly. The methods remain independently invokable:

```text
$setup-matt-pocock-skills
$setup-home-repo-permissions
$update-ai-workflow
$grill-with-docs
$grilling
$domain-modeling
$to-spec
$to-tickets
$implement-spec
$implement
$tdd
$code-review
```

`$grilling` interviews one decision at a time through a design tree. `$grill-with-docs` uses that interview together with `$domain-modeling` to record settled repository terms and decisions. During an `$ai-workflow` run, each reply identifies the active stage or Gate, progress, the pending decision or blocker, and the next step. Grill replies show the current question number, its prerequisite, and known queued decisions; the queue is recalculated after each answer.

`$triage`, GitLab, Linear, Jira, local-Markdown tracker execution and unauthorized issue closure are outside this release.

## Fast workflow

After [installation](#install-at-user-scope) and the same per-repository Setup, invoke the [fast controller](skills/fast-workflow/SKILL.md) in the project or name the target from Home. Fast and Full use the same natural-language project policy in `AGENTS.md`, with historical Project Contracts readable for migration and previously pinned Runs. New development in a repository requiring migration waits until that repair passes. No separate Fast Setup is required.

```text
$fast-workflow Preserve existing settings when the installer runs twice.
```

Preflight and the full Grill stay read-only. Review the target, branch, worktree operations, scope, acceptance criteria, verification and local commit at the **Execution Plan Gate**. Even a Grill with zero questions requires explicit plan approval.

That single approval covers the displayed workspace changes, parallel Implementation and Quality Agents, scoped fixes and one controller commit after complete verification and independent review. Workers run focused checks. Once both finish, the controller verifies their combined changes once and can reuse valid evidence on Resume. The workflow stops there without creating issues, pushing or opening a PR. From a Home launch select one explicit alias or nested alias path. Fast rechecks the same route, exact workspace and discovered policy evidence before each affected operation and resume. The selected project's complete verification command and restrictions are recorded in the Execution Plan. Develop or Full is required to complete the single local commit; Read and Write remain available to their underlying permitted capabilities without starting an incomplete Fast run. Other explicitly selected repositories may supply read-only context even if their own permission level allows writes. A second writable target requires a separate Full Workflow decision and approvals. See [Fast permission checks](skills/fast-workflow/SKILL.md#selected-target-and-permission-checks). Resume with `$fast-workflow Continue the paused run` and the exact prior plan, workspace and checkpoint.

## Install at USER scope

Use the versioned bootstrap from a reviewed local checkout pinned to one
commit. The bootstrap uses Python's standard library and Git. It previews and
installs a complete set into the explicit Codex USER home; it does not run
project Setup.

```bash
python3 scripts/install_workflow.py --source . --codex-home ~/.codex
```

Review the version, source commit, occupied Skills, conflicts and the returned
`planHash`. After approval, repeat the same operation with the exact displayed
hash.

```bash
python3 scripts/install_workflow.py --source . --codex-home ~/.codex \
  --apply --plan-hash <approved-plan-hash>
python3 scripts/install_workflow.py --codex-home ~/.codex --status
```

For a previous commit-based USER installation without managed metadata,
supply `--legacy-source /path/to/reviewed/previous-checkout` to both preview
and apply. The previous checkout must exactly explain the occupied Workflow
Skill bytes. Unknown conflicting names and edited Workflow Skills require
manual resolution before applying; unrelated Skills are preserved.

See [version installation and activation](skills/ai-workflow/references/version-lifecycle.md)
for package provenance, backups, recovery and retained version resources.
Restart Codex to load a newly activated version. Both controllers require
this managed installation and bind each Run to its exact retained package.
See [Run version binding](skills/ai-workflow/references/version-lifecycle.md#bind-one-complete-version-to-a-run)
for new Runs, updates and Resume.

The following built-in installer procedure describes historical unmanaged
installation and staging. It does not establish a managed version identity.
If these Skills are already installed, use the reviewed pinned source and
the managed bootstrap's `--legacy-source` adoption procedure above before
running either current controller.

The historical installer instruction reviews and installs the complete set from one commit:

```text
$skill-installer Install exactly these Skill paths from
https://github.com/pong1013/ai-workflow into my USER skill scope:

skills/ai-workflow
skills/code-review
skills/domain-modeling
skills/fast-workflow
skills/grill-with-docs
skills/grilling
skills/implement
skills/implement-spec
skills/setup-home-repo-permissions
skills/setup-matt-pocock-skills
skills/tdd
skills/to-spec
skills/to-tickets
skills/update-ai-workflow

Review and pin one source commit for the complete set first.
Review the Matt Pocock provenance and adaptations in UPSTREAM.md.
Do not modify the current repository.
Use one multi-path installer invocation with that pinned ref and a temporary
staging destination. Validate all 14 staged Skills before changing USER scope.
Preflight all 14 final destinations and stop before promotion if any exists.
If a legacy ship-feature Skill exists, move only that directory to a clearly
named recoverable backup outside the live USER skills directory (for example,
$CODEX_HOME/skill-backups/ship-feature-<timestamp>) after staging succeeds and
before promotion; stop if the backup target exists. Promote the complete staged
set. If promotion or final validation fails, remove only the newly promoted
paths from this attempt and restore the legacy directory from that backup.
Verify every installed file matches the reviewed source.
```

Manual installation makes the Skill files discoverable globally but leaves the installation unmanaged. Managed activation is still required for version-bound Runs. Neither installation procedure configures or modifies the repository that happens to be open.

The legacy migration instruction is intentionally explicit: without it, the removed `$ship-feature` controller could remain discoverable beside `$ai-workflow`. The local runner exercises this staged, recoverable migration; installation from a public commit is still a separate release gate.

For historical manual migration of an existing unmanaged USER installation, first review and pin the new complete source set, stage all fourteen Skills in a temporary directory and validate them together. Inventory the existing installed directories and their source provenance. Ask the user to approve the exact set of known Workflow Skill directories to move to a recoverable backup outside the active USER skills directory. Leave unrelated Skills and unknown conflicting directories untouched. With that backup in place, use the clean-install preflight and promote the complete staged set. If promotion or validation fails, restore the prior set and preserve the backup. Keep the old installation until staging succeeds. Before running either current controller, adopt the installed set using the managed bootstrap as described above. Provider-specific live installation/restart evidence remains a separate release check.

## Update an installed Workflow

Invoke [`$update-ai-workflow`](skills/update-ai-workflow/SKILL.md) to check for
stable releases and review a complete package update. It reports the current
and target versions, release notes, repository compatibility and required repairs,
existing Run dependencies, and recovery availability before requesting approval.
After approval it activates the exact reviewed release with a verified backup
and preserves all retained packages. Restart Codex for new Runs to use the
activated version. Existing Runs retain their original package bindings, and
any required Repository Migration needs its own review and approval.

During an explicit update, authorized Run checkpoints with verified activity
older than 30 days appear together for Resume, Keep paused, or Cancel. Resume
follows the existing safety gates. Keep paused suppresses reminders for 30
days after its approved decision. Cancel requires explicit approval of the
exact checkpoint-only action and preserves its version, workspaces, GitHub
artifacts, code and approval history. No choice leaves the Run unchanged.
Routine SessionStart does not report inactive Runs. See the
[inactive Run review](skills/update-ai-workflow/SKILL.md#review-inactive-runs-during-an-update).

Use the [retained version review](skills/update-ai-workflow/SKILL.md#review-retained-versions)
to preview unused historical packages and explicitly approve their exact
removal. The current version, previous verified stable release and every known
dependency remain installed. Incomplete inventory prevents pruning, and only
verified managed package directories are eligible for removal. Completed or
cancelled Runs retain their checkpoints and user work.

To roll back, explicitly invoke `$update-ai-workflow` and request restoration of
the previous stable Workflow release. The [rollback procedure](skills/update-ai-workflow/SKILL.md#roll-back-to-the-previous-stable-release)
verifies official release history and the exact complete release package, previews
compatibility and repair needs, and requires approval of the exact rollback plan
before activation. It preserves existing Run bindings and repository work, including
worktrees and committed changes. Any [reverse Migration](skills/ai-workflow/references/reverse-migration.md) needs its own repository
review and approval. The retained repair helper checks the actual restored package against explicitly authorized repositories and uses completed forward Migration backups for exact, independently approved reversals. Restart Codex after verified activation. If the restored
release predates version-aware tooling, use the original retained paths for bound
Runs and the trusted retained update helper for lifecycle status and recovery. Use the retained cancellation-aware entry helper for Resume checks before loading older controllers.

## Choose your starting point

For standalone work, configure the checkout once and start there. For a Home Repo, configure Home and each target separately. In Home, tell Setup which projects to include:

```text
$setup-matt-pocock-skills
This is my Home Repo. Register api at ../api (example/api) and web at ../web (example/web).
Keep project-specific instructions, verification and trackers in those checkouts.
```

Review the `## Other Repos` pointers in Home's `AGENTS.md` before applying. See the [Setup procedure](skills/setup-matt-pocock-skills/SKILL.md) for the format. Start a session in Home and name the project, for example `$ai-workflow Add a health endpoint to api`. The controller checks the current Home permission before entering the selected checkout, verifies its GitHub identity, and loads relevant instructions. A Root Home can select a nested Service using registered aliases such as `project/api`. Each Project Home independently owns its Service permissions, so the same leaf decision is resolved when starting there directly. Missing decisions default to Deny before target access. Route resolution does not extend the current Session's effective capabilities; a nested target may require a new explicitly approved Session configuration. For a cross-project feature, explicitly name every affected project in one session, for example `$ai-workflow Add OAuth to api and web`. The controller resolves both setup identities, routes each single-repository specification or ticket to its target, and any multi-project scope to the deepest verified common Home, and records fully qualified Issue identities. One controller retains repository-specific workspaces, progress, verification and review. Review an available repository independently while other safe work continues where the harness supports it. See [cross-repository workflow](skills/ai-workflow/references/multi-repository.md). Service conventions override the applicable nearest Project Home and outer Home defaults. Safety restrictions always apply together. Missing or conflicting evidence stops the workflow before writes.

## Configure Home Repository permissions

When you run `$setup-matt-pocock-skills` from a Home repository, it first completes or confirms the compatible core Setup, then delegates to [`$setup-home-repo-permissions`](skills/setup-home-repo-permissions/SKILL.md). Review and approve the permission plan separately. A compatible standalone Setup stops after its normal core validation. You can also invoke the permission Skill directly from a Home repository. Review the registered aliases and approve each needed access decision. The setup previews the tracked `.agents/permissions.toml`, ignored `.codex/config.toml`, and any ignore change before applying. A missing decision defaults to Deny. All non-Deny targets are identity-checked. Denied targets are never inspected during permission setup.

The setup supports five cumulative levels: Deny, Read, Write, Develop and Full. Write permits ordinary file and approved test writes while protecting known Git metadata. Develop permits gated local Git operations, and Full permits separately approved remote delivery. A named permission profile requests exact read, deny and write paths on supported Codex CLI versions. Legacy read-only mode reports its Deny-read and elevated-write limitations. Use the Skill's --check helper for read-only policy decisions; it cannot establish actual runtime access or waive Gates. A new trusted session and runtime verification are required before claiming effective protection. Host policy and applicable workflow gates still govern all operations.

The same permission setup manages common sensitive paths, explicit file exceptions, shared network domains and tool decisions. Network access is disabled with an empty allowlist. A nonempty allowlist generates a supported named-profile network proxy setting and specific domain rules. The policy queries --check-network, --check-tool and --check-sensitive report decisions for a concrete host, tool or repository-relative path. Actual proxy, sandbox and tool enforcement still require runtime verification. An allowed host does not grant a repository remote-delivery capability or replace the Delivery Gate; shell and connector enforcement cannot be inferred from the network allowlist. A matching deny glob may block a narrow approved exception, and older sandbox modes cannot enforce per-path deny or domain filtering.

Permission Setup previews a machine-local, ignored runtime manifest and SessionStart hook. Review and trust that exact hook through Codex's Hooks settings, then start a new Session. The hook reports launch Home settings drift without scanning repositories. Use the selected-route `check_permissions.py <launch-home> --target project/api --action write` helper for read-only operation checks. Known conflicts block only the affected scope. Matched configuration remains unverified runtime enforcement, and all applicable Gates still govern operations. To request a local grant for an already approved nested Service, preview `setup_permissions.py <root-home> --include-route project/api`, then explicitly approve its exact plan and start a new Session. The Project Home owns the Service decision, and shared network/tool permissions are conservatively intersected with the other enrolled Homes.

Full Workflow checks operation-specific permissions for each selected repository and tracker destination before existing Gates and side effects. A Home tracker destination can be used without selecting its product files for writing. Full is required for managed repository push/PR delivery. Permission Setup previews a narrow write rule for the ignored launch Home checkpoint directory `.agents/runs/`; actual checkpoint writes need the existing exact Workspace authority and host capability. See [Full Workflow operation permissions](skills/ai-workflow/references/home-permissions.md).

Run the Home permission acceptance harness with disposable Git repositories and
the installed Codex CLI when checking a release candidate:

```bash
python3 -B evals/home_permissions_e2e.py --output /tmp/home-permissions-evidence.json
```

The harness stages the bundled Skills into an isolated Codex scope, exercises
the original twenty Home permission acceptance IDs, probes real command
sandboxes, and uses a loopback scripted Responses provider to check actual
SessionStart trust and command behavior when supported. It never contacts
GitHub or copies account credentials. The JSON report distinguishes local
guard, sandbox, scripted Session, live conversation and remote evidence.
Use `--require-live` to fail when required live or platform evidence is still
pending or limited. See [the Home permission integration matrix](evals/integration-matrix.md#home-permissions-v030-acceptance).

Machine-local tool runtimes may need exact canonical read paths in addition to
an Allow decision, especially on macOS when a system launcher is unavailable.
Preview those paths with `--tool-runtime-read <tool> <absolute-canonical-path>`
under the existing permission Setup approval. The generated grant stays local,
requests reads only and never certifies actual executable access. For a managed
Develop or Full target that needs its ignored local checkpoint, separately
preview `--allow-target-checkpoint <verified-selector>`. Permission Setup does
not create the target directory or change its ignore policy. See the
[local runtime grant procedure](skills/setup-home-repo-permissions/SKILL.md#machine-local-tool-runtime-reads-and-target-checkpoints).

Re-run Home permission setup when navigation or approved decisions change. The preview identifies only changed repository and shared permission decisions, and a no-op leaves files and receipts untouched. A successful durable apply produces a separate ignored `.agents/setup/home-permissions-receipt.json`; use the shared setup receipt validator with that exact path and approved plan token to check evidence before configuration handoff.

## Upgrade an existing project

After updating Skills, start the workflow normally. Preflight validates the current checkout without writing files. Compatible core settings stay unchanged. When you explicitly rerun Setup from a Home repository, the separate permission stage checks only its relevant delta; a no-op leaves both receipts untouched. A stale checkpoint never restores approval.

If validation reports a missing capability or an obsolete generated GitHub tracker rule, explicitly invoke `$setup-matt-pocock-skills` in that checkout and request migration. Review only the missing or incomplete parts. Keep the existing tracker identity, domain notes and project restrictions. Known legacy serial-dispatch and unqualified-reference instructions are updated only through an approved migration preview; custom restrictions remain intact. A remote conflict requires a decision before migration. See [upgrade checks](skills/setup-matt-pocock-skills/SKILL.md#upgrade-checks).

## Configure each repository once

In each repository, explicitly run:

```text
$setup-matt-pocock-skills
```

Setup discovers project capabilities, workspace safety constraints and the complete verification command. For a new repository, AI prepares a natural-language `AGENTS.md` draft containing the project’s verification commands and specific restrictions. Review the complete draft; `--agents-file <draft-path>` binds it to the approved Setup plan. A new Setup does not create `.agents/project-contract.md`. Historical installs with a compatible Project Contract can continue to use it during migration; the explicit legacy `--contract-file` path retains the Setup Confirmation, bootstrap Workspace and Contract Persistence approvals for legacy Contract writes. Explicitly request [Project Contract retirement](skills/ai-workflow/references/project-migration.md) to migrate an existing repository. The migration previews an AI-reviewed AGENTS.md policy, preserves project-specific instructions and tracker identity, defers affected active or paused Runs, and removes the old Contract only after approval and projected policy validation. From a Root or Project Home, use [Home migration coordination](skills/ai-workflow/references/home-migration.md) to inspect explicit authorized repository selectors together, preview each required migration and apply only the independently approved subset. See the [Setup procedure](skills/setup-matt-pocock-skills/SKILL.md) for exact commands and the Home-only permission handoff. Core Setup approval never authorizes the delegated permission stage.

The setup Skill inspects remotes, repository instructions, domain docs, and ADRs; previews the preserved-content `.gitignore` rule for `.agents/setup/`, `docs/agents/issue-tracker.md`, `docs/agents/domain.md`, and reviewed `AGENTS.md` changes; then waits for confirmation before writing. Existing `CLAUDE.md`, domain documentation, ADRs and custom content are preserved. The preview emits a plan token, and apply refuses any changed file set, content, project-policy evidence, option, or fetch/push remote until the new diff is approved. The AGENTS policy path backs up original files and restores safe state if validation or receipt creation fails. The ignore rule is part of that exact approved file set and is never written silently to `.git/info/exclude`. Setup asks Git in an isolated temporary repository, with relevant nested `.agents` ignore files mirrored, to verify the proposed `.gitignore` effectively ignores the receipt. A later root negation is repaired in the preview; an incompatible lower-level negation stops before any repository write. Apply repeats the check before writing. Setup validates and shows the diff but never commits or pushes.

A successful mutating apply writes an ignored `.agents/setup/receipt.json` for handoff to a later Codex task. Existing effective broader ignore rules such as `.agents/` are preserved; setup validation uses the same isolated Git check as preview and apply rather than requiring a literal `.agents/setup/` rule. The receipt records only the outputs changed by that apply, with `setup/configuration` provenance and path/hunk before-and-after hashes; unchanged managed outputs remain part of the approved plan and are re-rendered during validation. A no-op apply does not create or replace a receipt. Before handoff, validate the live repository and, when retaining the preview token, its exact approved plan:

```bash
python3 skills/setup-matt-pocock-skills/scripts/validate_setup_receipt.py . \
  --plan-token <approved-token>
```

The next `$ai-workflow` task validates the receipt against repository identity, current managed outputs, and the plan binding before importing its mutations into Feature Run reconciliation. A valid receipt is evidence of locally self-consistent setup output, not approval authority: it cannot publish an issue, authorize a ticket or commit, or replace a Gate. Its unkeyed checksum detects accidental corruption and non-self-consistent local edits. It is not a signature and does not authenticate evidence against a local actor who can rewrite both the receipt and checksum; that adversarial model requires an external trust anchor and is outside this release.

This release of `$ai-workflow` requires the resulting tracker configuration to select GitHub. A valid GitLab or Local Markdown setup remains truthful configuration, but `$ai-workflow` stops at the Exception Gate because those execution paths are unsupported. Jira, Linear, and other custom tracker configurations are not accepted by this release's setup contract.

## Run or resume

Start a new full Feature Run:

```text
$ai-workflow Add team invitations with expiring email links.
```

Stop or resume naturally:

```text
$ai-workflow Start this feature and stop after Grill.
$ai-workflow Continue from GitHub spec #123.
$ai-workflow Continue from the existing tickets for #123.
```

New features always pass through Grill, which may finish immediately when no consequential decision remains. Resume from a specification or tickets requires current approval provenance or a fresh Resume Gate. Both workflows retain their retry budgets and failed attempts across sessions. Each full-workflow ticket and final feature review, and the Fast Execution Plan as a whole, have one initial attempt and at most three automatic retries when evidence materially advances. A repeated blocker or exhausted budget enters Exception.

For example, a Grill reply begins with `Stage: grill | Progress: workspace established | Pending: Q1 decision | Next: evaluate the answer`, followed by one decision question. A Gate reply names its Gate and shows the exact action awaiting approval. The question number indicates sequence, not a fixed total.

One Codex task owns one unfinished Feature Run. Run different features in different tasks and isolate their branches or worktrees when edits could overlap.

## Repository integration

The workflow reads:

- `docs/agents/issue-tracker.md` for tracker identity and operations;
- `docs/agents/domain.md` for domain-document layout;
- `AGENTS.md` for project-specific verification commands and restrictions, with `.agents/project-contract.md` supported for historical setups;
- applicable `CLAUDE.md`, `CONTEXT.md`, `CONTEXT-MAP.md`, and ADRs.

If Matt setup or complete project policy is missing, either controller stops before creating a run. Explicitly run `$setup-matt-pocock-skills` to review it. Full Workflow discovers project-specific policy from each verified checkout and checks its commands, restrictions and repository evidence before proceeding. Both workflows validate the same AGENTS.md project policy through `validate_setup.py --require-project-policy`. The historical `--require-contract` flag remains an alias for compatibility. Standalone Contracts remain readable for existing compatible setups and explicit migration or repair. New Setup does not authorize a run or waive any execution gate.

The full workflow uses GitHub for its canonical parent specification and ticket sub-issues. Fast Workflow retains the exact locally approved Execution Plan and uses the same ignored checkpoint location. To resume a paused Fast run, explicitly invoke `$fast-workflow Continue the paused run` in its task/workspace with the recoverable plan and evidence. See the [shared checkpoint procedure](skills/ai-workflow/references/checkpoints.md). Ignored `.agents/runs/<feature-id>.json` files store disposable local controller checkpoints, while ignored `.agents/setup/receipt.json` carries non-authoritative setup provenance across tasks. Losing either local artifact never restores or implies approval; an explicit GitHub parent issue can reconstruct work facts, but old approvals are not silently restored.

## Gates and delivery

Configuration reconciliation validates action-level provenance against the live Git diff before feature review. For clean baselines and live surfaces, exact contiguous commit history can prove commit-relative hunk coordinates across successive integrated tickets. Bind stable hunk repairs by original ordered action sequences and validate their Git parent/commit endpoints without replacing earlier events. Canceled historical actions remain in the ledger and pass only with independently proven base/live restoration; equal endpoint hashes alone are insufficient. Delivery allows a clean index/worktree or exact unchanged baseline unrelated hunks disclosed in the existing Delivery Gate; that single approval also covers their continued presence. Deferred configuration requires an Exception-approved standalone GitHub follow-up, and a later run requires a new Workspace Gate after the originating PR merges. See the [complete configuration reconciliation guide](docs/configuration-reconciliation.md) for receipt and ledger schemas, routing, cancellation limits, trust boundaries, resume, and troubleshooting.

- **Setup Confirmation Gate:** authorizes only the displayed per-repository setup files.
- **Workspace Gate:** authorizes the displayed branch/worktree or ownership change. The workflow preserves a name you supply or follows the repository convention (for example, `bugfix/SEARCH-2005-cloud-disconnect` or `feature/user-login`). It skips the automatic `codex/` prefix and verifies the checked-out name against your approval.
- **Contract Persistence Gate:** applies to explicit legacy Contract writes and authorizes only the displayed Project Contract.
- **Specification Gate:** approves and publishes one exact GitHub parent issue.
- **Ticket Breakdown Gate:** approves and publishes the exact ticket set and blocker graph.
- **Exception Gate:** resolves new consequential decisions, conflicts, missing capability, unsafe state, or a loop with no new evidence.
- **Delivery Gate (Final PR Gate):** after complete verification, review, combined integration checks and independent Implementation and Quality acceptance of every requirement, review one batch of all changed repositories. Choose manual merge, automatic merge or defer. Manual and automatic modes authorize the displayed pushes and ready PRs. Only [automatic merge](skills/ai-workflow/references/delivery.md#automatic-merge-and-ci-repair) permits the controller to merge after live CI and required reviews pass. Respect the project strategy, defaulting to squash. Verified absence of CI permits local double acceptance with the same branch protections. At most three in-scope CI repairs may run per repository, each changed candidate requires repeat verification and a new batch decision. Deferring preserves local work for Resume without any remote action. A fully unchanged feature requires no PR or decision.

All tickets stay local until Delivery. On Resume, any legacy draft requires verified identity and explicit final approval for update and ready. The controller records each remote effect and observes live GitHub state before retrying an uncertain action. See the [delivery procedure](skills/ai-workflow/references/delivery.md#local-ticket-delivery).

Full Workflow invokes `$implement-spec` to plan the approved ticket graph. Its scheduler considers dependency-ready tickets in approved order, reserves both worker roles according to live capacity and permits concurrent tickets when each has an independently established workspace and disjoint write ownership. Waiting tickets are reconsidered when prerequisites or capacity change. Each assigned Implementation Agent uses `$tdd` directly. Fast Workflow uses `$implement` and `$tdd`. Both implementation methods return evidence without committing. Each changed repository has an approved local integration branch. Each ticket gets its own approved branch and linked worktree. The controller synchronizes owned work to the current integration tip, requires focused checks and independent Quality acceptance on the resulting ticket diff, creates one local commit referencing the ticket, and fast-forwards the integration branch. After all tickets integrate and reconciliation passes, the controller applies complete verification once per integrated candidate and invokes `$code-review` across the entire feature. When integration moves, the controller first distinguishes stale compatible work from actual conflicts. A read-only Merger Agent may trace the competing intents; an owned repair with clearly approved behavior can proceed in an explicitly approved replacement worktree with bounded retry, focused checks and independent Quality acceptance. New decisions or unrelated changes enter Exception. Dependent tickets become ready only after the accepted commit is integrated. Workers never mutate branch or worktree metadata. See the [ticket workspace and integration procedure](skills/ai-workflow/references/workspace-and-contract.md#ticket-workspaces-and-integration). Legacy drafts and ticket commits use qualified non-closing issue references. For a default-branch PR, final Delivery adds `Closes` for every fully covered parent or ticket owned by and scoped solely to that repository. Other issues use `Refs`. Verify GitHub’s actual closing associations against the approved issue graph even when a legacy draft already has the final commit. [Merged issue repair](skills/ai-workflow/references/issue-repair.md) audits the live state through GitHub Actions and Resume. The Final PR Gate can explicitly authorize completing missed closures after all required PRs for each issue merge.

The controller keeps an ordered record of every ticket implementation/quality attempt and every feature verification/review attempt. Each round says what changed (or that nothing changed), which exact checks passed, failed, or were not applicable, the independent Quality result for tickets, the separate Standards and Spec outcomes at feature review, and the next action. Failed rounds remain visible after retries. Stopping-point and final reports include the accumulated record, and the Delivery Gate shows the complete record before approval. Local checkpoints cache it but do not establish approval or substitute for current evidence.

## Implementation plan

The [architecture review guide](docs/README.md) records the 26 design decisions for Home Repo, shared harness and both controllers. The earlier [Full Workflow v1 Implementation Plan](docs/plans/full-workflow-v1.md) is historical. See the [integration matrix](evals/integration-matrix.md) for current validation and release blockers.

## Development

```bash
python3 -m pip install --require-hashes --requirement requirements-dev.txt
make verify
```

Both controllers can reuse complete checks within one Run, including after Resume, when the verified scope, command, inputs and environment still match. Changeset notes alone require a release preview. Missing evidence requires fresh checks. A formal Release always runs complete verification again. See [verification evidence](skills/ai-workflow/references/harness.md#verification).

For a focused run, use `make focused FILTER='Plugin manifest'` or `bash tests/run.sh --filter 'Plugin manifest'`. The runner selects every test whose name contains the literal, case-sensitive substring. Empty, whitespace-only and unmatched filters fail.

`make verify` covers deterministic Plugin, Skill, provenance, state/authority, link, and negative-fixture checks. [Behavioral scenarios](evals/scenarios.md) and the [integration matrix](evals/integration-matrix.md) require fresh-task and external evidence; deterministic success alone never means the Plugin is release-ready.

See the [release readiness procedure](docs/release-management.md#before-merging) for mandatory automation, affected live checks and explicit risk review.

`make canonical-validate` is a separate external diagnostic and requires validator scripts outside this repository. Its current target runs the official Skill `quick_validate.py` and expects `plugin-creator/scripts/validate_plugin.py`. The [checked official public `plugin-creator` source](https://github.com/openai/skills/tree/e940b8a86138adf03972802b990a1dfc57fcbf09/skills/.system/plugin-creator/scripts) at commit `e940b8a86138adf03972802b990a1dfc57fcbf09` contains `create_basic_plugin.py`, but does not supply that Plugin validator. Installing that source therefore does not make the target runnable; current official Plugin validation remains unverified. The repository's own `scripts/validate_plugin.py`, included in `make verify`, checks a maintained subset of Plugin requirements and does not establish official validation. These packaging checks are separate from dependency integrity and security vulnerability scanning.

## License and provenance

MIT licensed. See [UPSTREAM.md](UPSTREAM.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for the pinned Matt Pocock sources, adaptations, and license notice.

Full Workflow defers new Grill knowledge proposals into their approved ticket. When validated Setup or earlier Grill edits are already pending, the controller retains that checkout and uses [an approved scoped handoff](skills/ai-workflow/references/workspace-and-contract.md#pre-ticket-handoff) into a clean isolated ticket worktree. The original receipt and source stay available for reconciliation.

### Release AI Workflow from the Final PR Gate

For AI Workflow itself the same gate can authorize the displayed next stable version, changelog and generated Release PR. After the feature merges, the controller follows the [product release procedure](skills/ai-workflow/references/product-release.md) through fresh formal verification and stable read-back. With local activation approved in that Gate, the same conversation verifies the published tag and installs the complete release into the specified Codex USER home. No separate update request is needed. Existing Runs stay pinned to their original packages. Other services never inherit release permission. Review [release evidence requirements](docs/release-management.md) before approval.

After verified same-session activation, [recursive Home inventory](skills/ai-workflow/references/home-migration.md#recursive-release-inventory) compares the release with the launch Home itself (selector `.`), registered Project Homes and Services. It groups required changes, permissions and unresolved routes without writing to downstream repositories. Compatible repositories need no PR. Review the [single downstream batch preview](skills/ai-workflow/references/home-migration.md#release-batch-preview) for the remaining eligible repositories. One approval covers the displayed changes, verification and delivery operations. The [downstream delivery loop](skills/ai-workflow/references/home-migration.md#approved-batch-delivery) verifies each resulting merge and resumes from live evidence after interruption.

[Local recovery](skills/ai-workflow/references/home-migration.md#local-recovery) limits repairs to three retries per affected repository. Independent services continue while dependents wait. Restored repositories keep their verified compatible package for new Full and Fast Runs. A merged change requires a separately approved revert PR.
