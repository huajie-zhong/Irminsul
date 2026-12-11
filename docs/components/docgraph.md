---
id: docgraph
title: DocGraph
status: stable
describes:
  - src/irminsul/docgraph.py
  - src/irminsul/docgraph_index.py
  - src/irminsul/markdown_layout.py
  - src/irminsul/marked_region.py
  - src/irminsul/clock.py
  - src/irminsul/source_tree.py
depends_on:
  - checks
  - config
  - frontmatter
  - surface
owns_tests:
  - tests/test_docgraph.py
  - tests/test_docgraph_index.py
  - tests/test_a_line_is_code_when_commonmark_reads_it_as_code.py
  - tests/test_headings_are_read_from_the_parse.py
  - tests/test_markdown_layout.py
  - tests/test_marked_region.py
  - tests/test_no_reader_compiles_its_own_markdown_pattern.py
  - tests/test_source_tree.py
summary: The in-memory model of the docs tree every check receives, and the one reader of fences and marked regions.
implements:
  - every-warning-hint-has-an-answer
---

# DocGraph

The [DocGraph](../GLOSSARY.md#docgraph) is the canonical in-memory representation of a repo's docs. `build_graph(repo_root, config)` walks `docs_root`, parses every `*.md`, and returns a graph indexed by id and by repo-relative path. It is the only input a registered check receives ([Architecture overview](../architecture/overview.md)), so anything a check needs to know — a diff's changed paths, the date to judge staleness by, which `--now` sets — reaches it through the graph.

A doc that cannot become a node does not stop the build. `build_graph` records it in a sideband field on `DocGraph` — frontmatter that is not valid YAML or that the schema rejected, no frontmatter at all, or an id another doc already took — and the `frontmatter` check reports it. A doc whose id collided is in `by_path` and absent from `nodes`, so code that iterates `nodes` never sees it. A doc that sets a retired frontmatter key still becomes a node: `DocNode.retired_fields` names the keys it set.
<!-- anchor: src/irminsul/docgraph.py#DocGraph.by_path @sha256:c06bfb81430b -->

`unloaded_doc` words why a file named by path is not in the graph: its frontmatter does not parse, or it has none. A message that no such doc exists reads as a mistyped path, so these print that reason in its place: `irminsul anchors --doc`, `irminsul list review --doc`, `irminsul change status`, `irminsul change verify`, `irminsul change transition` and `irminsul change finalize` for the [RFC](../GLOSSARY.md#rfc) they are given, `irminsul context` for a path it matches to no doc, and the findings `rfc-lifecycle/dangling-resolved-by` and `rfc-follow-through/missing-required-update-path` for a `resolved_by` or a required update that names such a file. A reference by id still says the id is unknown: the graph keeps no id for a doc it could not load.
<!-- anchor: tests/test_cli_anchors.py#test_a_doc_the_graph_refused_is_said_to_be_not_loaded @sha256:23126588a836 -->
<!-- anchor: tests/test_list_review.py#test_doc_filter_says_a_doc_that_does_not_parse_is_not_loaded @sha256:1236d4575027 -->
<!-- anchor: tests/test_cli_change.py#test_a_change_command_says_an_rfc_that_does_not_parse_is_not_loaded @sha256:fd771fe8a61c -->
<!-- anchor: tests/test_cli_context.py#test_a_doc_that_does_not_parse_is_said_to_be_not_loaded @sha256:d4df64099e2e -->
<!-- anchor: tests/test_checks_rfc_lifecycle.py#test_a_resolved_by_record_that_does_not_parse_is_said_to_be_not_loaded @sha256:50149195b487 -->
<!-- anchor: tests/test_checks_rfc_required_updates.py#test_a_required_update_that_does_not_parse_is_said_to_be_not_loaded @sha256:e0ebd3b87807 -->

`DocNode.body` starts *after* the frontmatter block, but findings point at files. Any check that scans the body must translate through `DocNode.file_line(body_line)` rather than reporting the enumeration index, or its line numbers land inside the frontmatter. The offset is computed once at parse time (`ParsedDoc.body_offset`) because it is not a fixed function of the frontmatter's length — the parser also strips the blank run that follows the closing delimiter.

A check that persists something across runs, such as the `external-links` HTTP cache, writes it under `state_root`; anything it reads from the tree under inspection comes from `repo_root`, or a delta run would judge the base revision by the working tree. The two differ only in [delta mode](baseline.md#delta-mode-check---delta), whose base pass walks a scratch `git worktree`.
<!-- anchor: src/irminsul/docgraph.py#DocGraph.state_root @sha256:f44252a113c4 -->
<!-- anchor: src/irminsul/docgraph.py#DocGraph.repo_root @sha256:9691f17adec9 -->

`graph.git` is a `GitReader` the graph owns ([Git helpers](git.md)), so a long-running process that builds a graph per call, such as the [MCP server](mcp-server.md), sees commits made between calls, and the base graph of delta mode reads its own history without discarding the working graph's. A check that caches something derived from the repository must be bounded the same way ([context keeps no session](../decisions/agents-get-stateless-read-only-queries-and-one-written-loop.md)).

`graph.change` is a `ChangeRange`, the diff range `check --diff` resolves, or `None` for a run that judges the tree alone. The type lives here as data and `checks/change_range.py` resolves it from git. Every pass that judges a change rather than the tree reads its range from here — the `co-change`, `diff-integrity` and `new-dependency` passes, which `checks/pipeline.py` runs exactly when the graph carries a range — so no two of them can be handed different ideas of what changed. Its `sources` hold the range of each sibling source repository that `--source-diff` names, one `SourceRange` each. The base pass of delta mode is built without one, so what those passes report is never counted as already there. `committed_only` is the one switch for leaving uncommitted work out, and a graph built with it, as the delta base graph always is, has no pending instant.
<!-- anchor: src/irminsul/docgraph.py#DocGraph.committed_only @sha256:f2bca604de9b -->
<!-- anchor: src/irminsul/docgraph.py#DocGraph.change @sha256:ff7335efed84 -->

`graph.source` is the graph's one snapshot of the configured source, a `SourceTree` created on first use and walked and surfaced once for the run, so every check reads one walk instead of walking for itself. It tells the `SourceReader` it is where to find the walked files, which that reader offers to each language's reader, so one that must know what the repository holds, as Go's must find every `go.mod`, asks the walk and makes none of its own. It is not an init field, so `dataclasses.replace` cannot carry one graph's snapshot into another. A snapshot with a different configuration is a different tree: the base side `diff-integrity` reads with the base's configuration builds its own rather than borrowing this one.
<!-- anchor: src/irminsul/docgraph.py#DocGraph.source @sha256:f985074291e4 -->

`graph.source_map` resolves which repository and revision each managed file answers to, from the same walks. Most commands (`list`, `refs`, `new`) never ask, so it is built on first use and cached. It lives on the graph so that there is one answer: see [where an entry is verified](adoption-record.md#where-an-entry-is-verified-decided-once). The adoption record is likewise parsed once, as `graph.adoption_record`, with `graph.adoption_error` holding why an unreadable one is not there. `graph.test_owners` is the one table of which docs own each test file, resolved from `owns_tests:` alone; [frontmatter](frontmatter.md) says what it counts.

`is_implemented_rfc` says whether a node is a finalized [RFC](../GLOSSARY.md#rfc), a record whose text `diff-integrity` seals. Two of the checks that would ask such a record for an edit pass it over through this predicate: the `frontmatter` check for a missing summary, and `glossary-discipline` for an unlinked term, in its finding and in its fix, and for a forbidden synonym. Other checks still reach a sealed RFC or pass over RFCs by rules of their own, which the backlog entry `three-checks-treat-a-sealed-rfc-by-rules-of-their-own` lists.
<!-- anchor: src/irminsul/docgraph.py#is_implemented_rfc @sha256:877b0f3c8f06 -->

Structured body sections are a graph concern, not a per-check regex ([RFCs have four states, and git history seals decided records](../decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)): `graph.requirements` holds the parsed `## Requirements` section of every doc that has one, and `graph.tasks` its `## Tasks` items, each with its checkbox when it has one, so the grammar check, transitions, and change reports share one line-accurate parser, which cuts each section by the layout's headings: a heading CommonMark reads begins one, so one underlined with `===` or `---` or indented up to three spaces does, and `## Title ##` is named `Title`. A reader that skips the lines of a code block asks the layout whether a line is code, `Layout.is_code`, which is true of a line of a fenced block, its marker lines included, and of an indented block. A marker is read from the layout's comments, so one written in a code span or a code block is an example for the anchor parser and for the part finder of [anchors](anchors.md#parts-of-a-file) alike. The text between a start and an end marker comment has one reader too, `src/irminsul/marked_region.py`, built on those comments, so `init`, `fix`, `agents-manifest`, `list review` and `retired-references` agree on which lines are a region and each words a malformed pair in its own terms. `docgraph_index.py` builds each derived index once, with a pure builder, at the end of `build_graph`. A body's markdown is parsed once (`DocNode.tokens`) and its links are read once (`DocNode.links`), then resolved by one rule, `resolve_href`, which is GitHub's. A heading is anchored by GitHub's rule too: `slugify` drops punctuation and turns each space into a hyphen without collapsing any, so `## Scope & Limitations` is linked as `#scope--limitations`, and `headings_of` numbers a repeated heading `-1`, `-2`. `section_end` says where a heading's section ends, at the next heading of its level or a higher one, for the layout's sections, `Layout.section_lines` among them, and for that part finder, and `body_lines` splits a body as the parser numbers its lines, at a line feed or a carriage return and nowhere else, with no line after a final line break, so a heading's line indexes them. `prose_of` reads the same tokens for the prose a reader sees, the text and code spans of each paragraph, heading, list item and quote with no code block, comment, raw HTML block or link destination, which is what a [topic search](context.md#what-a-topic-search-reads) matches a body by. The README and the agent guides are not nodes, so `graph.guidance_files` holds each once for the run, with the root of the repository it lives in.
<!-- anchor: src/irminsul/markdown_layout.py#Layout.is_code @sha256:c84e5f6f9f31 -->
<!-- anchor: src/irminsul/docgraph.py#DocGraph.requirements @sha256:5449f930ade6 -->
<!-- anchor: src/irminsul/docgraph.py#DocGraph.guidance_files @sha256:72b53e1c6d0a -->

A body is also laid out once from that one parse, so a reader can ask what the parse says instead of matching a pattern against the lines. `DocNode.layout` and `GuidanceFile.layout` hold a `Layout`, which `build_layout` in `src/irminsul/markdown_layout.py` makes from the parse's tokens and its environment, and `tokens` is the layout's own, so a run still parses each body once. The layout gives the kind of each line (prose, blank, heading, a fence's marker lines and its content, indented code, an HTML block, a table, a reference definition); each code block with its info string and whether a fence closes; each code span and each comment with where it starts and ends as a line and a column of the source, a comment whose place holds other text left out; each reference definition, which the parse keeps only in its environment, one that repeats an earlier label included; and each heading with the lines of its section. Lines are numbered as `body_lines` numbers them, a column counts characters from 0, and an end is exclusive. A section runs from the line after its heading, which for a setext heading is the line after its underline, to the one before the next heading of its level or a higher one. Only a heading at the top level of the body begins or ends a section: one inside a block quote or a list item is in `headings` and in no section. A reader that asks whether a doc has a section, or reads one, goes through `Layout.section_headings`, the headings that begin `sections`: `extract_section`, `section_gaps` of `adr-structure` and `rfc-structure`, the order and the agent's part of `rfc-structure`, `rfc-follow-through` and the blocker of `irminsul change` for a missing Resolution, `boundary` with `context`'s scope excerpt, and the required headings of `agents-manifest`. A reader that wants an anchor or a place goes through `headings` (`graph.headings`), every heading: the link anchors of `links`, the line `parent-child` names for a long index, and the topic search of `context`; the part finder of [anchors](anchors.md#parts-of-a-file) reads `headings_of` and `section_end` itself, so it counts those headings too. Every reader of `tokens` reads the layout's tokens, and `links_of` reads the offsets the parser recorded, which is what the layout locates from. The readers of a heading's section and of a code span ask the layout, `extract_section`, `Layout.sections_named`, `Layout.section_lines` and `code_spans`, and the readers of the glossary, the manifest, the Decision of a record, the comments that hold an anchor, a claim, an ignore, a placeholder, a part or a region marker, and the re-pin among them; `Layout.offsets` turns an item into offsets from line starts the layout found once. A code span inside an HTML comment is not in `code_spans` of the layout: each line of the comment's text is read from its first non-space character, so an indent does not make it code, the lines are parsed as a document, and the spans, and the lines of a fenced block, are located in the source from where the comment starts, as `comment_spans` and `comment_fenced`, which `code_spans` adds unless it is asked to skip comments. A fenced line is the code line itself, without the marker of a quote it stands in, which `Layout.fenced_text` holds by line number. `Layout.without_comments` gives a line with what comments cover on it taken out, and `Layout.source_of` the source an item covers. `file_body` lays out the body of a file's text, without its frontmatter, and says where that body stands in the file, so the anchor re-pin writes a marker at the place the parse found it. The glossary's mask, `schema-leak`, `duplicate-block`, the paragraphs of `seed`, the sentences of the review queue and the scan for ignore comments ask the layout which lines are code, and `schema-leak` also a fence's info string, from `code_blocks`. `duplicate-block`, `seed` and the sentences decide where a block or a sentence ends by their own rules, and the sentences also skip the lines that begin inside a comment the layout found, so a line of three backticks indented four spaces after a paragraph, which opens no block, neither hides what follows it nor ends the paragraph. A standalone ignore comment is handed to the code block that follows it, fenced or indented, so it covers every line of that block and none after it.
<!-- anchor: tests/test_a_line_is_code_when_commonmark_reads_it_as_code.py#test_a_comment_above_an_indented_code_block_covers_every_line_of_it @sha256:328e6531338c -->
<!-- anchor: tests/test_a_line_is_code_when_commonmark_reads_it_as_code.py#test_an_indented_fence_hides_no_sentence_after_it @sha256:321396efeaf9 -->
<!-- anchor: tests/test_a_line_is_code_when_commonmark_reads_it_as_code.py#test_an_indented_fence_ends_no_paragraph_and_hides_no_section @sha256:3255a789ead3 -->
<!-- anchor: src/irminsul/markdown_layout.py#build_layout @sha256:bdc97b39db73 -->
<!-- anchor: tests/test_docgraph.py#test_a_node_and_a_guidance_file_each_hold_one_layout_that_owns_their_tokens @sha256:20c5a44b2477 -->
<!-- anchor: tests/test_markdown_layout.py#test_a_line_is_of_the_kind_the_block_around_it_gives_it @sha256:c5392c0f578f -->
<!-- anchor: tests/test_markdown_layout.py#test_a_fence_knows_its_info_string_and_whether_it_closes @sha256:a0244ab670ad -->
<!-- anchor: tests/test_markdown_layout.py#test_a_reference_definition_leaves_the_environment_and_its_lines @sha256:c3ea613d6b07 -->
<!-- anchor: tests/test_markdown_layout.py#test_a_repeated_label_is_a_definition_that_a_reference_does_not_follow @sha256:7abdd05dc5f9 -->
<!-- anchor: tests/test_markdown_layout.py#test_a_heading_has_the_lines_of_its_section_up_to_the_next_of_its_level_or_higher @sha256:ae4738e1f6d1 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_a_section_runs_from_the_line_after_an_underlined_heading @sha256:cac0cb2bd569 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_items_under_a_tasks_heading_with_a_comment_are_read @sha256:e33272e792c8 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_a_requirement_heading_is_the_parsed_heading @sha256:eb4a7cdd14eb -->
<!-- anchor: tests/test_markdown_layout.py#test_a_code_span_inside_a_comment_is_found_by_the_comments_own_parse @sha256:e537301de191 -->
<!-- anchor: tests/test_markdown_layout.py#test_a_line_without_its_comments_leaves_the_rest_of_the_line @sha256:c90e71c1770c -->
<!-- anchor: tests/test_markdown_layout.py#test_the_body_of_a_file_is_what_follows_its_frontmatter_and_is_placed_in_the_file @sha256:043d0987f8b1 -->
<!-- anchor: tests/test_markdown_layout.py#test_a_span_is_at_the_offsets_of_its_source_in_the_text @sha256:a7148e3b9fd8 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_a_heading_in_a_quote_or_a_list_item_begins_no_section_and_ends_none @sha256:be74a9ec4591 -->
<!-- anchor: tests/test_checks_rfc_follow_through.py#test_a_heading_inside_a_quote_does_not_end_the_section_it_stands_in @sha256:7fe257157f51 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_a_quoted_unresolved_questions_heading_is_no_retained_section @sha256:ffca675b04b3 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_a_quoted_resolution_is_no_resolution_section @sha256:b487fe32e85c -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_an_adr_whose_only_decision_heading_is_quoted_lacks_the_section @sha256:d54c2df34883 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_a_quoted_owner_section_is_no_owner_section @sha256:b73f23273cf9 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_a_quoted_design_detail_neither_orders_nor_starts_the_agents_part @sha256:380f6bffa406 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_a_quoted_requirements_heading_needs_no_design_detail @sha256:8027d990bae3 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_a_quoted_manifest_heading_is_no_required_section @sha256:f67fb45e592b -->

The parser records where an inline item stands. `parse_markdown` wraps the parser's five inline rules, `backtick`, `html_inline`, `link`, `image` and `autolink`, through the public rule functions of `markdown_it.rules_inline`, so the token each rule makes, the code span, the inline tag or comment, the opening of a link and the image, notes the offsets of the source it consumed, which the parser does not otherwise keep; the text before it and the rest of a link carry none, and asking for theirs raises. The layout turns an offset into a line and a column through where the block's content sits in the source, since a quote marker or a list indent comes before it, and a link's line is read from the same offsets, so `links_of` counts a line break inside a code span, an image's title or a comment that comes before it. A test pins what the layout reads of each of the probe files under `tests/fixtures/markdown/`, small texts the parser reads in a way a line-by-line reader gets wrong, and fails by that file's name when a version of `markdown-it-py` reads one differently; another asserts that the source at every located span, comment and span inside a comment is that item, bar the one probe whose miss is recorded under Scope & Limitations. `markdown-it-py` is required at 4.0 or later because 3.0 reads a mid-line comment that holds `--` as text.
<!-- anchor: tests/test_markdown_layout.py#test_the_layout_reads_a_probe_as_pinned @sha256:e12693c43a39 -->
<!-- anchor: tests/test_markdown_layout.py#test_the_parser_records_a_position_only_for_the_token_a_rule_makes @sha256:c730f815df1c -->
<!-- anchor: tests/test_markdown_layout.py#test_an_item_the_layout_locates_is_the_source_at_that_place @sha256:f88a36bbae27 -->
<!-- anchor: tests/test_markdown_layout.py#test_an_inline_comment_that_holds_two_dashes_is_a_comment @sha256:c72f2cf2f3ec -->
<!-- anchor: tests/test_checks_links.py#test_a_broken_link_after_a_wrapped_code_span_is_reported_on_its_own_line @sha256:428a1077c415 -->

## Scope & Limitations

DocGraph does not check link targets — that is the `links` check's job. The graph itself does not parse source code or infer semantics from code structure: `graph.source` reads and parses source files for the checks that ask, as a `SourceReader`, and keeps what it read for the life of the graph.

The layout locates an item in the source from the content of its block, and the parser strips that content as a whole: a paragraph or a setext heading that opens with lines holding only white space Python strips and CommonMark does not count as blank, such as a no-break space or a form feed, puts every code span, comment and link of the block one line early for each such line, as `links_of` did before the layout. A comment in such a block is left out of the layout, since the place the layout finds for it holds other text: no marker in it is read, the re-pin writes nothing there, and the readers that cut comments out of text read it as prose. The backlog entry `a-block-whose-first-line-holds-only-a-no-break-space` records it and the probe `p07_nbsp_first_line_of_a_paragraph` pins it.

Checks use the graph as read-only: every check in a run reads the same graph object, and what the graph derives on first use, such as `source`, `claims`, `source_map` and `test_owners`, is derived once for all of them, so a check that wrote to it would change what later checks see. Nothing enforces this. `DocGraph` is a mutable dataclass, while `DocNode`, `GuidanceFile` and `ChangeRange` are frozen.

The graph is kept independent of individual checks, so the shared representation does not take on one check's behaviour and a check can be added or removed without the graph changing shape. That is a preference with a reason, not a rule: nothing enforces it and no claim declares it, so a concrete case that needs otherwise is a reason to revisit this paragraph, not to work around it. Say why in the change if you add such an import. `src/irminsul/source_tree.py` is one: it walks with `walk_configured_source_files`, which lives in `checks/globs.py` beside the `globs` check that reports what the walk finds, because a second walker would be a second answer to which files are source. `DocGraph.claims` is the other: it reads `uniqueness.resolve_claims`, the one routine that matches `describes` patterns for ownership, so `uniqueness`, `globs`, both import checks, `diff-integrity` and adoption read one claims table per graph instead of each matching every pattern again.

## Implemented requirements

- **every-warning-hint-has-an-answer#task-checkboxes-parse** — A `## Tasks` item SHALL accept `[ ]`, `[x]` or `[X]` between its bullet and its backticked id, reading the first as an open task and the others as a done one, and its id, text and reference SHALL read as they do without the box. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/docgraph_index.py#_parse_task_bullet @sha256:2986e8c5673f -->
  <!-- anchor: tests/test_tasks_parser.py#test_a_ticked_box_marks_the_task_done_and_leaves_the_rest_as_written @sha256:24da2fabbf46 -->
  <!-- anchor: tests/test_tasks_parser.py#test_an_open_box_marks_the_task_open_and_leaves_the_rest_as_written @sha256:f044efe6318f -->
  <!-- anchor: tests/test_checks_requirement_grammar.py#test_a_box_without_an_id_is_a_task_missing_its_id @sha256:9aed3be730cc -->
- **every-warning-hint-has-an-answer#old-style-tasks-stay-valid** — A task item with no checkbox SHALL stay valid and count as open; an RFC none of whose tasks has a checkbox SHALL be reported by `change status` as not tracked instead of as zero done, and SHALL NOT raise `rfc-follow-through/all-tasks-done`. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/docgraph_index.py#TasksSection.tracked @sha256:58a1708cb8b8 -->
  <!-- anchor: tests/test_checks_requirement_grammar.py#test_a_task_list_is_silent_whether_or_not_its_items_carry_a_box @sha256:208732335ed0 -->
  <!-- anchor: tests/test_change_report.py#test_an_implemented_rfc_with_no_checkbox_is_not_tracked_rather_than_zero_done @sha256:3996f3823003 -->
  <!-- anchor: tests/test_change_report.py#test_a_task_with_no_checkbox_among_ticked_ones_counts_as_open @sha256:f06f87ed1a46 -->
