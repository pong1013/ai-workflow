# Local Home permission E2E evidence

Observed on 2026-12-21 and 2026-12-22 with Codex CLI 0.179.0-alpha.5.1 on macOS. The isolated
T10 candidate is based on product commit
`387efa4fda7a66db2b67d9206ccde2369d6400de`. Run from that candidate with the
E2E harness, runtime/checkpoint repair, and canonical symlink correction:

```bash
python3 -B evals/home_permissions_e2e.py --output /tmp/home-permissions-evidence.json
```

Exit status 0. All twenty IDs had their required evidence layers accounted
for; 11 passed, 7 were partial, 2 limited and 0 failed or blocked. Source files,
index and revision fingerprint matched before and after. The result is a local
evaluation and does not satisfy the remaining live or remote release gates.

- Harness SHA-256: `a1a8403900606ae3216da3f5f4f463c575a2bfb44f5a553933a1d71cc0d0bf48`
- Offline Session probe SHA-256: `1b1b4ae944c8d477270e3b08840f1e569aedbad5f3966903cb3e01c61849f6df`
- [Exact JSON report](home-permissions-local.json) SHA-256:
  `53597685b9f8b986db52553c32e182258fc2c35e26029c23203609a08b1c7954`

Actual command probes used a disposable Codex home and generated named
permission profile; Git and HTTP operations used synthetic fixtures and
loopback traffic only. The genuine CLI Session probe observed a fresh
untrusted hook skipped, then reviewed the exact fixture hook hash through
Codex's configuration RPC and observed the generated SessionStart diagnostic
in a new CLI Session's local scripted Responses request. The same actual
CLI session machinery executed an approved Read command and rejected a
scripted command that attempted to change directory into a denied checkout.
The model endpoint was scripted; it did not use user authentication or a
live reasoning model. Trust was confined to the fixture, using the same
`hooks.state` hash-review RPC as the [Codex TUI implementation](https://github.com/openai/codex/blob/main/codex-rs/tui/src/hooks_rpc.rs).

The Develop fixture tested one real local Git commit with an explicit synthetic
approval binding the path, expected content hash and parent, a complete
fixture check and independent deterministic diff review. A preliminary run's
Python executable returned 126 under the named profile. The declared fixture
Contract was revised to use a supported shell verification command, which
passed in the final run. This does not establish runtime capability for every
project-specific interpreter or out-of-scope worktree path.

The runtime still denied an approved exact sensitive-file exception under the
shared protective glob. The fixture recorded this as limited and did not
disable the protective rule. Loopback allowlisting, denial and proxy-bypass
probes passed; tool and connector enforcement remains policy-only and
unverified. No remote Git or GitHub operation was attempted.

See the [per-ID integration matrix](../integration-matrix.md#home-permissions-v030-acceptance) for remaining live and remote evidence.

The repaired report adds actual canonical Python/Git execution, explicit
machine-local tool runtime read preview, disposable runtime read/no-write and
revocation checks, and an exact ignored target checkpoint grant. The target
directory remained absent during permission Setup; the actual sandbox later
created it and wrote the approved checkpoint. Prior report
[before the runtime repair](home-permissions-local-before-runtime-repair.json)
SHA-256 `4b4e0c370974e54977f52407671d74302e80192e98a9f3209407d00b795491e2`
is retained. See [native authenticated model evidence](home-permissions-native-local.md)
for actual controller preflight/plan observations.

The final correction uses genuine lexical symlink navigation in the disposable
Root and Project Home fixtures. The earlier generated profile could fail to
start when a writable checkout appeared twice, once through a symlink and once
through its canonical path. The corrected profile grants access through its
verified canonical path while retaining lexical Deny boundaries. Real Codex
commands passed Git metadata reads through a Develop alias, canonical Python
project resolution through that alias, and a direct Project Home Service read
through its alias. The final report records 50 actual-command-sandbox passes,
29 composed-local-guard passes and 4 actual scripted Session passes. Existing
platform limitations and the remaining live and remote evidence still apply.
[Prior runtime/checkpoint repair evidence](home-permissions-local-before-symlink-repair.json)
SHA-256 `5f78ea258767f0c33e22dbf27d2c3d45ad349c477a2c6ffc8d545c926c954e73`
is retained.
