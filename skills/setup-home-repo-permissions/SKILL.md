---
name: setup-home-repo-permissions
description: Preview and apply repository-specific access decisions for a registered Home Repo after explicit approval. Use only when invoked or delegated by Home setup.
---

# Set up Home Repository permissions

Use the Home's `AGENTS.md` navigation as the inventory. Each Home owns decisions for its own registered direct repositories. Keep a nested Service's decision in its managing Project Home instead of duplicating it in an outer Home's policy. Explicit slash-separated navigation can resolve the same inner decision from either entry point; the actual Session may still need independently approved configuration to access that Service. This Skill is invoked directly or as the separately approved Home permission handoff from the core `$setup-matt-pocock-skills` workflow. Check its Git identity using the configured GitHub tracker remote when present (origin for a Home that has no tracker yet), and existing `.agents/permissions.toml`. Never explore a denied or undecided target, including its instructions, path resolution and Git remote. The upper Home's registered alias, path and clone identity are sufficient for the inventory.

1. Read the Home instructions and existing decisions, and verify which Home the user intends to configure.
2. Ask the user individually for any required permission decision. Choose one of the five levels in the table below. Missing decisions default to Deny. Confirm permission to inspect the identity of any newly selected non-Deny target before invoking the preview. Never use a decision for a different repository or silently grant more access.
3. Use the bundled helper to preview the exact plan from the Home root:

   ```bash
   python3 -B <skill-root>/scripts/setup_permissions.py <home-root> \
     --permission api Read --permission example Deny
   ```

   Omit permission switches for existing unchanged decisions. Use repositoryChanges and sharedChanges to discuss only added, removed, identity-changed or explicitly altered decisions. A changed registered identity defaults to Deny until explicitly confirmed. If a previously approved checkout no longer matches its registered Git identity or metadata, resolve the specific alias before applying a new permission decision. Do not silently reuse the previous level. The helper checks non-Deny checkout identity, configured GitHub tracker identity when present, and Git metadata without reading unrelated project documents. Denied entries remain uninspected. Show the previous and proposed levels and exact added/removed policy capabilities. Reapproval is required for a higher level and any other changed plan. Confirm any shared network allowlist, individual tool decisions and exact sensitive exceptions. Show previous and proposed decisions, file paths, planned changes, generated profile type and every limitation. The tracked TOML contains only navigation identity, a path fingerprint and the approved level. The generated machine-local configuration remains ignored and its original contents are never printed.

4. Obtain explicit approval of the complete displayed plan before using the same command and permission switches with `--apply --plan-token <preview.planToken>`. A plan token checks that the plan did not change; it is not user approval. If the user declines, stop without applying.
5. Read back the status and report whether the generated configuration passed validation. If requiresConfirmation is false, the configuration is already current. Stop without applying, asking for another approval, or refreshing evidence. A local-config-only repair has a separate preview and still needs approval. A successful apply only confirms the configuration files and local Git ignore result. A new trusted Codex session is required to check effective permissions.

## Incremental setup and provenance

The plan token binds the displayed preview, current inputs including nested Git ignore rules, and generated outputs. Review the precise capability and shared permission deltas. The helper keeps existing effective ignore rules and refuses conflicting nested rules before applying. A changed unrelated file invalidates the approved plan; obtain a fresh preview. Apply checks the resulting files, rolls back its own writes on failure, and preserves a file if an unexpected concurrent modification makes rollback unsafe.

A successful apply with durable changes produces the ignored `.agents/setup/home-permissions-receipt.json`. Validate it independently using the shared setup validator:

```bash
python3 -B <skills-root>/setup-matt-pocock-skills/scripts/validate_setup_receipt.py <home-root> \
  --receipt .agents/setup/home-permissions-receipt.json --plan-token <preview.planToken>
```

