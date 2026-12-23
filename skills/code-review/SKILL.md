---
name: code-review
description: "Review the changes since a fixed point (commit, branch, tag, or merge-base) along two axes: Standards (does the code follow this repo's documented coding standards?) and Spec (does the code match what the originating issue/spec asked for?). Runs both reviews in parallel sub-agents and reports them side by side. Use when the user wants to review a branch, a PR, work-in-progress changes, or asks to \"review since X\"."
---

Two-axis, read-only review of the run-owned diff since a fixed point:

- **Standards**: does the code conform to this repo's documented coding standards?
- **Spec**: does the code faithfully implement the originating issue / spec?

Both axes run as **parallel read-only sub-agents** so they do not pollute each other's context, then this skill aggregates their findings. Do not modify reviewed files, fix findings, stage, commit, or update tracker content.

The issue tracker should have been provided to you. If `docs/agents/issue-tracker.md` is missing, tell the user to run `$setup-matt-pocock-skills`.

## Process

### 1. Pin the fixed point

Whatever the user or `$ai-workflow` envelope supplies is the fixed point (a ticket baseline commit, Feature Run baseline, branch, tag, or merge-base). If none is supplied, ask for it.

For a committed branch review, capture `git diff <fixed-point>...HEAD` and `git log <fixed-point>..HEAD --oneline`. For explicitly requested uncommitted review or Fast Workflow review before the controller commit, capture `git diff <fixed-point>` so staged and unstaged tracked changes are included, then separately enumerate and read run-owned untracked files. Record the selected mode and command once so both axes review the same content.

Before going further, confirm the fixed point resolves (`git rev-parse <fixed-point>`) and the combined run-owned diff is non-empty. A bad ref, empty diff, or ambiguous ownership fails here rather than inside the sub-agents. Exclude unrelated pre-existing paths and hunks; if that cannot be done reliably, return `blocked`.

### 2. Identify the spec source

For `$fast-workflow`, require the approved Execution Plan as the originating specification. Block if missing. Use its baseline SHA and the pre-commit diff procedure above. Never substitute tracker references.

For other reviews, look for the originating spec in this order:

1. The parent specification and all relevant tickets supplied by the `$ai-workflow` envelope.
2. Issue references in commit messages, fetched through `docs/agents/issue-tracker.md`.
3. A path or issue reference the user passed explicitly.
4. If nothing is found, ask the user where the spec is. If there is none, the **Spec** sub-agent skips and the review cannot satisfy `$ai-workflow` feature acceptance.

### 3. Identify the standards sources

Anything in the repo that documents how code should be written, such as `CODING_STANDARDS.md` or `CONTRIBUTING.md`.

On top of whatever the repo documents, the Standards axis always carries the **smell baseline** below: a fixed set of Fowler code smells (_Refactoring_, ch.3) that applies even when a repo documents nothing. Two rules bind it:

- **The repo overrides.** A documented repo standard always wins; where it endorses something the baseline would flag, suppress the smell.
- **Always a judgement call.** Each smell is a labelled heuristic ("possible Feature Envy"), never a hard violation. Like any standard here, skip anything tooling already enforces.

Each smell reads *what it is* → *how to fix*; match it against the diff:

- **Mysterious Name**: a function, variable, or type whose name doesn't reveal what it does or holds. → rename it; if no honest name comes, the design's murky.
- **Duplicated Code**: the same logic shape appears in more than one hunk or file in the change. → extract the shared shape, call it from both.
- **Feature Envy**: a method that reaches into another object's data more than its own. → move the method onto the data it envies.
- **Data Clumps**: the same few fields or params keep travelling together (a type wanting to be born). → bundle them into one type, pass that.
- **Primitive Obsession**: a primitive or string standing in for a domain concept that deserves its own type. → give the concept its own small type.
- **Repeated Switches**: the same `switch`/`if`-cascade on the same type recurs across the change. → replace with polymorphism, or one map both sites share.
- **Shotgun Surgery**: one logical change forces scattered edits across many files in the diff. → gather what changes together into one module.
- **Divergent Change**: one file or module is edited for several unrelated reasons. → split so each module changes for one reason.
- **Speculative Generality**: abstraction, parameters, or hooks added for needs the spec doesn't have. → delete it; inline back until a real need shows.
- **Message Chains**: long `a.b().c().d()` navigation the caller shouldn't depend on. → hide the walk behind one method on the first object.
- **Middle Man**: a class or function that mostly just delegates onward. → cut it, call the real target direct.
- **Refused Bequest**: a subclass or implementer that ignores or overrides most of what it inherits. → drop the inheritance, use composition.

### 4. Spawn both sub-agents in parallel

**Standards sub-agent prompt** should include:

- The full diff command and commit list.
- The list of standards-source files you found in step 3, **plus the smell baseline from step 3** pasted in full (the sub-agent has no other access to it).
- The brief: "Report, per file/hunk where relevant, (a) every place the diff violates a documented standard: cite the standard (file + the rule); and (b) any baseline smell you spot: name it and quote the hunk. Distinguish hard violations from judgement calls: documented-standard breaches can be hard, but baseline smells are always judgement calls, and a documented repo standard overrides the baseline. Skip anything tooling enforces. Under 400 words."

**Spec sub-agent prompt** should include:

- The diff command and commit list.
- The path or fetched contents of the spec.
- The brief: "Report: (a) requirements the spec asked for that are missing or partial; (b) behaviour in the diff that wasn't asked for (scope creep); (c) requirements that look implemented but where the implementation looks wrong. Quote the spec line for each finding. Under 400 words."

If the spec is missing, skip the Spec sub-agent and note this in the final report.

### 5. Aggregate

Present the two reports under `## Standards` and `## Spec` headings, verbatim or lightly cleaned. Do **not** merge or rerank findings, because the two axes are deliberately separate (see _Why two axes_).

End with a one-line summary: total findings per axis, and the worst issue _within each axis_ (if any). Don't pick a single winner across axes: that's the reranking the separation exists to prevent.

When called by `$ai-workflow`, also classify each finding without changing either axis's wording: production, test/coverage, specification/architecture, contract, or unrelated. Return reviewed baseline and diff identity, findings, limitations, and `passed`, `findings`, or `blocked`. A pass requires both applicable axes to pass and no unexplained mutation.

## Why two axes

A change can pass one axis and fail the other:

- Code that follows every standard but implements the wrong thing → **Standards pass, Spec fail.**
- Code that does exactly what the issue asked but breaks the project's conventions → **Spec pass, Standards fail.**

Reporting them separately stops one axis from masking the other.

## Provenance

Adapted from Matt Pocock's `code-review` at the commit recorded in [UPSTREAM.md](UPSTREAM.md), adding uncommitted ticket review, run ownership, controller finding classification, and an explicit read-only boundary.
