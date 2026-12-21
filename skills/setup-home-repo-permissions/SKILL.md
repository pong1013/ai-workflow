---
name: setup-home-repo-permissions
description: Preview and apply repository-specific access decisions for a registered Home Repo after explicit approval. Use only when invoked or delegated by Home setup.
---

# Set up Home Repository permissions

Use the Home's `AGENTS.md` navigation as the inventory. Check its Git identity and existing `.agents/permissions.toml`. Never explore a denied or undecided target, including its instructions, path resolution and Git remote. The upper Home's registered alias, path and clone identity are sufficient for the inventory.

1. Read the Home instructions and existing decisions, and verify which Home the user intends to configure.
2. Ask the user individually for any required permission decision. Choose one of the five levels in the table below. Missing decisions default to Deny. Confirm permission to inspect the identity of any newly selected non-Deny target before invoking the preview. Never use a decision for a different repository or silently grant more access.
3. Use the bundled helper to preview the exact plan from the Home root:

   ```bash
   python3 -B <skill-root>/scripts/setup_permissions.py <home-root> \
     --permission api Read --permission example Deny
   ```

   Omit permission switches for existing unchanged decisions. The helper checks non-Deny checkout identity and Git metadata without reading project documents, and reports denied entries as uninspected. Show the previous and proposed levels and exact added/removed policy capabilities. Reapproval is required for a higher level and any other changed plan. Show the user the decisions, file paths, planned changes, generated profile type and every limitation. The tracked TOML contains only navigation identity, a path fingerprint and the approved level. The generated machine-local configuration remains ignored and its original contents are never printed.

4. Obtain explicit approval of the complete displayed plan before using the same command and permission switches with `--apply --plan-token <preview.planToken>`. A plan token checks that the plan did not change; it is not user approval. If the user declines, stop without applying.
5. Read back the status and report whether the generated configuration passed validation. A successful apply only confirms the configuration files and local Git ignore result. A new trusted Codex session is required to check effective permissions.

## Permission levels

| Level | Policy capabilities |
| --- | --- |
| Deny | No access |
| Read | Read repository content |
| Write | Read, modify ordinary files and run approved tests |
| Develop | Write plus approved local Git branch, worktree and commit operations |
| Full | Develop plus gated remote delivery, including push and pull request |

These levels are cumulative capability decisions. Read-only policy forbids file mutation. Write requests write access to the registered repository, but protects its .git marker, actual Git directory and common Git directory from mutation. This includes known linked worktree metadata. Develop and Full request Git metadata writes for the verified checkout. A worktree destination or test that needs access outside authorized filesystem paths requires separate authority. The helper does not grant network access; Full cannot by itself bypass a Delivery Gate or any other restriction.

For a read-only policy query, run:

```bash
python3 -B <skill-root>/scripts/setup_permissions.py <home-root> --check api commit
```

Supported actions are read, write, test, branch, worktree, commit, push and pr. The helper uses only decisions tied to the current registered repository and path, and defaults a missing or stale decision to Deny. It reports whether the decision permits the action, any required Gate, and an effective status of unverified or denied-by-decision. An unverified result never establishes effective host access or an approved operation.

The helper validates TOML with Python 3.11+ or tomli (on older Python, a compatible installed pip-vendored tomli also works). If no TOML parser is available, install tomli or use a newer Python before setup.

The helper uses a Codex named permission profile when the installed CLI supports it. It requests exact local filesystem read, deny and write paths, keeping known Git metadata read-only for Write. Develop and Full request local Git metadata writes. Conflicting metadata permissions stop setup. Older or unavailable CLI versions fall back to the read-only sandbox and report that legacy mode cannot enforce per-repository deny-read or provide write/Git capabilities. Config precedence, trust, host requirements and approved escalations may affect session permissions. Lexically recorded Deny paths are never inspected, so path aliases and symlink targets remain unverified. Do not claim sandbox isolation until runtime evidence establishes it. Separate tool and connector permissions are outside the command sandbox. See the [official permission documentation](https://developers.openai.com/codex/permissions).

Preserve unrelated user settings. Conflicting local permissions settings or tracked local configuration require explicit resolution before setup. Never alter global configuration, trust a project, request elevated repository access, or waive Workflow approval requirements.
