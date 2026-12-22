# GitHub Specification and Ticket Flow

GitHub Issues are the only supported tracker for this release.

Check [tracker-only operation permissions](home-permissions.md#tracker-only-operations) before tracker reads, publishing each parent or ticket, relationship changes and deferred follow-ups. Assess the destination owner/repository independently of product scope, check exact tool and concrete domain and retain the existing tracker Gates.

## Canonical artifacts

Deferred configuration follow-ups are a separate standalone GitHub issue type authorized only by the exact Exception decision. Record originating feature relationship, reason, provenance and exact path/hunk/hash evidence; keep them outside the current parent's child-ticket/dependency graph. Follow [delivery.md](delivery.md); neither receipt validation nor the current Ticket Breakdown Gate authorizes their publication, and publication cannot initiate a post-merge branch/run.

- One GitHub parent issue is the canonical specification. For scope-based routing and full qualified identities, apply [multi-repository selection and routing](multi-repository.md#select-projects-and-route-issues).
- GitHub sub-issues are canonical implementation tickets.
- Do not create a committed or `.scratch/` mirror of the specification or tickets.
- `docs/agents/issue-tracker.md` is configuration, not an artifact copy.

## Specification publication

`$to-spec` first produces a complete draft with agreed testing seams. Present the Specification Gate with the exact title/body, target owner/repository, and consequence that approval publishes one parent issue. Publish only after approval and retain its URL, qualified `owner/repository#number` identifier, numeric database ID and immutable approval evidence in the run.

## Ticket publication

`$to-tickets` drafts tracer-bullet tickets and blocker edges without publishing. Present a Ticket Breakdown Gate covering granularity, dependency edges, merge/split choices, exact issue bodies, each destination tracker (which may differ from the affected work repositories), and sub-issue relationships. Iterate until approved, then create blockers first.

Link every ticket to the parent as a native sub-issue when available, including cross-repository relationships when the tracker permits. Prefer native GitHub issue dependencies, addressing the correct issue's numeric database ID. Verify the parent and dependencies with explicit `--repo owner/repository` or the matching API endpoint and read back the related issue repository and ID. When native capability is unavailable, record the limitation and use an approved full `Part of owner/repository#N` or `Blocked by: owner/repository#N` body fallback. Preview and approve any fallback text during Ticket Breakdown (with approved draft placeholders resolved to actual IDs). Never silently switch to fallback on authentication failure, routing mismatch or partial publication. Do not apply triage labels, close the parent, assign tickets, or perform other undisclosed tracker mutations.

Invoke `$implement-spec` for a read-only execution plan. The ready frontier contains open child tickets whose blockers are all complete in the current run. Validate the plan against approved ticket relationships and completion evidence. Use the controller's [ticket scheduler](quality-loop.md#dispatch-ready-tickets) to choose a batch in approved order, including only tickets with safe workspaces, disjoint write ownership and sufficient live worker capacity.

When validated setup evidence describes only mechanical, preview-approved repository setup required by the requesting feature, the breakdown makes that work the first blocker ticket. Setup that changes workflow semantics, expands the approved product scope, or conflicts with the discovered project policy enters Exception rather than being silently added. New Grill knowledge proposals stay read-only until their approved ticket workspace is ready. Prior durable Setup or Grill changes require the [exact pre-ticket handoff](workspace-and-contract.md#pre-ticket-handoff) and approved ticket scope or explicitly approved alternative before reconciliation.
