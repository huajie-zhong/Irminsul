---
id: a-findings-severity-is-read-from-its-code
title: "A finding's severity is read from its code"
status: draft
summary: A check would name no severity when it reports a finding; the level would be read from what the check declares about the code, and the output of a run would stay the same.
describes: []
rfc_state: draft
affects:
  - checks
weight: small
---

# A finding's severity is read from its code

## Summary

A check would no longer write a severity, the level of error, warning or info, when it
reports a finding. The level would be read from what the check declares about the finding's
code: a certain code is an error, a hint or time code is a warning, and five hint codes
declared as notes are info. Every run would report what it reports today. A census of the
places that build a finding found 141 that write the level the pipeline would set anyway,
and 8 that write a warning on a certain code, which the pipeline overwrites and the checks
doc says no check does. One decision waits for the owner.

## Decisions

1. **Where a hint's info level is declared.** Five hint codes are reported at info, which
   no flag fails on, and today the place that builds each finding is what says so.
   - A: the check declares them in a set, beside the set of codes a draft is excused. The
     three classes stay as they are. **Recommended.**
   - B: a fourth class, a note, which no flag fails on. The class then says it, and the
     decision record on classes changes, as does the class a reader of the JSON output sees
     for those five codes.
   - What decides it: the decision record already says a hint is a warning or an info; A
     changes no output; B is the plainer model and the larger change.

## Design detail

### What the census found

A research agent listed each place that builds a finding and each code it can build there,
at commit `7542927` on 2026-12-09: 190 pairs. The pairs were not counted again; the two
kinds of place under "writes a warning" and the count of `default_severity` were read or
counted again on `main`.

| Declared class | Written | Pairs | What the pipeline does |
| --- | --- | --- | --- |
| certain | error | 141 | sets error, or warning on an excused draft |
| certain | warning | 8 | overwrites with error, or warning on an excused draft |
| hint | warning | 32 | keeps it |
| hint | info | 5 | keeps it, and no flag fails on it |
| time | warning | 4 | keeps it |

No code is written at two levels, so the level is a function of the code.

- **Writes a warning on a certain code:** `_finding` in `src/irminsul/checks/ignore_comments.py`,
  for the seven `ignore-comment` codes, and the `globs` check for `globs/broken-symlink`.
- **Reported at info:** `acknowledgement/invalid`, `acknowledgement/unused`,
  `claim-anchor/unpinned`, `diff-integrity/base-config-unreadable` and
  `glossary-discipline/unlinked-term`.
- **`default_severity`** is declared by the protocol and by 39 sources, and read in one
  place, in `src/irminsul/checks/duplicate_block.py`.
- `docs/components/checks.md` says "A check emits every certain finding as an error", and
  `test_checks_emit_the_severity_their_class_demands` asserts it over the fixture corpus.
  Why that test passes with the eight places above was not looked into.

### The mechanism

- One function in `src/irminsul/checks/base.py` builds a finding for a source and a code. It
  takes the check's name from the source and the level from the source's `classes` and its
  set of notes. A code the source does not declare fails there.
- A source declares `notes`, the hint codes it reports at info, as it declares
  `drafts_exempt`.
- No place under `src/irminsul` outside that function writes a severity into a new finding.
  A test reads the source tree and names a place that does.
- `apply_classes` keeps what belongs to one occurrence: the warning for a certain finding a
  draft is excused, the hints a draft is not asked, and the time findings a run given a diff
  range leaves out. The step that accepts a finding by a trailer keeps setting info. The two
  branches of `apply_classes` that overwrite a level a source wrote go.
- `default_severity` goes from the protocol and from each source.

### Not chosen

- Setting the level only in the pipeline: a finding would have no level before the pipeline
  ran, and each reader of the field would have to handle that.
- Leaving it: the eight places stay untrue to the doc, and the 39 declarations stay unread
  but for one.

## Requirements

### Requirement: A source names no severity
ID: a-source-names-no-severity
Provenance: code

A source SHALL build each finding through the one function that reads the level from the
source's declarations.

#### Scenario: A check writes a level by hand
- **WHEN** a module under `src/irminsul` outside `src/irminsul/checks/base.py` passes a severity to a new finding
- **THEN** the test names the module and the line

### Requirement: A note is reported at info
ID: a-note-is-reported-at-info
Provenance: code

A hint code its source declares a note SHALL be reported at info, and each other hint or
time code as a warning.

#### Scenario: An unpinned anchor
- **WHEN** a doc holds an anchor with no pin
- **THEN** `claim-anchor/unpinned` is reported at info and a run given `--fail-on hint` does not fail on it

## Tasks

- [ ] `T1` Add the function and the `notes` declaration, declare the five codes, and add the test that names a place writing a severity, shown to fail on a planted one. (req: a-source-names-no-severity)
- [ ] `T2` Build each finding through the function, delete `default_severity` and the two overwriting branches of `apply_classes`, and rewrite the sentence of the checks doc and its test. (req: a-note-is-reported-at-info)
