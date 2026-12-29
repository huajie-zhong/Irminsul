---
id: the-review-queue-explains-why-a-name-matched
title: The review queue explains why a name matched
status: stable
describes: []
rfc_state: implemented
affects:
  - new-list-regen
  - init
resolved_by: docs/decisions/derive-facts-and-leave-meaning-to-the-reader.md
summary: "The accepted design explains bare name matches in the review legend and asks agents to check the rule and inputs before reporting a bug."
required_updates: []
weight: small
---

# The review queue explains why a name matched

## Summary

An agent reviewing a deletion can see why a sentence about a label appeared beside
a method with the same name. The existing legend can explain the match once per list.
The owner accepted both decisions on 2026-12-11.

## Decisions

1. **Where should the rule appear?** Put it in the legend. A note on each item repeats
   it, and a separate lookup depends on the reader suspecting a mistake in their own reasoning.
2. **When should an agent investigate?** Before reporting unexpected output as a bug,
   check the rule and its inputs. This leaves room to challenge a rule that worked as
   designed and avoids adding a lookup to every command.

## Design detail

### How a label matched a method

At `318969f`, running `irminsul list review --changed --base-ref ecd3048` marked six
sentences with `names-changed-code`. One described the lifecycle work kind `classify`.
The change removed `FenceTracker.classify`, the only definition with that name at the
base. The queue correctly found a name match. The sentence still described the work kind
accurately, so the reader could leave it alone.

The agent called the match a tool error without checking the
[review rules](../components/new-list-regen.md#irminsul-list-review).
[Derive facts and leave meaning to the reader](../decisions/derive-facts-and-leave-meaning-to-the-reader.md)
explains why the queue uses the same resolver on both sides of the change.
Keep that pairing, including its treatment of ambiguous names and surface identities.

### What the reader sees

Replace the meaning of `names-changed-code` in `MARKER_MEANINGS` in
`src/irminsul/listing/review.py`. This wording fits the 35 word limit set by
`test_every_marker_meaning_is_short` in `tests/test_list_review.py`.

> A code span matched a changed or removed function or class. A bare name can match the
> only definition with that name in either revision. Check what the sentence means.

The existing legend and the JSON `markers` object share this text. Each includes only
the markers shown. Keep the item text, marker names, JSON fields and exit codes as they are.
The legend explains a possible match. It makes no guess about the author's intent or the
likelihood that a particular match matters.

### When the output surprises an agent

In the section of the root `AGENTS.md` that `irminsul init` writes, keep the advice on
answering findings. Add this guidance for judging output, including empty results.

> Before reporting a tool bug, check the rule and the inputs the command used, even if the
> result was empty. Start with the legend or suggestion. For a finding, try
> `irminsul explain <code>`. If the output leaves the rule unclear, check the command's
> help and Irminsul's documentation. Say what you expected, what happened and whether
> the rule itself or its implementation needs attention. Flag anything you could not verify.

For example, `irminsul list review --written --base-ref origin/main` on this proposal at
`eceb762` listed zero sentences. The queue skips [RFCs](../GLOSSARY.md#rfc) and the generated
manifest table, and the backlog sits outside the files it reads. A reviewer still needs
to read the diff. There is no marker to look up in an empty list.

Keep the guidance in the [one shared loop](../decisions/agents-get-stateless-read-only-queries-and-one-written-loop.md).
A test can check what the scaffold says. Whether an agent follows it is a question for
review. Broader lookup through `irminsul explain` remains a separate backlog item.

## Requirements

### Requirement: The legend gives the bare name rule
ID: the-legend-gives-the-bare-name-rule
Provenance: code

When `list review` shows `names-changed-code`, its legend SHALL explain once that a bare
name can match the sole definition of that name on either side of the change and ask the
reader to check the sentence's meaning. JSON SHALL give the same explanation in `markers`.

#### Scenario: A label shares the name of a deleted method
- **WHEN** two unchanged sentences use the same bare name in code spans, one as a label and one for the only method of that name, and a change removes that method
- **THEN** `list review --changed` still lists both sentences with the removed definition and explains the match once in the legend

#### Scenario: A new definition matches a sentence
- **WHEN** a change adds the sole function named by a bare code span in an unchanged sentence
- **THEN** the plain legend and the JSON entry for `names-changed-code` give the same rule

#### Scenario: The marker is absent
- **WHEN** a review lists no item marked `names-changed-code`
- **THEN** neither the plain legend nor the JSON marker meanings include that explanation

### Requirement: The agent checks the rule before reporting a bug
ID: check-the-rule-before-reporting-a-bug
Provenance: code

The root guidance written by `irminsul init` SHALL ask agents to check the rule and inputs
before calling a result wrong and to distinguish a disagreement with the rule from a failure
to follow it.

#### Scenario: A fresh scaffold
- **WHEN** `irminsul init` writes the agent loop
- **THEN** the guidance points to the output and documentation for the rule, limits the advice to use `irminsul explain` to findings and covers unexpected empty results

## Tasks

- [x] `T1` Revise the shared marker meaning and test both output formats with a removed method, an added definition and an absent marker. Preserve the word limit and pairing. (req: the-legend-gives-the-bare-name-rule)
- [x] `T2` Update `src/irminsul/init/scaffolds/AGENTS.md.j2` and the matching section in the root `AGENTS.md` together. Test the generated guidance in `tests/test_init.py`. (req: check-the-rule-before-reporting-a-bug)
- [x] `T3` Update the review and init component docs and the changelog, and close only the backlog entry `nothing-asks-for-context-before-judging-what-a-command-printed`. (component: new-list-regen)

## Resolution

Accepted on 2026-12-11. The reader gets the reason in the output already at hand.
[Derive facts and leave meaning to the reader](../decisions/derive-facts-and-leave-meaning-to-the-reader.md)
records the legend decision.
[Agents get stateless read-only queries and one written loop](../decisions/agents-get-stateless-read-only-queries-and-one-written-loop.md)
records when agents should check the rule. The resolver stays unchanged.
