---
id: a-doc-is-read-through-its-one-parse
title: "A doc is read through its one parse"
status: draft
summary: Checks would read a doc's code spans, code blocks, comments, markers, headings and sentences from the one Markdown parse the tool already makes, where hand-written readers of the same text disagree with it.
describes: []
rfc_state: draft
affects:
  - docgraph
  - checks
  - anchors
  - context
  - new-list-regen
  - init
  - change
weight: large
---

# A doc is read through its one parse

## Summary

Every check would see the same code spans, code blocks, comments and headings in a doc,
because each would read them from one place: the Markdown parse the tool already makes of
every doc. Today that parse serves links, headings and prose, and over thirty hand-written
readers go through the same text line by line with patterns of their own. They disagree with
the parse and with each other, so a command written across a line break is not checked, and
a marker shown as an example is taken for a real one. Nothing new is installed: the parser
is a dependency today. Four decisions wait for the owner.

## Problem

One paragraph of the adoption-record doc names four commands in code spans. The second is
written across a line break: one line ends with a backtick and the word "context", and the
next begins with "--after-edit" and a closing backtick.

1. The parser reads the paragraph as a whole and finds all four commands.
2. The reader two checks of code spans use goes line by line. On the second line it pairs
   the closing backtick of the wrapped command with the opening backtick of the next one.
3. So on that line it reports two code spans made of the words between the commands, ", the
   MCP" and "tool and the", and none of the three commands that end or stand on it.

Planted on 2026-12-09: a command of this tool with a flag that does not exist, written across
a line break, got no finding, and neither did the same command written whole later on the
closing line. Written alone in a paragraph of its own it got two errors.

Counted the same day over 78 Markdown files here, the docs tree and three files at the root:
the parser finds 21 code spans in 9 files that this reader does not, and the reader reports
8 in 4 files that the parser does not.

The same kind of gap exists for other things a doc holds. A probe of 99 small files found,
among others, that a claim marker shown inside a code span is a real reference for one check
and an example for the reader of anchors; that a line of three backticks indented four
spaces, which Markdown reads as code, is taken for the start of a code block and hides the
headings after it; and that a heading underlined with dashes is a heading for the parse and
for none of five hand readers of headings. A scan of this repository's docs lists, besides
the code spans, nine sentences the review queue shows with the text of a comment in them,
and smaller items given under Design detail. An adopter's docs are written by other hands.

## How it works

**One layout per doc.** Beside the parse, the tool keeps a layout of each doc: which lines
are code, where each code span, comment and link starts and ends, where each heading is and
which lines its section holds, and where each paragraph and sentence is. It is built once
from the parse and kept with it.

**Readers ask the layout.** A check that skips code asks whether a line is code. A check
that judges names asks for the code spans. A marker, such as an anchor or an ignore comment,
is read from a comment the layout found, so one written in a code span or a code block is an
example to every reader.

**Text with no doc behind it** goes the same way: a doc as it was at the base of a change,
or one a fix is about to rewrite, is parsed by the same function when it is first asked
about.

**The rule is CommonMark**, the grammar the parser follows and GitHub's rendering is built
on. Where a pattern of today reads a doc differently, the parse wins; the differences found
are listed under Design detail.

**Left out:** frontmatter, which is split off before the parse; source files; and the
choice of `retired-references` to read fenced examples on purpose, which it keeps by asking
the layout for them.

## Cost and risk

- **Size.** Each hand reader in the table under Design detail changes, in about seven pull
  requests, one per kind of thing read. Each deletes patterns; the first adds the layout.
- **New findings on upgrade.** A command that wraps across lines is checked for the first
  time, so an adopter's tree can show findings it did not show. They are true findings that
  were missed. How many this repository gets is not measured: it needs the layout built.
- **The parser gives no position for a code span or a comment inside a paragraph.** A probe
  recorded the position as the parser works and got it right for a span wrapped over two
  lines, in a quote and in a list item. That reaches into the parser's table of rules, so a
  new major version of it could break the layout.
- **Speed.** The parse is paid for today: about half a second for every doc body here. The
  cost of building the layout is not measured.
- **Tests.** Some tests pin what a pattern does where it differs from CommonMark; each is
  re-read and changed with its reader.

## Decisions

1. **How much to move.**
   - A: each thing a doc holds, one kind per pull request: code spans, code blocks, comments
     and markers, headings and sections, paragraphs and sentences. **Recommended.**
   - B: code spans and markers, where the live misses are; the other patterns stay.
   - C: nothing; record the limits.
   - What decides it: the misses counted here are code spans; the others show in the probe
     and would show in an adopter's docs; B leaves two readers of a fence and of a heading.
