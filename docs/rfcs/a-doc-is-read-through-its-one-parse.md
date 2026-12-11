---
id: a-doc-is-read-through-its-one-parse
title: "A doc is read through its one parse"
status: draft
summary: Checks would read a doc's code spans, code blocks, comments, markers, headings and sections from the one Markdown parse the tool already makes, where hand-written line readers disagree with it; paragraphs and sentences stay as they are until measured.
describes: []
rfc_state: draft
affects:
  - docgraph
  - checks
  - anchors
  - context
  - init
  - change
  - new-list-regen
  - seed
weight: large
---

# A doc is read through its one parse

## Summary

Every check would see the code spans, code blocks, comments, markers and headings that GitHub
shows in a doc, because each would read them from the one Markdown parse the tool already
makes. A code span is text written between backticks and shown as code. Today hand-written
readers go through the same text line by line, and two of their misses are silent: a command
written across a line break is checked by no one, and an [RFC](../GLOSSARY.md#rfc)'s
requirements can vanish behind a line that only looks like the start of a code block.
Paragraphs and sentences, which feed the review queue, stay as they are. Nothing new is
installed. Prototyped on this repository, the readers that move add no finding and remove
none. Two decisions are open; four were answered on 2026-12-10.

## Problem

One paragraph of the adoption-record doc names four commands in code spans. The second,
`context --after-edit`, is written across a line break.

1. The parser reads the paragraph as a whole and finds all four commands.
2. The reader the code-span checks share goes line by line. On the second line it pairs the
   backtick that closes the wrapped command with the one that opens the next command.
3. So it checks two spans made of the words between commands, ", the MCP" and "tool and
   the", and none of the three commands that stand on that line.

Written the same way with a flag that does not exist, a command gets no finding today and
two findings when read from the parse. Across this repository's 78 Markdown files, 34 code
spans wrap over a line; the parse finds 54 spans the line reader misses, and the line reader
reports 19 spans the parse does not have.

The second miss loses text without a word. A line of three backticks indented four spaces is
one line of code to Markdown. The shared reader of code blocks takes it for the start of a
block and reads every line after it as code. Planted before the Requirements heading of an
implemented RFC here, it hid all 24 of its requirements and 27 of its tasks, and no check
reported anything.

Patching the patterns does not reach the Markdown standard. On 2026-12-10 the code-span reader
was changed to read a paragraph whole, and the change was withdrawn the same day: a backtick
the standard reads as plain text, such as an escaped one, paired with a later one and hid
every real span after it. Seven shapes of text showed it, and each would need one more
hand-written rule. The parser has all of them already.

## How it works

**One layout per doc.** Beside the parse, the tool keeps a layout of each doc: which lines are
code, where each code span and each comment starts and ends, and where each heading and its
section lie. It is built once from the parse and kept with it, as the parse is today.

**Readers ask the layout.** A check that skips code asks whether a line is code. A check that
judges names asks for the code spans. A marker, such as an anchor or an ignore comment, is
read from a comment the layout found, so a marker shown inside a code span or a code block is
an example to every reader. A section is cut at the headings the parse found.

**The rule is CommonMark**, the Markdown standard the parser follows and GitHub's rendering
is built on, with GitHub's tables. Where a pattern of today reads a doc differently, the
parse wins.

**Text with no doc behind it**, such as a doc as it was at the base of a change or a file a
fix is about to rewrite, goes through the same function when it is first asked about.

**Left out:** paragraphs and sentences until their effect is measured; the four hand-written
patterns for links, which can follow later; frontmatter, which is split off before the parse;
and the choice of `retired-references` to read code examples on purpose, which it keeps by
asking the layout for them.

## Cost and risk

- **Size.** Six or seven pull requests, one per kind of thing read. Each deletes the patterns
  it replaces; the first adds the layout.
- **New findings on upgrade.** In an adopter's docs, a wrapped command that names something
  gone is reported for the first time, and requirements a stray line hid are read and judged
  again. Both are true findings that were missed. This repository gets none from the readers
  prototyped; a few were not prototyped, and Design detail names them.
- **Positions.** The parser tells an item inside a paragraph only which paragraph it is in.
  The layout records where each item starts by wrapping five of the parser's rules through
  its public functions. A new major version could change those, and a test over 99 small
  probe files fails when one does.
- **Speed.** Parsing every doc body here takes about half a second. The table rule adds about
  6% to that, and the layout as prototyped about 18%: together about 1% of a full check run.
- **Tests.** Some tests pin what a pattern does where it differs from the standard; each is
  re-read and changed with its reader.

## Decisions

Two are open. Four were answered by the owner on 2026-12-10, and the two that waited on a
measurement have it.

1. **Open: the readers of paragraphs ask the layout which lines are code and which are
   comments.** Three readers cut a doc into sentences or blocks: the one behind the review
   queue, the one behind `duplicate-block`, and the one behind `seed`. Each skips code with
   the shared line-by-line reader of code blocks, and the review queue's also skips comments
   with a line-by-line tracker. This change otherwise deletes both.
   - A: they ask the layout that one question, and how they cut sentences and blocks stays as
     it is until paragraphs are measured. Both line readers are deleted. **Recommended.**
   - B: they keep the line readers until paragraphs move, and the test that allows one reader
     per construct names them as its exceptions.
   - What decides it: one reader per rule, against your word that paragraphs wait. Measured,
     A changes none of the 6,242 sentences of this repository, so the review queue reads the
     same, and the other two see every line as they do today.
2. **Open: a comment holds no code names, and only a comment holds a marker.** To the parse,
   a comment is one item and what is inside it is not Markdown. Two readings follow from
   that. A code span written inside a comment is no longer checked for names. A claim
   reference written in prose without the comment around it is no longer a marker.
   - A: follow the parse in both. **Recommended.**
   - B: keep both readings by matching patterns over a comment's text and over prose, which
     keeps two of the patterns this change deletes.
   - What decides it: a comment does not show on GitHub, so a name inside one misleads no
     reader of the page; the style guide and the decision record on claims write a claim
     marker in its comment form; on this repository neither reading changes a finding.
3. **Answered: the scope.** Code spans, comments and markers, code blocks, and headings and
   sections go through the parse. Paragraphs and sentences wait until they are measured.
4. **Answered: tables are read as GitHub reads them, once their effect on topic search is
   measured.** Measured: for 20 searches taken from headings and 12 from words in table cells,
   no top five changed. A phrase whose words sit in two cells of one row stops being an exact
   match; one of three such phrases moved a doc from first to second.
5. **Answered: new findings are accepted, once counted here.** Counted with the readers
   prototyped: none added and none removed, for each kind of thing read alone and all four
   together, with tables on and off.
6. **Answered: no upper bound on the parser's version.** A test over the probe files pins the
   positions the layout records, so a version that reads one differently fails it.

## Design detail

### What exists

- `parse_markdown` in `src/irminsul/docgraph_index.py` is the one call to the parser, with the
  `commonmark` preset. `DocNode.tokens` and `GuidanceFile.tokens` each cache one parse, and
  `test_a_run_parses_each_doc_body_once` holds a run to one parse per body. Two callers parse
  a text that has no node: the heading anchors of a link's target in
  `src/irminsul/checks/links.py` and the section finder in `src/irminsul/parts.py`.
- Read from the parse today: `links_of`, `headings_of`, `prose_of`, `section_lines` with
  `section_end`, and the `prose-file-reference` check. `body_lines` numbers a body's lines
  as the parser does.
- `markdown-it-py>=3.0` is in `pyproject.toml`. No doc under `docs/decisions` or
  `docs/foundation` names the parser or CommonMark; `irminsul context --topic commonmark`
  finds this RFC alone.
- `test_only_the_fences_module_reads_a_fence_itself` in `tests/test_fences.py` fails when a
  module other than `src/irminsul/fences.py` holds a fence pattern; T7 widens it.
- `docs/components/docgraph.md` says "Every consumer skips fenced code through one reader" and
  calls the docgraph component "the one reader of fences and marked regions". That is said of
  the consumers that skip fences; T7 rewrites both once T4 has moved every reader of a fence.

### What reads by hand, in this scope

Verified on 2026-12-10 against the tree this RFC was rewritten on: `FenceTracker` has 15 call
sites in 13 files (the earlier draft said 14). The other counts are from an inventory a
research agent made on 2026-12-09 against commit `7542927`, not counted again; each task
finds its readers again, and the test of T7 names what is left.

| Thing read | Hand readers |
| --- | --- |
| Fenced code | `FenceTracker` in `src/irminsul/fences.py`, 15 call sites in 13 files; ten or more readers of doc lines do not use it |
| Indented code | no hand reader recognises it |
| Code span | 9 patterns in 3 behaviours, `code_spans` and `mask_code_spans` among them |
| HTML comment | 11 hand readers, `CommentTracker` among them |
| Heading and section | 9 hand readers, one of them `extract_section`, which feeds `graph.requirements` and `graph.tasks` |
| Marker | 7 kinds read by 8 readers, in 3 combinations of skipping fences and masking code spans |

The readers each task moves, by module under `src/irminsul/`:

- **Code spans (T2):** `code_spans` in `checks/code_spans.py`, which `code-references`,
  `inventory-drift`, `rfc-structure`, `anchors --suggest` and `shipped_draft_evidence` read;
  the span patterns of `glossary.py`, `ignore_comments.py`, `init/placeholders.py` and
  `retired_references.py`.
- **Comments and markers (T3):** in `anchors.py`, `parse_anchors`, `_claim_marker_line`, the
  re-pin's `_with_markers` and `without_pins`; the claim references of `claim-provenance` and
  of `_claim_decisions` in `context.py`; `_scan` in `checks/ignore_comments.py`;
  `placeholder_lines`; `find_region` in `marked_region.py`; `_markers` in `parts.py`; and the
  comment patterns of `glossary.py`, `checks/sections.py`, `checks/boundary.py`,
  `retired_references.py` and `context.py`. `mask_code_spans` is deleted, and the paragraph of
  `docs/components/checks.md` on `claim-provenance`, which names the indented block and the
  wrapped span as gaps, is rewritten.
- **Code blocks (T4):** every call site of `FenceTracker`, `schema-leak` asking the layout
  for a block's info string; under decision 1, the three readers of paragraphs in
  `sentences.py`, `checks/duplicate_block.py` and `seed/command.py`. `FenceTracker` and
  `CommentTracker` are deleted.
- **Headings and sections (T5):** `extract_section`, its two hint patterns and the
  requirement and scenario heading patterns of `parse_requirements` in `docgraph_index.py`;
  `_answered` in `checks/boundary.py`; the `## Decision` cut of
  `diff-integrity`; the required headings of `agents-manifest`; the entry headings and the
  heading mask of `glossary.py`; `_first_substantive_block` in `context.py`; `_promotion_fix`
  in `change/finalize.py`. `append_section` in `checks/rfc_follow_through.py` keeps its guard
  over raw lines, for the reason its docstring gives: a heading inside an unclosed fence would
  otherwise be appended again on every run.

### What the probe found

Each row is a small file run through the hand readers and the parser on 2026-12-09, except
where it says it was measured again on 2026-12-10.

| Written in a doc | Today | With the layout |
| --- | --- | --- |
| A code span across a line break | `code_spans()` sees no span and pairs the leftover backticks into stray ones (measured again) | one span |
| A backslash before each backtick | a span for the six hand readers probed | no span |
| A claim marker inside a code span | a reference for `_claim_decisions`; `claim-provenance` reads it as an example since pull request #65 | an example |
| An anchor in a fenced block inside a quote | read as an anchor | an example |
| A claim or placeholder marker in an indented code block | a marker for four readers | an example |
| Three backticks indented four spaces | `FenceTracker` opens a fence and reads the lines after it as code (measured again) | one line of indented code |
| A heading underlined with `===` or `---` | a heading for `headings_of`, none for five hand readers | a heading |
| A heading indented one to three spaces | a heading for `headings_of`, none for `extract_section` | a heading |
| `## Title ##` | `extract_section` names the section `Title ##` | `Title` |
| A `##` line inside a fenced block under `## Decision` | ends the section for the reader `diff-integrity` uses | inside the section |
| The character U+2028 in a line | a line break for readers that split with `splitlines`, which number later lines one higher (measured again) | no break |

### Measured on 2026-12-10

Throwaway scripts, not committed, swapped each kind of reader for one that reads the parse and
ran `irminsul check --format json` before and after, on `main` at `1231110` with this branch
merged.

- **Findings.** None added and none removed, for code spans, comments and markers, code
  blocks, and headings and sections, each alone and all four together, with the table rule on
  and off. The readers moved were `code_spans`, the glossary mask's code, comment and fence
  parts, `parse_anchors`, `_claim_marker_line`, the claim references of `claim-provenance`,
  the ignore-comment scan, `placeholder_lines`, `find_region`, the part markers,
  `schema-leak`'s fence, `extract_section` and `_answered`.
- **What the moved readers read differently here.** Code spans in 4 files the span checks
  read: 12 spans newly read and 6 stray ones gone. The glossary mask: 36 lines in 12 docs.
  Every other moved reader read this repository as it does today, and `FenceTracker` and the
  parse agree on every line of the docs tree, `README.md`, `AGENTS.md` and `CHANGELOG.md`.
- **The planted cases** show the moved readers are live. In
  `docs/components/adoption-record.md`, `irminsul check` and `--no-such-flag` in one code span
  over two lines gave no finding today and `code-references/unknown-option` and
  `inventory-drift/unknown-mention` from the parse, on the line the span opens. An indented line of three backticks before `## Requirements` of
  `every-warning-hint-has-an-answer` left the graph no requirements and no tasks today, and
  24 and 27 from the parse, with no finding either way.
- **Spans over the whole tree**, the docs and the four Markdown files at the root, 78 files:
  the parse finds 54 spans `code_spans()` does not, in 11 files, and `code_spans()` reports 19
  the parse does not, in 6; 34 spans wrap over a line. They are counted by text, because the
  one U+2028 in `BACKLOG.md` makes a line reader number 1,410 later spans one line higher
  than the parse does.
- **Topic search with the table rule.** Ten docs hold tables and their `prose_of` changes.
  The ranking of `_pending_for_topic` was compared for 20 queries that are headings here and
  12 that are words in table cells: no order changed. Three phrases built across two cells of
  one row of the config doc's table, as `paths.test_roots test directories`, each stopped
  being an exact phrase in that doc, and one of the three reordered its matches.
- **Sentences.** With the sentence splitter asking the parse which lines are code and which
  begin inside a comment, and every rule of its own kept, none of the 6,242 sentences of the
  77 files above changed.
- **Speed**, the 74 doc bodies parsed 30 times, interleaved, median: 498 ms today, 528 ms with
  the table rule, 521 ms with recorded positions, 590 ms with the prototype layout built. A
  full `irminsul check` here takes about 9 seconds.
- **Positions**, recorded through the public rule functions: every one of the 9,471 code spans
  and 738 comments of the 78 files located at its opening backtick or `<!--`, none
  unlocated, on `markdown-it-py` 3.0.0 and 4.2.0.

### The layout

- Built by one function from a body's tokens and the parse's environment, and held as `tokens`
  is, on the node and on a guidance file; a text with neither is parsed and laid out when
  asked about.
- It answers: the kind of each line (prose, fenced code with its info string and marker
  lines, indented code, HTML block, heading, table, reference definition); each code span and
  comment with start and end as line and column of the source; each heading with level, text,
  slug and the lines of its section.
- **Inline positions.** The parser's inline tokens carry the lines of their block and no more.
  The layout's parser wraps the five inline rules `backticks`, `html_inline`, `link`, `image`
  and `autolink` through the public `md.inline.ruler.at`, calling the public functions
  `backtick`, `html_inline`, `link`, `image` and `autolink` of `markdown_it.rules_inline`, so
  each token a rule pushes records the source offsets it consumed. Nothing reaches into
  `ruler.__rules__`. An offset maps to a line through the line breaks before it in the block's
  content, and to a column through where that content line ends in the source line, since a
  quote marker or a list indent comes before it.
- **Reference definitions** leave no token: the parse records them only in its environment,
  `env["references"]`, each with its `href`, `title` and `map`, the lines it stands on, on
  3.0.0 and 4.2.0 alike. `parse_markdown` passes no environment today, so they are discarded.
  The layout keeps them, so the kind of every line is known; the link patterns are their
  first reader when links move.
- `links_of` takes a link's line from its recorded position. Its docstring records today's
  miss, a line break inside a code span that is not counted, which this closes.
- A code span's text is CommonMark's: a line break inside it reads as a space. A comment is an
  `html_inline` token that opens with `<!--`, or a `<!-- ... -->` inside an HTML block, an
  unclosed one running to the block's end.
- A line ends at a line feed or a carriage return, as the parser and git count, which
  `body_lines` already follows; `splitlines` also breaks at U+2028 and a few other characters.
- Under decision 2, `code_spans` loses `skip_comments` and `CommentTracker` goes, and a claim
  reference is read only from a comment.
- The re-pin reads the markers of the body's layout, the ones the checks read, and rewrites
  each in place at its recorded position rather than splitting and rejoining the file's lines.

### Left out, and why

- **Paragraphs and sentences**: `prose_sentences`, the block splitter of `duplicate-block`,
  `_sections` of `seed`, `_paragraphs` in `context.py`, `_first_paragraph` in
  `change/finalize.py`, and the span, comment and link patterns of `listing/review.py`, which
  read sentences. The owner's decision of 2026-12-10 keeps them until measured; decision 1
  moves only their question of which lines are code or comments.
- **Links**: `_LINK_RE`, `_REFERENCE_LINK_RE`, `_REFERENCE_DEFINITION_RE` and `_ADDRESS_RE`
  in `glossary.py`, the link patterns of `retired_references.py`, `_INLINE_LINK_RE` of
  `diff-integrity` and `_LINK_RE` of `listing/review.py`. The commonmark preset reads neither
  footnotes nor bare `www.` addresses, so the glossary's address mask stays a pattern either
  way.
- **Frontmatter**, which is split off before the parse.

### Not chosen

- Fixing each pattern where it is wrong: tried for code spans on 2026-12-10 in `1725f5d` and
  withdrawn in `2524a7a`, both on `main`.
- A plugin for frontmatter: frontmatter is split off before the parse.
- A second parser: the one in use reads CommonMark and gives block positions.
- Finding an inline item by searching for its text: a repeated span resolves to the first.
- Wrapping the rules through `ruler.__rules__`, as the research probe did: the public rule
  functions record the same positions.
- An upper bound on `markdown-it-py`: the owner chose a pinning test instead.

### Entries of `BACKLOG.md` it closes

- `a-code-span-that-wraps-over-a-line-is-read-by-no-hand-reader`, by T2 and T3.
- `an-indented-code-block-is-read-as-prose-by-the-marker-readers`, by T3 and T4.
- `the-re-pin-and-the-checks-read-different-markers`, by T3: a marker in the frontmatter is
  not the body's, a fence opened in the frontmatter does not reach the body's parse, a marker
  after a code span that opens one is read as the parse reads it, and a rewrite in place
  leaves a U+2028 in a value where it was. Each of the four cases is a test of T3; none is
  run yet.

It bears on two more. `the-glossary-mask-misses-some-markdown` loses its indented code block,
its two code-span cases and its headings to T2, T4 and T5; its link, definition, footnote and
address cases wait for the link patterns. `three-task-lists-are-not-read-as-written` loses
its first case to T5, a `## Tasks` heading with a comment after it on its line, since a
heading's slug is that of its rendered text; the indented item and the repeated id are not
headings.

### Not checked

- The research inventory's counts of hand readers, apart from `FenceTracker`'s call sites.
- The probe rows not marked as measured again.
- The effect on this repository of the readers not prototyped: the `## Decision` cut of
  `diff-integrity`, the required headings of `agents-manifest`, the glossary's entry headings
  and heading mask, the requirement and scenario headings, `_promotion_fix`, the readers in
  `context.py`, `retired-references` and the re-pin.
- The cost of the layout once it is written for real, not as a prototype.
- A doc read at a git ref with carriage returns in it.

## Requirements

### Requirement: An inline item knows its line
ID: an-inline-item-knows-its-line
Provenance: code

A finding about a code span, a comment or a link SHALL carry the line of the file the item
starts on.

#### Scenario: A link after a wrapped span
- **WHEN** a paragraph holds a code span across lines 3 and 4 and a broken link on line 5
- **THEN** `links/broken-link` reports line 5

### Requirement: A wrapped code span is one span
ID: a-wrapped-code-span-is-one-span
Provenance: code

Each reader of a doc's code spans SHALL report a span that crosses a line break as one span,
with the text CommonMark gives it, and SHALL report no span that CommonMark does not.

#### Scenario: A command across two lines
- **WHEN** a paragraph holds a code span that opens on one line with `irminsul check` and closes on the next after `--gone`
- **THEN** `inventory-drift` judges the flag `--gone` of that span on the line it opens on, and no span is made of the text between that span and the next

### Requirement: A marker is a comment the parse found
ID: a-marker-is-a-comment-the-parse-found
Provenance: code

Every reader of markers, the re-pin included, SHALL read a marker only from an HTML comment
that the parse of a doc's body finds.

#### Scenario: A claim marker in an indented code block
- **WHEN** a doc writes a claim marker for an id it does not declare on a line indented four spaces after a blank line
- **THEN** `claim-provenance` reports nothing for it

#### Scenario: An anchor in a quoted fence
- **WHEN** a fenced block inside a block quote holds an anchor comment naming a file that does not exist
- **THEN** `claim-anchor` reports nothing for it

#### Scenario: An anchor in the frontmatter
- **WHEN** a doc's `summary` holds an anchor marker
- **THEN** `irminsul anchors --re-pin` writes no pin into it and the frontmatter still parses

### Requirement: A line is code when CommonMark reads it as code
ID: a-line-is-code-when-commonmark-reads-it-as-code
Provenance: code

Each reader that skips code SHALL skip the lines CommonMark reads as a fenced or an indented
code block, and no other line.

#### Scenario: A fence shown in an indented code block
- **WHEN** a line indented four spaces opens with three backticks and a `## Requirements` heading follows
- **THEN** the requirements under that heading are read

### Requirement: A heading is what the parse says
ID: a-heading-is-what-the-parse-says
Provenance: code

A section SHALL begin at a heading CommonMark recognises, named by the slug of its rendered
text, and end at the next heading of its level or a higher one, for each reader of sections.

#### Scenario: A Decision under an underlined heading
- **WHEN** a decision record writes `Decision` on one line, `--------` on the next, and a paragraph under it
- **THEN** `adr-structure` does not report an empty Decision

#### Scenario: A comment after a Tasks heading
- **WHEN** an RFC's `## Tasks` heading has an HTML comment after it on its line
- **THEN** the items under that heading are read as its tasks

### Requirement: A table is read as GitHub reads it
ID: a-table-is-read-as-github-reads-it
Provenance: code

The parse SHALL read a GitHub table as a table, so each cell is prose of its own and the row
of dashes under the header is no prose.

#### Scenario: Topic search over a table
- **WHEN** a doc holds a table of two columns
- **THEN** `prose_of` gives each cell as its own text and nothing for the row of dashes

### Requirement: No reader compiles its own Markdown pattern
ID: no-reader-compiles-its-own-markdown-pattern
Provenance: code

A test SHALL fail when a module other than the layout's holds a pattern for a fence, a code
span, an HTML comment or a heading line of a doc, apart from the readers of sentences the
test names until they move.

#### Scenario: A new pattern for a fence
- **WHEN** a check module gains a regular expression that matches three backticks at the start of a line
- **THEN** the test names the module

## Tasks

- [ ] `T1` Build the layout from the parse with its environment and with inline positions recorded through the public rule functions, test it over the 99 probe files with their positions pinned, take each link's line from its position, and measure its cost. (req: an-inline-item-knows-its-line)
- [ ] `T2` Read code spans from the layout in `code_spans` and its callers and in the span patterns of the glossary mask, the ignore comments, the placeholders and `retired-references`, and delete those patterns. (req: a-wrapped-code-span-is-one-span)
- [ ] `T3` Read comments and the seven kinds of marker from the layout, the re-pin included, delete `mask_code_spans`, and turn each case of `the-re-pin-and-the-checks-read-different-markers` into a test. (req: a-marker-is-a-comment-the-parse-found)
- [ ] `T4` Ask the layout whether a line is code at every call site of `FenceTracker`, and delete it and `CommentTracker`. (req: a-line-is-code-when-commonmark-reads-it-as-code)
- [ ] `T5` Cut sections by the layout's headings in `extract_section` and the other hand readers of headings. (req: a-heading-is-what-the-parse-says)
- [ ] `T6` Turn the parser's table rule on. (req: a-table-is-read-as-github-reads-it)
- [ ] `T7` Widen the test that one module reads a fence to code spans, comments and heading lines, and rewrite what `docs/components/docgraph.md` says of the one reader of fences. (req: no-reader-compiles-its-own-markdown-pattern)