The receipt binds the exact output and previous-file hashes, managed output render-equivalence, identity, changed durable paths and hunks. It records hashes only for the ignored local Codex configuration and contains no configuration secret bytes. It never conveys approval. Existing Repository Setup receipt bytes remain untouched. The preview and applied result report that receipt's validation status separately; a new root ignore rule may invalidate its old plan binding. Each Home permission receipt describes the latest durable permission apply, and earlier imported evidence must remain in its approved retained source. A no-op or local-config-only repair does not replace an existing durable receipt. A stale receipt is unverified; it does not justify reconstructing historical approvals or an unexplained dirty diff.

## Permission levels

| Level | Policy capabilities |
| --- | --- |
| Deny | No access |
| Read | Read repository content |
| Write | Read, modify ordinary files and run approved tests |
| Develop | Write plus approved local Git branch, worktree and commit operations |
| Full | Develop plus gated remote delivery, including push and pull request |

These levels are cumulative capability decisions. Read-only policy forbids file mutation. Write requests write access to the registered repository, but protects its .git marker, actual Git directory and common Git directory from mutation. This includes known linked worktree metadata. Develop and Full request Git metadata writes for the verified checkout. A worktree destination or test that needs access outside authorized filesystem paths requires separate authority. An explicitly approved shared network allowlist is separate from each repository's level. Full cannot by itself bypass a Delivery Gate or any other restriction.

For a read-only policy query, run:

```bash
python3 -B <skill-root>/scripts/setup_permissions.py <home-root> --check api commit
```

Supported actions are read, write, test, branch, worktree, commit, push and pr. The helper uses only decisions tied to the current registered repository and path, and defaults a missing or stale decision to Deny. It reports whether the decision permits the action, any required Gate, and an effective status of unverified or denied-by-decision. An unverified result never establishes effective host access or an approved operation.

## Common sensitive paths, network and tool controls

All permission levels keep common sensitive paths protected. The preview shows the default protected patterns, including environment files, Secrets, private keys and credential files, cloud credentials, and local Codex auth files. It also shows global credential paths that the generated profile denies. The helper never reads those files to construct an exception.

To change the shared decisions, use the existing preview/apply procedure with switches such as:

```bash
python3 -B <skill-root>/scripts/setup_permissions.py <home-root> \
  --network-domain api.github.com --network-domain github.com \
  --tool git Allow --tool docker Deny \
  --sensitive-exception api .env
```

Provide the complete desired network hostname allowlist using repeated --network-domain switches, or --clear-network to remove it. No switch preserves the existing decision. Wildcards must be scoped to an explicit domain suffix, such as *.example.org or **.example.org. A bare wildcard is forbidden. An empty allowlist generates a disabled command network in the named permission profile. A nonempty allowlist requires a configured network proxy and generates only explicit domain rules. If an existing disabled proxy setting conflicts with the requested allowlist, resolve it with the user before writing. If the host disables the proxy, an enabled network can permit direct egress. Verify actual proxy activation before network operations. Domain rules do not apply to separate browser, connector or MCP surfaces. The shared allowlist does not enforce per-repository Git push or PR restrictions: a raw shell or connector may reach an allowed host under Develop. The repository's remote-delivery capability and Delivery Gate remain mandatory; their enforcement cannot be inferred from network configuration. An active network proxy may still reject local and private destinations.

Tool decisions are explicit Allow or Deny entries, with unknown tools denied by policy. They do not enable or configure host tools. Require independent host authorization and enforcement when available.

A sensitive exception must target one exact repository-relative regular file under a non-Deny verified checkout, or an exact file yet to be created. Directory-wide exceptions, wildcards, traversals, symlinks, overlapping Git metadata and crossing into another registered repository are rejected. Use --remove-sensitive-exception with the same alias and relative path to revoke it. The exception inherits the repository's level and is bound to its identity and pointer. It cannot grant higher access than the underlying decision.

For read-only checks, use --check-network with a concrete hostname, --check-tool with the tool's exact name, or --check-sensitive with an alias and relative path. These checks inspect the persisted policy only. An allowed decision requires actual runtime verification and any applicable Gate.

