---
id: change
title: Change lifecycle
status: stable
describes:
  - src/irminsul/change/**
depends_on:
  - baseline
  - checks
  - config
  - docgraph
  - frontmatter
  - git
  - user-errors
owns_tests:
  - tests/test_change_finalize.py
  - tests/test_change_footprint.py
  - tests/test_change_report.py
  - tests/test_change_transition.py
  - tests/test_cli_change.py
  - tests/test_requirements_parser.py
  - tests/test_tasks_parser.py
claims:
  - id: transition-applies-human-decisions
    state: implemented
    kind: invariant
    relation: governs-evidence
    claim: change transition writes only the two states a human decides, accepted and rejected; implemented is written exclusively by change finalize. An acceptance adds one dated item to the decision record resolved_by names, and creates no record.
    evidence:
      - src/irminsul/change/transition.py
      - src/irminsul/change/finalize.py#plan_finalize
    pinned:
      src/irminsul/change/transition.py: sha256:1262ed89922a
      src/irminsul/change/finalize.py#plan_finalize: sha256:cfc61545b32b
summary: Bound-change lifecycle reports and transitions for RFCs.
implements:
  - every-warning-hint-has-an-answer
  - decision-records-govern-what-they-decide
inventory:
  - kind: cli
    source: src/irminsul/cli.py
    items:
      - change status
      - change verify
      - change transition
---

# Change lifecycle

The `irminsul change` command group treats an [RFC](../GLOSSARY.md#rfc) as the forward artifact for significant change ([RFCs have four states, and git history seals decided records](../decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)): a work item that moves through `draft -> accepted -> implemented`, with `rejected` as the alternate terminal state. The module owns the read-only reports and the confirmed transitions; the RFC document itself stays the single authored source of intent.

Two linked rules shape every report:

1. **Derive what is mechanically knowable.** Changed files, owning components, test evidence, and check findings come from the diff and the [DocGraph](docgraph.md) on every call; they are never copied onto the RFC.
2. **Expose evidence for semantic judgment.** Whether an implementation satisfies its intent is not derivable. Reports separate mechanical *blockers*, derived *evidence*, and *semantic-review clues* — and may say `mechanically_ready_for`, never "behavior is correct".

## Transitions

`change status` and `change verify` are the read-only reports. `change transition` writes only the two states a person decides, `accepted` and `rejected`, and `implemented` is written only by `change finalize`. <!-- claim:transition-applies-human-decisions --> Each applies its coupled edits in one confirmed pass (an acceptance also records the decision record `--resolved-by` names), and without `--confirm` prints the plan and writes nothing.

An acceptance is written into the decision record that governs what the RFC changes, and creates none. `change transition` refuses a `resolved_by` that is no decision record, a blocker `change status` and `change verify` show on a draft that names one in its frontmatter, and adds `- <date>: Accepted [<title>](<path>).`, dated today, at the end of that record's `## Changes`, adding the section at the end of a record that has none. It writes no word of the record's Decision, which is the author's to write in the same change, and the item it adds is the one `check --diff` asks for beside that edit. When the components in `affects` describe files and the record governs none of them, the plan says so, names the records that do, and goes on. The record is written before the RFC, so a record that cannot be written leaves the RFC in its state, and the same command run again after a failed write adds no second item.
<!-- anchor: tests/test_change_transition.py#test_accepting_appends_a_dated_item_that_links_the_rfc @sha256:eb1ac1d128f1 -->
<!-- anchor: tests/test_change_transition.py#test_a_doc_that_is_no_decision_record_is_refused_and_nothing_is_planned @sha256:a799b056a659 -->
<!-- anchor: tests/test_cli_change.py#test_the_item_an_acceptance_adds_answers_the_decision_edit @sha256:45987edb95b8 -->
<!-- anchor: tests/test_change_transition.py#test_a_record_that_governs_none_of_the_affected_files_is_noted_with_those_that_do @sha256:60cfb4f91826 -->
<!-- anchor: tests/test_cli_change.py#test_an_acceptance_a_write_failed_in_is_completed_by_running_it_again @sha256:f586db5859f4 -->
<!-- anchor: tests/test_change_transition.py#test_affected_components_that_describe_no_file_draw_no_note @sha256:ab2d679ee4ac -->
<!-- anchor: tests/test_change_transition.py#test_an_item_already_written_is_not_written_again_on_a_later_day @sha256:8c072b0521ff -->

`change finalize` refuses a working tree with uncommitted work, with or without `--confirm`, before it plans anything, because a change with uncommitted work in it names a change that does not exist yet. `refuse_uncommitted_work` in `src/irminsul/change/finalize.py` is that refusal, so planning stays a pure function of the tree it is given. Which symbol satisfies a requirement is a semantic judgment code cannot infer, so each `--anchor <req>=<path>#<symbol>` binding is explicit, confirmed input. A requirement's owner is the declared component that owns its bindings' files, by the rule the footprint below applies to a changed source file, which `file_owners` in `src/irminsul/change/footprint.py` is: the doc whose `owns_tests:` entry names the file, else the doc whose `describes:` claims it. When that leaves more than one declared component, or none while `affects` declares more than one, the requirement needs `--owner <req>=<component>`; a requirement bound to code one component claims and to a test another owns is the first case when `affects` declares both. When the components that own a requirement's bindings are not among the RFC's `affects`, the `ambiguous-owner` blocker names them and says `affects` does not declare them, and its suggestion lists the declared components to choose from. Promotion is idempotent: a claim id already present in the owner doc is skipped, but the `implements` backlink is still ensured, so a hand-migrated claim never leaves the RFC without its inbound edge, and re-running against an identical implemented RFC writes nothing. The resulting anchor is a freshness tripwire, not proof of behavior.
<!-- anchor: tests/test_change_finalize.py#test_finalize_takes_the_owner_of_a_test_binding_from_the_owns_tests_entry_naming_it @sha256:4fbb35ad1d51 -->
<!-- anchor: tests/test_change_finalize.py#test_finalize_takes_an_owns_tests_entry_over_another_docs_describes_claim_on_one_file @sha256:5442d4b1c201 -->
<!-- anchor: tests/test_change_finalize.py#test_finalize_asks_for_an_owner_when_a_test_binding_is_owned_by_another_component @sha256:5eaccb58bd26 -->

Once the protected branch records an RFC as implemented, `diff-integrity` reports an edit to it under `--diff` ([RFCs have four states, and git history seals decided records](../decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)), so a later extension starts a new RFC.

## Requirements and tasks

A behavior-changing RFC carries a `## Requirements` section of blocks with a stable id, a `Provenance: code|adr|citation` obligation, SHALL/MUST text and WHEN/THEN scenarios; a maintenance RFC writes the explicit sentence `No new behavioral requirements: ...` instead, which is reviewable intent rather than a silent omission. Reports address each requirement as `<rfc-id>#<requirement-id>`, and a `Provenance: code` requirement stays an unbound evidence obligation until finalization binds it to an anchored claim. Grammar findings are warnings while drafting and blockers at `change transition ... accepted`.

A requirement with a single scenario draws one semantic-review clue, which asks whether its text names a case, a success or a failure, that no scenario shows. It presumes neither, because the one scenario may be the refusal, and a requirement may name only one case.
<!-- anchor: tests/test_change_report.py#test_a_single_scenario_is_asked_about_the_case_it_does_not_show @sha256:c37d761d122d -->

`## Tasks` is a plan: items with stable ids that reference a requirement or a declared component, never assignees or deadlines, and one status, the checkbox below. The reports list the tasks by id and text, and the evidence is the RFC's, listed once: the changed source of the components the change touches and the changed files their `recommended_tests:` name. Evidence is not per task, because a task may name no file of its own, so every task would show the same files. One clue for the whole RFC says what the change shows: no changed source belongs to its components, changed source with no changed test, or, when both changed, a request to confirm the changed tests assert each task's scenario. A changed test is the weakest evidence: Irminsul runs nothing, so it says a recommended test file was edited, never that it ran, passed, or covers the task beside it. When no baseline resolves, the evidence reads `unknown`, and the JSON carries `evidence_measured: false` beside its empty evidence list: an unmeasured change must never read as an unchanged one. A plan that fails to parse is a finding, never a silent `0/0`.

A task item may open with a checkbox, `- [x]` for done and `- [ ]` for open. Whoever does a task ticks it in the change that does it; the tick is a statement, and nothing here can tell whether it is true. `Task.done` holds it, empty for an item with no box, and the reports count from the RFC alone: `change status` and `change verify` print "4 of 7 tasks done" whether or not a baseline resolves, a task with no box counts as open beside boxed ones, and a list with no box on any item is reported as not tracked, where "0 of 7" would read as unstarted. A list with a box on every item and none ticked, as `irminsul new rfc` scaffolds it, is tracked and reads "0 of 7 tasks done".
<!-- anchor: tests/test_tasks_parser.py#test_a_ticked_box_marks_the_task_done_and_leaves_the_rest_as_written @sha256:24da2fabbf46 -->
<!-- anchor: tests/test_change_report.py#test_status_reports_how_many_tasks_are_done @sha256:3f34f1667967 -->
<!-- anchor: tests/test_change_report.py#test_the_task_count_shows_where_no_diff_baseline_resolves @sha256:23fb91478784 -->
<!-- anchor: tests/test_change_report.py#test_an_implemented_rfc_with_no_checkbox_is_not_tracked_rather_than_zero_done @sha256:3996f3823003 -->
<!-- anchor: tests/test_change_report.py#test_a_task_with_no_checkbox_among_ticked_ones_counts_as_open @sha256:f06f87ed1a46 -->
<!-- anchor: tests/test_change_report.py#test_a_list_with_a_box_on_every_item_and_none_ticked_is_tracked @sha256:0b1b029b2a1a -->

## Mechanical readiness

Readiness is composition, not a new invariant ([RFCs have four states, and git history seals decided records](../decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)). Each rule is one predicate in `src/irminsul/change/gate.py`, which the check owning the rule calls with the RFC's own state and `gate` calls with the state it judges, so a blocker and the finding for one rule share a wording and a code. `change verify`, `change finalize` and `change transition` ask the same `gate` for their target, so verify cannot report ready for a tree finalization would refuse; `change status` asks `step_gate`, which blocks on exactly what the RFC's next step does.

No check owns the scope rule. `_scope` in `src/irminsul/change/gate.py` compares the components the change touched with the `affects` of the one RFC the command was given, so finalization, and `change verify` of an accepted RFC, block on source in a component `affects` leaves out (`unreconciled-scope`) and on source no component claims (`unowned-change`). `check --diff` makes no such comparison, because it cannot know which RFC a change is for ([RFCs have four states, and git history seals decided records](../decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)).

An accepted RFC whose every task is ticked is `rfc-follow-through/all-tasks-done`, certain: the work is said to be done, so what is left is to finalize. `all_tasks_done` in `gate.py` is the rule, and `gate` judges it for every RFC and raises it for none. The finding asks for finalization, so counted as a blocker it could not be cleared, and two RFCs with every task ticked would each block the other. A list with an open task, a task with no box or an item that does not parse is not reported, and neither is an RFC in another state.
<!-- anchor: tests/test_checks_rfc_follow_through.py#test_an_accepted_rfc_with_every_task_ticked_asks_to_be_finalized @sha256:b903b4163f70 -->
<!-- anchor: tests/test_checks_rfc_follow_through.py#test_a_task_list_that_is_not_wholly_ticked_does_not_ask @sha256:f0234551e7a1 -->
<!-- anchor: tests/test_checks_rfc_follow_through.py#test_only_an_accepted_rfc_is_asked_to_finalize @sha256:a0ffd6bed4eb -->
<!-- anchor: tests/test_change_report.py#test_every_task_ticked_does_not_block_the_rfc_it_asks_to_finalize @sha256:5e3b84873a1c -->
<!-- anchor: tests/test_change_report.py#test_another_rfcs_ticked_tasks_do_not_block_this_one @sha256:8387fd8ef3c1 -->
<!-- anchor: tests/test_change_finalize.py#test_finalizing_is_not_blocked_by_the_finding_that_asks_for_it @sha256:58aa6bc12bf7 -->

`open_rfc_tasks` in `src/irminsul/change/footprint.py` lists the accepted RFCs a change may be the work of: each has a box on at least one task, declares in `affects` a component that owns a source file the change touched, and has an open task. `list review --changed` shows each as an `open-task` item and `context --after-edit` in a block of its own, with the ids of the open tasks and the words "if this is its work, tick the task". Both give it the change's paths and not its changed lines, so a file the change deleted counts for the component that owned it, and a file it renamed for the component that owns the new path. It is a reminder and no finding: it has no code, `check` does not report it, and one that does not apply is read and left. An RFC with no box on any task is not tracked, so it is not listed. Neither is one whose component the change touched only in its doc, or only in a test file outside the source roots: the footprint holds the source files a component owns, so a test file kept among them counts as a change to the component: the doc whose `owns_tests:` entry names it, or, with no entry, the doc whose `describes:` claims it, which is a routing answer, so a test an entry names is no `unowned-change` for lacking a claim.
<!-- anchor: tests/test_change_footprint.py#test_a_change_in_a_declared_component_lists_the_rfc_with_its_open_tasks @sha256:84a88f17f97b -->
<!-- anchor: tests/test_change_footprint.py#test_the_reminder_says_to_tick_the_task_if_the_change_is_its_work @sha256:be28cc6bd5c8 -->
<!-- anchor: tests/test_change_footprint.py#test_a_change_that_is_not_an_open_rfcs_work_lists_none @sha256:f34c979ab4c6 -->
<!-- anchor: tests/test_change_footprint.py#test_a_test_file_among_a_components_source_files_is_a_change_to_it @sha256:fcfabd2b2c4a -->
<!-- anchor: tests/test_change_footprint.py#test_a_test_an_owns_tests_entry_names_is_a_change_to_its_owner @sha256:78dc664004f8 -->
<!-- anchor: tests/test_change_footprint.py#test_the_reminder_reads_the_range_the_queue_was_given @sha256:8bfd0ee3b71a -->
<!-- anchor: tests/test_change_footprint.py#test_a_file_the_change_deleted_or_renamed_is_a_change_to_its_component @sha256:38ec95d932e1 -->
<!-- anchor: tests/test_change_footprint.py#test_the_reminder_is_no_finding_and_leaves_the_exit_status_alone @sha256:976bf7ab122f -->

Findings are partitioned by their relation to the change. Every error an enabled check reports after the baseline is a blocker, because it would fail `irminsul check` too, but one: `rfc-follow-through/all-tasks-done`, above, fails `irminsul check` and is raised for no RFC, so a report can show an RFC ready to finalize while that run is red on this RFC's ticked tasks or on another's. Every warning is either scoped to this change — the RFC, a declared component doc, or a changed path — or counted under `repository_debt`, visible but never a barrier to someone else's transition.
<!-- anchor: src/irminsul/change/report.py#ChangeReport.repository_debt @sha256:732e1616b7ff -->

## Diff baseline

Evidence is measured over the range `check --diff` judges, from the merge base to the working tree, or to `HEAD` under `--committed-only` ([A change is judged from its merge base to the working tree](../decisions/a-change-is-judged-from-its-merge-base-to-the-working-tree.md)), and the resolver never guesses a clean result: a base it cannot resolve is `unknown`, which is never mechanically ready for finalization. Which base that is, and why a base is refused, is `resolve_change_base`'s answer, the one `check --diff` and `list review` ask ([Git helpers](git.md)): the `unknown-baseline` blocker carries its sentence for the cause.

A deleted path is matched against the same configured source policy as the on-disk inventory. A deletion that `.gitignore` or `paths.source_excludes` covers therefore does not appear as owned or undocumented source merely because the file is no longer there for the walker.

## Scope & Limitations

The module does not implement tasks, judge semantic completion, or transition an RFC on its own conclusions — acceptance and rejection are human decisions it validates and records.

## Implemented requirements

- **every-warning-hint-has-an-answer#all-tasks-done-finalizes** — `rfc-follow-through` SHALL report `rfc-follow-through/all-tasks-done`, certain, with the message "every task is done: run `irminsul change finalize`", on an accepted RFC that has at least one task, no task item that fails to parse and every task ticked; `change finalize` and `change status` SHALL NOT treat it as a blocker. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/change/gate.py#all_tasks_done @sha256:50a846194f5f -->
  <!-- anchor: src/irminsul/checks/rfc_follow_through.py#RfcFollowThroughCheck._check_tasks @sha256:3cb117ba401c -->
  <!-- anchor: tests/test_checks_rfc_follow_through.py#test_an_accepted_rfc_with_every_task_ticked_asks_to_be_finalized @sha256:b903b4163f70 -->
  <!-- anchor: tests/test_checks_rfc_follow_through.py#test_a_task_list_that_is_not_wholly_ticked_does_not_ask @sha256:f0234551e7a1 -->
  <!-- anchor: tests/test_checks_rfc_follow_through.py#test_only_an_accepted_rfc_is_asked_to_finalize @sha256:a0ffd6bed4eb -->
  <!-- anchor: tests/test_change_finalize.py#test_finalizing_is_not_blocked_by_the_finding_that_asks_for_it @sha256:58aa6bc12bf7 -->
- **every-warning-hint-has-an-answer#status-shows-task-progress** — `change status` SHALL report how many of an RFC's tasks are done, as "4 of 7 tasks done", from the ticks in the RFC alone and whether or not a diff baseline resolves, and its JSON SHALL carry each task's done state and the count. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/change/report.py#_tasks @sha256:169ba74f2dea -->
  <!-- anchor: src/irminsul/change/report.py#_task_summary_words @sha256:e4bc3a93a568 -->
  <!-- anchor: tests/test_change_report.py#test_status_reports_how_many_tasks_are_done @sha256:3f34f1667967 -->
  <!-- anchor: tests/test_change_report.py#test_the_task_count_shows_where_no_diff_baseline_resolves @sha256:23fb91478784 -->
  <!-- anchor: tests/test_change_report.py#test_the_json_carries_each_tasks_done_state_and_the_count @sha256:8cabd969d9a8 -->
- **every-warning-hint-has-an-answer#review-queue-names-rfc-work** — `list review --changed` and `context --after-edit` SHALL list each accepted RFC that has a box on at least one task, declares a component the change touched and has an open task, with those tasks and the words "if this is its work, tick the task", and SHALL list none for a change that touched no declared component; the reminder SHALL NOT be a finding and SHALL NOT change a run's exit status. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/change/footprint.py#open_rfc_tasks @sha256:2e971ba8ab6d -->
  <!-- anchor: src/irminsul/listing/review.py#_open_rfc_tasks @sha256:34a392995f24 -->
  <!-- anchor: tests/test_change_footprint.py#test_a_change_in_a_declared_component_lists_the_rfc_with_its_open_tasks @sha256:84a88f17f97b -->
  <!-- anchor: tests/test_change_footprint.py#test_a_change_that_is_not_an_open_rfcs_work_lists_none @sha256:f34c979ab4c6 -->
  <!-- anchor: tests/test_change_footprint.py#test_the_reminder_is_no_finding_and_leaves_the_exit_status_alone @sha256:976bf7ab122f -->
- **decision-records-govern-what-they-decide#acceptance-writes-into-the-governing-record** — `change transition <rfc> accepted` SHALL refuse a `resolved_by` that names no decision record, SHALL append to that record's `## Changes` an item dated today that links the RFC, creating the section when it is absent, unless the record holds that item already, whatever its date, and SHALL create no record. (provenance: code; [RFC](../rfcs/decision-records-govern-what-they-decide.md))
  <!-- anchor: src/irminsul/change/transition.py#plan_transition @sha256:6bbd5c58239f -->
  <!-- anchor: tests/test_change_transition.py#test_accepting_appends_a_dated_item_that_links_the_rfc @sha256:eb1ac1d128f1 -->
  <!-- anchor: tests/test_change_transition.py#test_a_doc_that_is_no_decision_record_is_refused_and_nothing_is_planned @sha256:a799b056a659 -->
  <!-- anchor: tests/test_change_transition.py#test_an_item_already_written_is_not_written_again_on_a_later_day @sha256:8c072b0521ff -->
