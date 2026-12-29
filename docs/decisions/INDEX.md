---
id: decisions
title: Architecture decisions
status: stable
summary: ADRs are the canonical home for why; this index gives their template and the rules every record follows.
describes: []
---

# Architecture decisions (ADRs)

[ADRs](../GLOSSARY.md#adr) are the canonical home for *why*. Use the standard template (Michael Nygard's original works fine):

```
# Adopt event sourcing for the order service

## Status
Accepted, 2026-04-01.

## Context
What forces are at play? What are we currently doing?

## Decision
What we will do.

## Alternatives Considered
What we explicitly rejected, and why.

## Consequences
What becomes easier. What becomes harder. What new risks appear.

## Changes
- 2026-05-12: What changed in the decision, in one sentence. A record never changed has no such section.
```

Four non-obvious rules:
- **A record is a living topic.** Each record lists under `governs:` the files, parts of files and settings it decides, and no two records govern one item. A changed decision is edited in place, with a dated item in a closing `## Changes` section and a commit trailer that names the record, and a new record is written only for something no record governs ([Decision records govern what they decide](../rfcs/decision-records-govern-what-they-decide.md), accepted and implemented in part). The checks hold the edit, its item and its trailer, and nothing reads `governs:` yet. A weakening is answered by a trailer rather than by an added record, as the fourth rule says.
- **The "Alternatives Considered" section is mandatory.** Without it, future contributors will keep proposing the same rejected ideas.
- **Write the smallest record that is reviewable.** For an ordinary policy or configuration change, three things have to be obvious at a glance: what changes — name the setting by its dotted name and give both values, `checks.parent_child.length_warning_lines` 300 → 3000; the concrete reason; and what protection is gained or lost, which findings stop being reported. Background a reader can reconstruct, and justification for a decision nobody disputed, are what makes a record go unread. A decision that genuinely needs the length may take it, but length is earned by the decision, not by the template.
- **A trailer makes a weakening visible, not authorised.** `diff-integrity` accepts a weakened setting when a commit trailer names it, and that is all it establishes: a reason exists in the commit history, where the reviewer and every later change inherit it. The same author can write both in one commit. Whether the reason is good, and whether that person may decide it, is a question about people and permissions that no check in this repository can answer — it lives in review and in the forge's branch protection ([enforcement](../foundation/enforcement.md)).
