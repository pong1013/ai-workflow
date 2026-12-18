# Workflow suite local candidate evidence

Base of final documentation and release verification work: `31abc32ccb5ba68180fe3ef7e9b141e4425dbac7` (the accepted #34 ticket commit). The #35 candidate adds the 26-decision knowledge guide, composed test fixture, and exact commit-relative reconciliation evidence. This record describes the actual local candidate, before final release commit. It does not record external GitHub delivery or fresh-session behavior.

| Command | Observed outcome |
|---|---|
| `make verify` on #34 accepted implementation | 145 checks, zero failures |
| `make verify` on #35 candidate | 147 checks, zero failures |
| `bash evals/run-local.sh` on #35 candidate | Five passes: clean temporary 12-Skill copy, repeat-install refusal, conflict prevention, staged legacy migration, unchanged source repository |
| `python3 tests/staged_workflow_fixture.py` | 2/2, composed installed-byte local fixture; disposable Git repositories only |
| `python3 tests/commit_history_acceptance.py` | 7/7 after adding a failing fixture for an intervening create/delete of a pending Grill path, then correcting the guard; includes forged evidence, hidden index flags, binary/mode and knowledge snapshots |
| `python3 scripts/validate_state_machine.py skills/ai-workflow/references/state-machine.json` | Workflow state model validation passed |
| `make canonical-validate` | Twelve official Skill validations reported `Skill is valid!`; Plugin stage failed with exit 2 because `~/.codex/skills/.system/plugin-creator/scripts/validate_plugin.py` does not exist |

The canonical Skill validator is the installed `~/.codex/skills/.system/skill-creator/scripts/quick_validate.py`. Local staging copies the candidate files into temporary directories and compares source repository status. It does not modify the live USER installation. Composed fixtures exercise the bundled setup/resolution and local Git planning commands rather than an actual end-to-end Codex session. GitHub releases, remote issue/PR writes, public commit installation, resumed fresh tasks, and concurrency behavior across real Gates remain unverified. The canonical Plugin-validator blocker is independent of the Plugin subset validator in this repository and requires the missing official tool or a documented supported validation path.

See [the release matrix](../integration-matrix.md).

Controller history was independently inspected before the final ticket commit: all 13 existing accepted commit groups (413 commit-relative event hashes) matched live Git parent-to-commit evidence. The final commit and approval-bound knowledge snapshot still require the controller’s post-commit reconciliation.

## Feature review correction history

At feature correction base `e0c4797`, after the legacy tracker migration, retained-source handoff and shared-issue reference corrections, `make verify` passed 148/148 and `bash evals/run-local.sh` passed. The controller reran reconciliation against 17 accepted commits and 544 mutation events. Official canonical validation again passed twelve Skills and was blocked at the missing external Plugin validator. Real fresh-session and hosted GitHub integration remain separate external evidence gates.