2. **The parse wins where it and today's patterns differ, and tables are read as GitHub
   reads them.** The parser's table rule is off today, so a table is one paragraph to it,
   and the review queue reads a table row by hand as one sentence. Recommended: turn the
   rule on, so a code span in a cell is read like any other. On this repository it took the
   parse from 529 to 593 milliseconds. Its effect on topic search is not tested and is the
   first thing its task measures.
3. **New findings are accepted as they are.** No flag and no grace period: the change log
   names them as a change of behaviour. Recommended, because each is a wrong sentence the
   tool already claims to catch.
4. **The parser's major version gets an upper bound.** The dependency is `markdown-it-py`,
   declared today with a lower bound and no upper one. Recommended: bound it below the next
   major version, with a test over the probe files that fails when a new version reads one
   differently.

## Design detail

### What exists

- `parse_markdown` in `src/irminsul/docgraph_index.py` is the one call to the parser, with
  the `commonmark` preset. `DocNode.tokens` and `GuidanceFile.tokens` each cache one parse,
  and `test_a_run_parses_each_doc_body_once` holds a run to one parse per body. Two callers
  parse a text that has no node: the heading anchors of a link's target in
  `src/irminsul/checks/links.py` and the section finder in `src/irminsul/parts.py`.
- Read from the parse today: `links_of`, `headings_of`, `prose_of`, `section_lines` and
  the `prose-file-reference` check.
- `markdown-it-py>=3.0` is in `pyproject.toml`. A search of `docs/decisions` and
  `docs/foundation` for the parser's name and for "CommonMark" finds nothing.

### What reads by hand

Counts from an inventory a research agent made on 2026-12-09 against commit `7542927`. They
were not counted again, and the list of sites is not reproduced here: each task finds its
readers again, and the test of the last task names what is left.

| Thing read | Hand readers |
| --- | --- |
| Fenced code | `FenceTracker` in `src/irminsul/fences.py`, 15 call sites in 14 files; ten or more readers of doc lines do not use it |
| Indented code | no hand reader recognises it |
| Code span | 9 patterns in 3 behaviours |
| Link | 4 files with a pattern of their own beside `links_of` |
| HTML comment | 11 hand readers |
| Heading and section | 9 hand readers, one of them `extract_section`, which feeds `graph.requirements` and `graph.tasks` |
| Paragraph and sentence | 5 hand splitters |
| Marker | 7 kinds read by 8 readers, in 3 combinations of skipping fences and masking code spans |

`docs/components/docgraph.md` says "Every consumer skips fenced code through one reader".
That is said of the consumers that skip fences.

### What the probe found

Each row is a small file run through the hand readers and the parser on 2026-12-09.

| Written in a doc | Today | With the layout |
| --- | --- | --- |
| A code span across a line break | `code_spans()` and three other patterns see no span, and pair the leftover backticks into stray ones; the review queue's sentence pattern sees it | one span |
| A backslash before each backtick | a span for the six hand readers probed | no span |
| A claim marker inside a code span | a reference for `claim-provenance` and for `context`; not for the anchors reader | an example |
| An anchor in a fenced block inside a quote | read as an anchor | an example |
| A claim or placeholder marker in an indented code block | a marker for four readers | an example |
| Three backticks indented four spaces | `FenceTracker` opens a fence and reads the lines after it as code | one line of indented code |
| A heading underlined with `===` or `---` | a heading for `headings_of`, none for five hand readers | a heading |
| A heading indented one to three spaces | a heading for `headings_of`, none for `extract_section` | a heading |
| `## Title ##` | `extract_section` names the section `Title ##` | `Title` |
| A `##` line inside a fenced block under `## Decision` | ends the section for the reader `diff-integrity` uses | inside the section |
| A comment after prose on a line | kept in the sentence the review queue shows | left out |
| The character U+2028 in a line | a line break for readers that split with `splitlines`, which number later lines one higher | no break |

### What the scan of this repository found

Run by the same agent over 79 files at commit `7542927`, counted by position:

