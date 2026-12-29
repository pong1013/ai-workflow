# AI Workflow

Take a change from idea to reviewed code in Codex. Both workflows clarify requirements,
run implementation and QA in parallel, and verify the result against your project's rules.

## Installation

You'll need Codex, Git, and Python 3. Clone the repository and preview the installation.

```bash
git clone https://github.com/pong1013/ai-workflow.git
cd ai-workflow
python3 scripts/install_workflow.py --source . --codex-home ~/.codex
```

Review the source commit, version, and proposed changes. If you approve, paste the
preview's `planHash` when prompted.

```bash
printf 'Approved planHash: ' && read -r PLAN_HASH &&
python3 scripts/install_workflow.py --source . --codex-home ~/.codex \
  --apply --plan-hash "$PLAN_HASH" &&
python3 scripts/install_workflow.py --codex-home ~/.codex --status
```

Restart Codex. Open the GitHub repository you want to work on and run this once per project.

```text
$setup-matt-pocock-skills
```

## Usage

| Workflow | Best for | Delivery |
| --- | --- | --- |
| ⚡ `$fast-workflow` | Fixes and small changes in one repository | One reviewed local commit |
| 🚀 `$ai-workflow` | Features spanning one or more repositories | GitHub issues and pull requests with your approval |

**Fast** — Approve a single plan and keep the work local.

```text
$fast-workflow Add dark mode to the settings page.
```

**Full** — Plan the feature, split it into tickets, and review the changes before delivery.

```text
$ai-workflow Add team invitations with expiring email links.
```

Both workflows use test-driven development and independent code review.
To resume, use the same workflow in the original workspace, e.g. `$fast-workflow Continue the paused run`.

## Documentation

[Setup](skills/setup-matt-pocock-skills/SKILL.md) · [Fast](skills/fast-workflow/SKILL.md) · [Full](skills/ai-workflow/SKILL.md) · [Updates](skills/update-ai-workflow/SKILL.md) · [Architecture](docs/README.md)

Adapted from [Matt Pocock's skills](UPSTREAM.md). [MIT License](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)

<details>
<summary>Legacy installations and migration</summary>

If you installed skills manually, follow the [migration instructions](skills/ai-workflow/references/version-lifecycle.md)
to supply `--legacy-source` for both preview and installation. The historical procedure below
is for reference only. It cannot activate a managed version.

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

</details>
