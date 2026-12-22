# Composed local Workflow lifecycle verification

The single disposable integration scenario passed all 16 checks against candidate commit `181164048bdf8e5dccd3286e2d3a4324429e3e68`. It exercised product CLIs and actual local Git repositories, package files, migration backups and checkpoints. GitHub release metadata, approval references and one terminal Run transition were synthetic. Named permission profile generation used a simulated Codex version probe. The scenario used no real GitHub remote, user installation, personal project or live Codex worker.

Run from a checkout containing the harness and the historical Contract-based validator commit. Use a complete Git history or provide the legacy reference.

```sh
python3 -B evals/workflow_lifecycle_e2e.py --candidate-ref 181164048bdf8e5dccd3286e2d3a4324429e3e68
```

The command retains a unique temporary fixture with `summary.json`, `commands.log`, local release evidence and migration backups. The disposable source packages are committed and tagged from the exact candidate archive with synthetic version metadata. The predecessor additionally uses the genuine Contract-required Setup validator from Spec 1 commit `d5f867a21eeca33cb5500166295abf328e6d9b34`.

| Sequence | Observation |
| --- | --- |
| Installation and update | Initial managed installation, controlled stable-release discovery, exact approval preview, stale-plan rejection, activation, prior package resolution and new Run binding passed. An injected promotion failure restored the exact prior active package. |
| Compatible native project | AGENTS-only Setup, actual project verification, Full and Fast read-only resolver and compatibility preflight passed. Both controller preflights blocked the selected legacy project. |
| Legacy project and dependencies | Existing active Runs deferred migration. Retention kept both Runs' shared historical package. Keep paused suppressed the old reminder. Exact cancellation preserved the checkpoint and cancelled Resume was refused. After terminal completion, retention removed only the historical package. |
| Nested Home coordination | Root to Project Home to two Full Services, Read-compatible Service, denied target and an unselected target exercised actual generated local permission configuration and the coordinator. A stale token failed independently while an approved Service succeeded. Fresh subset approval repaired the other. Repeated preview was compatible and made no changes. |
| Migration and rollback | Forward migration removed the legacy Contract, retained a recovery backup and verified the project. Exact previous-version rollback preserved both repositories and Run checkpoints. Reverse migration restored the original legacy policy and preserved unrelated staged work, independent native repository and unrelated installed Skill. Repeated reverse preview found the repaired project compatible. |

## Evidence boundaries

- E2E-03/04 has local Setup, real verification command and both shared policy resolver/preflight observations. Live controller Gates and execution remain unverified.
- E2E-23/24/25 has local inactivity inventory, reminder suppression, independent cancellation and version-bound Resume refusal observations. Live approval, actual Resume execution and complete temporal boundary coverage remain unverified by this composed fixture.
- E2E-28 formal publication, real GitHub release history and remote writes, live Codex hooks/restart, and effective multi-level Home permissions in a live Codex command sandbox remain unverified by this fixture.
