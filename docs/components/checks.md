---
id: checks
title: Checks
status: stable
describes:
  - src/irminsul/checks/**
depends_on:
  - adoption-record
  - anchors
  - change
  - config
  - docgraph
  - frontmatter
  - git
  - init
  - languages
  - new-list-regen
  - surface
  - user-errors
owns_tests:
  - tests/test_acknowledgement.py
  - tests/test_check_flags.py
  - tests/test_check_runner.py
  - tests/test_checks_adr_structure.py
  - tests/test_checks_agents_manifest.py
  - tests/test_checks_anchors.py
  - tests/test_checks_boundary.py
  - tests/test_checks_change_binding.py
  - tests/test_checks_claim_anchor.py
  - tests/test_checks_claim_provenance.py
  - tests/test_checks_code_references.py
  - tests/test_checks_coverage.py
  - tests/test_checks_dependency.py
  - tests/test_checks_doc_refs.py
  - tests/test_checks_doc_structure.py
  - tests/test_checks_external_links.py
  - tests/test_checks_foundation_readiness.py
  - tests/test_checks_frontmatter.py
  - tests/test_checks_globs.py
  - tests/test_checks_glossary.py
  - tests/test_checks_history_depth.py
  - tests/test_checks_links.py
  - tests/test_checks_new_dependency.py
  - tests/test_checks_orphans.py
  - tests/test_checks_parent_child.py
  - tests/test_checks_phantom_layer.py
  - tests/test_checks_pipeline_classes.py
  - tests/test_checks_prose_file_reference.py
  - tests/test_checks_requirement_grammar.py
  - tests/test_checks_retired_references.py
  - tests/test_checks_rfc_follow_through.py
  - tests/test_checks_rfc_lifecycle.py
  - tests/test_checks_rfc_required_updates.py
  - tests/test_checks_rfc_structure.py
  - tests/test_checks_schema_leak.py
  - tests/test_checks_sections.py
  - tests/test_sealed_text.py
  - tests/test_checks_stale_reaper.py
  - tests/test_checks_supersession.py
  - tests/test_checks_uniqueness.py
  - tests/test_source_ownership_readers.py
  - tests/test_diff_base_semantics.py
  - tests/test_diff_integrity.py
  - tests/test_diff_integrity_bypasses.py
  - tests/test_diff_worktree.py
  - tests/test_draft_status.py
  - tests/test_finding_codes.py
  - tests/test_finding_enforcement_class.py
  - tests/test_ignore_comments.py
  - tests/test_owned_tests.py
  - tests/test_walk_source_files.py
summary: Registered checks; exact names live in `src/irminsul/checks/__init__.py`.
implements:
  - acknowledge-a-reviewed-co-change-or-evidence-drift
  - a-gate-file-is-sealed-not-scored
  - an-rfc-has-an-owners-part-and-an-agents-part
  - claim-evidence-names-a-part
  - every-warning-hint-has-an-answer
  - a-layers-folder-places-the-docs-directly-in-it
  - a-doc-is-read-through-its-one-parse
  - a-source-file-has-one-claim
  - a-change-to-the-foundation-asks-for-the-owners-sign-off
  - a-history-file-is-checked-for-its-links
  - a-path-is-named-when-git-lists-it
  - decision-records-govern-what-they-decide
inventory:
  - kind: checks
    source: src/irminsul/checks/*.py
    explained_in: any
  - kind: cli
    source: src/irminsul/cli.py
    items:
      - check
      - context
      - fix
      - seed
---

# Checks

Checks consume a [DocGraph](docgraph.md) and return `Finding` records with severity, message, and a path/line where applicable. The exact registry surface is defined by the registry in `src/irminsul/checks/__init__.py`.

**What a finding code means, and how to fix it, is `irminsul explain <code>`; `irminsul explain <check>` lists one check's codes.** Every code carries its explanation beside the code that raises it, and each check's module docstring says why the check is shaped as it is, so this doc restates neither: a second copy would be a cache of a derivable fact, and would go stale exactly where being wrong costs most. What follows is what no single module can say: how the set fits together, and where a check deliberately stops short.

## The checks by what they govern

- **The graph and its edges** — `frontmatter`, `doc-refs`, `links`, `orphans`, `supersession`, `phantom-layer`, `parent-child`, `uniqueness`, `globs`, `coverage`, `test-ownership`
- **Layer discipline** — `boundary`, `schema-leak`, `foundation-readiness`, `glossary-discipline`, `duplicate-block`, `prose-file-reference`
- **Prose against code** — `claim-provenance`, `claim-anchor`, `code-references`, `inventory-drift`, `import-deps`
- **Records and lifecycle** — `rfc-lifecycle`, `rfc-follow-through`, `requirement-grammar`, `change-binding`, `adr-structure`, `rfc-structure`, `retired-references`, `agents-manifest`
- **Elapsed time and the outside world** — `stale-reaper`, `external-links`

## What a check declares

Whether a finding blocks follows its class, which each check declares for every code it explains ([Finding classes decide what blocks](../decisions/finding-classes-decide-what-blocks.md)); a test runs every check over the fixture corpus and fails if one emits a severity its class does not allow, and two more cover the two certain sources that once wrote a warning and that the corpus does not reach: the `ignore-comment` findings of `apply_ignore_comments`, which is no registered check, and a broken symlink under a source root, which no fixture holds.
<!-- anchor: tests/test_finding_codes.py#test_checks_emit_the_severity_their_class_demands @sha256:4391c295dcba -->
<!-- anchor: tests/test_finding_codes.py#test_the_ignore_comment_source_emits_every_code_as_an_error @sha256:a914f762a93a -->
<!-- anchor: tests/test_finding_codes.py#test_a_broken_symlink_is_emitted_as_an_error @sha256:c533147501bb -->

A check emits every certain finding as an error and never reads a doc's status to pick a severity. What a draft is excused is declared, and the pipeline applies it: `drafts_exempt` names the codes. A certain code is there when it reports a doc as unfinished, and `apply_classes` reports it as a warning on a draft doc and every other certain finding as an error, whatever severity the check gave it. A hint is there when it asks about what a draft has not settled, and is not reported about a draft doc: the three hints of `code-references`, about a name the draft may be about to introduce, and `claim-provenance/evidence-drift`, about prose that is not finished. It is dropped after the ignore comments are read, so a comment the draft already carries for it is not reported as unused. A certain finding a draft is excused enforces as nothing: its JSON carries `class: certain` beside `effective_class: null`, and no `--fail-on` value fails a run on it until the doc is stable, when it is an error again. A hint on the same draft still fails a run that fails on hints, so a draft [RFC](../GLOSSARY.md#rfc) or decision record in flight on the main branch passes a gate that fails on hints while its unfinished sections are all it has to report. `irminsul explain` says so on the class line of a certain code. Two checks leave a draft out by their scope instead, declared nowhere: `duplicate-block`, and `inventory-drift` for an entry explained in any doc, read stable guidance only.
<!-- anchor: tests/test_finding_enforcement_class.py#test_failing_on_hints_fails_on_a_hint_and_not_on_what_a_draft_is_excused @sha256:b3b41d71c52c -->
<!-- anchor: tests/test_finding_enforcement_class.py#test_a_fresh_draft_rfc_and_decision_record_do_not_fail_a_run_that_fails_on_hints @sha256:8cb7daf9cc7c -->
<!-- anchor: tests/test_checks_code_references.py#test_the_check_asks_a_draft_every_code_and_the_pipeline_drops_its_hints @sha256:986d9ba06070 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_draft_keeps_the_ignore_comment_its_hint_will_need @sha256:43e06f1e60ad -->
<!-- anchor: tests/test_cli_explain.py#test_explain_says_a_finding_a_draft_is_excused_fails_no_run @sha256:8d59213d767c -->
<!-- anchor: tests/test_checks_pipeline_classes.py#test_the_severity_a_check_picks_for_a_certain_finding_is_never_the_last_word @sha256:52962a740f02 -->

How a correct doc turns a finding green is the code's answer, which a check declares in `answers` beside `classes`: `fix`, the doc or config is wrong; `line`, a reasoned ignore comment on the finding's line; `pin`, a re-pin after re-reading; or `trailer`, an `Irminsul-Reviewed` commit trailer that signs off one change. Every hint and time code declares one, and a certain code only when a trailer answers it, so `answer_of` reads a code with none as the fix its explanation gives. `irminsul explain` prints the answer, the JSON of a finding carries it as `answer` beside `subject`, the item a sign-off names, and `finish` ends the suggestion of a `line` finding with the comment `comment_for` writes and of a `trailer` finding with the trailer `trailer_for` writes. A test fails on a hint or time code with no answer. A guard over every run of the suite fails a test that reports a `line` code off every line `coverable_lines` gives, which are a doc's body lines and every line of a guidance file, or a `trailer` code with no subject.
<!-- anchor: src/irminsul/checks/pipeline.py#answer_of @sha256:2215b944043e -->

An ignore comment waives a finding only where its code declares `line`, which `_waivable` reads from the declared answer. `apply_ignore_comments` leaves a finding of any other code reported, and reports a comment that names another hint or time code as `ignore-comment/wrong-answer`, a certain finding whose suggestion names the answer the code declares, because a comment on a code answered by a fix, a re-pin or a trailer would go on hiding the finding after that answer was due again. A comment that names a whole check applies code by code: it waives that check's `line` codes and is no wrong answer. A standalone comment directly above a code block, fenced or indented, covers every line of that block and none after it, since the scan reads which lines are a block from the layout. A comment that waived nothing is `ignore-comment/unused` in a run where each name it holds either names a check that ran or can waive nothing whichever checks ran: a certain code, a code answered another way, or a check with no `line` code. The exception is a comment whose every known name can waive time codes alone, today `external-links` and its `external-links/unreachable`: a run may lack a finding that comes from elapsed time, so that comment is never called unused. Every pass is a check with no `line` code, so a comment that names one is unused in every run, and a test fails once a pass declares a `line` code, because a run names only the registered checks it made.
<!-- anchor: tests/test_ignore_comments.py#test_a_comment_on_a_code_answered_another_way_waives_nothing @sha256:5059cd75713a -->
<!-- anchor: tests/test_ignore_comments.py#test_a_comment_waives_a_code_only_where_the_code_declares_line @sha256:5344fcdd1c82 -->
<!-- anchor: tests/test_ignore_comments.py#test_a_comment_that_can_waive_nothing_is_unused_whichever_checks_ran @sha256:77299928ed5c -->
<!-- anchor: tests/test_ignore_comments.py#test_only_a_registered_check_declares_a_code_answered_on_its_line @sha256:061a86545d65 -->
<!-- anchor: tests/test_a_line_is_code_when_commonmark_reads_it_as_code.py#test_a_comment_above_an_indented_block_after_a_blank_line_covers_it @sha256:74a4d9256a2f -->
<!-- anchor: tests/test_ignore_comments.py#test_a_comment_above_a_fence_covers_that_fence_and_not_the_line_after @sha256:ea08fe4b3263 -->
<!-- anchor: tests/test_ignore_comments.py#test_a_comment_that_names_a_whole_check_is_no_wrong_answer @sha256:9d9363b61281 -->

A fact about a check that other code acts on is a `CheckFlag` the check declares in `flags`, and `flagged` derives the set from the registry: off unless a project lists it (`opt_in`), answers from commit history (`reads_history`), takes exceptions from the adoption record (`consults_adoption_record`), reaches the network (`uses_network`). No list of check names is kept beside the code that reads one, so renaming a check or adding a sibling cannot leave one stale, and a test reads the source for any module that keeps such a list.
<!-- anchor: src/irminsul/checks/base.py#CheckFlag.opt_in @sha256:905c9f146ced -->
<!-- anchor: src/irminsul/checks/base.py#CheckFlag.reads_history @sha256:7d834b6d32e4 -->
<!-- anchor: src/irminsul/checks/base.py#CheckFlag.consults_adoption_record @sha256:539eb59b4d35 -->
<!-- anchor: src/irminsul/checks/base.py#CheckFlag.uses_network @sha256:3f8f4fc65bb0 -->

## Notes on single checks

`supersession` reads the one direction a successor declares, `supersedes`; the inverse is derived, never written. A superseded doc is `deprecated` or `removed`, because `stale-reaper` asks an aged deprecated doc to become `removed`; `irminsul fix` deprecates only one that is still live. RFC records are excluded: a new proposal must not demand a metadata write to an implemented predecessor, which does not change.

`retired-references` reads fenced examples too, because an obsolete command there is operationally dangerous, so a migration note showing the retired invocation has no in-fence remedy: a Markdown link cannot live inside a fence. Two answers exist and both are deliberate: wrap the example in an HTML comment, which is not read as a current claim, or keep it in the changelog, a history file of [`paths.history_docs`](config.md), whose text this check does not audit. A `draft` doc is not such a place: a retired command is as wrong there as in a stable doc.

`parent-child/index-too-long` stands on the line of the INDEX's first heading, or on the first line of a body that has none, and declares `line`: only a reader can tell an index that grew into exposition from one that lists a long folder. An index that needs its length keeps a reasoned ignore comment above that heading, which is reported as unused once the body is back under `length_warning_lines`.
<!-- anchor: tests/test_checks_parent_child.py#test_a_long_index_is_reported_on_the_line_of_its_first_heading @sha256:0590b49368bf -->
<!-- anchor: tests/test_checks_parent_child.py#test_a_long_index_with_no_heading_is_reported_on_its_first_line @sha256:2e9a1cf5fa08 -->
<!-- anchor: tests/test_checks_parent_child.py#test_a_comment_above_the_first_heading_answers_a_long_index_while_it_is_long @sha256:3290e1727fa1 -->

<!-- irminsul:ignore inventory-drift/unattributed-mention reason="a flag of git, the example this paragraph gives of a flag written alone" -->
An explained inventory entry of a kind with a mention pattern, as `cli-options`, makes a finding of a code span that names something shaped like one of its identities which the code does not declare, and the program the span invokes decides which finding. After one of this project's own programs, seen through a launcher and a path, it is `inventory-drift/unknown-mention`, certain: a flag our program does not have. After another program it is that program's, and is not judged. A span whose first word is a label, a variable or a key, as `Usage:`, `FOO=1` or the `run =` of a config example, opens with no command, and what follows may be a command line, a value or a sentence: it is this project's program's when one of its words is that program's name, and no program's otherwise, so the word after a label is never taken for another program whose flags go unjudged. A flag in a span attributed to no program, as one in a span that opens with a flag, in such a span that does not name this project's program, or after launchers alone, is `inventory-drift/unattributed-mention`, a hint declared `line`: `--no-verify` alone may be git's, which only a reader can tell, so a reasoned ignore comment on its line answers it. Its message says the span is attributed to no program, since another tool's name may stand before the flag. An identity of another shape, as a task name a configured kind's pattern finds, is taken as this project's: it is `unknown-mention` in a span attributed to no program too. Each of the two is reported once for a doc and an identity, at the first span, so a comment that answers a flag written alone does not hide the same flag after this project's program.
<!-- anchor: tests/test_checks_inventory_drift.py#test_a_bare_flag_may_be_any_tools_so_it_is_a_hint_on_its_line @sha256:4952ddfd44cd -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_an_ignore_comment_above_a_bare_flag_of_another_tool_answers_it @sha256:7822fe297150 -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_a_wrong_flag_of_ours_is_not_hidden_behind_the_same_flag_written_alone @sha256:bd699f98cdaa -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_a_flag_after_launchers_alone_is_attributed_to_no_program @sha256:679adc0fbd3e -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_a_span_that_opens_with_a_flag_is_no_programs_whatever_follows @sha256:3a96c1887beb -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_the_hint_says_the_span_is_no_programs_where_another_tool_stands_in_it @sha256:ebd2ed44b112 -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_a_span_that_opens_with_no_command_and_names_our_program_is_ours @sha256:dcc6868a40c5 -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_a_span_that_opens_with_no_command_and_names_no_program_of_ours_has_none @sha256:e6c659fff2f4 -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_our_program_is_recognised_past_a_variable_a_launcher_sets @sha256:72f89f3f1c15 -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_every_flag_of_a_list_in_a_config_example_is_judged @sha256:43c2a0d4b97f -->
<!-- anchor: tests/test_framework_packs.py#test_configured_kind_with_mention_pattern_reports_unknown_mentions @sha256:6a6ab1001f3a -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_a_config_assignment_is_not_an_invocation @sha256:139f9e5f51d7 -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_our_own_cli_is_recognised_behind_a_launcher_or_a_path @sha256:ea1bf64151df -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_another_programs_options_are_not_measured_against_ours @sha256:bceefb8b34ff -->

`schema-leak/pattern-match` is a hint declared `line`: a line that matches a definition pattern is a leaked type or an example of what a user writes, and only a reader can tell which. An example keeps a reasoned ignore comment on its line, or directly above its code block, fenced or indented, which covers every line of the block. An indented block is read as an unlabelled fence is, and a fence labelled with anything but `sql` or a label of a language profile is skipped. A run therefore fails on a leak only under `--fail-on hint`, the flag this repository's gate runs with.
<!-- anchor: tests/test_checks_schema_leak.py#test_a_model_in_a_fence_is_a_hint_that_fails_a_run_only_under_fail_on_hint @sha256:1fc6c017b21b -->
<!-- anchor: tests/test_checks_schema_leak.py#test_an_ignore_comment_above_the_fence_answers_a_users_model @sha256:b7a6eee013a9 -->
<!-- anchor: tests/test_a_line_is_code_when_commonmark_reads_it_as_code.py#test_an_indented_code_block_is_read_as_an_unlabelled_fence_is @sha256:14716621799d -->
<!-- anchor: tests/test_a_line_is_code_when_commonmark_reads_it_as_code.py#test_a_comment_above_an_indented_code_block_covers_every_line_of_it @sha256:328e6531338c -->

`adr-structure` and `rfc-structure` each name the sections their record requires and read them through `section_gaps` in `src/irminsul/checks/sections.py`, which reports a required level-2 section that is absent, repeated, or, when the list says it must be substantive, empty apart from comments and marked prompts. A heading is read as CommonMark reads it, so a section may be underlined with `===` or `---`, and its substance is cut from the lines under that heading, a fenced or an indented code block left out: a required section that holds only one is empty, `adr-structure/empty-decision` for the Decision and `rfc-structure/missing-section` for an owner's section. `adr-structure` requires substance of `## Decision` alone, so a record may leave the other four to the template's comments; `rfc-structure` requires it of every owner's section its weight asks for, and does not report a repeated one. `adr-structure` also reads each record's `governs:`. A stable record whose list is absent, empty or emptied by its own `!` entries is `adr-structure/missing-governs`, and an entry of a stable or draft record that names nothing is `adr-structure/unresolved-governs`; a superseded record is asked neither. A `governs:` list on a doc that is no decision record, the decisions `INDEX.md` included, has no effect and is `adr-structure/misplaced-governs`. A deprecated or removed doc is not asked about it, and neither is an implemented RFC, since taking the list out would be an edit to a sealed record.
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_a_decision_under_an_underlined_heading_is_read @sha256:157e2476759e -->
<!-- anchor: tests/test_checks_adr_structure.py#test_a_decision_holding_only_a_code_block_is_empty @sha256:fb7e8b9b7543 -->
<!-- anchor: tests/test_checks_rfc_structure.py#test_an_owners_section_holding_only_a_code_block_is_empty @sha256:ad9ada646663 -->
<!-- anchor: tests/test_checks_adr_structure.py#test_a_stable_record_with_no_list_is_reported @sha256:5482c01069ef -->
<!-- anchor: tests/test_checks_adr_structure.py#test_a_draft_with_no_list_is_warned_and_a_superseded_record_is_not_asked @sha256:c80dbb13ff99 -->
<!-- anchor: tests/test_checks_adr_structure.py#test_a_list_on_a_doc_that_is_no_record_is_reported_on_its_line @sha256:249c4b971569 -->

A decision record may close with `## Changes`, the log of the edits to its Decision, and `changes_items` in `src/irminsul/checks/sections.py` reads it for the two checks that judge it. An item is an entry of a list that stands in the section itself, with the lines it wraps over and any list nested in it, so one item is one change. `adr-structure/malformed-changes` reports a `##` section that follows it, on the line of the `## Changes` heading, and, each on its own line, text that belongs to no item, such as a paragraph, a sub-heading or a comment, an item that opens with no `YYYY-MM-DD:` date of a day that exists, an item that holds no letter or digit after its date, comments left out, and an item dated earlier than the dated one before it. A last section that is empty is not reported.
<!-- anchor: tests/test_checks_sections.py#test_changes_items_are_the_entries_of_a_list_in_the_section @sha256:bed8196cb5c9 -->
<!-- anchor: tests/test_checks_sections.py#test_an_item_that_says_nothing_beyond_its_day_is_blank @sha256:29199818a18a -->
<!-- anchor: tests/test_checks_adr_structure.py#test_an_undated_changes_item_of_a_draft_is_an_error_on_its_line @sha256:3b9f73ec3b4e -->
<!-- anchor: tests/test_checks_adr_structure.py#test_a_changes_section_of_another_shape_is_reported_where_it_breaks @sha256:81a35cfebd4c -->
<!-- anchor: tests/test_checks_adr_structure.py#test_a_changes_section_in_shape_is_silent @sha256:303810456f7b -->

## What a run consists of

Five enforcements are passes, in `PASSES` in `checks/pipeline.py` rather than in `REGISTRY`, so no `checks.enabled` list can leave one out. `co-change`, `diff-integrity` and `new-dependency` judge a change: they read its range from the graph and report nothing for a graph without one. `CHANGE_PASSES` names them, and a test fails when a pass that reads `DocGraph.change` is missing from it, so the test that each reports nothing without a range asks every one of them. `history-depth` judges the checkout, and `adoption-record` the record the ownership checks take their exceptions from; both scope themselves by the names of the checks the run is making. `run_checks` assembles every run that reaches a verdict — the selected checks, then the passes, then ignore comments, classes, the trailer step and the baseline — and `RunResult.failed` is the one rule that turns it into pass or fail. `irminsul check`, the [change](change.md) lifecycle gates, `context --after-edit` and the [MCP server](mcp-server.md)'s `check` tool each ask it for their run, so a run means the same thing wherever it is asked for; a view of one check's items, such as `irminsul fix` or `list undocumented`, takes that check through `run_check`, which reaches no verdict.
<!-- anchor: src/irminsul/checks/pipeline.py#CHANGE_PASSES @sha256:14a5db692c54 -->

`glossary-discipline/unlinked-term` reads a doc's body through the mask its fixer writes through, `_masked_for_link` in `checks/glossary.py`, and both ask `_use_to_link` where a term's first use is, so a finding stands on the term's first use in that text, the use its fix links unless another entry's fix, applied in the same run, takes it first, as where two entries' match strings overlap. The mask blanks code blocks, fenced or indented, code spans, comments and headings as the parse reads them, a span that wraps over a line break or is fenced by two backticks and an underlined heading included, and links, reference definitions and written-out addresses each as a pattern recognises it, so a doc that names a term in a heading or in a link's text and nowhere in its prose is not reported. Those patterns are not a Markdown parse: what they do not recognise, such as a link whose text runs over a line break, reads as prose to both, and is reported and linked. The glossary itself is asked for no link. An implemented RFC is neither asked nor linked, by the detector or by the fixer, since the link would be a change to a sealed record, which `diff-integrity/implemented-rfc-changed` refuses and no trailer answers; `glossary-discipline/forbidden-synonym` passes over it too, since the edit that answers a synonym the glossary forbids after the RFC was finalized is such a change. `irminsul fix --only glossary-discipline --confirm` answers a finding by writing the link. The fix is held until `--confirm` because it edits prose without reading it: a term inside a quoted example is linked like any other, so its edits are read before they are committed.
<!-- anchor: tests/test_checks_glossary.py#test_a_term_is_reported_only_where_the_fixer_can_link_it @sha256:57f825177e0b -->
<!-- anchor: tests/test_checks_glossary.py#test_the_fix_links_the_use_the_finding_points_at_and_answers_it @sha256:e1f26e1ecd0c -->
<!-- anchor: tests/test_checks_glossary.py#test_the_fix_leaves_an_address_that_holds_the_term_as_it_is @sha256:757afb4290c7 -->
<!-- anchor: tests/test_checks_glossary.py#test_each_term_of_a_doc_is_reported_and_fixed_at_its_own_first_use_in_prose @sha256:f534d9f4126c -->
<!-- anchor: tests/test_checks_glossary.py#test_a_term_used_first_where_no_link_goes_beside_one_in_prose_gets_no_fix @sha256:f1db710fdd9a -->
<!-- anchor: tests/test_checks_glossary.py#test_the_glossary_itself_is_not_asked_to_link_its_terms @sha256:d86dd45a8fda -->
<!-- anchor: tests/test_checks_glossary.py#test_an_implemented_rfc_is_neither_asked_to_link_a_term_nor_linked_by_the_fix @sha256:f59143ea9ee0 -->
<!-- anchor: tests/test_checks_glossary.py#test_the_fixer_leaves_an_implemented_rfc_alone_whatever_finding_it_is_handed @sha256:3dc125ff0bd7 -->
<!-- anchor: tests/test_checks_glossary.py#test_an_implemented_rfc_is_not_reported_for_a_synonym_the_glossary_forbids_later @sha256:9d6a5b65bdb2 -->

How many link results a run read from the `external-links` cache is a fact about the run that nothing answers, so it is in the summary and is no finding. No check hands it over. `run_checks` records when the run began, as `RunResult.started`, and after the run `cached_links` in `checks/render.py` asks `cache_reads` in `checks/external_links.py`, which counts each linked URL whose stored result was observed before that instant: the run stores every result it requests under the time of the request, so an older one was read and not requested. A cached failure is counted like a cached success, and a URL that two docs link is counted once. `check` prints the count and the time of the oldest observation on the line before its counts, in the plain and the GitHub formats, and `--format json` gives both as `cached_links` in `summary`, a key that is absent when nothing was read; a run with a baseline or with `--delta` gives it the same way. A run given a diff range says it too, though it leaves time findings out, since the count blames no change. `context --after-edit` does not print it. The cache is read after the run, so what another run writes to it meanwhile is not told apart: under `--delta` the base pass runs before the summary is made, and a result that expired between the two passes is requested by the base pass and then missing from the count. Deleting the cache file requests every link again. Lowering `checks.external_links.ttl_hours` requests again each reachable result older than the new lifetime; an unreachable one is kept for an hour whatever the setting.
<!-- anchor: tests/test_checks_external_links.py#test_the_mcp_check_tool_carries_the_cached_count @sha256:46164db8c437 -->
<!-- anchor: tests/test_checks_external_links.py#test_a_cached_failure_is_counted_and_still_reported @sha256:7ba90260ca21 -->
<!-- anchor: tests/test_checks_external_links.py#test_a_url_linked_from_two_docs_is_counted_once @sha256:8d45865dde87 -->
<!-- anchor: tests/test_checks_external_links.py#test_the_count_is_given_by_a_run_that_hides_or_compares_findings @sha256:2b9971ee3431 -->
<!-- anchor: tests/test_checks_external_links.py#test_the_summary_says_how_many_results_came_from_the_cache_and_the_oldest @sha256:cde22435a137 -->
<!-- anchor: tests/test_checks_external_links.py#test_the_json_summary_carries_the_cached_count_and_no_finding_does @sha256:8ca26b89927b -->
<!-- anchor: tests/test_checks_external_links.py#test_only_the_results_the_run_did_not_request_are_counted @sha256:be71f7d0a02a -->
<!-- anchor: tests/test_checks_external_links.py#test_a_run_that_reads_nothing_from_the_cache_says_nothing_about_it @sha256:0c16ee5d9ec1 -->
<!-- anchor: tests/test_checks_external_links.py#test_a_run_given_a_diff_range_still_counts_what_came_from_the_cache @sha256:bf899523eb67 -->

`co-change` counts a doc as shipped with its code only when the doc's words changed. `cosmetic_docs` reads both ends of each changed doc of the graph, and no other changed file, with whitespace collapsed and pins left out, through `without_pins`, the reading `diff-integrity/decision-rewritten` compares a Decision with, so a blank line in the owning doc, or a re-pin of it, leaves the warning standing and the warning says the doc changed only in pins or whitespace: the re-pin answers the drift, and a trailer or an edit answers `co-change`. That reading is not exact, in either direction. A claim's first pin sends the frontmatter through the YAML writer, so where the writer changes more than whitespace, as a list written `[a,b]` or a null written `~`, the re-pin still counts as an edit. And an edit that `without_pins` reads as no change counts as none: an anchor marker swapped for the words that spell it, which `diff-integrity/anchor-removed` reports, or a YAML comment added under a claim's pins. Where a doc's frontmatter nests deeper than the round-trip YAML reader follows, which is shallower than what the graph loads, its claim pins stay in the reading, so a claim pin that moved counts as an edit; its anchor pins are still left out.
<!-- anchor: tests/test_cli_cochange.py#test_cochange_is_not_satisfied_by_a_re_pin_alone @sha256:46d1cf290a88 -->
<!-- anchor: tests/test_cli_cochange.py#test_cochange_is_not_satisfied_by_a_whitespace_only_doc_edit @sha256:ed248d159ccb -->
<!-- anchor: tests/test_cli_cochange.py#test_cochange_is_satisfied_by_a_re_pin_with_an_edit @sha256:c6735e2d3761 -->
<!-- anchor: tests/test_cli_cochange.py#test_cochange_reads_no_changed_file_that_is_no_doc @sha256:c6acfeb52af7 -->

Under `--source-diff`, `co-change` reads the range of each sibling source repository as it reads this repository's own. `ChangeRange.sources` holds one `SourceRange` for each repository, its files in the display spellings a `describes` glob uses, and the pass reports once for each range, so a doc that claims a file in both repositories gets two findings. A doc ships with code changed there by changing in this repository's range. The trailer step reads the trailers of each of those ranges too, and a trailer answers only for what the range of its own repository changed: a commit of one repository is neither before nor after a change in another, so the lapse rule cannot be asked of it, and the finding's suggestion names such a trailer as not a commit of the repository that changed the file.
<!-- anchor: tests/test_private_docs_siblings.py#test_a_doc_that_claims_a_file_in_each_repository_is_asked_once_for_each @sha256:c964a98a7d0b -->
<!-- anchor: tests/test_private_docs_siblings.py#test_a_doc_edited_in_this_repositorys_range_ships_with_the_other_ones_change @sha256:df3d81dfd0db -->
<!-- anchor: tests/test_private_docs_siblings.py#test_a_later_change_to_the_claimed_file_in_the_code_repository_lapses_its_trailer @sha256:4b08e9a247c2 -->
<!-- anchor: tests/test_private_docs_siblings.py#test_uncommitted_work_in_the_code_repository_is_later_than_its_trailer @sha256:bc33a2e167ee -->

The trailer step is the one place an `Irminsul-Reviewed` commit trailer accepts a finding. It is neither a check nor a pass, and `finish` runs it after classes. `parse` reads a trailer as a code, a path, an optional subject and a reason, and `acknowledge` matches it to a finding by that code, path and subject, and only when the code declares `trailer`. A trailer covers the changes up to its own commit: a later commit of the change, or uncommitted work, that touches a file the finding is about lapses it, and the finding's suggestion says so. `uncommitted_about` names the files a finding is about that hold uncommitted work: `placement` reads it to put the trailer in the message of the commit to come, and `awaits_commit` to say that no commit of the change can answer the finding yet, which is what `context --after-edit` does not fail on ([context](context.md)). An accepted finding stays at info under its own code and quotes the reason. A trailer that does not parse, gives no reason (the printed `...` counts as none, so a trailer pasted unedited accepts nothing), or names a code not declared `trailer` is reported as `acknowledgement/invalid`. One that matches no finding, a doc's id among them, is `acknowledgement/unused`, and when a finding on its path and subject carries another code that declares `trailer`, the message names that code, because the trailer named the wrong one. Both are reported only by a run that names its checks, so a view of one check's items reports neither.
<!-- anchor: src/irminsul/checks/acknowledgement.py#acknowledge @sha256:9ef4dde1ac66 -->

**A check may delegate error reporting only where the calling execution path guarantees that the responsible validation runs.** `uniqueness` and `test-ownership` say nothing about an unreadable adoption record because the `adoption-record` pass reports it, and that holds only while every path runs the pass. So a test replaces every entry in `PASSES` with a sentinel and asserts each entry point fired all of them, and another reads the source so that nothing outside `checks/pipeline.py` calls a check's `run`.

The range every diff pass reads is resolved once, by `resolve_change_range` in `checks/change_range.py`, and carried on the graph: git supplies the merge base and the changed paths, from a base that `resolve_change_base` accepts, or refuses with the one sentence every command prints for it ([Git helpers](git.md)), and `after_text` and `after_paths` there give `co-change`, `diff-integrity`, `new-dependency` and the review queue the same after side — the working-tree text and the files `listed.py` lists, or `HEAD` under `--committed-only` — while under `--source-diff` `source_ranges` in `adoption.py` reads each sibling source repository's own range by the same rule, and names each root it cannot read with that sentence. So this component depends on `git` and `adoption-record`.

**`diff-integrity` reads protection from the base, never from the change under review.** Which folders hold sealed records, where the baseline lives, and whether a claim governs its evidence all come from the merge base; otherwise a change could lower its own protection in one commit and edit freely in the next ([RFCs have four states, and git history seals decided records](../decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)). `JudgedChange` in `checks/judged_change.py` is the change as every seal reads it, the configuration the merge base holds beside the change's own, so that rule is written once. The seal on the adoption record, in `checks/adoption_seal.py`, reads the change through it and imports nothing else of the pass, which is what lets the record's claims cite that seal without the others ([adoption record](adoption-record.md)). Every setting is sealed under its dotted name: `_SEALS` in `checks/diff_integrity.py` says which way each known setting weakens, and the schema is walked rather than listed, so a setting outside the map is still reported from the day it is added rather than sealed by somebody remembering to ([A change may not lower its own gates](../decisions/a-change-may-not-lower-its-own-gates.md)).
<!-- anchor: src/irminsul/checks/diff_integrity.py#_SEALS @sha256:62e9d66dc316 -->
<!-- anchor: src/irminsul/checks/judged_change.py#JudgedChange @sha256:05cbc6a192d1 -->

A narrowing of a setting that names files is judged against the disk. `_Disk` in `checks/diff_integrity.py` reads what the base's configuration read in the tree the change leaves: the files under a source root or a test root the change removed, the files `paths.test_patterns` named as tests before it was emptied, and a file removed from `paths.extra_docs` or `paths.history_docs`. Where one of those files is still there and nothing the change keeps does for it what the setting did, the finding is `diff-integrity/files-dropped`, certain, in place of the hint `source-excluded` or `extra-doc-removed`, and it names the files. What such a file loses differs by setting: a source root's are no longer read, an extra doc's are no longer read as guidance, though `links` still checks the links of one that `paths.history_docs` names (one read as guidance without the setting, such as `docs/CONTRIBUTING.md`, is `files-dropped` all the same), a history file's links are no longer checked, a test root's are no longer held to the rule that every test has an owner, and a pattern's are read as source. A test root turned into a source root is `files-dropped` for that reason: the source walk reads its tests and holds none of them to that rule. A root removed with its files, a source root replaced by any root that holds it, a test root replaced by a test root that holds it, a root left holding only what gitignore excludes, and patterns whose files the enabled languages still name as tests each stay the hint, and a root or an extra doc that is only respelled, as `./lib/` for `lib`, is no change. A file removed from `paths.history_docs` that is still read as a doc or a guidance file, as one moved to `paths.extra_docs` is, has not lost the check of its links, so it stays `extra-doc-removed`, as one the change deletes does.
<!-- anchor: tests/test_diff_integrity_bypasses.py#test_a_file_taken_off_the_history_list_is_reported_under_the_name_of_the_list @sha256:23fb860da74e -->
<!-- anchor: tests/test_diff_integrity_bypasses.py#test_a_narrowing_is_certain_only_while_the_files_it_drops_are_on_disk @sha256:4d5f8c9211bb -->

A base configuration that does not load is read back through its history. `_base_config` in `checks/judged_change.py` is the one loader the config seal and the adoption seal share. Where the `irminsul.toml` at the merge base is not valid TOML, or holds a value the schema refuses, it reads the versions that the commits before the base gave the file, newest first, and uses the first that loads. The change that repairs the file is so compared with the configuration from before it broke, and a setting it loosens beside the repair is still `setting-weakened`. Only where no version loads is `diff-integrity/base-config-unreadable` reported, at info, since no change can repair its own base: config changes, sealed folders and the adoption record are then judged by the change's own configuration.
<!-- anchor: tests/test_diff_integrity.py#test_a_base_config_that_does_not_load_is_read_as_the_newest_earlier_one_that_loads @sha256:427d87bc04b4 -->
<!-- anchor: tests/test_diff_integrity.py#test_a_base_no_version_of_whose_config_loads_fails_no_run @sha256:1ec1bed32e43 -->

`diff-integrity/claim-downgraded` compares each claim's `relation` at the merge base with the one the change ends on. A claim moved to another doc is the same claim, by its id and sentence, so it is compared with what that doc declares, and the finding stands on that doc and says where the claim came from; `governing-claim-changed` reads a moved governing claim the same way, so a move releases neither. A claim that asked for a review when it and its evidence part, by `review-on-divergence` stated or left out, and follows its evidence now is reported under the claim's id: a hint, since the change may be right that the sentence only reports what its evidence does, and a trailer naming the id says so. A governing claim turned the same way is `governing-claim-changed` alone, and a claim that followed its evidence at the base is not reported when a later change removes it, since the downgrade was the decision and was asked about when it was made. Without the hint, a claim could be turned to follow its evidence in one change and removed in the next with nothing asked, which would get round `claim-removed`, the finding for removing a claim that still asks for review.
<!-- anchor: tests/test_diff_integrity.py#test_a_claim_is_downgraded_when_it_asked_for_review_at_the_base_and_follows_now @sha256:ef56464f27be -->
<!-- anchor: tests/test_diff_integrity.py#test_a_claim_moved_to_another_doc_is_judged_where_it_is_declared_now @sha256:ac3ac9d7da47 -->
<!-- anchor: tests/test_diff_integrity.py#test_a_governing_claim_moved_to_another_doc_may_not_be_weakened_on_the_way @sha256:2da625f2798c -->
<!-- anchor: tests/test_diff_integrity.py#test_removing_a_claim_that_already_followed_its_evidence_is_not_reported @sha256:c943cbcd3d63 -->

`diff-integrity/decision-rewritten` compares an accepted record's `## Decision` at the merge base with where the change ends, so it asks about a rewrite any commit of the change made. The section is cut at the parse's headings, so a `##` line inside a fenced block in it does not end it. Each version is cut as written and its anchors' pins are left out of the cut text only, so what the leaving out writes cannot turn a line above a rule into a heading or change the Decision's own heading. Its message quotes where the Decision first differs, as it reads now and as it read at the base, so the reader sees which edit it is about. It is an error, reported while the record's `## Changes` holds no more items than it did at the merge base, whether the decision changed or only its wording was corrected: comparing words does not tell the two apart. A new item answers it and no trailer does. The items are counted at the merge base and now, so rewording an old item is no gain, and one new item answers every rewrite the change made of that record's Decision. The count reads neither the date nor the words of an item: `adr-structure/malformed-changes` is what reports an item that lacks either, so a date alone still fails the run, and where `checks.enabled` leaves out `adr-structure`, such an item answers this finding too.
<!-- anchor: tests/test_diff_integrity.py#test_a_date_alone_does_not_confirm_a_rewritten_decision @sha256:5a0da08f5221 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_a_hash_line_in_a_fence_does_not_end_the_decision @sha256:259d916aa53a -->
<!-- anchor: tests/test_diff_integrity.py#test_a_rewritten_decision_is_quoted_where_it_differs @sha256:93dd16a67662 -->
<!-- anchor: tests/test_diff_integrity.py#test_an_anchor_line_above_a_rule_does_not_hide_a_rewrite_of_the_decision @sha256:54c9f79c1dc5 -->
<!-- anchor: tests/test_diff_integrity.py#test_an_anchor_on_the_decision_heading_does_not_hide_a_rewrite_of_the_decision @sha256:5c48c08fe84e -->
<!-- anchor: tests/test_diff_integrity.py#test_a_decision_edit_with_no_changes_item_is_reported @sha256:a8ad2f77ef91 -->
<!-- anchor: tests/test_diff_integrity.py#test_a_decision_edit_with_its_item_is_answered @sha256:cebc5c94e93f -->
<!-- anchor: tests/test_diff_integrity.py#test_one_new_item_answers_every_edit_of_the_change @sha256:2782d3ebaf9e -->
<!-- anchor: tests/test_diff_integrity.py#test_an_undated_item_answers_where_adr_structure_is_left_out @sha256:e27dfbd9e1fb -->
<!-- anchor: tests/test_diff_integrity.py#test_rewording_an_old_item_is_no_gain @sha256:73e8eed17a81 -->
<!-- anchor: tests/test_acknowledgement.py#test_no_trailer_answers_a_rewritten_decision @sha256:e0e9875e7624 -->

`diff-integrity/foundation-changed` compares the body of each doc in the foundation layer at the merge base with where the change ends. `_foundation_changes` reads both through `_body_wording`, which leaves out frontmatter and comments, so an anchor added, retargeted or re-pinned is no change, and then, as `decision-rewritten` does, white space, backticks and an inline link's target. A doc added, deleted, or moved into or out of the layer is reported, except a doc that the change that adopts Irminsul, as `_adopting` judges it, adds to the layer or moves into it: that change is still told of an edit or removal of a foundation doc its base held. A rename inside the layer, once git sees it, is read at its old path, and a doc written where the renamed one was is compared with what the base held there.
<!-- anchor: tests/test_diff_integrity.py#test_prose_put_inside_a_comment_is_reported @sha256:6000a58014f6 -->
<!-- anchor: tests/test_diff_integrity.py#test_adopting_irminsul_is_not_told_of_the_foundation_docs_it_adds @sha256:ab573a68dbe7 -->
<!-- anchor: tests/test_diff_integrity.py#test_adopting_irminsul_is_not_told_of_a_doc_it_moves_into_the_foundation @sha256:d4186c991ead -->
<!-- anchor: tests/test_diff_integrity.py#test_a_repository_that_already_uses_irminsul_is_told_of_a_new_foundation_doc @sha256:b698d4fa8246 -->
<!-- anchor: tests/test_diff_integrity.py#test_adopting_irminsul_is_told_of_a_change_to_a_foundation_doc_it_found @sha256:89e14e59111f -->
<!-- anchor: tests/test_diff_integrity.py#test_a_doc_written_where_a_renamed_foundation_doc_was_is_reported @sha256:4ddac290d4a8 -->
<!-- anchor: tests/test_diff_integrity.py#test_a_narrowed_non_goal_is_a_hint_naming_the_doc @sha256:16660e2f1c60 -->
<!-- anchor: tests/test_diff_integrity.py#test_an_edit_that_leaves_the_body_prose_is_not_reported @sha256:dfb739113630 -->
<!-- anchor: tests/test_diff_integrity.py#test_a_new_foundation_doc_is_reported @sha256:9a5c15bc3e91 -->
<!-- anchor: tests/test_diff_integrity.py#test_a_deleted_foundation_doc_is_reported @sha256:e9fa665a67bb -->
<!-- anchor: tests/test_diff_integrity.py#test_a_doc_moved_across_the_foundation_boundary_is_reported @sha256:4d81dbb6c33a -->
<!-- anchor: tests/test_diff_integrity.py#test_a_foundation_doc_renamed_inside_the_layer_is_not_reported @sha256:583963e538b6 -->

`diff-integrity/changes-rewritten` looks for each dated item that a decision record's `## Changes` held at the merge base among the items it holds now, and quotes the one it does not find. It reads an item's words as `decision-rewritten` reads a Decision, so rewrapping an item, retargeting a link in it and reducing an inline link to its text are no edit. It compares no order, which is `adr-structure/malformed-changes`'s to judge, so sorting the items is no edit either. The record's status does not matter here, and a record the change renamed is read under its new path. An item that opened with no `YYYY-MM-DD:` date at the base is found by its words after any `YYYY-MM-DD` they open with, so it may gain the date `adr-structure/malformed-changes` asks for and is still reported when it is removed or reworded. An item that said nothing at the base is not looked for, so it may gain the words that check asks for. The items of a record the change deletes are not compared: a record stable at the base is `accepted-decision-removed` unless another record holds its text, and deleting one that was not stable raises neither.
<!-- anchor: tests/test_diff_integrity.py#test_altering_a_merged_changes_item_is_an_error @sha256:6b3e02ab78da -->
<!-- anchor: tests/test_diff_integrity.py#test_an_edit_that_changes_no_word_of_an_item_passes @sha256:505fe7a57c14 -->
<!-- anchor: tests/test_diff_integrity.py#test_an_item_with_no_date_may_be_put_under_one @sha256:628fd045c631 -->
<!-- anchor: tests/test_diff_integrity.py#test_an_item_with_no_date_at_the_base_keeps_its_words @sha256:ebd8872d6678 -->
<!-- anchor: tests/test_diff_integrity.py#test_an_item_that_said_nothing_may_gain_its_words @sha256:fe3d306df555 -->
<!-- anchor: tests/test_diff_integrity.py#test_deleting_a_record_that_was_not_stable_is_not_reported @sha256:a1e9971162c5 -->
<!-- anchor: tests/test_diff_integrity.py#test_the_items_of_a_renamed_record_are_kept_whatever_its_status @sha256:9ea7a3134d71 -->

`diff-integrity/accepted-decision-removed` reports a decision record that was stable at the merge base and is gone with no other record holding its text, and one that is still there with a `status` other than `stable`, renamed or not, because either way its decision is no longer in force. A record that `irminsul fix` deprecates because another doc supersedes it is asked about too. A trailer answers it, naming the path the record had at the base, which is the finding's path and its subject.
<!-- anchor: tests/test_diff_integrity.py#test_a_record_no_longer_stable_is_reported_as_removed @sha256:042bd7f79116 -->
<!-- anchor: tests/test_acknowledgement.py#test_a_reviewed_fold_of_a_record_is_info_under_its_own_code @sha256:2ca233ea1865 -->

A removed anchor, inventory entry or implemented RFC is answered by a trailer too, and each finding names what was removed as its subject, because the trailer step matches a finding by its path and its subject, and one doc can lose two things in one change. `diff-integrity/anchor-removed` names the anchor as `path#symbol`, or as the bare path when it bound a whole file. `diff-integrity/inventory-removed` names the entry as `source#kind`, since a doc may hold two entries on one source. `diff-integrity/implemented-rfc-removed` names the RFC's own path, which is the trailer's path too, so folding an implemented RFC into a decision record has an answer. Without a trailer each stays an error, and a trailer that names one of two removed anchors leaves the other one.
<!-- anchor: tests/test_acknowledgement.py#test_a_reviewed_pruned_paragraph_is_info_quoting_its_reason @sha256:bf7bb4ab1528 -->
<!-- anchor: tests/test_acknowledgement.py#test_the_same_pruned_paragraph_with_no_trailer_is_an_error @sha256:70be5d9a38c0 -->
<!-- anchor: tests/test_acknowledgement.py#test_a_trailer_naming_one_of_two_removed_anchors_leaves_the_other_an_error @sha256:ad1fd3130a6f -->
<!-- anchor: tests/test_acknowledgement.py#test_a_trailer_naming_the_bare_path_accepts_a_removed_whole_file_anchor @sha256:fc3d718f5756 -->
<!-- anchor: tests/test_acknowledgement.py#test_a_reviewed_inventory_entry_removal_is_info_and_the_entry_that_stays_is_silent @sha256:e24f87ea90c2 -->
<!-- anchor: tests/test_acknowledgement.py#test_a_reviewed_inventory_entry_removal_leaves_the_entry_that_stays_judged_as_before @sha256:1c51e204117b -->
<!-- anchor: tests/test_acknowledgement.py#test_the_same_inventory_entry_removal_with_no_trailer_is_an_error @sha256:46d311b74596 -->
<!-- anchor: tests/test_acknowledgement.py#test_a_reviewed_removal_of_an_implemented_rfc_is_info_quoting_its_reason @sha256:5ec3dfb4c8cd -->
<!-- anchor: tests/test_acknowledgement.py#test_the_same_removal_with_no_trailer_is_an_error @sha256:1896cbdf355a -->

`diff-integrity/anchor-removed` lets an anchor go only when what it named is gone, which it reads as the two seals on claims read it, through `Resolution.gone`: the file is missing, its type has no finder and no marker names the part, or the file's finder read it and found no such name. A target that does not resolve is still there, as a heading two share, a marker closed and never opened or a file that does not parse, because none of those shows the code went, and the finding says which of the two it met. An anchor on a directory never named a file, so removing it is correcting it. Where the code did go from a file that can no longer be read, nothing can show it, and the trailer is the answer. The seal resolves the anchor in the working tree, under `--committed-only` too, where the seals on claims read the commit.
<!-- anchor: src/irminsul/anchors.py#Resolution.gone @sha256:841db3a9d779 -->
<!-- anchor: tests/test_diff_integrity.py#test_removing_an_anchor_whose_target_only_stopped_resolving_is_an_error @sha256:285603748401 -->
<!-- anchor: tests/test_diff_integrity.py#test_removing_a_whole_file_anchor_whose_file_survives_is_an_error @sha256:7e774f971581 -->
<!-- anchor: tests/test_diff_integrity.py#test_removing_an_anchor_whose_target_is_gone_is_allowed @sha256:ae401cfb2b9a -->
<!-- anchor: tests/test_diff_integrity.py#test_removing_an_anchor_on_a_directory_is_allowed @sha256:6c9b84eaf0ac -->
<!-- anchor: tests/test_diff_integrity.py#test_a_trailer_answers_an_anchor_whose_code_went_from_a_file_that_cannot_be_read @sha256:e51066c2e296 -->

`diff-integrity/owner-changed` is reported while a doc that claimed a file at the base, and no longer does while another doc does, still names it: a file the change moved, or one a second claim was narrowed away from, as when an overlap is fixed. <!-- anchor: tests/test_diff_integrity.py#test_a_second_claim_narrowed_away_is_not_reported_as_a_move @sha256:22c9841dd603 --> `leftovers` in `src/irminsul/ownership_moves.py` reads the old owner's body sentence by sentence, with `prose_sentences`, the reader of the review queue, and gives each sentence that names the file by its path or its file name, so the check and the `moved-file` items of `list review --changed` are the same sentences ([new, list and fix](new-list-regen.md)). The finding stands on the old owner at the first such sentence, which it quotes, one for each moved file, with the file as its subject. It stands while any sentence of the old owner names the file, so only taking the name out clears it: a sentence corrected to say where the file went still names it, and is acknowledged by a trailer that names the file, as is any mention that is right. The reading is by name, so it also reports a sentence that uses the file's bare name for another file, as `__init__.py` is every package's, one that names a longer file the name opens, as `a.py.bak`, and a name inside a comment that does not open its line; each takes the same trailer. A split that moves the prose with the file reports nothing, and a link between the two docs answers nothing, since a link says nothing about the prose the old doc kept ([Docs are atoms in six layers, and code has one owner](../decisions/docs-are-atoms-in-six-layers-and-code-has-one-owner.md)).
<!-- anchor: tests/test_diff_integrity.py#test_a_file_moved_to_another_doc_is_a_hint_and_its_old_prose_is_listed @sha256:5ea8e0896870 -->
<!-- anchor: tests/test_diff_integrity.py#test_a_moved_file_the_old_owner_no_longer_names_is_not_reported @sha256:f568c9a1740e -->
<!-- anchor: tests/test_diff_integrity.py#test_a_sentence_corrected_to_say_where_the_file_went_still_names_it @sha256:791866759e7f -->
<!-- anchor: tests/test_diff_integrity.py#test_a_name_shared_with_another_file_or_opening_a_longer_one_is_reported @sha256:415ff2f79ca6 -->
<!-- anchor: tests/test_diff_integrity.py#test_a_link_between_the_two_docs_does_not_answer_a_leftover_mention @sha256:c253555b7ffb -->
<!-- anchor: tests/test_diff_integrity.py#test_a_trailer_that_names_the_moved_file_acknowledges_the_old_owners_mention @sha256:070884c41025 -->
<!-- anchor: tests/test_diff_integrity.py#test_each_moved_file_the_old_owner_names_is_reported_once_at_its_first_sentence @sha256:065f586c302f -->

`diff-integrity/implemented-rfc-changed` compares an implemented RFC with what it was, the comments of its body aside, which is where an anchor with its pin, and an ignore comment, are written. So running `anchors --re-pin` inside one is no change to the record, and neither is respelling an anchor whose function was renamed, taking out an ignore comment that waives nothing any more, or adding one with its reason: each answers a finding that stands in the RFC and changes no word a reader sees. Whether an anchor may go is for `diff-integrity/anchor-removed` to judge, as in any doc.

`same_but_comments` in `src/irminsul/checks/sealed_text.py` compares the two line by line. A comment is one the parse finds, so one shown in a code span or a code block is text, and a sentence put into a comment, or taken out of one, is a change. Apart from the white space that ends the file, spacing may differ only beside a comment, since taking one out leaves some: the spaces of a line that holds one, its code spans aside, and the blank lines around one on a line of its own, where one of them stays if there were any. A comment that turns another line into something else is a change too: one between two rows ends the table, and one put at the front of a line makes the line HTML, so its Markdown shows as it is typed. Write it after the words it is about, or below the block. Taking one out from the front of a line is no change, and neither is taking out one that wraps, as long as the text before and after it then stands on one line. `foundation-changed` leaves comments out as well, but compares words, which here would let a sealed record change a link's target.

A claim's pin stands in the frontmatter, so the old version is first given the `pinned` maps of the new one by `with_claim_pins_of`, through the writer the re-pin uses, which writes the whole frontmatter back where a map changed. A reference pointed at a doc the same change renamed is no change either. Any other edit of an implemented RFC is an error, which no trailer answers: a word of prose, a blank line, or frontmatter laid out again where no claim's pin changed.
<!-- anchor: src/irminsul/checks/sealed_text.py @sha256:0243fc421a66 -->
<!-- anchor: src/irminsul/frontmatter_edit.py#with_claim_pins_of @sha256:c941b5d653ea -->
<!-- anchor: tests/test_sealed_text.py#test_a_comment_added_or_taken_out_leaves_the_text_the_same @sha256:567839328270 -->
<!-- anchor: tests/test_sealed_text.py#test_a_comment_may_leave_the_front_of_a_line_and_not_be_put_there @sha256:40e99d0d784b -->
<!-- anchor: tests/test_sealed_text.py#test_a_comment_that_makes_another_line_something_else_is_a_change @sha256:60863017315e -->
<!-- anchor: tests/test_diff_integrity.py#test_an_anchor_of_an_implemented_rfc_may_change_once_its_code_is_gone @sha256:59fe46f0278b -->
<!-- anchor: tests/test_diff_integrity.py#test_removing_an_ignore_comment_that_waives_nothing_answers_it_in_an_implemented_rfc @sha256:02181f2acbe5 -->
<!-- anchor: tests/test_sealed_text.py#test_every_other_edit_is_a_change @sha256:ca6deb708399 -->
<!-- anchor: tests/test_sealed_text.py#test_the_frontmatter_is_compared_as_written @sha256:ff93a6845d71 -->
<!-- anchor: tests/test_diff_integrity.py#test_moving_an_anchors_pin_in_an_implemented_rfc_is_not_a_change @sha256:202993da3f29 -->
<!-- anchor: tests/test_diff_integrity.py#test_re_pinning_a_drifted_claim_of_an_implemented_rfc_answers_the_drift_and_trips_no_seal @sha256:5249ad6d9ef2 -->
<!-- anchor: tests/test_diff_integrity.py#test_a_bare_re_pin_of_an_implemented_rfc_trips_no_seal @sha256:fedd9495115c -->
<!-- anchor: tests/test_diff_integrity.py#test_moving_a_pin_together_with_a_prose_edit_is_still_a_change @sha256:26e44e7b4a33 -->
<!-- anchor: tests/test_diff_integrity.py#test_frontmatter_laid_out_again_is_a_change_where_no_claims_pin_moved @sha256:91a88a5195e0 -->
<!-- anchor: tests/test_diff_integrity.py#test_an_anchor_swapped_for_the_words_that_spell_it_is_a_change @sha256:503989f685cd -->
<!-- anchor: tests/test_diff_integrity.py#test_an_edit_of_an_implemented_rfc_that_is_not_a_pin_is_a_change @sha256:cc4f2a450ec3 -->
<!-- anchor: tests/test_acknowledgement.py#test_a_trailer_for_an_edited_implemented_rfc_is_invalid_and_the_edit_stays_an_error @sha256:0237dfe9fb39 -->

## RFC checks

`rfc-follow-through` asks a required-update doc for its `implements` back-link only once the driving RFC reaches `implemented`, because `rfc-lifecycle` rejects `implements:` on any RFC that has not ([RFCs have four states, and git history seals decided records](../decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)); asking earlier would tell an author, and `irminsul fix`, to write what the gate rejects. Between acceptance and finalization the pending work is already visible as `irminsul list lifecycle --queue`. For the same reason a `required_updates` entry of `kind: create` is missing only once the RFC is `implemented`: the doc is what the implementation writes. Finalization judges the RFC as implemented, so `required_update_findings` still blocks it while a doc it creates is absent.

`rfc-follow-through/stable-doc-links-draft-rfc` is reported on each line of a stable doc that holds a link to a draft RFC, and declares `line`. A link that is right while the RFC is a draft, as one that says the proposal is still open, keeps a reasoned ignore comment on its line; once the RFC is decided the finding is gone, so the comment waives nothing and is `ignore-comment/unused`, which asks for its removal.
<!-- anchor: tests/test_checks_rfc_lifecycle.py#test_a_link_to_a_draft_rfc_is_reported_on_each_line_that_holds_one @sha256:8c6e97b090a7 -->
<!-- anchor: tests/test_checks_rfc_lifecycle.py#test_an_ignore_comment_answers_a_link_to_a_draft_rfc_until_the_rfc_is_decided @sha256:69dae2893519 -->

`rfc-structure` judges only a draft or accepted RFC, because an implemented or rejected one is a sealed record and the layout is not asked of what was written before it existed. It never infers a weight from the body: an RFC with none, or an unknown one, is asked only for its weight, since a guess would demand sections its owner may not want. Its hint counts code spans with the reader `code-references` uses, in each paragraph above the first of `## Design detail`, `## Requirements`, `## Tasks` and `## Resolution`, with each list item a paragraph of its own; four in one paragraph says a list of names is probably in the owner's part, and it judges nothing about the prose ([RFCs have four states, and git history seals decided records](../decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)).

The rules `rfc-lifecycle`, `rfc-follow-through` and `change-binding` share with the [change](change.md) gate — a dangling `resolved_by`, a missing scaffolding section, a missing or unknown `affects` entry — are predicates in `src/irminsul/change/gate.py`, which is why this component depends on `change`: each check calls them with the RFC's own state and the gate with the state it judges, so a finding and the blocker for the same rule have one wording and one code. `rfc-follow-through/all-tasks-done`, an accepted RFC whose every task is ticked, is such a rule that the gate judges and raises for no RFC ([change](change.md)).

## Source inventory and glob resolution

A run walks each scope once — the configured source roots, and the declared test roots under the same policy — and every check reads that walk from the graph's [source tree](docgraph.md) rather than walking for itself. Ownership has one matcher too: `claims_for` in `checks/uniqueness.py` matches each doc's `describes` entries against files as one gitignore list, so an entry that starts with `!` takes files out of its own doc's claim, for `uniqueness`, both import checks, `co-change`, `context`, and the owner moves `diff-integrity` and `list review` compare across refs. It ranks no claim: a reader is given every doc that claims a file, and while there are two `uniqueness/duplicate-claim` is an error. <!-- anchor: tests/test_source_ownership_readers.py#test_every_reader_names_both_docs_that_claim_a_file @sha256:f43a228299e2 --> A test file is owned by `owns_tests:` alone, through `resolve_owns_tests` in `declared_tests.py`, which `test-ownership` and the adoption seal read; the readers that ask which doc to read or re-read, such as `co-change`, keep reading `describes:` for a test, and [frontmatter](frontmatter.md) lists them. `uniqueness` asks the same of decision records: a file, a part of a file or a setting that two stable records' `governs:` cover is `uniqueness/duplicate-governance`, on the later record by path, with the edit that leaves it to either. A part that the record keeping it takes out with a `!` entry is governed after that edit only where some record lists it, and nothing reports one that none does. Two parts of one file overlap when one is inside the other by its dotted name, or, where their finders give lines, when the lines meet.
<!-- anchor: tests/test_checks_uniqueness.py#test_a_part_inside_a_file_another_record_governs_is_reported @sha256:d66d245044cc -->
<!-- anchor: tests/test_checks_uniqueness.py#test_two_records_that_share_nothing_are_not_reported @sha256:b70df58fa5bc -->
<!-- anchor: tests/test_checks_uniqueness.py#test_the_suggested_edit_leaves_only_the_shared_item @sha256:0f5261bf3dc5 -->

A `describes:` entry that does not compile as a gitignore pattern, such as one with the range `[z-a]`, matches no file, and `globs/empty-describes-pattern` gives that as the cause. One that starts with `!` leaves out nothing, and no check reports it.
<!-- anchor: tests/test_checks_globs.py#test_a_glob_that_does_not_compile_matches_no_file_and_says_why @sha256:35dde8526a58 -->
<!-- anchor: tests/test_checks_globs.py#test_an_exclusion_that_does_not_compile_leaves_out_nothing @sha256:1aa1fb4c0e13 -->

No check names a language. What the source walk leaves out of a language's tools, the files `uniqueness` asks no doc to claim, the installed code the file index leaves out and the launchers of its tools that `inventory-drift` looks past are each a list of the language's [profile](languages.md), read from the registry, so a language registered there is known to every check with none edited. The shell's own launchers, such as `sudo` and `env`, are no language's and stay with that check.
<!-- anchor: tests/test_languages.py#test_no_check_holds_a_name_a_profile_lists @sha256:29c2646a5de0 -->

## Scope & Limitations

`diff-integrity/implemented-rfc-changed` still reports two rare re-pins of an implemented RFC, both through the frontmatter a claim's pin is written in. A record that ends its lines with a carriage return alone and still holds a newline, as after its last line, reaches the re-pin with its carriage returns, and a re-pin that writes a claim's pin then lays the frontmatter out without its indentation; writing the record's line endings as newlines first is no change to it, and the re-pin after that is none either. Two re-pins, the second of which brings a claim's pin back to the hash it had, leave the frontmatter laid out again where no claim's pin changed, which restoring the record's text answers. Some comments that break what spans lines or parts of one are not reported either: on a line of its own inside a wrapped paragraph a comment splits the paragraph, at the left edge inside a list one ends the list, and between a link's text and its target one breaks the link.

Checks do not apply fixes; `irminsul fix` remediates. They do not evaluate prose quality or writing style, and they do not modify source files or docs. Neither the source walk nor the doc walk follows a directory symlink.

Where the lines of two marked regions only partly meet, `uniqueness/duplicate-governance` names the later record's whole region as what both govern, so the edit that removes it from that record leaves its other lines to neither.

`import-deps` reports a `depends_on` that no import backs only where a missing import means something: the two docs own code of a language in common, and every file the depending doc owns of each such language has all its imports placed, which its [reading](languages.md#readers) says. A file whose imports are only partly placed, because a path alias, another package or a missing manifest may stand between two files, or because the file does not parse whole or is not UTF-8, backs the dependencies it finds and denies none, so two components that each own a JavaScript file beside their Python are not judged ([Surface rules and language profiles are data](../decisions/surface-rules-and-language-profiles-are-data.md)).
<!-- anchor: tests/test_languages_go_reader.py#test_a_depends_on_no_import_backs_is_reported_once_and_one_backed_is_not @sha256:fb06c34dcf38 -->
<!-- anchor: tests/test_languages_rust_reader.py#test_an_unbacked_depends_on_is_silent_because_rust_does_not_place_every_import @sha256:2cfe5d282d84 -->
<!-- anchor: tests/test_languages_go_reader.py#test_a_true_dependency_is_not_reported_where_no_go_mod_says_where_imports_lead @sha256:94689059519a -->
<!-- anchor: tests/test_languages_tree_sitter.py#test_a_missing_import_denies_a_dependency_only_where_every_shared_import_is_placed @sha256:efbd9523343f -->
<!-- anchor: tests/test_languages_tree_sitter.py#test_two_components_with_other_languages_that_differ_are_still_judged @sha256:c74df8b874ff -->

A Python dependency made by a call of `importlib.import_module` on a string literal is an import to both checks that read imports: it backs a `depends_on` for `import-deps`, and `new-dependency` reports one a change adds. A dependency that is real and that no import shows, as one through a subprocess or a registry, is no `depends_on` entry, and the explanation of `import-deps/hallucinated-dependency` says where it belongs: a sentence of the body that links the other doc.
<!-- anchor: tests/test_checks_dependency.py#test_every_python_import_form_backs_a_dependency @sha256:27e36f5d464b -->
<!-- anchor: tests/test_checks_new_dependency.py#test_a_literal_call_of_import_module_is_reported_too @sha256:c6e0df6dda79 -->

`claim-provenance` reads the claims a doc declares and never the prose around them: no wording, however emphatic, asks for a claim ([Derive facts and leave meaning to the reader](../decisions/derive-facts-and-leave-meaning-to-the-reader.md)). Valid evidence shows a claim points at something real, not that the claim is true. An entry `path#part` is read as its path for whether it exists and which state it can back, and its part is looked for by the file's [finder](anchors.md#parts-of-a-file): a part the finder read the file and did not find is `evidence-part-missing`, a part of a file no finder reads is `evidence-part-unsupported`, both are certain, and an entry reported for either is judged for no drift. An entry that ends at its `#` names no part and is one of the two whatever its file holds: unsupported for a directory and for a file whose type has no finder and whose text was read, missing in any other. An entry whose file could not be read where the entry needs it read, for its part or for the hash its pin is compared with, is `evidence-unreadable`, a hint in every layer, and is judged for no drift either. Evidence drift is reported for the claims of every stable doc, whatever its layer, and of no doc with another status: it is a hint about finished prose, which a draft is not yet, so the check declares it among the codes a draft is excused and the run drops a draft's.
<!-- anchor: tests/test_claim_parts.py#test_a_pinned_part_drifts_in_a_doc_of_any_layer @sha256:abe711a3fcca -->
<!-- anchor: tests/test_claim_part_rules.py#test_a_part_that_is_not_there_is_reported_in_every_doc_and_a_drafts_drift_is_dropped_by_the_run @sha256:a448cba9f25e -->

A claim marker, `<!-- claim:<id> -->`, in a doc's body that names no claim the doc declares is `claim-provenance/unknown-claim-ref`, certain. A marker is an HTML comment of the body that the parse finds, so one written in a code span, a fenced block, an indented code block or the frontmatter is an example: a doc can show the marker without declaring a claim. `claim:<id>` written in prose, outside any comment, is no marker and no reference.
<!-- anchor: tests/test_checks_claim_provenance.py#test_a_claim_marker_written_in_a_code_span_is_an_example_and_not_a_reference @sha256:c3912a1d13f7 -->
<!-- anchor: tests/test_a_marker_is_a_comment_the_parse_found.py#test_a_claim_marker_in_an_indented_code_block_is_an_example @sha256:8b6b0345881a -->
<!-- anchor: tests/test_a_marker_is_a_comment_the_parse_found.py#test_a_bare_claim_reference_in_prose_is_no_marker @sha256:deb37fd34fe5 -->

Two limits are deliberate, because each is a wide net on a finding that does not fail a default run, and narrowing one would report things that are not wrong, which is what teaches an author to reach for an ignore comment. `code-references` treats a name as defined when it appears as a whole identifier anywhere in a source file, so a name surviving only in a comment or a string still resolves. A history file of [`paths.history_docs`](config.md) that a source root holds is not searched, so the changelog line that records a removal does not keep the removed name alive. And a doc's freshness is its commit time, so a commit that touches a doc for any reason — a formatting sweep, a mass rename — resets `stale-reaper` and the commit-time fallback of `claim-provenance/evidence-drift` for it, and so does an uncommitted edit ([Git helpers](git.md)). Anchors are the precise instrument; the commit clock is the coarse net behind them.
<!-- anchor: tests/test_checks_code_references.py#test_a_name_that_only_a_history_file_in_a_source_root_holds_is_unknown @sha256:d28c92bf073e -->

`code-references` judges a code span in a doc's `summary:` at that doc, by that doc's rules: a live doc's summary is read and a decision record's or RFC's is not, as their bodies are not. A summary is asked only the certain codes, because its line is frontmatter, where no ignore comment reaches, so a hint there would have no answer. It skips the generated table in `docs/AGENTS.md`, which repeats every summary and which `irminsul fix` rewrites, so a finding there could only name a sentence that lives, and can only be answered, in another doc.

A code span is read as CommonMark reads it, from the doc's layout, by `code-references`, `inventory-drift`, `rfc-structure` and `irminsul anchors --suggest`, and a summary and the manifest with its generated table taken out are laid out as texts of their own. So a span that wraps over a line break is one span, judged on the line it opens on, and the text between two stray backticks is no span. A code name inside an HTML comment is still read by `code-references` and `inventory-drift`: each line of the comment is cut from its first non-space character and the lines are then parsed as Markdown, so a span is found on an indented line and a fenced block gives its lines, each without the marker of a quote it stands in, and `anchors --suggest` leaves them out, since what a scaffold's guiding comment shows is not something the doc names.
<!-- anchor: tests/test_checks_inventory_drift.py#test_a_command_across_two_lines_is_one_span_judged_on_the_line_it_opens_on @sha256:0bafed83e2a1 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_code_name_inside_a_comment_is_still_checked @sha256:d240b8237211 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_span_after_the_manifests_generated_region_keeps_its_line @sha256:5f63e1da826d -->
<!-- anchor: tests/test_checks_code_references.py#test_names_in_the_indented_lines_of_a_comment_are_checked @sha256:aacc488d274e -->
<!-- anchor: tests/test_checks_code_references.py#test_a_fenced_block_inside_a_comment_is_read_line_by_line @sha256:0885468dc26e -->
<!-- anchor: tests/test_checks_code_references.py#test_a_fenced_line_in_a_quote_is_the_code_line_itself @sha256:2b26a50a3a68 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_fenced_line_in_a_comment_in_a_quote_is_the_code_line_itself @sha256:a4bc2c1f462a -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_a_span_inside_a_comment_is_judged_like_one_outside_it @sha256:593719485bd6 -->

A path a doc names, in a code span or as a claim's evidence, exists by one rule, `path_exists` in `checks/file_paths.py` ([Code is named in code spans and bound by anchors](../decisions/code-is-named-in-code-spans-and-bound-by-anchors.md)): git lists it or a file under it ([Git helpers](git.md)), or the walk of the source roots holds it. So a generated file git ignores is reported on the machine that built it as it is in a fresh clone, and so is a file deleted from disk that the index still holds. `_repositories` there says who answers for the project and for each configured source or test root outside it. A repository answers for a root it ignores too, whether it is the project's own or a sibling's, so a file there that the source walk does not hold is missing on every machine. The disk answers for the project or such a root where git finds no repository, as in an extracted tarball, or finds only one around the project that lists no file of either, as a home folder's repository that ignores its projects. The project's repository and one that holds a configured root outside the project answer for every path in them. So in a project git holds, a path outside those repositories and outside every configured root names nothing, whether or not another checkout lies there, since another clone of the project need not have it. Where the config spells the way to a root outside the project through a symlink or a Windows junction, as a docs worktree reaches the code checkout, `path_exists` looks a path spelled the same way up where the link leads. `FileIndex` asks the rule about the span read from the root and from the doc's directory, and finds the end of a path among the files git lists for the project, the walked source files and those walked test files the rule holds, so a code span and claim evidence agree about a test file git ignores. So a file of a submodule that no configured root covers is named by its whole path and not by its end. In a git repository an absolute path names nothing. `resolve_display_path` in `checks/globs.py` asks the rule at each place a display path may lead, so `claim-provenance`, the review queue, the seals on claims and `irminsul anchors` agree about what an entry names in the working tree.
<!-- anchor: tests/test_checks_claim_provenance.py#test_evidence_git_does_not_list_is_missing_though_it_is_on_disk @sha256:5077bb55fe65 -->
<!-- anchor: tests/test_checks_claim_provenance.py#test_a_directory_is_evidence_when_git_lists_a_file_under_it @sha256:e932e9146b49 -->
<!-- anchor: tests/test_checks_claim_provenance.py#test_evidence_in_a_sibling_repository_is_what_that_repository_lists @sha256:fb4da20e7125 -->
<!-- anchor: tests/test_part_review.py#test_evidence_git_no_longer_lists_is_gone_though_it_is_on_disk @sha256:05a58c1ed73e -->
<!-- anchor: tests/test_checks_code_references.py#test_a_generated_file_git_ignores_is_not_named_by_its_copy_on_disk @sha256:bc187eb76714 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_deleted_file_is_not_named_while_the_index_still_holds_it @sha256:ef868294bfc5 -->
<!-- anchor: tests/test_checks_code_references.py#test_without_git_the_disk_names_a_file @sha256:1999c011d0b0 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_project_an_enclosing_repository_ignores_is_read_from_disk @sha256:9ed56618361d -->
<!-- anchor: tests/test_checks_code_references.py#test_an_absolute_path_on_disk_is_named_only_without_git @sha256:a73a373433b2 -->
<!-- anchor: tests/test_checks_code_references.py#test_an_absolute_path_to_a_listed_file_is_not_named @sha256:020c836dcb32 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_sibling_repository_that_holds_a_test_root_alone_names_its_files @sha256:5c7d6c241c36 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_sibling_repository_answers_for_a_project_git_does_not_hold @sha256:ce7e29121f0a -->
<!-- anchor: tests/test_checks_code_references.py#test_a_clone_in_an_ignored_folder_names_no_file @sha256:da1ab3035b4a -->
<!-- anchor: tests/test_checks_code_references.py#test_a_file_no_repository_holds_is_not_named_from_a_project_in_git @sha256:7fb9b3be6a9b -->
<!-- anchor: tests/test_checks_code_references.py#test_a_sibling_folder_in_another_letter_case_is_not_named @sha256:dc31d42534d4 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_repository_answers_for_a_configured_root_it_ignores @sha256:5156959c9d95 -->
<!-- anchor: tests/test_checks_claim_provenance.py#test_evidence_under_a_root_a_sibling_repository_ignores_is_missing @sha256:82bfde215cf8 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_configured_root_is_reached_through_the_link_the_config_spells @sha256:acbc6ff371f8 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_sibling_repository_behind_a_link_lists_its_files_outside_the_configured_root @sha256:2449bb378280 -->
<!-- anchor: tests/test_checks_claim_provenance.py#test_evidence_in_an_ignored_clone_is_missing @sha256:23d0275ead04 -->
<!-- anchor: tests/test_checks_claim_provenance.py#test_an_ignored_file_a_declared_test_root_holds_is_not_evidence @sha256:bec3eaecad00 -->
<!-- anchor: tests/test_checks_code_references.py#test_an_ignored_test_file_is_not_named_by_the_walk_of_the_test_roots @sha256:03465d9987e6 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_repository_that_holds_no_configured_root_names_no_file @sha256:1635ef75c7c7 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_worktree_in_an_ignored_folder_does_not_name_the_checkout_around_it @sha256:610eb3db7981 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_sibling_folder_beside_an_ignored_project_is_read_from_disk @sha256:bb7af7bfd4a5 -->
<!-- anchor: tests/test_checks_code_references.py#test_a_clone_that_holds_a_source_root_inside_the_project_names_only_walked_files @sha256:4df575507b55 -->

`schema-leak` and `duplicate-block` read a body's lines as the parse numbers them, so a line ends at a line feed or a carriage return and not at U+2028, U+2029 or U+0085. A finding of either is on the line the parse gives it, which is where an ignore comment looks, and `duplicate-block` no longer splits a block at such a character: a paragraph that holds one before a list marker or a `#` is one block.
<!-- anchor: tests/test_checks_doc_structure.py#test_a_line_separator_before_a_list_marker_does_not_split_a_block @sha256:e574a62ea306 -->
<!-- anchor: tests/test_checks_schema_leak.py#test_an_ignore_comment_answers_a_model_after_a_line_separator_in_the_doc @sha256:26d78fc6a002 -->

## Implemented requirements

- **acknowledge-a-reviewed-co-change-or-evidence-drift#trailer-acknowledges-co-change** — A `co-change` warning on a doc SHALL NOT be reported as a warning when a commit in the diff range carries an `Irminsul-Reviewed: co-change <doc> reason="..."` trailer naming that doc with a non-empty reason, unless a later commit in the range changed one of the files the warning lists, and SHALL be reported as an info finding that quotes the reason. (provenance: code; [RFC](../rfcs/acknowledge-a-reviewed-co-change-or-evidence-drift.md))
  <!-- anchor: src/irminsul/checks/co_change.py#run_co_change @sha256:0ca086a99d38 -->
  <!-- anchor: src/irminsul/checks/acknowledgement.py#acknowledge @sha256:9ef4dde1ac66 -->
- **acknowledge-a-reviewed-co-change-or-evidence-drift#acknowledgement-needs-reason** — A trailer without a reason, naming no doc, or naming a doc `co-change` does not warn on SHALL acknowledge nothing and SHALL be reported as an info finding. (provenance: code; [RFC](../rfcs/acknowledge-a-reviewed-co-change-or-evidence-drift.md))
  <!-- anchor: src/irminsul/checks/acknowledgement.py#parse @sha256:50dbb5f28023 -->
- **a-gate-file-is-sealed-not-scored#gate-file-change-is-certain** — Under `--diff <base>`, when the merge base holds an Irminsul config or a baseline, `diff-integrity` SHALL report `diff-integrity/gate-file-changed` as a certain finding for each file under `.github/workflows/`, and each `action.yml` or `action.yaml`, that mentions `irminsul` at the base or at the head and differs between them. (provenance: code; [RFC](../rfcs/a-gate-file-is-sealed-not-scored.md)) <!-- irminsul:ignore code-references reason="the alternative spelling GitHub accepts, which this repository does not use" -->
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_changed_gate_files @sha256:c78eccb98931 -->
- **a-gate-file-is-sealed-not-scored#adopting-change-is-not-sealed** — When the merge base holds neither an Irminsul config nor a baseline, `diff-integrity` SHALL NOT report `gate-file-changed`. (provenance: code; [RFC](../rfcs/a-gate-file-is-sealed-not-scored.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_adopting @sha256:666fe5decf75 -->
- **a-gate-file-is-sealed-not-scored#gate-scoring-removed** — `diff-integrity` SHALL NOT emit [`gate-weakened`](../decisions/a-change-may-not-lower-its-own-gates.md), [`filter-unreadable`](../decisions/a-change-may-not-lower-its-own-gates.md) or [`filter-not-compared`](../decisions/a-change-may-not-lower-its-own-gates.md), and `irminsul explain` SHALL report each as an unknown code. (provenance: code; [RFC](../rfcs/a-gate-file-is-sealed-not-scored.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_changed_gate_files @sha256:c78eccb98931 -->
- **an-rfc-has-an-owners-part-and-an-agents-part#an-rfc-declares-its-weight** — `rfc-structure` SHALL report `rfc-structure/missing-weight` for an RFC whose `rfc_state` is `draft` or `accepted` and whose frontmatter has no `weight`, or one other than `small` or `large`. (provenance: code; [RFC](../rfcs/an-rfc-has-an-owners-part-and-an-agents-part.md))
  <!-- anchor: src/irminsul/checks/rfc_structure.py#RfcStructureCheck._weight_findings @sha256:c4d243b8b73a -->
  <!-- anchor: tests/test_checks_rfc_structure.py#test_no_weight_is_reported @sha256:6238c0676321 -->
- **an-rfc-has-an-owners-part-and-an-agents-part#an-owners-section-is-required** — `rfc-structure` SHALL report `rfc-structure/missing-section` for each owner's section the RFC's weight requires (Summary and Decisions for `small`; Summary, Problem, How it works, Cost and risk and Decisions for `large`) that is absent, or empty apart from HTML comments and placeholder lines, in an RFC whose `rfc_state` is `draft` or `accepted`. (provenance: code; [RFC](../rfcs/an-rfc-has-an-owners-part-and-an-agents-part.md))
  <!-- anchor: src/irminsul/checks/rfc_structure.py#RfcStructureCheck._section_findings @sha256:d85f612d1f5f -->
  <!-- anchor: tests/test_checks_rfc_structure.py#test_a_large_rfc_needs_all_five_owners_sections @sha256:155f503616df -->
- **an-rfc-has-an-owners-part-and-an-agents-part#the-owners-part-comes-first** — `rfc-structure` SHALL report `rfc-structure/section-out-of-order` for an owner's section heading below `## Design detail`, and for an RFC that has `## Requirements` but no `## Design detail`. (provenance: code; [RFC](../rfcs/an-rfc-has-an-owners-part-and-an-agents-part.md))
  <!-- anchor: src/irminsul/checks/rfc_structure.py#RfcStructureCheck._order_findings @sha256:d4e6b0f6912a -->
  <!-- anchor: tests/test_checks_rfc_structure.py#test_an_owners_section_below_design_detail_is_out_of_order @sha256:19f411f5348d -->
- **an-rfc-has-an-owners-part-and-an-agents-part#a-dense-owners-paragraph-is-a-hint** — `rfc-structure` SHALL report `rfc-structure/dense-paragraph`, a hint, for a paragraph of the owner's part that holds four or more code spans, and SHALL NOT report one in the agent's part. (provenance: code; [RFC](../rfcs/an-rfc-has-an-owners-part-and-an-agents-part.md))
  <!-- anchor: src/irminsul/checks/rfc_structure.py#RfcStructureCheck._dense_findings @sha256:a0ca0f0b4bb5 -->
  <!-- anchor: tests/test_checks_rfc_structure.py#test_a_paragraph_of_claim_ids_in_how_it_works_is_a_hint @sha256:590155ad6360 -->
- **claim-evidence-names-a-part#part-pin-suppresses-drift** — When an evidence entry's current hash equals its pin, keyed by the entry as written, `evidence-drift` SHALL NOT report that entry; otherwise the entry SHALL be judged by the commit-time comparison of its file, unless its part does not resolve, or its file could not be read where the entry needs it read, for a part or for a pinned whole file: such an entry is reported for that and judged for no drift. (provenance: code; [RFC](../rfcs/claim-evidence-names-a-part.md))
  <!-- anchor: src/irminsul/checks/claim_provenance.py#ClaimProvenanceCheck._scan_evidence_drift @sha256:6c381efef045 -->
  <!-- anchor: tests/test_claim_parts.py#test_a_change_to_another_part_of_the_file_does_not_ask_a_pinned_part_again @sha256:86581bdd3cdf -->
  <!-- anchor: tests/test_claim_parts.py#test_a_doc_committed_after_its_evidence_answers_a_part_whose_pin_no_longer_matches @sha256:4904abe126f7 -->
- **claim-evidence-names-a-part#missing-part-is-certain** — When an entry's file exists and its part does not resolve, `claim-provenance` SHALL report `claim-provenance/evidence-part-missing`, a certain finding naming the closest names the finder knows in that file, and `evidence-drift` SHALL NOT also report the entry. Where the file could not be read, so that the part can be neither found nor ruled out, or a pinned whole file has no hash to compare, it SHALL instead report `claim-provenance/evidence-unreadable`, a hint, and neither `evidence-part-missing` nor `evidence-drift` SHALL report the entry. (provenance: code; [RFC](../rfcs/claim-evidence-names-a-part.md))
  <!-- anchor: src/irminsul/checks/claim_provenance.py#ClaimProvenanceCheck._validate_evidence @sha256:a28e9da70060 -->
  <!-- anchor: tests/test_claim_parts.py#test_a_renamed_function_is_a_missing_part_that_names_the_closest_and_asks_no_drift @sha256:61af15666047 -->
  <!-- anchor: tests/test_claim_parts.py#test_a_slug_two_headings_share_is_a_missing_part_that_says_so @sha256:f1552ac67128 -->
  <!-- anchor: tests/test_claim_parts.py#test_a_part_of_a_file_that_does_not_parse_is_unreadable_and_keeps_its_pin @sha256:12c26182d0b7 -->
- **claim-evidence-names-a-part#removed-claim-reads-part-evidence** — Under `--diff <base>`, `diff-integrity` SHALL count a removed claim's `path#part` entry as existing when its file exists at head and its part resolves there, and in every other case where the entry is not gone at head, as `repointing-unresolved-evidence-is-a-repair` reads gone. (provenance: code; [RFC](../rfcs/claim-evidence-names-a-part.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_removed_governance @sha256:2fe991ff03ae -->
  <!-- anchor: src/irminsul/evidence.py#EvidenceReader.gone @sha256:6ef7a1c4b4ea -->
  <!-- anchor: tests/test_part_review.py#test_removing_a_claim_whose_part_is_still_there_is_reported @sha256:e0a32ee06497 -->
  <!-- anchor: tests/test_part_review.py#test_removing_a_claim_with_the_part_it_cited_is_allowed @sha256:cb396e105c41 -->
  <!-- anchor: tests/test_part_review.py#test_removing_a_claim_whose_entry_is_not_gone_is_reported @sha256:48e575c51871 -->
- **claim-evidence-names-a-part#repointing-unresolved-evidence-is-a-repair** — When only a `governs-evidence` claim's `evidence` changed and every entry the base listed but the head does not is gone at head, by a missing part or a missing file, `diff-integrity` SHALL NOT report `governing-claim-changed`, and `list review --changed` SHALL list the claim where its set of entries changed. A part whose name its file still holds without resolving, as a heading two share, is not gone. Any other change to its evidence SHALL still be reported. (provenance: code; [RFC](../rfcs/claim-evidence-names-a-part.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_rewritten_governing_claims @sha256:fbeeafec0090 -->
  <!-- anchor: tests/test_part_review.py#test_repointing_from_a_renamed_function_is_a_repair_that_is_read @sha256:438c6f09be39 -->
  <!-- anchor: tests/test_part_review.py#test_repointing_from_a_renamed_file_is_a_repair_that_is_read @sha256:d9ee47e6103a -->
  <!-- anchor: tests/test_part_review.py#test_adding_an_entry_is_quiet_and_read @sha256:c59c7ad29270 -->
  <!-- anchor: tests/test_part_review.py#test_a_name_made_ambiguous_is_not_gone @sha256:b5078e620392 -->
  <!-- anchor: tests/test_part_review.py#test_taking_out_an_entry_whose_target_is_still_there_is_reported @sha256:d77011ffa259 -->
  <!-- anchor: tests/test_part_review.py#test_a_trailer_naming_the_claim_answers_a_narrowed_entry @sha256:3ce1d6b8cc55 -->
- **claim-evidence-names-a-part#drift-judged-in-every-layer** — `evidence-drift` SHALL judge the claims of every stable doc, whatever its layer. (provenance: code; [RFC](../rfcs/claim-evidence-names-a-part.md))
  <!-- anchor: src/irminsul/checks/claim_provenance.py#ClaimProvenanceCheck.run @sha256:1aff92320550 -->
  <!-- anchor: tests/test_claim_parts.py#test_a_pinned_part_drifts_in_a_doc_of_any_layer @sha256:abe711a3fcca -->
  <!-- anchor: tests/test_claim_part_rules.py#test_a_part_that_is_not_there_is_reported_in_every_doc_and_a_drafts_drift_is_dropped_by_the_run @sha256:a448cba9f25e -->
- **every-warning-hint-has-an-answer#every-hint-declares-answer** — Every hint and time code a check explains, info included, SHALL be declared `line`, `trailer`, `pin` or `fix`, and a certain code SHALL be declared `trailer` or not at all; every finding of a code declared `line` SHALL carry a line in a file the ignore-comment pass reads, and every finding of a code declared `trailer` SHALL carry a subject. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/base.py#Answer @sha256:f32983f141d1 -->
  <!-- anchor: src/irminsul/checks/pipeline.py#answer_of @sha256:2215b944043e -->
  <!-- anchor: tests/test_finding_codes.py#test_every_code_declares_its_answer @sha256:a1d6b8f5c41e -->
  <!-- anchor: tests/test_finding_codes.py#test_the_declaration_test_catches_a_planted_gap @sha256:7a735c9c7c99 -->
  <!-- anchor: tests/test_check_runner.py#test_the_guard_records_a_line_code_off_every_line_a_comment_covers @sha256:94201683cebf -->
  <!-- anchor: tests/test_check_runner.py#test_the_guard_records_a_trailer_code_without_a_subject @sha256:b5a2631112d4 -->
- **every-warning-hint-has-an-answer#trailer-pass** — An `Irminsul-Reviewed` trailer SHALL acknowledge a finding whose code is declared `trailer` when its code, path, and subject match and neither a later commit of this change nor uncommitted work touches a file the finding is about, reporting it at info under its own code. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/acknowledgement.py#acknowledge @sha256:9ef4dde1ac66 -->
  <!-- anchor: src/irminsul/checks/acknowledgement.py#_lapse @sha256:c1af8bd97b85 -->
  <!-- anchor: tests/test_acknowledgement.py#test_a_reviewed_claim_rewording_is_info_and_the_other_claim_still_warns @sha256:58c1f4122d91 -->
  <!-- anchor: tests/test_acknowledgement.py#test_a_later_commit_to_the_doc_makes_a_reviewed_rewording_a_warning_again @sha256:670e3c61c4e7 -->
- **every-warning-hint-has-an-answer#acknowledgement-step** — One acknowledgement step SHALL read the change's `Irminsul-Reviewed` trailers, accept a finding only through the answer its code declares, by its code, path and subject, and report each finding it accepts at info under its own code with the trailer's reason; no check SHALL test for a decision record. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/acknowledgement.py#apply_acknowledgements @sha256:8f261711494d -->
  <!-- anchor: src/irminsul/checks/acknowledgement.py#_code_named @sha256:46b95dc4dc3d -->
  <!-- anchor: tests/test_acknowledgement.py#test_a_reviewed_widening_of_a_setting_is_info_quoting_its_reason @sha256:7ae7e05426fc -->
  <!-- anchor: tests/test_acknowledgement.py#test_the_same_widening_with_no_trailer_is_an_error @sha256:6eebccf7aa31 -->
  <!-- anchor: tests/test_acknowledgement.py#test_a_trailer_for_a_fix_code_is_invalid_and_accepts_nothing @sha256:066070d78a50 -->
  <!-- anchor: tests/test_acknowledgement.py#test_a_decision_record_alone_leaves_the_widening_an_error @sha256:9a93d1386455 -->
- **every-warning-hint-has-an-answer#setting-directions** — The config seal SHALL report `diff-integrity/setting-weakened` when `checks.external_links.ttl_hours` or `checks.external_links.timeout_seconds` is raised, and when `checks.external_links.cache_path` changes, and nothing when one of the first two moves the other way; it SHALL report `diff-integrity/unreviewed-setting-change` only for a setting with no direction, such as `checks.schema_leak.protected_paths`. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_SEALS @sha256:62e9d66dc316 -->
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_config_weakening @sha256:65eacb462dd2 -->
  <!-- anchor: tests/test_diff_integrity_bypasses.py#test_a_seal_reports_its_setting_moved_the_weaker_way_only @sha256:006cd4ad84e4 -->
  <!-- anchor: tests/test_diff_integrity_bypasses.py#test_a_setting_no_seal_judges_is_reported_when_it_changes @sha256:9a596bd187f8 -->
  <!-- anchor: tests/test_diff_integrity_bypasses.py#test_widening_the_docs_schema_leak_scans_asks_for_a_trailer_and_is_not_a_weakening @sha256:8d9a91aeced7 -->
  <!-- anchor: tests/test_diff_integrity_bypasses.py#test_a_trailer_answers_an_unreviewed_setting_change @sha256:8cef2a2a8af3 -->
- **every-warning-hint-has-an-answer#one-answer-per-code** — An ignore comment SHALL waive a hint or time finding only when its code is declared `line`, and SHALL be reported as `ignore-comment/wrong-answer` when it names a hint or time code declared otherwise; a doc change that only moves pins SHALL NOT count as a change to that doc for `co-change`. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/ignore_comments.py#apply_ignore_comments @sha256:af026ea2d342 -->
  <!-- anchor: src/irminsul/checks/co_change.py#cosmetic_docs @sha256:6c205e211a0f -->
  <!-- anchor: tests/test_ignore_comments.py#test_a_comment_on_a_code_answered_another_way_waives_nothing @sha256:5059cd75713a -->
  <!-- anchor: tests/test_cli_cochange.py#test_cochange_is_not_satisfied_by_a_re_pin_alone @sha256:46d1cf290a88 -->
- **every-warning-hint-has-an-answer#sealed-narrowings** — `diff-integrity` SHALL report `diff-integrity/claim-downgraded`, a hint, when a claim whose relation at the base is `review-on-divergence`, stated or omitted, becomes `follows-evidence`, and a trailer naming the claim id SHALL answer it. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_downgraded_claims @sha256:f4a45045c4d0 -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_claim_is_downgraded_when_it_asked_for_review_at_the_base_and_follows_now @sha256:ef56464f27be -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_downgraded_claim_is_a_hint_that_names_the_claim @sha256:085c9a64e192 -->
  <!-- anchor: tests/test_diff_integrity.py#test_removing_a_claim_that_already_followed_its_evidence_is_not_reported @sha256:c943cbcd3d63 -->
- **every-warning-hint-has-an-answer#glossary-detector-matches-fixer** — `glossary-discipline/unlinked-term` SHALL be reported for a doc only when a use of the term lies outside code, comments, headings and links, the text that `irminsul fix` links, and SHALL be reported at info; an implemented RFC SHALL be passed over by the detector and by the fixer, since a link written into it is a change to a sealed record. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/glossary.py#GlossaryDisciplineCheck.run @sha256:cff0b9cbbf1a -->
  <!-- anchor: src/irminsul/checks/glossary.py#GlossaryDisciplineCheck.fixes @sha256:f6f8dd628d1b -->
  <!-- anchor: tests/test_checks_glossary.py#test_a_term_is_reported_only_where_the_fixer_can_link_it @sha256:57f825177e0b -->
  <!-- anchor: tests/test_checks_glossary.py#test_an_implemented_rfc_is_neither_asked_to_link_a_term_nor_linked_by_the_fix @sha256:f59143ea9ee0 -->
- **every-warning-hint-has-an-answer#gate-fails-on-hints** — This repository's pull-request gate SHALL run `irminsul check --diff` with `--fail-on hint`, and failing on hints SHALL not include a finding the draft exemption demoted; the draft exemption SHALL be the only place a draft's own findings are excused, and a check may leave a draft out of the docs it reads as current guidance. (provenance: adr; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
- **every-warning-hint-has-an-answer#implemented-rfc-removal-answered** — A trailer SHALL accept `diff-integrity/implemented-rfc-removed` when it names the path at the base of the implemented RFC that is gone; `diff-integrity/implemented-rfc-changed` SHALL compare an implemented RFC with these left out: the comments of its body, with the spacing beside one, and the pins of its claims, with what `irminsul anchors --re-pin` writes with a pin; and SHALL still be reported for any other edit, a comment that turns another line into something else among them. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_sealed_records @sha256:b3cfdb22cb1a -->
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_sealed_rewrites @sha256:d9307e0ca3df -->
  <!-- anchor: tests/test_acknowledgement.py#test_a_reviewed_removal_of_an_implemented_rfc_is_info_quoting_its_reason @sha256:5ec3dfb4c8cd -->
  <!-- anchor: tests/test_acknowledgement.py#test_the_same_removal_with_no_trailer_is_an_error @sha256:1896cbdf355a -->
  <!-- anchor: tests/test_diff_integrity.py#test_moving_an_anchors_pin_in_an_implemented_rfc_is_not_a_change @sha256:202993da3f29 -->
  <!-- anchor: tests/test_sealed_text.py#test_a_comment_added_or_taken_out_leaves_the_text_the_same @sha256:567839328270 -->
  <!-- anchor: tests/test_sealed_text.py#test_a_comment_that_makes_another_line_something_else_is_a_change @sha256:60863017315e -->
  <!-- anchor: tests/test_sealed_text.py#test_every_other_edit_is_a_change @sha256:ca6deb708399 -->
  <!-- anchor: tests/test_diff_integrity.py#test_an_edit_of_an_implemented_rfc_that_is_not_a_pin_is_a_change @sha256:cc4f2a450ec3 -->
  <!-- anchor: tests/test_acknowledgement.py#test_a_trailer_for_an_edited_implemented_rfc_is_invalid_and_the_edit_stays_an_error @sha256:0237dfe9fb39 -->
- **every-warning-hint-has-an-answer#removed-governance-answered** — A trailer SHALL accept `diff-integrity/anchor-removed` when it names the anchor as `path#symbol`, and `diff-integrity/inventory-removed` when it names the entry as `source#kind`. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_removed_governance @sha256:2fe991ff03ae -->
  <!-- anchor: tests/test_acknowledgement.py#test_a_reviewed_pruned_paragraph_is_info_quoting_its_reason @sha256:bf7bb4ab1528 -->
  <!-- anchor: tests/test_acknowledgement.py#test_the_same_pruned_paragraph_with_no_trailer_is_an_error @sha256:70be5d9a38c0 -->
  <!-- anchor: tests/test_acknowledgement.py#test_a_reviewed_inventory_entry_removal_is_info_and_the_entry_that_stays_is_silent @sha256:e24f87ea90c2 -->
- **every-warning-hint-has-an-answer#base-config-nearest-ancestor** — When the `irminsul.toml` at the base does not load, `diff-integrity` SHALL compare the change, in both the config seal and the adoption seal, with the newest earlier version of `irminsul.toml` that loads, and SHALL report `diff-integrity/base-config-unreadable`, at info, only when no earlier version loads. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/judged_change.py#_base_config @sha256:b32ddd7714ad -->
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_base_config_and_baseline @sha256:728e67f0e91b -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_base_config_that_does_not_load_is_read_as_the_newest_earlier_one_that_loads @sha256:427d87bc04b4 -->
  <!-- anchor: tests/test_adoption_validation_contract.py#test_a_base_whose_config_does_not_load_is_not_judged_by_the_head_s_rules @sha256:8f3b2215c113 -->
  <!-- anchor: tests/test_adoption_validation_contract.py#test_a_base_no_version_of_whose_config_loads_is_reported_once_at_info @sha256:50442acfb0cd -->
- **every-warning-hint-has-an-answer#mtime-drift-retired** — [`mtime-drift`](../decisions/finding-classes-decide-what-blocks.md) SHALL NOT be a registered check, its codes and the setting [`overrides.mtime_drift_days`](../decisions/finding-classes-decide-what-blocks.md) SHALL be gone, and a stable decision record SHALL declare a `retires:` tombstone for it, so `retired-references` reports current guidance that presents it as live. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/pipeline.py#DELETED_CHECKS @sha256:9abdce07fecc -->
  <!-- anchor: tests/test_config.py#test_a_check_deleted_from_the_registry_is_named_as_deleted_not_as_a_misspelling @sha256:2186143be970 -->
  <!-- anchor: tests/test_config.py#test_the_overrides_table_is_refused_with_a_message_that_the_check_is_gone @sha256:74c87ed7c8f1 -->
  <!-- anchor: tests/test_cli_check.py#test_a_doc_whose_source_was_committed_forty_days_after_it_is_not_asked_about @sha256:670a178fb7e6 -->
- **every-warning-hint-has-an-answer#co-change-source-range** — When a run is given `--source-diff` beside `--diff`, `co-change` SHALL also read the source repository's range and report `co-change/unreflected-change` on a doc that claims a file that range changed, as it does for a file the docs repository's range changed, and a trailer on a commit of the source repository's range SHALL acknowledge it. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/co_change.py#CoChangePass.run @sha256:feee570191fe -->
  <!-- anchor: src/irminsul/checks/co_change.py#run_co_change @sha256:0ca086a99d38 -->
  <!-- anchor: tests/test_private_docs_siblings.py#test_a_code_change_in_the_other_repository_asks_the_doc_that_claims_it @sha256:357cf5b41157 -->
  <!-- anchor: tests/test_private_docs_siblings.py#test_a_trailer_on_a_commit_of_the_code_repository_answers_its_change @sha256:b887d6663d7a -->
- **every-warning-hint-has-an-answer#fenced-lines-ignorable** — A standalone ignore comment directly above a fenced block SHALL cover every line of that block, and an `ignore-start` and `ignore-end` pair SHALL cover the fenced lines between them; a comment written inside a fence SHALL NOT be read. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/ignore_comments.py#_scan @sha256:d88765a14e66 -->
  <!-- anchor: tests/test_ignore_comments.py#test_a_comment_above_a_fence_covers_its_lines @sha256:3aebf53bfbdf -->
  <!-- anchor: tests/test_ignore_comments.py#test_a_block_around_a_fence_covers_its_lines @sha256:17db37188c8e -->
  <!-- anchor: tests/test_ignore_comments.py#test_a_comment_inside_a_fence_covers_nothing_and_is_not_reported @sha256:ca8afbb6485a -->
- **every-warning-hint-has-an-answer#line-less-warnings-answered** — `diff-integrity/decision-rewritten` SHALL be answered by a new dated item in the record's `## Changes`, and by no trailer; `diff-integrity/owner-changed` SHALL be reported only while the old owner's body still names the moved file, on that doc, and SHALL be acknowledged by a trailer naming the file; `rfc-follow-through/stable-doc-links-draft-rfc` SHALL carry the line of its link; and `import-deps` SHALL count a call of `importlib.import_module` with a string literal as an import. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_sealed_rewrites @sha256:d9307e0ca3df -->
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_record_edits @sha256:0ff55f4ab96e -->
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_owner_changes @sha256:7e3726a7852d -->
  <!-- anchor: src/irminsul/checks/rfc_follow_through.py#RfcFollowThroughCheck._check_draft @sha256:9fe3c7496b7c -->
  <!-- anchor: src/irminsul/languages/python_reader.py#_dynamic_imports @sha256:36a66cce2b3f -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_decision_edit_with_its_item_is_answered @sha256:cebc5c94e93f -->
  <!-- anchor: tests/test_acknowledgement.py#test_no_trailer_answers_a_rewritten_decision @sha256:e0e9875e7624 -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_file_moved_to_another_doc_is_a_hint_and_its_old_prose_is_listed @sha256:5ea8e0896870 -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_trailer_that_names_the_moved_file_acknowledges_the_old_owners_mention @sha256:070884c41025 -->
  <!-- anchor: tests/test_checks_rfc_lifecycle.py#test_an_ignore_comment_answers_a_link_to_a_draft_rfc_until_the_rfc_is_decided @sha256:69dae2893519 -->
  <!-- anchor: tests/test_checks_dependency.py#test_every_python_import_form_backs_a_dependency @sha256:27e36f5d464b -->
- **every-warning-hint-has-an-answer#narrowing-of-present-files-is-certain** — `diff-integrity/files-dropped`, certain, SHALL be reported when a change removes a source root that still holds files, removes a test root or empties `paths.test_patterns` while test files exist, or removes an `extra_docs` entry whose file still exists, and a trailer naming the setting's dotted name SHALL accept it. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_config_weakening @sha256:65eacb462dd2 -->
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_Disk @sha256:ac1dc5535f75 -->
  <!-- anchor: tests/test_diff_integrity_bypasses.py#test_a_narrowing_is_certain_only_while_the_files_it_drops_are_on_disk @sha256:4d5f8c9211bb -->
  <!-- anchor: tests/test_diff_integrity_bypasses.py#test_a_narrowing_that_leaves_files_on_disk_is_files_dropped_under_the_settings_name @sha256:b598f3f88b7a -->
- **every-warning-hint-has-an-answer#meaning-codes-are-hints** — A flag in a code span that no program name precedes SHALL be reported as `inventory-drift/unattributed-mention`, a hint declared `line`, while a flag in a span that invokes this project's program SHALL stay `inventory-drift/unknown-mention`, certain; and `schema-leak/pattern-match` SHALL be a hint declared `line`. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/inventory_drift.py#InventoryDriftCheck._explained_findings @sha256:1d568c3ecc13 -->
  <!-- anchor: src/irminsul/checks/schema_leak.py#SchemaLeakCheck @sha256:cbbd1e7a5999 -->
  <!-- anchor: tests/test_checks_inventory_drift.py#test_an_ignore_comment_above_a_bare_flag_of_another_tool_answers_it @sha256:7822fe297150 -->
  <!-- anchor: tests/test_checks_inventory_drift.py#test_a_wrong_flag_of_ours_is_not_hidden_behind_the_same_flag_written_alone @sha256:bd699f98cdaa -->
  <!-- anchor: tests/test_checks_schema_leak.py#test_an_ignore_comment_above_the_fence_answers_a_users_model @sha256:b7a6eee013a9 -->
- **every-warning-hint-has-an-answer#cached-results-in-summary** — `external-links` SHALL report how many results came from the cache, and the oldest observation among them, in the run's summary and SHALL NOT report them as a finding. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/checks/external_links.py#cache_reads @sha256:a138aedfb1e8 -->
  <!-- anchor: src/irminsul/checks/render.py#findings_json @sha256:0175029fbb47 -->
  <!-- anchor: tests/test_checks_external_links.py#test_the_summary_says_how_many_results_came_from_the_cache_and_the_oldest @sha256:cde22435a137 -->
  <!-- anchor: tests/test_checks_external_links.py#test_the_json_summary_carries_the_cached_count_and_no_finding_does @sha256:8ca26b89927b -->
- **a-layers-folder-places-the-docs-directly-in-it#a-doc-directly-in-a-layers-folder-is-placed** — `orphans` SHALL NOT report a doc whose file sits directly in the folder a configured layer names, whether or not an `INDEX.md` sits beside it or a doc links to it. (provenance: code; [RFC](../rfcs/a-layers-folder-places-the-docs-directly-in-it.md))
  <!-- anchor: src/irminsul/checks/orphans.py#_directly_in_a_layers_folder @sha256:7e27a70fe9dc -->
  <!-- anchor: tests/test_checks_orphans.py#test_a_first_doc_directly_in_a_layers_folder_is_placed_with_no_index @sha256:7989ad7dd631 -->
- **a-layers-folder-places-the-docs-directly-in-it#elsewhere-an-index-or-a-link-places-a-doc** — `orphans` SHALL report a doc that does not sit directly in a layer's folder when no `INDEX.md` sits in its folder and no doc links to it or names it in `depends_on`, `implements` or `resolved_by`, including a decision record and a doc whose own `resolved_by` names a doc. (provenance: code; [RFC](../rfcs/a-layers-folder-places-the-docs-directly-in-it.md))
  <!-- anchor: src/irminsul/checks/orphans.py#OrphansCheck.run @sha256:6fac77caa967 -->
  <!-- anchor: tests/test_checks_orphans.py#test_a_decision_record_in_a_sub_folder_with_nothing_placing_it_is_an_orphan @sha256:c7981a76bded -->
- **a-doc-is-read-through-its-one-parse#a-wrapped-code-span-is-one-span** — Each reader of code spans that T2 moves SHALL report a span that crosses a line break as one span, with the text CommonMark gives it, and SHALL report no span outside a comment that CommonMark does not. The review queue's readers of sentences are not among them, and the spans read from a comment's text are CommonMark's reading of that text. (provenance: code; [RFC](../rfcs/a-doc-is-read-through-its-one-parse.md))
  <!-- anchor: src/irminsul/checks/code_spans.py#code_spans @sha256:7c660f903663 -->
  <!-- anchor: tests/test_checks_inventory_drift.py#test_a_command_across_two_lines_is_one_span_judged_on_the_line_it_opens_on @sha256:0bafed83e2a1 -->
  <!-- anchor: tests/test_checks_code_references.py#test_a_code_name_inside_a_comment_is_still_checked @sha256:d240b8237211 -->
- **a-source-file-has-one-claim#a-file-two-docs-claim-is-an-error** — `uniqueness` SHALL report `uniqueness/duplicate-claim` for each source file that the `describes:` of two or more docs match, naming every such doc and the pattern that matched, and SHALL NOT report a file exactly one doc's claim matches. (provenance: code; [RFC](../rfcs/a-source-file-has-one-claim.md))
  <!-- anchor: src/irminsul/checks/uniqueness.py#UniquenessCheck.run @sha256:cde3249d5e55 -->
  <!-- anchor: tests/test_checks_uniqueness.py#test_a_parent_wildcard_over_a_childs_file_is_an_error_that_names_both_docs @sha256:7520162bb27a -->
  <!-- anchor: tests/test_checks_uniqueness.py#test_a_wildcard_that_overlaps_nothing_is_not_reported @sha256:dd44930a6cd4 -->
- **a-source-file-has-one-claim#an-exclusion-removes-files-from-its-docs-claim** — A `describes:` entry that starts with `!` SHALL remove the files it matches from its own doc's claim, read in gitignore order with the other entries, so they count toward neither that doc's ownership nor an overlap. (provenance: code; [RFC](../rfcs/a-source-file-has-one-claim.md))
  <!-- anchor: src/irminsul/checks/uniqueness.py#claims_for @sha256:4b302a4199b5 -->
  <!-- anchor: tests/test_checks_uniqueness.py#test_a_carve_out_from_a_glob_leaves_the_file_to_the_doc_that_names_it @sha256:d614351df6c9 -->
  <!-- anchor: tests/test_checks_uniqueness.py#test_an_exclusion_no_other_doc_picks_up_leaves_the_file_undocumented @sha256:1e25c49bed25 -->
- **a-source-file-has-one-claim#ownership-has-no-tie-break** — Every reader that asks which doc owns a source file SHALL get every doc whose claim matches it, with no ranking among them. (provenance: code; [RFC](../rfcs/a-source-file-has-one-claim.md))
  <!-- anchor: src/irminsul/checks/uniqueness.py#claims_for @sha256:4b302a4199b5 -->
  <!-- anchor: tests/test_source_ownership_readers.py#test_every_reader_names_both_docs_that_claim_a_file @sha256:f43a228299e2 -->
- **a-change-to-the-foundation-asks-for-the-owners-sign-off#foundation-edit-is-reported** — Under `--diff`, a foundation doc whose body prose differs between the merge base and the working tree SHALL be reported as `diff-integrity/foundation-changed`, a hint, naming the doc, and so SHALL a foundation doc the change deletes or moves out of the layer. A change to a doc's frontmatter alone SHALL NOT be reported, nor SHALL a doc added to the layer by a change whose merge base holds neither an Irminsul config nor a baseline. (provenance: code; [RFC](../rfcs/a-change-to-the-foundation-asks-for-the-owners-sign-off.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_foundation_changes @sha256:9e6cc3efc0e6 -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_narrowed_non_goal_is_a_hint_naming_the_doc @sha256:16660e2f1c60 -->
  <!-- anchor: tests/test_diff_integrity.py#test_an_edit_that_leaves_the_body_prose_is_not_reported @sha256:dfb739113630 -->
  <!-- anchor: tests/test_diff_integrity.py#test_adopting_irminsul_is_not_told_of_the_foundation_docs_it_adds @sha256:ab573a68dbe7 -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_deleted_foundation_doc_is_reported @sha256:e9fa665a67bb -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_doc_moved_across_the_foundation_boundary_is_reported @sha256:4d81dbb6c33a -->
- **a-history-file-is-checked-for-its-links#history-file-links-checked** — `links` SHALL report a local link to a missing file, and a link to a missing heading, in each file `paths.history_docs` names, as it does in a guidance file. (provenance: code; [RFC](../rfcs/a-history-file-is-checked-for-its-links.md))
  <!-- anchor: src/irminsul/checks/links.py#LinksCheck._guidance_file_findings @sha256:7426dd1191ad -->
  <!-- anchor: tests/test_extra_docs.py#test_a_changelog_is_a_history_file_unless_a_setting_says_otherwise @sha256:bd7204039f22 -->
  <!-- anchor: tests/test_extra_docs.py#test_a_history_files_link_to_a_missing_heading_is_reported @sha256:1470a0b57538 -->
- **a-history-file-is-checked-for-its-links#history-file-removal-sealed** — Under `--diff`, a change that removes a file from `paths.history_docs` SHALL be reported, naming `paths.history_docs`: as `diff-integrity/files-dropped` while the file is still on disk and is read neither as a doc nor as a guidance file, and as `diff-integrity/extra-doc-removed` otherwise. (provenance: code; [RFC](../rfcs/a-history-file-is-checked-for-its-links.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_Disk.history_doc @sha256:d4accd7bf9e4 -->
  <!-- anchor: tests/test_diff_integrity_bypasses.py#test_a_file_taken_off_the_history_list_is_reported_under_the_name_of_the_list @sha256:23fb860da74e -->
- **a-path-is-named-when-git-lists-it#a-named-path-exists-when-git-lists-it** — In a git repository, `code-references` and `claim-provenance` SHALL treat a named path as existing only when git lists it as tracked or as untracked and not ignored, or when the configured source walk holds it, and SHALL NOT treat a file as existing because it is on disk. (provenance: code; [RFC](../rfcs/a-path-is-named-when-git-lists-it.md))
  <!-- anchor: src/irminsul/checks/file_paths.py#path_exists @sha256:3cad95329527 -->
  <!-- anchor: tests/test_checks_code_references.py#test_a_generated_file_git_ignores_is_not_named_by_its_copy_on_disk @sha256:bc187eb76714 -->
  <!-- anchor: tests/test_checks_code_references.py#test_a_new_file_the_change_adds_is_named @sha256:89402b3a86fa -->
  <!-- anchor: tests/test_checks_code_references.py#test_an_ignored_file_the_source_walk_holds_is_named @sha256:7973e81401de -->
  <!-- anchor: tests/test_checks_claim_provenance.py#test_evidence_git_does_not_list_is_missing_though_it_is_on_disk @sha256:5077bb55fe65 -->
- **a-path-is-named-when-git-lists-it#a-directory-is-named-when-git-lists-a-file-under-it** — A named path that is a directory SHALL exist when git lists at least one file under it. (provenance: code; [RFC](../rfcs/a-path-is-named-when-git-lists-it.md))
  <!-- anchor: src/irminsul/checks/file_paths.py#path_exists @sha256:3cad95329527 -->
  <!-- anchor: tests/test_checks_claim_provenance.py#test_a_directory_is_evidence_when_git_lists_a_file_under_it @sha256:e932e9146b49 -->
  <!-- anchor: tests/test_checks_code_references.py#test_a_directory_with_a_dot_in_its_name_is_named_by_a_listed_file @sha256:8fec11ff3d57 -->
- **a-path-is-named-when-git-lists-it#without-git-the-disk-answers** — Outside a git repository, a named path SHALL exist when it is on disk. (provenance: code; [RFC](../rfcs/a-path-is-named-when-git-lists-it.md))
  <!-- anchor: src/irminsul/checks/file_paths.py#path_exists @sha256:3cad95329527 -->
  <!-- anchor: tests/test_checks_code_references.py#test_without_git_the_disk_names_a_file @sha256:1999c011d0b0 -->
- **decision-records-govern-what-they-decide#a-record-declares-what-it-governs** — `adr-structure` SHALL report `adr-structure/missing-governs` for a stable decision record with no `governs:` entry, and `adr-structure/unresolved-governs` for each entry of a stable or draft decision record that resolves to no file, part, component, check or setting. (provenance: code; [RFC](../rfcs/decision-records-govern-what-they-decide.md))
  <!-- anchor: src/irminsul/checks/adr_structure.py#AdrStructureCheck._governs_findings @sha256:427477bdd78f -->
  <!-- anchor: tests/test_checks_adr_structure.py#test_a_stable_record_with_no_list_is_reported @sha256:5482c01069ef -->
  <!-- anchor: tests/test_checks_adr_structure.py#test_an_entry_that_names_nothing_is_reported_on_its_line @sha256:e801a67b798a -->
  <!-- anchor: tests/test_governs.py#test_a_setting_resolves_where_the_config_does_not_set_it @sha256:7b09e8148fd1 -->
- **decision-records-govern-what-they-decide#one-record-governs-each-item** — `uniqueness` SHALL report `uniqueness/duplicate-governance` for each file, part or setting that items of two or more stable decision records cover, after each record's exclusions, naming both records and both entries, and SHALL NOT report two parts of one file that do not overlap. (provenance: code; [RFC](../rfcs/decision-records-govern-what-they-decide.md))
  <!-- anchor: src/irminsul/governs.py#overlaps @sha256:5d5a3b19f901 -->
  <!-- anchor: tests/test_checks_uniqueness.py#test_a_part_inside_a_file_another_record_governs_is_reported @sha256:d66d245044cc -->
  <!-- anchor: tests/test_checks_uniqueness.py#test_two_records_that_share_nothing_are_not_reported @sha256:b70df58fa5bc -->
  <!-- anchor: tests/test_checks_uniqueness.py#test_what_both_records_cover_is_reported @sha256:29110e0ccbab -->
- **decision-records-govern-what-they-decide#changes-items-are-dated-and-kept** — `adr-structure` SHALL report `adr-structure/malformed-changes` for a decision record's `## Changes` that is not its last H2, holds anything but list items each opening with a `YYYY-MM-DD:` date and saying something after it, or lists its dates out of order; and `diff-integrity` SHALL report `diff-integrity/changes-rewritten` for each item of a record's `## Changes` at the base whose date or words the change removes or alters, read as the wording of a Decision is read, unless the change deletes the record. An item that opened with no date at the base may gain one, and an item that said nothing there is not compared. (provenance: code; [RFC](../rfcs/decision-records-govern-what-they-decide.md))
  <!-- anchor: src/irminsul/checks/adr_structure.py#_changes_faults @sha256:1e870a29acc1 -->
  <!-- anchor: tests/test_checks_adr_structure.py#test_an_undated_changes_item_of_a_draft_is_an_error_on_its_line @sha256:3b9f73ec3b4e -->
  <!-- anchor: tests/test_checks_adr_structure.py#test_a_changes_section_of_another_shape_is_reported_where_it_breaks @sha256:81a35cfebd4c -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_date_alone_does_not_confirm_a_rewritten_decision @sha256:5a0da08f5221 -->
  <!-- anchor: tests/test_diff_integrity.py#test_altering_a_merged_changes_item_is_an_error @sha256:6b3e02ab78da -->
  <!-- anchor: tests/test_diff_integrity.py#test_an_edit_that_changes_no_word_of_an_item_passes @sha256:505fe7a57c14 -->
  <!-- anchor: tests/test_diff_integrity.py#test_an_item_with_no_date_may_be_put_under_one @sha256:628fd045c631 -->
  <!-- anchor: tests/test_diff_integrity.py#test_an_item_that_said_nothing_may_gain_its_words @sha256:fe3d306df555 -->
  <!-- anchor: tests/test_diff_integrity.py#test_deleting_a_record_that_was_not_stable_is_not_reported @sha256:a1e9971162c5 -->
- **decision-records-govern-what-they-decide#a-decision-edit-adds-a-changes-item** — `diff-integrity` SHALL report `diff-integrity/decision-rewritten`, certain, its subject the record's path, for a decision record stable at the base whose Decision wording changed while its `## Changes` holds no more items than it did at the base. No trailer SHALL answer it, and its suggestion SHALL name the in-place edit and the dated Changes item rather than a superseding record. (provenance: code; [RFC](../rfcs/decision-records-govern-what-they-decide.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_record_edits @sha256:0ff55f4ab96e -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_decision_edit_with_no_changes_item_is_reported @sha256:a8ad2f77ef91 -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_decision_edit_with_its_item_is_answered @sha256:cebc5c94e93f -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_rewritten_decision_is_offered_the_edit_in_place @sha256:a90967666ab5 -->
  <!-- anchor: tests/test_acknowledgement.py#test_no_trailer_answers_a_rewritten_decision @sha256:e0e9875e7624 -->
- **decision-records-govern-what-they-decide#removing-a-record-is-signed-off** — `diff-integrity/accepted-decision-removed` SHALL be reported for a decision record stable at the base that the change deletes, unless another record holds its text, or leaves with any status other than stable, and SHALL be accepted by a trailer naming that code and the record's path at the base. (provenance: code; [RFC](../rfcs/decision-records-govern-what-they-decide.md))
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_sealed_records @sha256:b3cfdb22cb1a -->
  <!-- anchor: src/irminsul/checks/diff_integrity.py#_record_edits @sha256:0ff55f4ab96e -->
  <!-- anchor: tests/test_diff_integrity.py#test_a_record_no_longer_stable_is_reported_as_removed @sha256:042bd7f79116 -->
  <!-- anchor: tests/test_diff_integrity.py#test_deleting_an_accepted_decision_is_an_error @sha256:1727fff84c31 -->
  <!-- anchor: tests/test_acknowledgement.py#test_a_reviewed_fold_of_a_record_is_info_under_its_own_code @sha256:2ca233ea1865 -->
