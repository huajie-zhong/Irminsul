---
id: explain-answers-for-every-code-a-command-prints
title: "Explain answers for every code a command prints"
status: draft
summary: "`irminsul explain` would say what every code a command prints means and where its rule is written, not only a finding's, and the agent guidance's first rule about findings would cover everything Irminsul reports."
describes: []
rfc_state: draft
affects:
  - cli
  - new-list-regen
  - change
  - init
weight: small
---

# Explain answers for every code a command prints

## Summary

When an agent reads something Irminsul printed and is about to call it wrong, one command
should tell it how the tool decided it. Today the explain command does that for findings only.
On 2026-12-11 an agent reported a review-queue item as a false hit: the queue had listed a
sentence about a work kind called "classify" because a change deleted an unrelated method of
the same name. The queue pairs a bare name with the only definition of that name, and its doc
says so, but nothing pointed the agent there, and asking explain about the item's marker
answered "unknown code". The codes on the blockers that verifying and finalizing an RFC report,
and the work kinds of the lifecycle queue, are in the same state: 37 codes in all. This
[RFC](../GLOSSARY.md#rfc) has explain answer for each of them, from text the tool already keeps
where it has some, and widens the agent guidance's first rule about findings to everything
Irminsul reports. Four decisions need the owner.

## Decisions

1. **Which codes.** Every code a command prints beside an item that explain does not know
   today: the review queue's markers, the blocker codes of the RFC commands, and the lifecycle
   queue's work kinds, with a test that fails when a command can print one it does not know.
   Not chosen: the review queue's markers only, which fixes the case met and leaves the same
   trap in the other two; a note on each printed item saying how it was decided, which would be
   noise: in the run where this was met, the queue tied six sentences to changed code, all six
   through a bare name, and five of the six rightly. What decides it: one rule an agent can
   rely on, against writing about 37 explanations, for 15 of the 18 blocker codes the first
   definition written anywhere. Recommended: every code.
2. **Names stay as printed.** Explain takes the bare name an output shows, such as
   `ambiguous-owner`, and a test refuses a name that two groups share or that is also a check's
   name. Not chosen: a prefix per group, which changes what three commands print and their
   JSON. Recommended: as printed.
3. **Each text is kept once, beside the code that prints it.** The review queue's closing
   legend and explain read the same table of marker meanings; the blocker codes and the work
   kinds gain a table each beside their command. Not chosen: one central table in the CLI,
   a second copy the legend would drift from. Recommended: beside the code.
4. **The guidance rule widens.** The first rule of "What a finding tells you", in the section
   of the root `AGENTS.md` that `irminsul init` writes for every adopter, says that a finding,
   a review-queue item or a blocker is right about its fact, and its sentence on explain says
   it explains any code a command prints. The moment this rule speaks to, "I am about to say
   the tool is wrong", is one an agent notices. Not chosen: a loop step asking for `context`
   before judging any output, which relies on the agent feeling unsure, and the agent that met
   this was sure. Recommended: widen it.

## Design detail

- **Today.** `explain_command` (`src/irminsul/cli.py:1292-1346`) reads `finding_sources()`
  (`src/irminsul/checks/pipeline.py:101-111`): a finding code prints its check, class, answer
  and remedy, a check name lists its codes, and anything else exits 2 with a did-you-mean.
  There is no `--format`. `docs/components/cli.md:87` and `docs/components/checks.md:96`
  describe it for finding codes; no doc says why it stops there. The docstring of
  `test_every_emitted_code_is_explainable` (`tests/test_finding_codes.py:566`) already says
  "Every code the CLI can print must resolve through `irminsul explain`", and the test checks
  only findings.
- **The codes.** Census on `aa54084`, each confirmed unknown to explain (exit 2):
  - Review-queue markers, 11: `names-code`, `edited`, `unbound-name`, `names-changed-code`,
    `governing-claim`, `evidence`, `stale-summary`, `moved-file`, `removed-sentence`,
    `open-task`, `rewritten-copy`, in `MARKER_MEANINGS` (`src/irminsul/listing/review.py:66-116`).
    The closing `markers:` legend and the JSON key `markers` print the meaning of each marker
    shown in a run (`review.py:908-916`, `review.py:1097-1099`, `review.py:958`).
    `docs/components/new-list-regen.md` holds their rules; its line 96 is the bare-name pairing.
  - Blocker codes of `change verify`, `change finalize` and `change transition`, 18:
    `baseline-unreadable`, `missing-adr`, `missing-requirements`, `unknown-baseline`,
    `unreconciled-scope`, `unowned-change` (`src/irminsul/change/gate.py:49-54`);
    `invalid-state`, `unknown-requirement`, `missing-binding`, `unresolvable-binding`,
    `unsupported-binding`, `conflicting-owner`, `owner-not-declared`, `no-owner`,
    `ambiguous-owner`, `promoted-retired-reference` (`src/irminsul/change/finalize.py`);
    `invalid-transition`, `unsupported-resolved-by` (`src/irminsul/change/transition.py`).
    They print as `[code] message` (`src/irminsul/change/report.py:549,577`) and
    `blocker [code]` (`cli.py:1198`), most with a per-instance suggestion
    (`report.py:519`), and no legend. Only `ambiguous-owner`, `unreconciled-scope` and
    `unowned-change` are defined in a doc (`docs/components/change.md`). Five more blocker codes
    are finding codes passed through by `Issue.of` (`gate.py:73`) and are already explained.
  - Lifecycle work kinds, 8: `classify`, `finalize`, `create`, `update`, `resolve`,
    `review-state`, `implement`, `review-shipped`, from `_KIND_MAP`
    (`src/irminsul/listing/command.py:162-172`) and two literals (`command.py:212`, `:247`),
    printed as `[priority:kind]` and as `kind` in the JSON. Six stand for `rfc-lifecycle`
    finding codes explain already knows; no doc defines the kinds.
- **What explain prints for them.** The command that prints the code, its meaning, how it is
  decided, what to do, and the doc that holds the rule. No class or answer: these are not
  findings, and a blocker blocks the command that reports it. A marker's meaning is the
  legend's text; a work kind also lists the finding codes it stands for.
- **The guidance.** "What a finding tells you" is `AGENTS.md:60-85`, inside the section bounded
  at lines 9 and 94 and rendered from `src/irminsul/init/scaffolds/AGENTS.md.j2:60-62`, which
  `test_this_repositorys_root_agents_md_carries_the_template_section`
  (`tests/test_init.py:1047`) keeps equal. `docs/guides/agent-protocol.md:62,72` say the same
  of findings and change with it.
- **Out of scope.** A JSON form of explain, which has none today. The MCP server, which has no
  explain tool (`src/irminsul/mcp_server.py:233-288`). The resolution statuses of `anchors`,
  the next actions and content kinds of `context`: they are printed as words inside a message
  or beside a command, not as a code an agent answers.
- **Not chosen, and why.**
  - *Answer inline on every item.* The output would carry the rule wherever it applies,
    with no lookup, but a note that sits on most items is skimmed past. Measured on the run
    that met this (`list review --changed --base-ref ecd3048` at `318969f`): six items were
    tied to changed code, `prose_sentences` twice, `Layout`, `extract_section` twice and
    `classify`, every one by a bare name, and only `classify` wrongly.
  - *Name the rule's doc in the review queue's legend only.* It fixes one marker of one
    command.
  - *Ask for `context` before judging output.* The loop asks for it before editing
    (`AGENTS.md:17-19`); a wider trigger fires only when the agent knows it is missing
    something, and the miss came from not knowing.

## Requirements

### Requirement: Every printed code is explained
ID: every-printed-code-is-explained
Provenance: code

`irminsul explain <name>` SHALL print, for each review-queue marker, each blocker code of
`change verify`, `change finalize` and `change transition`, and each lifecycle work kind, the
command that prints it, its meaning and the doc that holds its rule, and SHALL exit 0.

#### Scenario: A review-queue marker
- **WHEN** `irminsul explain names-changed-code` runs
- **THEN** it prints the meaning the queue's legend prints, names `list review` and `docs/components/new-list-regen.md`, and exits 0

#### Scenario: A blocker code
- **WHEN** `irminsul explain ambiguous-owner` runs
- **THEN** it prints what makes `change finalize` report it and how to answer it, and exits 0

### Requirement: A printed code nothing explains fails a test
ID: an-unexplained-printed-code-fails-a-test
Provenance: code

A test SHALL fail when a review-queue marker, a blocker code or a lifecycle work kind has no
explanation, or when one name belongs to two of those groups or to a group and a check.

#### Scenario: A new blocker code
- **WHEN** `change finalize` gains a blocker code with no explanation
- **THEN** the test fails and names the code

### Requirement: The fact rule covers everything Irminsul reports
ID: the-fact-rule-covers-everything-reported
Provenance: code

The section `irminsul init` writes into `AGENTS.md` SHALL say that a finding, a review-queue
item or a blocker is right about its fact, and that `irminsul explain` explains any code a
command prints.

#### Scenario: A fresh scaffold
- **WHEN** `irminsul init` writes `AGENTS.md`
- **THEN** its "What a finding tells you" section names review-queue items and blockers beside findings

## Tasks

- [ ] `T1` Give explain the markers, blocker codes and work kinds, each group's text in one table beside the command that prints it, the queue's legend reading the same marker table. (req: every-printed-code-is-explained)
- [ ] `T2` Test that every printed code is explained and that no name is in two groups or is a check's name. (req: an-unexplained-printed-code-fails-a-test)
- [ ] `T3` Widen the first rule and the explain sentence in the `AGENTS.md` template, this repository's `AGENTS.md` and the agent protocol. (req: the-fact-rule-covers-everything-reported)
- [ ] `T4` Say it in the CLI, checks, change and new-list-regen docs and the changelog, and close the backlog entry `explain-knows-only-finding-codes`. (component: cli)