Supported Codex profiles use scoped deny globs with a bounded glob scan depth. Linux, WSL and native Windows may snapshot matches at command startup. Files created after startup or beyond the bounded depth can escape a glob snapshot. Narrow explicit exception entries may still be blocked by a matching deny or stricter host restrictions. Do not disable shared protections to make an exception work. Report the observed runtime limitation and obtain separate approval for any alternate operation. Legacy read-only mode cannot enforce the sensitive-path and network-domain rules. The shared decision remains available as policy evidence. Never claim host tool access is sandbox-enforced from a tool decision alone.

The new shared decisions migrate the existing generated version-1 permission file to version 2 through the same preview and approval. Existing registered levels and unchanged identity bindings are preserved.

The helper validates TOML with Python 3.11+ or tomli (on older Python, a compatible installed pip-vendored tomli also works). If no TOML parser is available, install tomli or use a newer Python before setup.

The helper uses a Codex named permission profile when the installed CLI supports it. It requests exact local filesystem read, deny and write paths, keeping known Git metadata read-only for Write. Develop and Full request local Git metadata writes. Conflicting metadata permissions stop setup. Older or unavailable CLI versions fall back to the read-only sandbox and report that legacy mode cannot enforce per-repository deny-read or provide write/Git capabilities. Config precedence, trust, host requirements and approved escalations may affect session permissions. Lexically recorded Deny paths are never inspected, so path aliases and symlink targets remain unverified. Do not claim sandbox isolation until runtime evidence establishes it. Separate tool and connector permissions are outside the command sandbox. See the [official permission documentation](https://developers.openai.com/codex/permissions).

Preserve unrelated user settings. Conflicting local permissions settings or tracked local configuration require explicit resolution before setup. Never alter global configuration, trust a project, request elevated repository access, or waive Workflow approval requirements.

## Local Session configuration and drift

Permission Setup also previews a machine-local route manifest at
`.agents/setup/home-permissions-runtime.json` and a SessionStart registration in
`.codex/hooks.json`. Both are ignored. The manifest records approved route
evidence and generated rule expectations, and contains no credentials or
approval authority. The hook checks only launch Home's local settings and reports
diagnostics. It does not traverse registered checkouts or stop unrelated work.
The launch Home SessionStart hook also checks the shared [stable release cache](../ai-workflow/references/release-discovery.md) for a version-managed installation. It only attempts a network check when the live Home policy, generated profile and applicable host access permit the GitHub API. Offline checks or unavailable version state do not suppress permission diagnostics or install updates.

Review and trust the project and the exact generated hook in Codex's Hooks
settings (or the CLI `/hooks` command). Setup cannot grant this trust. Existing
inline hook definitions require explicit reconciliation. Start a new Session
after applying. The current Session does not acquire any grants by changing
directory.

From Root Home, include an explicitly selected Service route when a new Session
needs an independent local grant:

```bash
python3 -B <skill-root>/scripts/setup_permissions.py <root-home> --include-route project/api
```

Use the same preview and approved plan token procedure. The Project Home must
already have approved the Service decision, and the Root Home must already
authorize entering the Project Home. Root decisions remain unchanged. Repeat
`--include-route` or `--remove-route` to add or remove particular derived grants.
The profile protects unselected registered siblings encountered along selected
routes without reading their contents or following denied paths. The selected
route's ancestry, identity, Git metadata and policy are recorded locally. Shared
network domain and tool grants use the conservative intersection of the selected
Home policies. Exact sensitive exceptions are kept out of derived profiles; the
protected globs remain active. The preview reports this limitation and retains
the underlying tracked exceptions. If the current sandbox cannot read the
approved path's verification evidence, stop and obtain access through the
existing explicit authority before preparing the new configuration. No child
Home configuration is changed.

For a selected route and specific action, use the read-only runtime check:

```bash
python3 -B <skill-root>/scripts/check_permissions.py <launch-home> \
  --target project/api --action write
```

Add `--network-domain <hostname>` or `--tool <name>` to check relevant shared
boundaries. A denied decision or known route/configuration conflict blocks the
affected operation. Investigate and preview a repair for that scope. A matched
configuration with `effectiveStatus: unverified` means the recorded policy and
configuration agree. Process environment markers and the hook payload provide
only informational diagnostics. Verify any required current-session capability
with available non-destructive current evidence under the applicable existing
Gates; the actual host enforces its effective restrictions. Never create test
files in Read or Deny repositories or assume hooks, tools or connector access
are sandbox-enforced. Known drift in one unrelated target does not prevent
working with an independent, verified target.

Full Workflow may retain its cross-repository run checkpoint within the launch
Home. Permission Setup previews the exact ignored `.agents/runs/` directory and
its narrow write rule under a supported named profile. It adds the specific
ignore rule and creates the directory only through the exact approved apply
when needed. It refuses a symlink or tracked file in that directory and rejects
overlap with registered repositories or protected metadata. No Home product
file or Git write is granted by the checkpoint rule. Legacy read-only mode
reports the checkpoint grant as unsupported. The controller still requires the
exact checkpoint Workspace authority and actual host capability before writing.

## Machine-local tool runtime reads and target checkpoints

A tool's Allow decision is logical policy. If an authorized local tool cannot
run because the current sandbox lacks read access to its executable or runtime,
preview the necessary **exact canonical local paths** separately:

```bash
python3 -B <skill-root>/scripts/setup_permissions.py <home-root> \
  --tool python Allow --tool-runtime-read python <absolute-canonical-runtime-path>
```

Repeat `--tool-runtime-read <tool> <absolute-path>` for the required executable
or runtime directories. A tool must remain allowed across the currently
enrolled Home policies. The preview displays its machine-local read grants and
exact added/removed entries, with no absolute runtime paths in tracked policy.
Use the existing exact preview/token approval procedure. The ignored runtime
manifest records the tool, canonical path and file or directory kind. Revoke a
specific entry with `--remove-tool-runtime-read <tool> <absolute-path>`; changing
a shared tool decision to Deny also removes its affected runtime grants in the
approved preview.

These are physical read rules visible to sandboxed commands in the new
Session. They do not restrict the grant to only the named program, permit
writes, enable execution or certify actual host support. Another overlapping
approved read rule may keep a revoked path readable. Directory grants receive
the shared sensitive deny patterns, subject to the runtime's documented glob
limits. The helper refuses symlink components, noncanonical or nonexistent
paths, and overlap with known Home, registered repository, Git metadata or
protected credential paths before granting access. Never add a broad tool or
user home directory merely to make a wrapper succeed. On macOS a system
launcher or symlink can still be unavailable even when its target has an
approved read grant. Use the actual verified canonical executable and needed
runtime paths (for example the installed Python framework interpreter and
developer Git), and report unavailable commands. Current host restrictions,
not the configuration alone, determine whether they execute. Restart the
trusted Session after the explicit apply.

For a managed Develop or Full target whose local workflow needs an ignored
checkpoint, preview an exact optional grant:

```bash
python3 -B <skill-root>/scripts/setup_permissions.py <home-root> \
  --allow-target-checkpoint project/api
```

The selector must already be a verified direct or enrolled nested route.
The helper verifies that the target's `.agents/runs/` directory is already
Git-ignored, untracked and safe from symlinks or other repository/metadata
overlap. This preview requests only that registered checkout's runtime
directory write rule. Applying never writes to the child, creates the
directory, or changes its ignore files. If the directory is absent and the
host cannot create it, separately approve its exact creation through the
existing Workspace or Fast Execution Plan authority. An independently
authorized linked worktree needs its own actual checkpoint location authority;
the registered checkout grant does not cover it. Use
`--remove-target-checkpoint <selector>` to revoke the route grant. A downgrade
below Develop or a changed route identity does not retain its former grant.

For an authorized registered alias that resolves through a checkout symlink,
the generated named profile uses the verified canonical checkout and Git
metadata paths. The lexical pointer remains navigation and path-safety
evidence. Duplicate positive lexical symlink roots are omitted because Codex
can reject them at sandbox startup. Declared Deny paths remain lexical and
are never resolved to inspect denied content. Verify the actual canonical
checkout, runtime and applicable restrictions when starting the new Session.
If an older generated configuration retains a positive lexical alias, preview
its canonical repair and obtain the existing exact setup approval before
starting a new Session.
