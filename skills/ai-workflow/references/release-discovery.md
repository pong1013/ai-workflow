# Stable release discovery

Version-managed Workflow installations can check the latest stable GitHub
Release for `pong1013/ai-workflow`. The checker identifies the active installed
package by verifying its recorded complete installation. An unmanaged,
drifted, or interrupted installation does not produce a version notice.

Use [release_discovery.py](../scripts/release_discovery.py) for a manual check:

```bash
python3 -B ~/.codex/skills/ai-workflow/scripts/release_discovery.py --codex-home ~/.codex --manual --allow-network
```

Use `--allow-network` only when access to api.github.com has been approved and
the host permits it. Home contexts additionally check their explicit shared
network domain policy and generated profile. Without network permission,
the checker can use locally cached information. A disabled network marker
always prevents a fetch. The checker does not alter network permissions,
trust decisions, Skills, repositories or credentials.

The GitHub latest-release endpoint and the returned stable semantic version
identify the candidate. Drafts, pre-releases and non-version development
references are ignored. Release notices are advisory and do not install or
authorize updates.

## SessionStart

After installing the version-managed package, optionally register the
user-level checker using `scripts/setup_workflow_update_check.py` from the
reviewed product checkout. Preview first, then apply the exact approved plan:

```bash
python3 -B scripts/setup_workflow_update_check.py --codex-home ~/.codex --allow-network
python3 -B scripts/setup_workflow_update_check.py --codex-home ~/.codex --allow-network --apply --plan-hash APPROVED_HASH
```

Omit `--allow-network` for a cache-only hook. Preview validates the managed
installation, retains unrelated hooks, and binds the proposed hook, prior
hook bytes and existing global config hash to the plan. Apply rejects drift
and does not change inline hooks or grant hook trust. Review and trust the
generated hook in Codex before using it in a new Session.

Home's existing SessionStart permission check also invokes the checker,
using the same cache and current Home network boundary. It never relies
on the hook payload to select a repository. The user-level hook recognizes
an applicable local Home policy and does not fetch if its approved
boundary cannot be verified. The host remains responsible for actual
network access; moving into another checkout never grants it. Failure to
check does not suppress Home permission diagnostics.

Automatic checks share `workflow-versions/release-cache.json` under the
selected Codex user home. A single process lock serializes updates across
Sessions and Home Repos. An attempt is recorded before the network request,
so a network failure still respects the rolling 24-hour automatic-check
interval. Manual checks bypass the interval, but all checks share a
one-notice-per-stable-version UTC-day record. No update is silent. A failed
request continues with the installed version and previously recorded
stable release, if present. Invalid or unavailable local cache evidence
does not block workflow operations.

No installer or update operation is initiated by this checker.
