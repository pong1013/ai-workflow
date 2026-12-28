# Repository working agreement

<!-- ai-workflow:agent-skills:start -->
## Agent skills

### Issue tracker

Specifications and tickets are tracked in `pong1013/ai-workflow` GitHub Issues. See `docs/agents/issue-tracker.md`.

### Domain docs

This is a single-context repository with lazy root domain documentation. See `docs/agents/domain.md`.
<!-- ai-workflow:agent-skills:end -->

## Architecture

- Keep full-workflow state, shared harness, transitions, authorities and delivery in `skills/ai-workflow/` and the fast controller state and local commit semantics in `skills/fast-workflow/`.
- Keep Matt-derived method decisions in their own Skills; the controller must load the exact Skill names registered in `state-machine.json` rather than recreating them from memory.
- Preserve `$ai-workflow` as the Feature Run controller and `$fast-workflow` as the single-repository local-only controller. Keep all bundled Skills independently invokable and explicit-only.
- Treat `docs/agents/issue-tracker.md` as the source for specification and ticket configuration, `AGENTS.md` as repository safety and delivery policy, and `.agents/runs/` as ignored disposable runtime state.
- Treat `.codex-plugin/plugin.json` and `skills/*/agents/openai.yaml` as product metadata, not runtime instructions.

## Safety and scope

- This Plugin targets Codex only in version 0.2 and executes only the GitHub tracker path.
- Preserve explicit approval before setup writes, legacy Contract persistence, branch/worktree mutation, specification issue publication, ticket publication, push, or pull-request creation.
- Create ticket commits only after ticket-level verification and review pass; worker Skills never commit.
- Only an explicitly approved automatic Final PR Gate can authorize merging exact verified feature PRs after all live checks and applicable project rules permit it. A separately disclosed product release authorization at that same Gate permits the exact generated Release PR and evidence steps under docs/release-management.md. Only repair a still-open issue under a verified Final PR Gate grant after all its required merges and acceptance checks. Use non-closing qualified references in drafts, commits and shared multi-PR issues. A final PR may use a closing reference only when its verified tip covers the issue’s complete required single-repository scope.
- Keep Implementation and Quality Agent write ownership disjoint and preserve unrelated user work.
- Never store credentials in tracked configuration, checkpoints, evidence, or Skill files.

## Workspace and delivery

- The default branch must be discovered from the repository. The delivery remote and target branch must be discovered and confirmed before delivery.
- Preserve unrelated working-tree changes.
- Full Workflow delivery uses a pull request and requires the Delivery Gate.
- Domain-language and architecture-decision documentation follows repository evidence and `docs/agents/domain.md`; no project-specific overrides are configured.

## Change workflow

- Update deterministic mappings and behavioral scenarios whenever workflow transitions, authorities, public Skills, gates, or tracker effects change.
- Keep README installation, per-repository setup, invocation, and resume examples aligned with the Skills.
- Preserve the pinned upstream commit, MIT attribution, and documented adaptation boundaries in `UPSTREAM.md` and `THIRD_PARTY_NOTICES.md`.
- For local changes to CI and release automation, run the affected focused checks from [the CI guide](docs/ci.md). The PR and main workflows handle the full suite.
- Use `make verify` for complete verification when required. Follow the [same-Run evidence policy](skills/ai-workflow/references/harness.md#verification) before handoff. For Changeset notes alone, preview with pinned dependencies and `npm run release:prepare` in a disposable checkout. For formal releases, reuse Main CI at the exact release SHA and run the release-specific checks afresh. For focused checks run `make focused FILTER='Plugin manifest'`, replacing the example with a case-sensitive substring of the relevant test name. Treat canonical validators and external behavioral/E2E evidence as separate release gates.
