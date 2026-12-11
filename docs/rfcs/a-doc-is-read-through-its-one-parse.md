---
id: a-doc-is-read-through-its-one-parse
title: "A doc is read through its one parse"
status: stable
describes: []
rfc_state: implemented
affects:
  - docgraph
  - checks
  - anchors
  - context
  - init
  - change
  - new-list-regen
  - seed
  - cli
resolved_by: docs/decisions/a-docs-markdown-is-read-through-one-commonmark-parse.md
summary: Checks would read a doc's code spans, code blocks, comments, markers, headings and sections from the one Markdown parse the tool already makes, where hand-written line readers disagree with it; how paragraphs are cut into sentences stays as it is until measured.
required_updates: []
weight: large
---

# A doc is read through its one parse

## Summary

Every check would read a doc's code spans, code blocks, comments, markers and headings as the
Markdown standard reads them, from the one parse the tool already makes. Today hand-written
readers go line by line and miss two things without a word: a command in backticks written
across a line break, and an [RFC](../GLOSSARY.md#rfc)'s requirements hidden behind a line
that only looks like the start of a code block. Where a sentence ends stays as it is. Nothing
new is installed, and the readers prototyped here change no finding. Nine decisions,
answered.

## Problem

One paragraph of the adoption-record doc names four commands, each in backticks. The second,
`context --after-edit`, runs across a line break.

1. The parser reads the paragraph whole and finds all four.
2. The shared reader of code spans goes line by line, so on the second line it pairs the
   backtick that closes that command with the one that opens the next.
3. It checks ", the MCP" and "tool and the", and none of the three commands on that line.

Written that way with a flag that does not exist, a command gets no finding today and two from
the parse. Before this rewrite, 34 code spans wrapped over a line in the docs and four root
files.

The second miss hides whole sections. Indented four spaces, a line of three backticks is code,
prose, or a block that ends with its list item, never more; the shared reader of code blocks
reads every line after it as code. Planted above an implemented RFC's Requirements heading
here, it hid all 24 requirements and 27 tasks, and no check said so.

Patching the patterns does not reach the standard: a code-span reader that took a paragraph
whole, withdrawn on 2026-12-10, let one stray backtick hide every real span after it in seven
shapes of text, listed under Design detail. The parser handles all seven.

## How it works

**One layout per doc**, built once from the parse and kept with it: which lines are code,
where each code span and comment starts and ends, and where each heading and its section lie.

**Readers ask the layout.** A check that skips code asks whether a line is code; one that
judges names asks for the code spans; a marker, such as an anchor or an ignore comment, is
read from a comment the layout found; a section is cut at the parsed headings. The rule is
CommonMark, on which GitHub's rendering is built, with GitHub's tables.

**Links feel it twice:** a link after a wrapped code span is reported on its true line, and
the layout keeps reference definitions, though nothing here reads them yet.

**Left out:** where sentences and blocks end, until measured; the hand-written link patterns;
frontmatter.

## Cost and risk

- **Size.** Seven pull requests, each deleting the patterns it replaces.
- **Adopters gain findings**: a wrapped command naming something gone, and requirements a
  stray line hid.
- **Adopters lose some waivers.** An ignore comment or anchor the standard reads as code, as
  one indented four spaces after a blank line or one in a fence inside a quote, stops working,
  and so does a part marker written bare in Markdown prose; this repository has none. Decisions
  2, 3 and 5 say what else changes in what is read.
- **The parser's version.** Positions come from wrapping five of the parser's rules through
  its public functions, and a test fails if a version changes them. The floor rises from 3.0
  to 4.0, since 3.0 reads a mid-line comment that holds `--` as text; Irminsul then cannot be
  installed beside a package that holds the parser below 4.0.
- **Speed.** The table rule and the prototype layout together add under 2% to a check run.

## Decisions

The owner accepted the proposal on 2026-12-11, with each of decisions 1 to 5 as it was
recommended; decisions 6 to 9 were answered on 2026-12-10. The evidence is under Decisions in
full.

1. **Answered, A: the readers of paragraphs ask the layout which lines are code and
   comments.** The splitters behind the review queue, `duplicate-block` and `seed` keep their
   own rules for where a sentence or block ends, and the two hand-written line readers are
   deleted. Here no sentence changes; in an adopter's docs, a sentence inside indented code
   leaves the review queue, and a stray indented line of backticks stops hiding the sentences
   after it.
2. **Answered, A: only a comment holds a marker.** A claim reference written bare in prose no
   longer counts. The style guide, the decision record on claims and the component template
   write only the comment form, one reader already accepted only it, and no bare reference
   exists here.
3. **Answered, B: code names inside a comment are still checked.** The comment's text is
   parsed with the same parser, so `code-references` and `inventory-drift` keep today's
   findings and no hand pattern returns. An agent reads the raw file, where comments show.
4. **Answered, A: the parser's lowest version is 4.0**, so a mid-line comment that holds `--`
   is a comment wherever Irminsul runs. The lock already installs 4.2. The cost: Irminsul
   cannot be installed beside a package that holds the parser below 4.0, as `myst-parser`
   before version 5 does.
5. **Answered, A: an ignore comment above an indented code block covers the whole block**, as
   one above a fenced block does, where today it covers the first line. This widens the rule
   decided for fenced blocks. No doc here holds an indented code block.
6. **Answered: the scope**: code spans, comments and markers, code blocks, headings and
   sections; paragraphs and sentences wait.
7. **Answered: tables are read as GitHub reads them.** Measured: no top five changed in 32
   topic searches.
8. **Answered: new findings are accepted.** Counted: none for the readers prototyped; each
   task counts its own before it lands.
9. **Answered: no upper bound on the parser.** A test over the probe files pins positions.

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
- `markdown-it-py>=3.0` is in `pyproject.toml`, and `uv.lock` resolves 4.2.0, which is what CI
  installs. That dependency list is evidence of the `checks-are-deterministic` claim of
  `docs/foundation/enforcement.md`, so raising the floor asks that claim again. No doc under
  `docs/decisions` or `docs/foundation` names the parser or CommonMark; `irminsul context
  --topic commonmark` finds this RFC alone.
- `test_only_the_fences_module_reads_a_fence_itself` in `tests/test_fences.py` fails when a
  module other than `src/irminsul/fences.py` holds a fence pattern; T7 widens it.
- `docs/components/docgraph.md` says "Every consumer skips fenced code through one reader" and
  calls the docgraph component "the one reader of fences and marked regions". That is said of
  the consumers that skip fences; T7 rewrites both once T4 has moved every reader of a fence.

### What reads by hand, in this scope

Verified on 2026-12-10: `FenceTracker` has 15 call sites in 13 files (the earlier draft said
14). The other counts are from an inventory a research agent made on 2026-12-09 against
commit `7542927`, not counted again; each task finds its readers again, and the test of T7
names what is left.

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
  `retired_references.py`. The review queue's `_SPAN_RE` and `_CODE_OR_COMMENT_RE` in
  `listing/review.py` read sentences and stay.
- **Comments and markers (T3):** in `anchors.py`, `parse_anchors`, `_claim_marker_line`, the
  re-pin's `_with_markers` and `without_pins`; the claim references of `claim-provenance` and
  of `_claim_decisions` in `context.py`; `_scan` in `checks/ignore_comments.py`;
  `placeholder_lines`; `find_region` in `marked_region.py`; `_markers` in `parts.py`; and the
  comment patterns of `glossary.py`, `checks/sections.py`, `checks/boundary.py`,
  `retired_references.py` and `context.py`. `mask_code_spans` is deleted. In a Markdown file
  `_markers` reads `irminsul:part` and `irminsul:end` only from a comment, so a bare one in
  prose stops counting: the 228 Markdown files git tracks hold 11 mentions of `irminsul:part`,
  every one in a code span, and no part marker, bare or in a comment. The sentence of
  `docs/components/anchors.md` that says "A marker is plain text" is rewritten for Markdown,
  with the explanation and the paragraph on `claim-provenance` named under Decisions in full.
- **Code blocks (T4):** every call site of `FenceTracker`, `schema-leak` asking the layout
  for a block's info string, and the three readers of paragraphs in `sentences.py`,
  `checks/duplicate_block.py` and `seed/command.py`, which ask only which lines are code and
  comments. `FenceTracker` and `CommentTracker` are deleted. `_scan` covers an indented code
  block by the rule `every-warning-hint-has-an-answer#fenced-lines-ignorable` gives a fenced
  one. When T4 lands, the layout's module joins the `governs:` of
  `a-docs-markdown-is-read-through-one-commonmark-parse` and `src/irminsul/fences.py` leaves
  it.
- **Headings and sections (T5):** `extract_section`, its two hint patterns and the
  requirement and scenario heading patterns of `parse_requirements` in `docgraph_index.py`;
  `_answered` in `checks/boundary.py`; the `## Decision` cut of `diff-integrity`; the
  required headings of `agents-manifest`; the entry headings and the heading mask of
  `glossary.py`; `_first_substantive_block` in `context.py`; `_promotion_fix` in
  `change/finalize.py`. `append_section` in `checks/rfc_follow_through.py` keeps its guard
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
| Three backticks indented four spaces | `FenceTracker` opens a fence and reads the lines after it as code (measured again) | after a blank line at the left margin, one line of indented code; after a line of prose, text of that paragraph; inside a list item, a fence that ends with the item; never past the item, so a heading at the left margin stays a heading (measured again) |
| A heading underlined with `===` or `---` | a heading for `headings_of`, none for five hand readers | a heading |
| A heading indented one to three spaces | a heading for `headings_of`, none for `extract_section` | a heading |
| `## Title ##` | `extract_section` names the section `Title ##` | `Title` |
| A `##` line inside a fenced block under `## Decision` | ends the section for the reader `diff-integrity` uses | inside the section |
| The character U+2028 in a line | a line break for readers that split with `splitlines`, which number later lines one higher (measured again) | no break |

### Measured on 2026-12-10

Throwaway scripts, not committed, swapped each kind of reader for one that reads the parse and
ran `irminsul check --format json` before and after. Unless a bullet names another tree, the
tree is `31fbe4b`, this branch with `main` at `1231110` merged and before this rewrite.

- **Findings.** None added and none removed, for code spans, comments and markers, code
  blocks, and headings and sections, each alone and all four together, and all four together
  again with the table rule on.
- **What was prototyped:** `code_spans`; the glossary mask's code, comment and fence parts;
  `parse_anchors`; the claim references of `claim-provenance`; the ignore-comment scan;
  `placeholder_lines`; `find_region`; the part markers; `schema-leak`'s fence;
  `extract_section`; and `_answered`. `_claim_marker_line` was swapped but never called,
  since no claim pin is stale here. The rest of the readers listed above were not
  prototyped; Not checked names them.
- **What the prototyped readers read differently.** Code spans in 4 files the span checks
  read: 12 spans newly read and 6 stray ones gone. The glossary mask: 36 lines in 12 docs.
  Every other prototyped reader read this repository as it does today, and `FenceTracker`
  and the parse agree on every line of the 74 docs, `README.md`, `AGENTS.md` and
  `CHANGELOG.md`.
- **The planted cases** show the readers are live. In
  `docs/components/adoption-record.md`, `irminsul check` and `--no-such-flag` in one code span
  over two lines gave no finding today and `code-references/unknown-option` and
  `inventory-drift/unknown-mention` from the parse, on the line the span opens. An indented
  line of three backticks after a blank line, right after the list that ends the Design
  detail of `every-warning-hint-has-an-answer` and before its `## Requirements`, left the
  graph no requirements and no tasks today, and 24 and 27 from the parse, which reads the
  line as an empty fence inside the last list item; no finding either way.
- **Spans over 78 files**, the 74 docs and four of the five Markdown files at the root
  (`CLAUDE.md` aside), of the 227 Markdown files git tracks: the parse finds 54 spans
  `code_spans()` does not, in 11 files, and `code_spans()` reports 19 the parse does not, in
  6; 34 spans wrap over a line, 35 on `b3c763d` by the second review's count, since this RFC
  wraps one. They are counted by text, because the one U+2028 in `BACKLOG.md` makes a line
  reader number 1,410 later spans one line higher than the parse.
- **Topic search with the table rule.** Ten docs hold tables and their `prose_of` changes.
  The ranking of `_pending_for_topic` was compared for 20 queries that are headings here and
  12 that are words in table cells: no order changed. Three phrases built across two cells of
  one row of the config doc's table, as `paths.test_roots test directories`, each stopped
  being an exact phrase in that doc, and one of the three moved it from first to second. The
  review of this draft found that on `adda2b2`, where this RFC quotes that phrase, the config
  doc falls to third.
- **Sentences.** With the sentence splitter asking the parse which lines are code and which
  begin inside a comment, and every rule of its own kept, none of the 6,242 sentences of the
  74 docs, `README.md`, `AGENTS.md` and `CHANGELOG.md` changed. `duplicate-block` and `seed`
  skip only code, on whose lines `FenceTracker` and the parse agree, so they read the same.
- **Speed**, the 74 doc bodies parsed 30 times, interleaved, median: 498 ms today, 528 ms with
  the table rule, 521 ms with recorded positions, 590 ms with the prototype layout built. A
  second run, by the review of this draft, gave the layout a median 25% above today's. A
  full `irminsul check` here takes about 9 seconds.
- **Positions**, recorded through the public rule functions, on `adda2b2`: every one of the
  9,634 code spans and 738 comments of the same 78 files located at its opening backtick or
  `<!--`, none unlocated, on `markdown-it-py` 3.0.0, 4.0.0, 4.2.0 and 4.3.0.

### Decisions in full

- **1.** Requirement `a-line-is-code-when-commonmark-reads-it-as-code` covers the three
  readers of paragraphs. Where a sentence or a block ends is decided as today; the answer
  changes only which lines they read, which is how it squares with paragraphs staying out.
- **2.** `_claim_marker_line` in `src/irminsul/anchors.py` matches only
  `<!-- claim:<id> -->`, while `_validate_body_claim_refs` in
  `src/irminsul/checks/claim_provenance.py` matches `claim:<id>` anywhere outside code. The
  style guide, `authority-follows-the-kind-of-claim` and
  `src/irminsul/new/templates/component.md.j2` write the comment form. No bare reference
  exists here: the prototype that read claim references only from comments read the same.
  The explanation of `claim-provenance/unknown-claim-ref` in
  `claim_provenance.py`, which says "A `claim:<id>` marker", and the paragraph of
  `docs/components/checks.md` on that code, which names the indented block and the wrapped
  span as gaps, are rewritten.
- **3.** `code-references` and `inventory-drift` call `code_spans` without `skip_comments`, so
  they read spans inside comments today; `anchors --suggest` in `src/irminsul/cli.py` calls
  it with `skip_comments=True` and skips them, which stays as it is. The docstring of
  `code_spans` gives the reason for that skip: "what a scaffold's guiding comment shows is not
  something the doc names". The guiding comment of `src/irminsul/new/templates/component.md.j2`
  names Irminsul's commands and an example `Class.method`; the second review found that
  scaffolding a component raises no finding about the names in that comment (it raises two
  others, a missing summary and an unfilled scope section), so reading names inside comments
  keeps today's findings. A comment's inner text is parsed by the same function and its spans
  are located from the comment's start; `skip_comments` is answered from the layout once
  `CommentTracker` goes.
- **4.** An inline comment that holds `--`, as
  `Text <!-- irminsul:ignore x reason="the --diff flag" --> more`, is `html_inline` on 4.0.0,
  4.1.0, 4.2.0 and 4.3.0 and plain text on 3.0.0; the same comment alone on its line is an HTML
  block on all of them. 4.0.0 requires Python 3.10, below this project's 3.12, and the same
  `mdurl` as 3.0.0. The first review found that none of the 99 probe files reads differently on
  3.0.0 and 4.2.0, so no probe today would catch the difference. The second review found the
  floor's cost: with `markdown-it-py>=4.0`, `uv pip compile` finds no solution beside
  `myst-parser<5`, and `myst-parser` 5.2.0 resolves with markdown-it-py 4.3.0. Not re-run
  here.
- **5.** Today `_scan` reads an indented code block's lines as prose, so a standalone ignore
  comment directly above one covers its first line. Once T4 reads those lines as code, the
  comment would cover none of them, because only a fence's opening line hands a waiting
  comment on to the block; and since a waiting comment passes over code lines, it would land
  on the first prose line after the block (`src/irminsul/checks/ignore_comments.py`,
  `_scan`), which T4 must not ship. `every-warning-hint-has-an-answer#fenced-lines-ignorable`,
  an implemented requirement, speaks of fenced blocks only, and the rule chosen widens it to
  an indented block. No doc here holds an indented code block: `FenceTracker` and the parse
  agree on every line, so no comment here stands above one.
- **7.** Answered with the topic-search measurement above.
- **8.** Answered with the findings measurement above; a reader not prototyped is counted by
  the task that moves it, before it lands.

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
- The re-pin reads the markers of the body's layout, the ones the checks read, and rewrites
  each in place at its recorded position rather than splitting and rejoining the file's lines.
- The probe files are 99 small Markdown files in a scratch directory today. T1 makes them
  fixtures under `tests/fixtures/` and adds what they lack: the inline comment that holds
  `--`, and the seven shapes that broke the withdrawn paragraph reader of code spans, each
  with a real span after it that must still be read:
  1. an escaped backtick;
  2. an unclosed double backtick;
  3. a block quote of two paragraphs;
  4. a heading underlined with `===` or `---`;
  5. a `***` thematic break;
  6. an HTML block, such as `<details>`;
  7. a multi-line comment that holds one stray backtick.
- The test of T7 holds module-level regular expressions: it fails when one outside the
  layout's module matches, whole, a sample fence line, a sample code span or a sample heading
  line, and does not also match, whole, a sample of plain prose. The control leaves out a
  pattern that matches anything, as `_TRAILER_RE` in `checks/acknowledgement.py` and
  `_SEGMENT_RE` in `parts.py` do. The second review counted 104 module-level patterns and
  found two more that match a sample and stay, which the test names with their reason:
  `_MARKDOWN_DECORATION_RE` in `checks/sections.py` matches the line of a fence because it
  strips decoration characters from a section's text to see whether anything is left, and
  reads no structure; `_TASK_ID_RE` in `docgraph_index.py` matches a code span because a
  task's id is written as one inside a task item, and task items are list items this change
  leaves out. A comment pattern is not in the test, because the marker patterns that stay,
  such as `ANCHOR_RE` in `anchors.py`, `_COMMENT_RE` in `checks/ignore_comments.py` and
  `_MARKER_RE` in `init/placeholders.py`, hold `<!--` and match inside a comment's text; the
  scenarios of `a-marker-is-a-comment-the-parse-found` hold comments instead. A string test,
  such as `startswith("<!--")` or `text.find("\n## ")`, escapes such a test and is left to
  review.

### Left out, and why

- **Paragraphs and sentences**: where `prose_sentences`, the block splitter of
  `duplicate-block` and `_sections` of `seed` end a sentence or block; `_paragraphs` in
  `context.py`; `_first_paragraph` in `change/finalize.py`; and the span, comment and link
  patterns of `listing/review.py`, which read sentences. The owner's decision of 2026-12-10
  keeps them until measured; decision 1 moves only which lines the first three read.
- **Links**: `_LINK_RE`, `_REFERENCE_LINK_RE`, `_REFERENCE_DEFINITION_RE` and `_ADDRESS_RE`
  in `glossary.py`, the link patterns of `retired_references.py`, `_INLINE_LINK_RE` of
  `diff-integrity` and `_LINK_RE` of `listing/review.py`. The commonmark preset reads neither
  footnotes nor bare `www.` addresses, so the glossary's address mask stays a pattern either
  way.
- **Frontmatter**, which is split off before the parse.
- **`retired-references` reading code examples on purpose**, which it keeps by asking the
  layout for them.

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
- The effect on this repository of the readers not prototyped: the comment patterns of
  `checks/sections.py` and `checks/boundary.py`; `_claim_marker_line`, swapped but never
  called; the `## Decision` cut of `diff-integrity`; the required headings of
  `agents-manifest`; the glossary's entry headings and heading mask; the requirement and
  scenario headings; `_promotion_fix`; the readers in `context.py`; `retired-references`;
  and the re-pin.
- The spans read from a comment's text, and the cover of an indented code block in `_scan`.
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

Each reader of code spans that T2 moves SHALL report a span that crosses a line break as one
span, with the text CommonMark gives it, and SHALL report no span outside a comment that
CommonMark does not. The review queue's readers of sentences are not among them, and the
spans read from a comment's text are CommonMark's reading of that text.

#### Scenario: A command across two lines
- **WHEN** a paragraph holds a code span that opens on one line with `irminsul check` and closes on the next after `--gone`
- **THEN** `inventory-drift` judges the flag `--gone` of that span on the line it opens on, and no span is made of the text between that span and the next

#### Scenario: A code name inside a comment
- **WHEN** an HTML comment in a stable component doc holds the code span `` `irminsul check --gone` ``
- **THEN** `code-references` reports `--gone`

### Requirement: A marker is a comment the parse found
ID: a-marker-is-a-comment-the-parse-found
Provenance: code

Every reader of markers, the re-pin included, SHALL read a marker only from an HTML comment
that the parse of a Markdown file finds, of its body when the file is a doc. A claim
reference written bare in prose is no marker.

#### Scenario: A claim marker in an indented code block
- **WHEN** a doc writes a claim marker for an id it does not declare on a line indented four spaces after a blank line
- **THEN** `claim-provenance` reports nothing for it

#### Scenario: An anchor in a quoted fence
- **WHEN** a fenced block inside a block quote holds an anchor comment naming a file that does not exist
- **THEN** `claim-anchor` reports nothing for it

#### Scenario: An anchor in the frontmatter
- **WHEN** a doc's `summary` holds an anchor marker
- **THEN** `irminsul anchors --re-pin` writes no pin into it and the frontmatter still parses

#### Scenario: A bare claim reference in prose
- **WHEN** a doc's prose holds `claim:undeclared` outside any comment and any code, and the doc declares no claim of that id
- **THEN** `claim-provenance` reports nothing for it

### Requirement: A line is code when CommonMark reads it as code
ID: a-line-is-code-when-commonmark-reads-it-as-code
Provenance: code

Each reader that skips code and that T4 moves SHALL skip the lines CommonMark reads as a
fenced or an indented code block, and no other line; the three readers of paragraphs are
among them. A standalone ignore comment directly above an indented code block covers every
line of it.

#### Scenario: Three backticks indented four spaces
- **WHEN** a line indented four spaces that opens with three backticks stands after a blank line, below a paragraph or a list item, and a `## Requirements` heading follows
- **THEN** the requirements under that heading are read

#### Scenario: An ignore comment above an indented code block
- **WHEN** a standalone ignore comment with a reason stands directly above an indented code block whose second line raises the finding it names
- **THEN** that finding is not reported, and the comment is not reported as unused

### Requirement: A heading is what the parse says
ID: a-heading-is-what-the-parse-says
Provenance: code

For each reader of sections that T5 moves, a section SHALL begin at a heading CommonMark
recognises, named by the slug of its rendered text, and end at the next heading of its level
or a higher one. `append_section`, which looks for a heading over raw lines, is not among
them.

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

A test SHALL fail when a module-level regular expression outside the layout's module matches,
whole, a sample fence line, a sample code span or a sample heading line and does not match,
whole, a sample of plain prose, apart from the patterns the test names with their reason:
those of the readers of sentences, `_MARKDOWN_DECORATION_RE` in `checks/sections.py` and
`_TASK_ID_RE` in `docgraph_index.py`.

#### Scenario: A new pattern for a fence
- **WHEN** a check module gains a module-level regular expression that matches a line of three backticks
- **THEN** the test names the module

#### Scenario: A pattern that matches anything
- **WHEN** a module-level regular expression matches a fence line and also fully matches the plain words `plain words`, a sample with no punctuation
- **THEN** the test passes over it

## Tasks

- [x] `T1` Build the layout from the parse with its environment and with inline positions recorded through the public rule functions, make the probe files fixtures under `tests/fixtures/` with the cases they lack and their positions pinned, take each link's line from its position, raise the floor of `markdown-it-py` to 4.0, and measure the layout's cost. (req: an-inline-item-knows-its-line)
- [x] `T2` Read code spans from the layout in `code_spans` and its callers and in the span patterns of the glossary mask, the ignore comments, the placeholders and `retired-references`, and delete those patterns. (req: a-wrapped-code-span-is-one-span)
- [x] `T3` Read comments and the seven kinds of marker from the layout, the re-pin included, delete `mask_code_spans`, and turn each case of `the-re-pin-and-the-checks-read-different-markers` into a test. (req: a-marker-is-a-comment-the-parse-found)
- [x] `T4` Ask the layout whether a line is code at every call site of `FenceTracker`, let a standalone ignore comment cover every line of the indented code block under it, and delete `FenceTracker` and `CommentTracker`. (req: a-line-is-code-when-commonmark-reads-it-as-code)
- [x] `T5` Cut sections by the layout's headings in `extract_section` and the other hand readers of headings. (req: a-heading-is-what-the-parse-says)
- [x] `T6` Turn the parser's table rule on. (req: a-table-is-read-as-github-reads-it)
- [x] `T7` Widen the test that one module reads a fence to code spans and heading lines, and rewrite what `docs/components/docgraph.md` says of the one reader of fences. (req: no-reader-compiles-its-own-markdown-pattern)

## Resolution

Accepted by the owner on 2026-12-11, with the answers recorded under Decisions, and resolved
by [A doc's Markdown is read through one CommonMark parse](../decisions/a-docs-markdown-is-read-through-one-commonmark-parse.md),
a record written for it, since no record governed how a doc's Markdown is read. Its Decision
stated its rules as accepted and not yet implemented, and each lost that mark when the task
that built it landed; its Changes item of that day records the acceptance. [Finding classes decide what blocks](../decisions/finding-classes-decide-what-blocks.md)
records its part, an ignore comment above an indented code block, and
[Code is named in code spans and bound by anchors](../decisions/code-is-named-in-code-spans-and-bound-by-anchors.md)
its part, a part marker in Markdown, each with a Changes item of that day.
