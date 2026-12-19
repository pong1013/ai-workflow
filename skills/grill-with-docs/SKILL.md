---
name: grill-with-docs
description: Stress-test a plan through $grilling while $domain-modeling records settled glossary terms and durable decisions. Use explicitly before specification when a repository should retain the resulting domain knowledge.
---

# Grill with Docs

Load and apply both [$grilling](../grilling/SKILL.md) and [$domain-modeling](../domain-modeling/SKILL.md). `$grilling` is independently invokable for a design-tree interview. This Skill composes that interview with `$domain-modeling`, which challenges terminology and records only knowledge that actually settles. Domain terminology or ADR choices count as consequential Grill decisions: include them in the same frontier and ask at most one decision question in each user-facing reply. Do not append a second domain question to a Grill question.

Inspect the repository, configured domain docs, relevant code, `CONTEXT.md` or `CONTEXT-MAP.md`, and applicable ADRs before asking questions. Facts are the agent's job; decisions are the user's.

When called by either Workflow Controller, remain read-only during Grill. Return a precise proposal for each settled glossary or ADR change, including original path, before/after evidence and intended patch; the controller routes the proposed writes into the approved ticket or Execution Plan. Tell composed Skills to defer writes and preserve the proposal as run context. If a resumed run already has knowledge changes, report the source and exact mutations to the controller for its handoff procedure. When independently invoked, preview any proposed knowledge mutation and obtain explicit approval before writing. A template or `vibe-engineering-base` repository requires confirmation that knowledge is project-specific before writing inherited docs.

Do not write a specification, create tracker issues, implement code, or advance a Feature Run. Return settled decisions and terminology, changed glossary/ADR paths, unresolved frontier decisions, mutations, and `complete` or `blocked` status.

## Provenance

Adapted from Matt Pocock's `grill-with-docs`, `grilling`, and `domain-modeling` at the commit recorded in [UPSTREAM.md](UPSTREAM.md).
