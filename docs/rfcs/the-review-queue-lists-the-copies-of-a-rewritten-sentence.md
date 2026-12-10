---
id: the-review-queue-lists-the-copies-of-a-rewritten-sentence
title: "The review queue lists the copies of a rewritten sentence"
status: draft
summary: The review queue of a change would list each place it finds, in a doc or in a source file, that still holds the words of a sentence the change rewrote or deleted.
describes: []
rfc_state: draft
affects:
  - new-list-regen
weight: small
---

# The review queue lists the copies of a rewritten sentence

## Summary

When a change corrects a sentence in a doc, the same words often stand somewhere else: in
a message the program prints, in a scaffolded template, in another doc. The review queue
reads docs for sentences that name changed code, so it lists none of those copies. One
commit of this repository corrected a doc sentence and left the old words in a message of
the init command and in a workflow template; both were found by a reviewer, later.

The queue of a change would list a place that still holds a run of six words of a sentence
the change rewrote or deleted, with the old sentence and the new one beside it. It is a
reading list, as the rest of the queue is: nothing fails on it and nothing needs a recorded
answer. Over the last 60 commits it would have listed nine places in seven commits, seven
of them real copies. Five decisions wait for the owner. The code is built in pull request
56, which is under review and does not merge before this is decided.

## Decisions

1. **Which words count.** A sentence that is edited still shares most of its words with
   itself, so counting every run of words would list the whole neighbourhood.
   - A: a run counts when the sentence's own file no longer holds it anywhere: the words
     that left. **Recommended.**
   - B: every run of a sentence the change touched.
   - What decides it: over 60 commits A lists 9 places in 7 commits, and B lists 165 in 21.
     Both list the two known copies.
2. **How long a run.**
   - A: six words. Nine places, of which seven are real copies and two are stock phrases.
     **Recommended.**
   - B: eight words. Five places, all real: two real copies are lost with the two stock
     phrases.
   - What decides it: an item costs a reader a few seconds, and a missed copy stays wrong.
3. **Where copies are looked for.**
   - A: the docs the queue already reads, and every file under the configured source
     roots, which covers messages in code, comments and scaffolded templates.
     **Recommended.**
   - B: also directories whose name starts with a dot, so that a workflow file is read.
   - What decides it: A uses the one rule that already says which files are source. B
     needs a second rule, for one kind of file.
4. **A deleted sentence counts.** A place that holds the words of a deleted doc sentence
   is listed too. When the deletion removed a repeat, the place listed is the copy that
   should stay, so the item says the place is stale only if it still says what the change
   corrected or took back.
   - A: list it. **Recommended.**
   - B: list rewrites only.
   - What decides it: a deletion that takes a statement back leaves the same stale copies
     a rewrite does; the cost is an item to read after a deletion that only removed a
     repeat.
5. **The JSON output gains one field.** Each item would carry where its sentence came
   from, and the field is empty on every other kind of item.
   - A: keep the report's version number. **Recommended.**
   - B: raise it.
   - What decides it: the field is an addition and no reader of the output breaks; two
     earlier additions kept the number.

## Design detail

### What exists

- `build_review` in `src/irminsul/listing/review.py` builds the queue. With `--changed` it
  lists items each chosen by a fact, among them a sentence that names changed code, a
  doc's summary left behind an edited body, and what an old owner still says about a moved
  file.
- The decision record `derive-facts-and-leave-meaning-to-the-reader` lists what
  `--changed` queues. Its list would gain this item when this [RFC](../GLOSSARY.md#rfc) is
  finalized.
- The backlog entry `a-corrected-sentence-leaves-its-copies-in-strings-and-templates`
  records the case of 2026-12-09: a sentence corrected in `docs/guides/private-docs.md`
  stayed in `src/irminsul/init/command.py` and in a scaffolded `code-pr.yml.j2`, and a
  reviewer found both by searching for the words.
- The `duplicate-block` check reports a paragraph or list item of at least 80 characters
  repeated within a doc or copied into another. It reads the docs as they stand, not a
  change, and no source file, so it is a different rule.

### The mechanism

- A sentence counts when the change rewrote it or, in a Markdown doc, deleted it.
- A run is `REWRITTEN_COPY_WORDS` consecutive words, compared in lowercase and without
  punctuation, HTML comments and link targets; a hyphenated word is one word.
- A run counts when the text of the sentence's own file, after the change, does not hold
  it.
- Hits within three lines of each other are one place. A place the change itself touched
  is not listed.
- The item gives the place, and under it the file and line of the sentence, the old text
  and the new text, or that it was deleted.
- With `--committed-only` the docs and the source are read as `HEAD` holds them.

### Measured

Over the last 60 commits of `main` on 2026-12-09, with the function as built:

| Rule | Words | Places | Commits |
| --- | --- | --- | --- |
| words that left | 6 | 9 | 7 |
| words that left | 7 or 8 | 5 | 4 |

The rows for every run (165 places in 21 commits at six words, 65 in 14 at eight) came
from a variant of the function that was not kept. An independent reviewer read the nine
places: seven real, two stock phrases. The search costs about half a second of a run of
seven to fifteen seconds on this repository.

### Limits, recorded in `BACKLOG.md`

A copy is not found when it is reworded past six shared words, when it stands in the
sentence's own file, in a file under a dot-directory or in another doc's frontmatter, or
when the doc was renamed or deleted in the same change.

### Not chosen

- A finding. Whether a place is stale is a judgment, and the queue is where judgments are
  listed.
- A cap on how much text one place quotes. A whole doc copied into another gives one very
  long item; it is recorded as a limit.

## Requirements

### Requirement: A place holding the words that left is listed
ID: a-place-holding-the-words-that-left-is-listed
Provenance: code

`irminsul list review --changed` SHALL list, as `rewritten-copy`, a place in a doc the
queue reads or in a file under a configured source root that holds a run of six words of a
sentence the change rewrote or deleted, when the sentence's own file no longer holds that
run and the change did not touch the place.

#### Scenario: The old words stand in a message
- **WHEN** a change rewrites a sentence of a doc and a string in a source file holds six consecutive words that the doc no longer holds
- **THEN** the queue lists the line of that string as `rewritten-copy`

#### Scenario: The words stayed in the doc
- **WHEN** a change moves a sentence within its doc without changing its words
- **THEN** the queue lists no `rewritten-copy` item for it

#### Scenario: The change corrected the copy too
- **WHEN** a change rewrites a sentence and edits the line of the copy in the same change
- **THEN** the queue lists no `rewritten-copy` item for that line

### Requirement: The item names the sentence it came from
ID: the-item-names-the-sentence-it-came-from
Provenance: code

A `rewritten-copy` item SHALL give the file and line of the sentence, its old text, and
its new text or that it was deleted, in the plain output and in the JSON output.

#### Scenario: A rewritten sentence
- **WHEN** the queue lists a copy of a rewritten sentence with `--format json`
- **THEN** the item's `rewritten_from` holds the sentence's path, its line, the old text and the new text

## Tasks

- [ ] `T1` Build the item in `build_review`, with its tests, each shown to fail on a planted break. (req: a-place-holding-the-words-that-left-is-listed)
- [ ] `T2` Print where the sentence came from in the plain output and carry it in the JSON output. (req: the-item-names-the-sentence-it-came-from)
- [ ] `T3` Say what the item is and how to read it in the component doc, the agent loop and its scaffold, and record the limits in the backlog. (new-list-regen)
