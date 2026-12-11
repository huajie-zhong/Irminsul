---
id: a-docs-markdown-is-read-through-one-commonmark-parse
title: "A doc's Markdown is read through one CommonMark parse"
status: stable
describes: []
summary: A doc's code spans, code blocks, comments, markers, headings and sections are read from the one CommonMark parse the graph already makes, not by hand-written line patterns; a marker is a comment that parse found.
governs:
  - src/irminsul/docgraph_index.py#parse_markdown
  - src/irminsul/docgraph_index.py#extract_section
  - src/irminsul/fences.py
  - src/irminsul/markdown_layout.py
  - src/irminsul/marked_region.py
  - src/irminsul/parts.py#_markers
---

# A doc's Markdown is read through one CommonMark parse

## Status

Accepted, 2026-12-11, with [A doc is read through its one parse](../rfcs/a-doc-is-read-through-its-one-parse.md).
Partly implemented: a decision below that is still marked "not yet implemented" is not built.
[Finding classes decide what blocks](finding-classes-decide-what-blocks.md)
records its part, an ignore comment above an indented code block, and
[Code is named in code spans and bound by anchors](code-is-named-in-code-spans-and-bound-by-anchors.md)
its part, a part marker in Markdown.

## Context

Every doc is parsed once with `markdown-it-py`, and links, headings and prose are read from
that parse. Code spans, code blocks, comments, markers and sections are read again, line by
line, by hand-written patterns that disagree with it. A command in backticks written across a
line break is checked by none of the code-span checks, and a line of three backticks indented
four spaces, which Markdown never reads as opening a block past its list item, hid all the
requirements and tasks of an [RFC](../GLOSSARY.md#rfc) it was planted in, with no finding.
A code-span reader that took a paragraph whole was tried on 2026-12-10 and withdrawn: a stray
backtick hid every real span after it in seven shapes of text the parser already reads.

## Decision

- **A doc is read through its one parse** (accepted, not yet implemented). Code spans, fenced
  and indented code blocks, comments, markers, and headings with their sections are read from
  a layout built once from the parse every doc already has, with each item's line and column,
  under CommonMark with GitHub's tables. No module outside the layout keeps a pattern for a
  fence, a code span or a heading line, apart from three: the readers of sentences, which ask
  the layout only which lines are code and comments until where a sentence ends is measured;
  `_MARKDOWN_DECORATION_RE` in `checks/sections.py`, which strips decoration characters from a
  section's text to see whether anything is left and reads no structure; and `_TASK_ID_RE` in
  `docgraph_index.py`, which reads a task's id written as a code span inside a task item, a
  list item this record leaves to the readers of lists.
- **A marker is a comment the parse found** (accepted, not yet implemented). An anchor, claim,
  ignore, placeholder, generated-region or part marker is read only from an HTML comment of
  that parse, by every reader, the re-pin included, so one shown in a code span or a code
  block is an example. A bare `claim:<id>` in prose is no marker. Code names inside a comment
  are still checked, by parsing the comment's text with the same parser.
- **`markdown-it-py` is required at 4.0 or later, with no upper bound** (accepted). Version 3.0 reads a mid-line comment that holds `--` as text, so a marker in it
  would be read on one version and not another. A test over small probe files pins the
  positions the layout records, so a version that reads one differently fails it.

## Alternatives Considered

- **Fix each pattern where it is wrong.** Rejected: tried for code spans and withdrawn the same
  day, and every fix is one more hand-written block rule.
- **A second parser.** Rejected: the one in use reads CommonMark and gives block positions.
- **Find an inline item by searching for its text.** Rejected: a repeated span resolves to the
  first.
- **Let the readers of sentences keep their own line readers of code and comments until
  sentences move.** Rejected on 2026-12-11: two readers would answer which lines are code, and
  on this repository asking the layout changes no sentence.
- **Stop checking code names inside comments.** Rejected: an agent reads the raw file, where a
  comment shows, and reading them keeps today's findings.
- **Keep a bare `claim:<id>` as a reference.** Rejected: the style guide and the component
  template write only the comment form.
- **Keep 3.0 as the floor and test it in CI.** Rejected: whether a marker is read would depend
  on the installed version.
- **An upper bound on `markdown-it-py`.** Rejected: the pinning test catches a version that
  reads differently.

## Consequences

- A wrapped command that names something gone is reported, and requirements a stray indented
  line hid are read and judged again: true findings that were missed. On this repository the
  readers prototyped changed no finding, and each task counts the findings of the rest before
  it lands.
- An ignore comment or an anchor that CommonMark reads as code, such as one indented four
  spaces after a blank line or one in a fence inside a quote, stops working: its finding
  returns, or its code stops being asked about. A bare claim reference in prose stops counting,
  and so does a bare part marker in Markdown prose; this repository's docs hold neither.
- Irminsul cannot be installed beside a package that holds `markdown-it-py` below 4.0.
- The layout and the table rule cost a tenth of a second or a little more over this
  repository's docs, under 2% of a check run.

## Changes

- 2026-12-11: Accepted [A doc is read through its one parse](../rfcs/a-doc-is-read-through-its-one-parse.md),
  with its nine decisions as the owner answered them. This record is written for it, since no
  record governed how a doc's Markdown is read; the two records the Status names record the
  parts that change their rules.