- code spans: 34 the parser has and `code_spans()` misses, in 11 files, and 11 the other
  way in 5 (the count in the Problem section is by text and per file, on today's tree);
- 9 sentences in 6 files that the review queue shows with comment text in them;
- 7 link targets in 5 files that two patterns find where the parser has no link;
- 23 lines of tables that the parser reads as paragraph text and the sentence reader skips;
- one ignore comment on a line where the parser has no comment;
- one U+2028 in `BACKLOG.md`.

### The layout

- Built by one function from a body's tokens and held as `tokens` is, on the node and on a
  guidance file; a text with neither is parsed and laid out when asked about.
- It answers: the kind of each line (prose, fenced code, indented code, HTML block,
  heading, table); the inline items of a block with start and end as line and column of the
  source; the headings with level, text and slug, and the lines of a section; the
  paragraphs, and the sentences of each.
- Inline positions: the parser's inline tokens carry the lines of their block and no more.
  The probe wrapped five inline rules (code span, HTML, link, image, autolink) so each
  records the offsets it consumed, then mapped an offset to a line and column through the
  block's own lines.
- The docstring of `links_of` records a miss of today: a line break inside a code span is
  not counted, so a link after one reads a line early. Recorded positions close it.

### Not chosen

- Fixing each pattern where it is wrong: the readers stay as many as they are.
- A plugin for frontmatter: frontmatter is split off before the parse.
- A second parser: the one in use reads CommonMark and gives block positions.
- Finding an inline item by searching for its text: a repeated span resolves to the first.

### Entries of `BACKLOG.md` it bears on

`the-glossary-mask-misses-some-markdown`, `the-re-pin-and-the-checks-read-different-markers`,
`prose-beside-a-comment-marker-is-misread`, and the indented items of
`three-task-lists-are-not-read-as-written`.

### Not checked

- How many findings the change adds in this repository.
- The cost of building the layout.
- The table rule's effect on `prose_of` and topic search.
- A doc read at a git ref with carriage returns in it.
- The research agent's counts of hand readers.

## Requirements

### Requirement: A wrapped code span is one span
ID: a-wrapped-code-span-is-one-span
Provenance: code

Each reader of a doc's code spans SHALL report a span that crosses a line break as one
span, with the text CommonMark gives it, and SHALL report no span that CommonMark does not.

#### Scenario: A command across two lines
- **WHEN** a paragraph holds a code span that opens on one line with `irminsul check` and closes on the next after `--gone`
- **THEN** `inventory-drift` judges the flag `--gone` of that span, and no span is made of the text between that span and the next

### Requirement: A marker in code is an example
ID: a-marker-in-code-is-an-example
Provenance: code

A marker written inside a code span, a fenced block or an indented code block SHALL be read
as a marker by no reader.

#### Scenario: A claim marker shown in a code span
- **WHEN** a doc writes a claim marker for an id it does not declare inside a code span
- **THEN** `claim-provenance` reports nothing for it

#### Scenario: An anchor in a quoted fence
- **WHEN** a fenced block inside a block quote holds an anchor comment naming a file that does not exist
- **THEN** `claim-anchor` reports nothing for it

### Requirement: A heading is what the parse says
ID: a-heading-is-what-the-parse-says
Provenance: code

A section SHALL begin at a heading CommonMark recognises and end at the next heading of its
level or a higher one, for each reader of sections.

#### Scenario: A Decision under an underlined heading
- **WHEN** a decision record writes `Decision` on one line, `--------` on the next, and a paragraph under it
- **THEN** `adr-structure` does not report an empty Decision

#### Scenario: A fence shown in an indented code block
- **WHEN** a line indented four spaces opens with three backticks and a `## Requirements` heading follows
- **THEN** the requirements under that heading are read

### Requirement: An inline item knows its line
ID: an-inline-item-knows-its-line
Provenance: code

A finding about a code span, a comment or a link SHALL carry the line of the file the item
starts on.

#### Scenario: A link after a wrapped span
- **WHEN** a paragraph holds a code span across lines 3 and 4 and a broken link on line 5
- **THEN** `links/broken-link` reports line 5

### Requirement: No reader compiles its own Markdown pattern
ID: no-reader-compiles-its-own-markdown-pattern
Provenance: code

A test SHALL fail when a module other than the layout's holds a pattern for a fence, a code
span, an HTML comment or a heading line of a doc.

#### Scenario: A new pattern for a fence
- **WHEN** a check module gains a regular expression that matches three backticks at the start of a line
- **THEN** the test names the module

## Tasks

- [ ] `T1` Build the layout from the parse with inline positions, with the 99 probe files as its tests, and measure its cost and the findings it would add here. (req: an-inline-item-knows-its-line)
- [ ] `T2` Read code spans from the layout in each caller of `code_spans()` and in the glossary mask, the ignore comments and `retired-references`, and delete their patterns. (req: a-wrapped-code-span-is-one-span)
- [ ] `T3` Ask the layout whether a line is code at each call site of `FenceTracker`, and delete it. (req: a-marker-in-code-is-an-example)
- [ ] `T4` Read comments and the seven kinds of marker from the layout. (req: a-marker-in-code-is-an-example)
- [ ] `T5` Cut sections by the layout's headings in `extract_section` and the other hand readers of headings. (req: a-heading-is-what-the-parse-says)
- [ ] `T6` Split paragraphs and sentences from the layout, turn the table rule on after measuring topic search, and read links from `links_of` in the four files with their own patterns. (req: a-heading-is-what-the-parse-says)
- [ ] `T7` Widen the test that one module reads a fence to code spans, comments and heading lines, and bound the parser's major version. (req: no-reader-compiles-its-own-markdown-pattern)
