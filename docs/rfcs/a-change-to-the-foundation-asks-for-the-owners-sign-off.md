---
id: a-change-to-the-foundation-asks-for-the-owners-sign-off
title: "A change to the foundation asks for the owner's sign-off"
status: stable
describes: []
rfc_state: implemented
affects:
  - checks
resolved_by: docs/decisions/a-change-may-not-lower-its-own-gates.md
summary: A pull request that edits the body of a foundation doc gets a hint that a commit trailer answers, so a principle or non-goal is never changed in passing by a feature branch.
required_updates: []
weight: small
---

# A change to the foundation asks for the owner's sign-off

## Summary

When a change edits a foundation doc's text, the pull request run says so, and the owner's
sign-off in a commit trailer answers it. In the 2026-10-29 dogfood an agent narrowed the
project's "budgets" non-goal itself to fit the feature it was building, and nothing noticed.
Three decisions, answered.

## Decisions

Answered by the owner on 2026-10-29:

1. **A hint under `check --diff`, answered by a trailer**, rather than no signal.

Answered by the owner on 2026-12-29:

2. **The change that adopts Irminsul is not told of the foundation docs it adds**, rather
   than a hint for each one.
3. **A foundation doc a change deletes, or moves out of the layer, is reported**, rather than
   only one whose text the change leaves in the layer.

## Design detail

- **The finding.** `diff-integrity/foundation-changed`, a hint at warning, under `--diff`, for
  each doc in the foundation layer whose body prose differs between the merge base and the
  working tree. A change to frontmatter alone, such as a re-pin, is not reported. A new
  foundation doc is reported too, since it adds a principle, and so is one deleted or moved
  out of the layer. A doc added to the layer, or moved into it, by the change that adopts
  Irminsul, whose merge base holds neither an Irminsul config nor a baseline, is not reported;
  that change is still told of an edit or removal of a foundation doc the base held.
- **The answer.** `Irminsul-Reviewed: diff-integrity/foundation-changed <path> reason="..."`,
  through the one acknowledgement step of `every-warning-hint-has-an-answer`.
- **Not chosen.** A certain finding: an agent cannot honestly answer it, and the owner's
  answer is the trailer anyway. Blocking only `## Non-goals`: every principle binds.
- **Evidence.** Agent D's commit in the dogfood repo, which edited
  `docs/foundation/principles.md` inside a feature branch.
- **Governing record.** `a-change-may-not-lower-its-own-gates`, which governs the
  `diff-integrity` seals.

## Requirements

### Requirement: A foundation edit is reported under a diff
ID: foundation-edit-is-reported
Provenance: code

Under `--diff`, a foundation doc whose body prose differs between the merge base and the
working tree SHALL be reported as `diff-integrity/foundation-changed`, a hint, naming the
doc, and so SHALL a foundation doc the change deletes or moves out of the layer. A change to
a doc's frontmatter alone SHALL NOT be reported, nor SHALL a doc added to the layer by a
change whose merge base holds neither an Irminsul config nor a baseline.

#### Scenario: A non-goal narrowed
- **WHEN** a branch edits a sentence under `## Non-goals` in `docs/foundation/principles.md`
- **THEN** `check --diff` reports `diff-integrity/foundation-changed` for that doc

#### Scenario: A re-pin only
- **WHEN** a branch changes only a claim's pin in a foundation doc's frontmatter
- **THEN** `check --diff` reports no `diff-integrity/foundation-changed`

#### Scenario: The adopting change adds a principle
- **WHEN** the merge base holds neither an Irminsul config nor a baseline, and the branch adds
  `docs/foundation/principles.md`
- **THEN** `check --diff` reports no `diff-integrity/foundation-changed`

#### Scenario: A foundation doc deleted or moved out
- **WHEN** a branch deletes `docs/foundation/principles.md`, or moves it to `docs/guides/`
- **THEN** `check --diff` reports `diff-integrity/foundation-changed` for that doc

## Tasks

- `T1` Report a foundation body edit under `--diff`. (req: foundation-edit-is-reported)
- `T2` Declare its answer as a trailer once the acknowledgement step exists. (component: checks)

## Resolution

Accepted by the owner on 2026-10-29, with its answer recorded under Decisions, where the answers of 2026-12-29 follow it, and resolved by [A change may not lower its own gates](../decisions/a-change-may-not-lower-its-own-gates.md), whose Changes item records it. Each rule joins its record's Decision with the implementation, as an edit in place once decision records are living topics.
