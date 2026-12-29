---
id: context
title: Agent context command
status: stable
describes:
  - src/irminsul/context.py
  - src/irminsul/path_decisions.py
  - src/irminsul/ranked_tests.py
depends_on:
  - adoption-record
  - anchors
  - baseline
  - change
  - checks
  - config
  - docgraph
  - frontmatter
  - git
  - languages
  - new-list-regen
  - user-errors
owns_tests:
  - tests/test_cli_context.py
  - tests/test_context_statelessness.py
  - tests/test_context_test_ranking.py
  - tests/test_context_unit.py
  - tests/test_context_validation_states.py
  - tests/test_part_review.py
  - tests/test_part_review_rules.py
  - tests/test_path_decisions.py
  - tests/test_seeded_rot.py
claims:
  - id: context-is-stateless
    state: implemented
    kind: invariant
    relation: governs-evidence
    claim: Context keeps no session — a call stores no task, selection, ownership result, or other repository-derived result for a later call to read, and every call derives those from the repository when it runs.
    evidence:
      - src/irminsul/context.py
      - src/irminsul/git/mtime.py
    pinned:
      src/irminsul/context.py: sha256:86f1421cd37b
      src/irminsul/git/mtime.py: sha256:9c04fccfa367
summary: What governs a path — owning doc, ranked tests, active RFCs, governing records, sign-offs and next commands before an edit, findings after it.
implements:
  - an-edit-with-no-base-is-judged-against-head
  - a-topic-search-reads-doc-bodies
  - a-change-re-asks-the-sentences-that-name-its-code
  - claim-evidence-names-a-part
  - decision-records-govern-what-they-decide
---

# Agent context command

`irminsul context` tells an agent what governs a file before and after it edits one: the doc that owns the path, the tests that doc declares and the ones that import the file, the dependencies that doc declares, active [RFCs](../GLOSSARY.md#rfc) that affect it, the decision records that govern it, the docs that name the file's code, the sign-offs on it, and the next commands to run. After the edit it says less, because an edit's packet is about the change: each owning doc with the changed files it owns, and the findings the change caused. It is a runtime lookup over the current [DocGraph](docgraph.md), not a generated artifact, and it is a starting map rather than the documentation itself: its excerpts are bounded, so read the owning doc it names before changing code.

The command takes exactly one input mode, and `irminsul context --help` says what each takes: `<path...>` is the packet to read before editing, `--topic` finds the docs for a concept, and `--after-edit` maps the change made and is the one mode that runs checks. That change is the one `check --diff` judges ([A change is judged from its merge base to the working tree](../decisions/a-change-is-judged-from-its-merge-base-to-the-working-tree.md)). A source file under a configured root outside the repository, such as the sibling code repository of the [private-docs layout](../guides/private-docs.md), is named by the display spelling `describes:` uses, and its filesystem path maps to that spelling. A path that is not on disk yet is answered too, because that is when an agent asks which doc a new file belongs to: `_repo_relative` gives it the spelling it would have, the owner is the doc whose `describes` glob covers it, and `ContextResult.missing_inputs` (or `UnmatchedPath.missing`, where no glob does) says the file does not exist. A path outside the repository and every configured root is refused whether or not it exists.
<!-- anchor: src/irminsul/context.py#_repo_relative @sha256:1ee947247a89 -->
<!-- anchor: src/irminsul/context.py#ContextResult.missing_inputs @sha256:244fe8cd607f -->
<!-- anchor: src/irminsul/context.py#UnmatchedPath.missing @sha256:7f726f922998 -->

A doc path is its own owner, and a test file reaches every doc that lists it in `owns_tests:` or `recommended_tests:`. A doc whose frontmatter does not parse, or that has none, is no node and owns nothing: unless a `describes` glob of another doc claims its file, its path is listed as unmatched, with the reason `unloaded_doc` gives where another path says no owning doc was found. A source file is owned by the doc whose `describes` claims it, read by `claims_for`, the routine the `uniqueness` check reads. While two docs claim it, the packet gives a result for each, and `uniqueness` reports the overlap as an error. <!-- anchor: tests/test_cli_context.py#test_two_docs_that_claim_one_file_are_both_named_as_its_owners @sha256:c96846ee00a3 --> A path nothing owns still lists the claims whose `evidence` names it, so an agent editing a file no component owns is told which contract binds the change. When the [adoption record](adoption-record.md) excepts such a path, `UnmatchedPath.recorded_debt` says so before the edit: a change that edits it must give it an owner in the same change (`describes:` for source, `owns_tests:` for a test), or `check --diff` fails with `diff-integrity/adoption-debt-touched`. A test is the exception to "a path nothing owns is unmatched": a doc whose `describes:` claims it, whose `owns_tests:` pattern or directory reaches it, or whose `recommended_tests:` lists it is still the owner a packet names to read, because that answers which doc to read, but when the record excepts such a test and no `owns_tests:` entry names it, `graph.test_owners` says nobody owns it, so it is also listed as unmatched with the note. After an edit, the files Irminsul writes and judges itself, which `_tool_files` names from `paths.baseline`, `paths.adoption` and `manifest_rel_path` (the manifest path [`irminsul fix`](new-list-regen.md) regenerates, read from there so the two cannot name different files), the files of `DocGraph.guidance_and_history_files` (the README, the agent guides, `paths.extra_docs` and `paths.history_docs`), and the files `paths.source_excludes` names, such as the fixture repositories of a test suite, are left out of the unmatched list unless a claim cites one, because no doc is meant to own them.
<!-- anchor: src/irminsul/context.py#UnmatchedPath.recorded_debt @sha256:ba5798ce6f3b -->
<!-- anchor: tests/test_test_ownership_readers.py#test_context_warns_before_an_edit_to_a_recorded_test_only_describes_claims @sha256:7ab44de3ae56 -->
<!-- anchor: tests/test_test_ownership_readers.py#test_context_names_describes_in_the_warning_for_a_recorded_source_file @sha256:b6264e20d26c -->
<!-- anchor: tests/test_cli_context.py#test_context_after_edit_leaves_files_the_config_excludes_out_of_unmatched @sha256:e2e0460449ba -->
<!-- anchor: tests/test_cli_context.py#test_a_doc_that_does_not_parse_is_said_to_be_not_loaded @sha256:d4df64099e2e -->

## Which tests a source file gets

A flat list of an owner's tests buries the one that exercises the file in hand, so for a source path the packet adds every test in `paths.test_roots` that imports the file, whichever doc owns it, and `Ranker.rank` orders them by evidence: tests that import the file, then tests by how many commits changed both, then the rest alphabetically. `ContextResult.test_reasons` keeps why each is named. A test file's imports, and the files each may load, are read by the [reader](languages.md#readers) of its language, which is why this component depends on `languages`. An import is a direct import of the module, so a test that reaches it through a package re-export is not an importer. `Ranker.importers` is that reading on its own, and [`irminsul anchors --suggest --doc`](anchors.md#offering-the-test-that-asserts-a-sentence) asks it which test files to search for the tests that name a function, so the packet and the suggestion agree on which tests import a file. A test another doc owns says so in its reasons, as `owned by` that doc, and the doc it names is the one `graph.test_owners` gives, the first by path where two list the file, so an `owns_tests:` entry that names no test or no file names nobody.
<!-- anchor: src/irminsul/ranked_tests.py#Ranker.rank @sha256:80ecdd726c83 -->
<!-- anchor: tests/test_test_ownership_readers.py#test_the_ranker_names_no_owner_for_an_entry_that_owns_nothing @sha256:7fb45f71735e -->
<!-- anchor: tests/test_test_ownership_readers.py#test_the_ranker_names_the_first_doc_by_path_among_the_owners @sha256:a016a3d3e403 -->
<!-- anchor: src/irminsul/context.py#ContextResult.test_reasons @sha256:d4d118e24f76 -->

## What a topic search reads

`--topic` splits the query into case-folded terms and returns each doc that holds every term as a substring. `_match_topic` looks for a term in the doc's id, title, path, `describes`, tests, tags and `summary`, then in its heading texts, then in its body prose, so a topic a doc names only in a sentence, such as a non-goal, is found. The prose is `prose_of` the body tokens the graph already parsed, so no file is read a second time: the text and the code spans of each paragraph, heading, list item and quote, and the description of an image. A code block, a comment, the lines of a raw HTML block and the destination of a link are not in it. A table cell is a text of its own and the row of dashes under the header is none, so a phrase written across two cells of a row is no exact phrase of that doc, though each of its terms is still found there.
<!-- anchor: src/irminsul/context.py#_match_topic @sha256:c8f69df5714b -->
<!-- anchor: src/irminsul/docgraph_index.py#prose_of @sha256:3c3358a33807 -->
<!-- anchor: tests/test_a_table_is_read_as_github_reads_it.py#test_each_cell_of_a_table_is_prose_of_its_own_and_the_row_of_dashes_is_none @sha256:c14b637ce5ef -->

`_pending_for_topic` ranks a doc that needs a heading for a term below every doc whose metadata holds all the terms, and a doc that needs its body prose for a term below every doc that matches without it. `ContextResult.needs_body` marks a match that needed the body, whatever holds the query's other terms: `needs_body` in the JSON, and `matched: needs body prose` in plain output.
<!-- anchor: src/irminsul/context.py#_pending_for_topic @sha256:61ec7a8f51b7 -->
<!-- anchor: src/irminsul/context.py#ContextResult.needs_body @sha256:a8a0e49d986a -->

A common word is in most bodies, so the packet bounds the matches that needed the body as it bounds the active RFCs. `_bound_topic_matches` keeps the first `_MAX_BODY_MATCHES` of them, eight, among the results and leaves the rest out, and `OmittedMatches` counts them and names them by id. The JSON, which is also what an MCP caller gets, carries that as `omitted`, `omitted_ids` and `retrieve` beside `results`, and plain output as one closing line. `retrieve` is a topic search for a doc's id, which finds the doc through its id whatever its body says. A match through any other field is always listed.
<!-- anchor: src/irminsul/context.py#_bound_topic_matches @sha256:60d7090f8ddc -->
<!-- anchor: src/irminsul/context.py#_MAX_BODY_MATCHES @sha256:633c47a6dbbe -->
<!-- anchor: src/irminsul/context.py#OmittedMatches.omitted_ids @sha256:a19e05dee87a -->

## Claims to review

A report's `claim_reviews` lists every claim whose `evidence` names a path in hand — a named path, or a changed one after an edit — except `follows-evidence` claims, where the code wins outright. Each carries a question that quotes the claim back at those files. It is a request to a reader, not a finding: the change reached the code a contract is written against, and only a reader can say whether the contract still holds, so it prints outside the findings, `--after-edit` exits 0 on it, and `check` never reports it. The signal is the change itself, so it does not go quiet once the doc is touched, as `claim-provenance`'s commit-time comparison can, and it reaches code the declaring doc does not own. An entry names a file by its path, whether it cites the whole file or `path#part`, and the question names the entry as the claim writes it. After an edit, an entry that names a part asks only where that part may differ between the two ends of the change (`EvidenceReader.part_changed`): it hashes differently, is at one end only, or could not be read at one, where nothing can say; a change to another function of the file asks nothing. A `governs-evidence` claim whose set of entries the change rewrote is listed too, with the entries it wrote, because the seal lets a claim be re-pointed from what is gone and a reader confirms the new target. `irminsul list review --changed` queues the same claims as `governing-claim` items.
<!-- anchor: tests/test_part_review.py#test_a_change_to_another_part_of_the_file_asks_nothing @sha256:b421a6d4e2e0 -->
<!-- anchor: tests/test_part_review.py#test_a_part_that_cannot_be_read_asks_whenever_its_file_changes @sha256:36ec10860ac7 -->
<!-- anchor: tests/test_part_review.py#test_before_an_edit_a_file_lists_the_claims_on_its_parts @sha256:d42a082c68ee -->
<!-- anchor: src/irminsul/context.py#ContextReport.claim_reviews @sha256:c7754845d0d8 -->

After an edit a report's `rfc_tasks` lists the accepted RFCs the change may be the work of, each with the ids of its open tasks: the list `list review --changed` shows as `open-task` for the same change, from the one function both ask ([change](change.md)). It is a reminder, printed in a block of its own, and no finding.
<!-- anchor: src/irminsul/context.py#ContextReport.rfc_tasks @sha256:eaf4cf18ff0f -->

## What was decided about a path

A path packet's `governing_records` gives, for each input path, every stable decision record whose [`governs:`](frontmatter.md) has an item in that file: the record's id and path, the entry that covers it, and the part when the entry names one. `governing_file` in `src/irminsul/governs.py` answers it. A draft or deprecated record is not listed. Plain output prints a `governing record:` line for each record with its parts, after `whole file` where the record has the whole file too, and `governing record: (none)` where there is none, which is no fault and leaves the exit code as it was: a file needs a record once somebody has decided something about it. A path that is not on disk is matched against the paths and globs the records list, excluding entries included, so a new file under a governed folder names its record before it is written, and a file a record lists by name keeps naming it while it is deleted or moved. A `path#part` entry is listed with its part for its path even where the part is not found, as when the file is gone, does not parse or no longer holds it; on `irminsul.toml` such an entry is listed for nothing. A file on disk that git ignores names none, unless the walk of a source or test root holds it, as it does where the root itself is ignored or `honor_gitignore` is false.
<!-- anchor: src/irminsul/governs.py#governing_file @sha256:a3c3970fc248 -->
<!-- anchor: tests/test_path_decisions.py#test_each_record_is_listed_with_the_part_it_governs @sha256:60c79ff797ab -->
<!-- anchor: tests/test_path_decisions.py#test_a_path_no_record_governs_says_so_and_exits_0 @sha256:1995dce83f80 -->
<!-- anchor: tests/test_path_decisions.py#test_a_record_that_is_not_stable_is_not_listed @sha256:c90f65159d38 -->
<!-- anchor: tests/test_path_decisions.py#test_a_new_file_under_a_governed_folder_names_its_record @sha256:caa306477223 -->
<!-- anchor: tests/test_governs.py#test_an_ignored_file_is_governed_by_no_record_until_it_is_listed @sha256:73e35e1a7bda -->
<!-- anchor: tests/test_governs.py#test_an_ignored_file_of_a_sibling_repository_is_governed_by_no_record @sha256:60b58cff3c04 -->
<!-- anchor: tests/test_path_decisions.py#test_a_file_listed_by_name_that_is_not_on_disk_names_its_record @sha256:eb9fc43e8229 -->
<!-- anchor: tests/test_path_decisions.py#test_a_part_that_is_not_found_is_still_listed_for_its_file @sha256:ecf9986672fd -->
<!-- anchor: tests/test_path_decisions.py#test_a_part_of_the_config_file_is_listed_for_nothing @sha256:311a287e41b5 -->
<!-- anchor: tests/test_path_decisions.py#test_an_ignored_test_of_a_sibling_repository_names_no_record @sha256:484458dd781e -->
<!-- anchor: tests/test_path_decisions.py#test_an_ignored_file_the_walk_holds_is_listed_where_gitignore_is_not_honoured @sha256:005e1a7bf9dd -->
<!-- anchor: tests/test_path_decisions.py#test_a_record_of_a_whole_file_and_of_something_in_it_says_both @sha256:5b6d89ee165a -->

For `irminsul.toml`, the packet also lists each stable record that governs a setting, once for each setting or table its `governs:` names, whether or not the file sets it. Plain output prints those names on the record's line.
<!-- anchor: src/irminsul/path_decisions.py#_setting_records @sha256:b3ba1a64c2f9 -->
<!-- anchor: tests/test_path_decisions.py#test_the_config_file_names_the_record_of_each_governed_setting @sha256:8bcf209fbe0b -->

A path packet's `sign_offs` gives, for each input path, the `Irminsul-Reviewed` trailers on the commits that changed it which name that path or its owning doc, newest first, so the reason a change gave is found from the file it is about. A trailer names a path as its path, or as its subject up to a `#`; one that does not parse names a path when one of its words does, and is shown as written. The owning docs are the ones `file_owners` gives: those whose `owns_tests:` names a test, else each doc whose `describes:` claims the file. A doc that only recommends a test is not among them. The list does not say whether the gate accepted a trailer. `decisions_on` keeps the newest five and `omitted` counts the older ones. Each has its commit and date, the trailer as written, and its code, path, subject and reason where it parses, with the path as the subject where the trailer leaves it out. Plain output prints them under the path's governing records. A folder is in neither list, and a topic lookup and an edit's report carry neither key.
<!-- anchor: src/irminsul/path_decisions.py#decisions_on @sha256:9d68f0e4db7d -->
<!-- anchor: tests/test_path_decisions.py#test_the_newest_five_sign_offs_are_listed_and_the_rest_counted @sha256:15553222c8b2 -->
<!-- anchor: tests/test_path_decisions.py#test_a_trailer_that_names_the_owning_doc_is_listed_for_the_code @sha256:88774e8b9a74 -->
<!-- anchor: tests/test_path_decisions.py#test_the_owner_of_a_test_is_the_doc_that_owns_it_and_no_doc_that_only_runs_it @sha256:0707180fbf74 -->
<!-- anchor: tests/test_path_decisions.py#test_a_test_that_only_a_describes_claim_owns_lists_that_docs_sign_offs @sha256:540eb563e460 -->
<!-- anchor: src/irminsul/change/footprint.py#file_owners @sha256:628407102092 -->
<!-- anchor: tests/test_path_decisions.py#test_a_trailer_that_does_not_parse_is_shown_as_written @sha256:4c948c51b51b -->

`trailers_on` reads them from one `git log` for each path, on every call, in the repository that holds the file, which for a sibling code repository is that one. With no history, or no git to read it, the list is empty and the packet is printed all the same.
<!-- anchor: src/irminsul/git/changes.py#trailers_on @sha256:1fbe6ef6fa4f -->
<!-- anchor: tests/test_path_decisions.py#test_the_history_of_a_file_in_a_sibling_repository_is_read_there @sha256:ad43e9006a2f -->
<!-- anchor: tests/test_path_decisions.py#test_the_history_of_a_test_in_a_sibling_repository_is_read_there @sha256:b5d56632be58 -->
<!-- anchor: tests/test_path_decisions.py#test_a_packet_is_printed_where_git_is_missing @sha256:3f31bd896fe0 -->

## Docs that name the file's code

A path packet's `named_by` names each doc with a sentence whose code span names code in a path in hand, and says how many of its sentences do: anything Irminsul resolves to that path, a function or class, a command, an option, an environment variable, or any other surface identity the configured extractors and rules give the path, such as a TypeScript export, an MCP tool or a name a `surface.rules` entry declares. `_named_by` asks `docs_naming`, which pairs spans as the [review queue](new-list-regen.md) does, so it reads what the queue reads, live docs, the `## Decision` of decision records and the guidance files, and it lists the owning doc beside a guide or a README that owns nothing. Each entry is the doc's path, `sentences`, the count, and `names`, the path whose code they name; the entries of one path are ordered by the count, largest first. An option counts for the file of its command, and only when one command alone declares it: option identities are not scoped by command, so a sentence that holds an option several commands declare says nothing of which file it is about, and one that names the command as well counts through the command. A span that names the file by its path does not count. An HTTP route is an identity such as `GET /items`, which a code span resolves to only through a `surface.rules.mention_pattern` declared for its kind, so without one it counts for no file. It is derived on every call, like the rest of the packet, and says nothing about whether a sentence is right: it is which docs to read before the edit, and `irminsul list review --doc <doc> --all` lists the sentences of one. Plain output lists the eight docs with the most sentences for each path and counts the rest, as it bounds the active RFCs, and the JSON lists every doc. A topic lookup and an edit's report carry no `named_by`, and a file no doc owns still has one.
<!-- anchor: src/irminsul/context.py#_named_by @sha256:06d48241ea4e -->
<!-- anchor: src/irminsul/context.py#ContextReport.named_by @sha256:6e608a7b114b -->
<!-- anchor: src/irminsul/context.py#NamingDoc.sentences @sha256:0c8b1ea9a90d -->

## Active RFCs and next actions

The packet lists the active RFCs whose `affects` names the owner's id or whose `required_updates` names its doc path. Both are exact matches on authored frontmatter, and neither is transitive: an RFC affecting a component this one depends on, or a path child of it, does not appear. `rfc_state` must be `draft` or `accepted`, but supersession is not consulted, so a superseded draft still counts as active. Requirement prose is quoted, not matched against the edit: whether the edit meets a requirement is the agent's judgment, not a finding. The packet names a few RFCs and counts the rest by id, and its next actions are commands, each with a reason derived from the report's own state. After an edit that introduced errors, the command is the run that lists them, which `_change_check_command` picks: `irminsul check --diff <base>` with the base the run used when a change was judged, with `--committed-only` when the run had it, and plain `irminsul check` when none was. The plain run makes none of the passes that judge a change, so it lists nothing for a finding one of them raised. Errors the change did not introduce are still left to plain `irminsul check`; a finding that waits for the commit's trailer is the change's own, so it names no command when it is the only error.
<!-- anchor: src/irminsul/context.py#ContextResult.active_changes @sha256:62a843d4c211 -->
<!-- anchor: src/irminsul/context.py#ContextReport.next_actions @sha256:48a958a14349 -->

## How the two modes pair

The two calls encode a stateless inspect–edit–verify loop. A context call keeps no
session: it stores no task, selection, or result for a later call to read, and every
call re-derives what it reports from the docs, the config, and git when it runs, so the
loop is safe to re-enter ([context keeps no session](../decisions/agents-get-stateless-read-only-queries-and-one-written-loop.md)). Git history is read once
per graph and each call builds its own, so a commit made between two calls reaches the
second. What a [reader](languages.md#readers) looks up on disk to place an import, a `go.mod`
or a directory's listing, is kept on that graph's source tree in the same way.
<!-- claim:context-is-stateless -->

`tests/test_context_statelessness.py` pins the observable half of that: within one
process, ownership moved between two calls reaches the second, a commit made between
two calls reaches the second, a `go.mod` rewritten between two calls changes which test
the second ranks, and three calls leave every file in the repository
byte-identical. What it cannot show is that no code path holds hidden state, so the
contract still needs a reader when the code changes. Listing it under `owns_tests:` routes
it to this document and makes `test-ownership` verify the file exists; nothing in Irminsul
executes a declared test, so only the project's own suite proves it passes.

What does outlive a call is an external check's cache of what it observed: with
`external-links` enabled, a call can report what a link returned earlier, and the finding
carries its observation time.

`--after-edit` exits non-zero when **this change** introduced errors, so it does not
fail forever on debt the change did not create. Before a commit the change is the
uncommitted work, and the run says what the next commit would be judged for. What counts
as debt is the baseline's rule: a finding from outside the check registry, or one auditing
a suppression, is charged to the change however long it has been there, as it is under
`check --delta`. Where no trustworthy baseline exists the repository verdict decides
instead, which is the safe direction. The pull-request gate is independent of this and
still fails on the repository's own state.

One kind of error the run reports and does not fail on: a certain finding that a commit
trailer answers and that is about a file with uncommitted work, such as
`diff-integrity/check-disabled` after a check is taken out of `checks.enabled`. Its trailer
goes in the message of the commit that carries that work, and that commit does not exist
yet, so failing would refuse the work for something only committing it can answer.
`_awaiting_trailer` picks these findings with `awaits_commit`, the rule that lapses a
trailer on an earlier commit ([checks](checks.md)). `ChangeValidation.awaiting_trailer`
counts them apart from the new errors, the verdict line says how many wait, and where the
repository verdict decides the exit code they are left out of that too. So the run passes
in a pre-commit hook on work whose only error waits for its commit. It does not see whether
the trailer gets written: `check --diff` is the gate, and it fails on the finding until a
commit of the change carries the trailer. Once the work is committed, a run given
`--base-ref` reads the trailer, so a CI step can gate on the exit code: with no trailer, and
no further uncommitted work in the file, the finding is a new error here too, because a
commit could have carried it.
<!-- anchor: src/irminsul/context.py#_awaiting_trailer @sha256:70a8135de9ad -->
<!-- anchor: src/irminsul/context.py#ChangeValidation.awaiting_trailer @sha256:f22d1c9532bf -->

The findings an edit reports are the ones this change caused: the comparison above, over
every severity, listed once for the whole report and not under each owner. When the change
could not be compared, every finding of the run is listed instead, and `validation.change`
says why, so a list that looks clean is never one nothing measured. Under those findings
the plain output lists the trailer each open one can take, under the heading `irminsul check`
uses, and the JSON gives each finding that trailer as `trailer`. A finding that waits for
the commit's trailer is one of the findings and is counted in their heading; the plain
output lists it after the others, under `_WAITING_HEADING`, and the JSON marks it
`awaiting_trailer`, a key no other finding has. The comparison counts a
finding by its fingerprint, so when a doc has the same finding twice and the count grew, the
first one in report order is taken as the old one. The finding named can then sit on the
line that did not change, and the verdict is still right: one more of them was introduced.
<!-- anchor: src/irminsul/context.py#_WAITING_HEADING @sha256:304d249e147e -->

With no base given, the uncommitted work is the change and `HEAD` its base. `_change_range`
puts on the graph the range `check --diff HEAD` judges, so the passes that judge a change
(`CHANGE_PASSES`) run before the first commit: an edit to a file the adoption record
excepts fails here, as it does under `--base-ref HEAD`. The run names the base it used.
`ChangeValidation.baseline` is `HEAD` then and the ref that resolved otherwise, which is
`origin/trunk` where `GITHUB_BASE_REF=trunk` found only that, and never replaced by the
merge-base commit;
the plain output prints it in the verdict and in the heading of the findings. `HEAD` holds
whatever the branch already committed, so that work is judged only when `--base-ref` names
the branch point. With a base given, the comparison `check --delta` makes is run at the merge
base of that ref and `HEAD`, where the change starts, and not at the ref's tip, whether the
base is a flag or `IRMINSUL_BASE_REF` or `GITHUB_BASE_REF`. So a finding the base branch has
fixed since this branch was cut is inherited and not caused, and one the base branch has
gained since does not hide an identical finding the change introduced. When the tree at that
merge base is the one the change already holds, the verdict is `not_run`, and its reason names
the merge base together with the ref it was found from, or the ref alone when the merge base
is the ref's tip, and never a bare commit id the user did not write. A clean tree with no base has no change, and
neither has `--committed-only` with no base, which reads nothing uncommitted: the graph gets
no range, those passes report nothing, and the verdict is `not_run` with its reason. A base
that `resolve_change_base` refuses, as `check --diff` does, leaves the verdict `not_run` with
the sentence that says why as its reason ([Git helpers](git.md)). A run that judges a change
leaves out the findings elapsed time caused, so those show after an edit only when no
change was judged.
<!-- anchor: src/irminsul/context.py#_change_range @sha256:f00cafabdda8 -->
<!-- anchor: src/irminsul/context.py#ChangeValidation.baseline @sha256:585832c6aa9e -->
<!-- anchor: tests/test_context_validation_states.py#test_a_finding_the_base_has_since_fixed_is_not_charged_to_the_change @sha256:c2ad1b41a55f -->
<!-- anchor: tests/test_context_validation_states.py#test_a_finding_the_base_has_since_gained_does_not_hide_the_changes_own @sha256:b64f625b3c0d -->
<!-- anchor: tests/test_context_validation_states.py#test_a_clean_branch_names_its_merge_base_and_the_ref_it_was_found_from @sha256:d7a121b3371a -->
<!-- anchor: src/irminsul/checks/pipeline.py#CHANGE_PASSES @sha256:14a5db692c54 -->

## Content excerpts

Path reports carry authored content by default: the owning doc's first substantive block,
its `## Scope & Limitations` section, its claim text, and requirement prose from the active
RFCs that affect it. `--include` selects among these categories; `dependencies`, the direct
`depends_on` docs, is not in the default. A topic lookup and an after-edit report carry
content only when given `--include`.

The boundary excerpt is that one section and nothing else, and a doc that draws no
boundary contributes none rather than an empty one. It carries the section's caveats
verbatim, including a sentence saying a stated limit is not enforced — reading such a
limit as a rule the tool checks is the misreading the excerpt exists to prevent.

The section and the first block are cut at the headings the parse reads, so a section
underlined with `---` is found, and its excerpt starts after the underline. The section is
the one `boundary` judges: the last heading of any level whose text holds the phrase, down
to the next heading of its level or a higher one. A heading inside a block quote or a list
item is no section, so a doc whose only such heading is quoted has none.
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_the_boundary_excerpt_of_an_underlined_heading_leaves_out_its_underline @sha256:9f85f4856a84 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_the_boundary_excerpt_takes_a_scope_heading_of_any_level @sha256:ef1142573b99 -->
<!-- anchor: tests/test_headings_are_read_from_the_parse.py#test_the_boundary_excerpt_is_the_last_of_two_scope_sections @sha256:f4328af95e65 -->
<!-- anchor: tests/test_checks_boundary.py#test_a_scope_heading_inside_a_quote_is_no_section_of_the_doc @sha256:ecc594482487 -->

## Scope & Limitations

Topic search is deterministic per-term substring matching over doc metadata, heading texts and body prose, every term required, not fuzzy or semantic search. A term is matched as written, so `budget` finds a doc that says "budgets" and the plural does not find the singular. A word that appears only in a fenced or indented code block, in a comment, or in the lines of a raw HTML block such as `<details>`, which run to its next blank line, finds nothing; a paragraph set between such tags by blank lines is prose and is read. Outside a heading, whose text is searched as written, the destination and title of a `[text](destination)` link, the definition of a reference link and the source of an image find nothing. A URL written out, bare or as an autolink in angle brackets, is text a reader sees, so a word in it does match.

`--after-edit` reads the paths `changed_since` reports for its base, which is `HEAD` when none is given. A file moved without `git mv` reads as a deletion plus a new file until it is staged. For a repository with no commits and for a project below its git root, where there is no history of its own to diff, it falls back to the staged, unstaged, and untracked paths from `git status` and judges no change; outside a git worktree it reports the git error instead of guessing. <!-- anchor: src/irminsul/git/changes.py#working_tree_changed_paths @sha256:86b253bf9d54 -->

`tests/test_seeded_rot.py` makes one sentence of a fixture's docs false by changing its code and no doc, and pins how far `check --diff`, `list review --changed` and `context --after-edit` then lead a reader, for an uncommitted change in the docs' own repository: to the sentence when its paragraph is anchored to the changed code or the sentence names the changed function in a code span, in the doc that owns the file, a guide that owns nothing or a README alike; to the declaration of its claim when it carries one that cites the changed file; otherwise to its doc alone when that doc owns the changed file, and nowhere when it does not. A probe run against the fixture's code shows that each edit changes what its sentences state. Each case that stops short of the sentence is also a strict expected failure whose reason names the accepted RFC or backlog entry for that gap, so a change that closes one fails the suite until it updates the case. One case's sentence is anchored to a test of the fixture and not to its code: the edit that makes it false draws three warnings on the fixture's component doc, which owns the changed function, from `check --diff` and again from `context --after-edit`, nothing from `list review --changed`, and nothing on the sentence's own doc, since no view runs a test, and it makes that test fail, run as a probe is; the case then edits the test to pass again, and `claim-anchor/pinned-drift` points at the sentence's paragraph.
<!-- anchor: tests/test_seeded_rot.py#CASES @sha256:348b6cbf7c29 -->

A `component:` or `check:` entry of a record covers the files that are there, so a new file under that component's glob names no record until it exists. A record of a whole file that excludes one of its parts is listed for the file with no part named.
<!-- anchor: src/irminsul/governs.py#_named_files @sha256:5d2229ba6d5b -->

A sign-off is found through the commits that changed the path in hand. A trailer on a commit that did not change it is not listed, though it may name it, and the earlier ones of a renamed file are listed under its old path, whatever `log.follow` says. After a merge that left the file as one side had it, git's log of the path leaves out the other side's commits, and their trailers with them. Git reads a trailer only from the closing block of a message, so a squash merge that joins several messages hides the others. A shallow clone holds only the commits it fetched, and counts the oldest ones it holds as having added every file. A file no longer on disk in a sibling code repository is looked for in the docs repository, so its sign-offs are not listed. A file inside a git submodule that no source or test root holds is not among the files a record's entries are matched against, so while it is on disk it names no record.
<!-- anchor: tests/test_path_decisions.py#test_a_renamed_file_lists_its_earlier_sign_offs_under_its_old_path @sha256:bb96772f762d -->
<!-- anchor: tests/test_path_decisions.py#test_sign_offs_do_not_follow_a_rename_where_git_is_set_to @sha256:44f73d42af57 -->

Test ranking is evidence of relation, not of coverage: nothing runs a test, and one that imports a file or changed with it may not exercise the change in hand. Imports are read only in a language that has a [reader](languages.md#readers), and placed only as far as that reader places them, so a test in any other language, or one that reaches a file through a path alias or another crate, ranks by history alone, and the history count follows no rename and skips merge commits.

Content extraction does not rank relationships, estimate tokens, perform semantic search, or persist session state; those remain separate retrieval concerns.

## Implemented requirements

- **an-edit-with-no-base-is-judged-against-head#uncommitted-work-is-judged-against-head** — `context --after-edit` with no base given and uncommitted work in the tree SHALL judge that work as the change, with `HEAD` as its base, running the checks that judge a change. (provenance: code; [RFC](../rfcs/an-edit-with-no-base-is-judged-against-head.md))
  <!-- anchor: src/irminsul/context.py#_change_range @sha256:f00cafabdda8 -->
  <!-- anchor: tests/test_context_validation_states.py#test_an_uncommitted_edit_to_recorded_debt_fails_with_no_base @sha256:da6599ed4e48 -->
- **an-edit-with-no-base-is-judged-against-head#a-finding-that-waits-for-the-commits-trailer-does-not-fail** — `context --after-edit` SHALL NOT count as a new error, and SHALL NOT fail on, a certain finding whose code declares the answer `trailer` and that is about a file with uncommitted changes. It SHALL report that finding apart from the errors the change introduced, with the trailer to write, and SHALL say how many such findings wait. `check --diff` SHALL still fail on the finding until a commit of the change carries the trailer. (provenance: code; [RFC](../rfcs/an-edit-with-no-base-is-judged-against-head.md))
  <!-- anchor: src/irminsul/context.py#_awaiting_trailer @sha256:70a8135de9ad -->
  <!-- anchor: tests/test_context_validation_states.py#test_a_finding_the_commits_trailer_answers_does_not_fail_before_the_commit @sha256:c6ab05e586ee -->
- **a-topic-search-reads-doc-bodies#topic-search-matches-body-prose** — `context --topic` SHALL return a doc whose body prose contains every word of the query, ranked below each doc that matches through its id, title, path, `describes`, tests, tags, `summary` or headings. (provenance: code; [RFC](../rfcs/a-topic-search-reads-doc-bodies.md))
  <!-- anchor: src/irminsul/context.py#_pending_for_topic @sha256:61ec7a8f51b7 -->
  <!-- anchor: tests/test_cli_context.py#test_context_topic_finds_a_doc_by_a_word_only_its_body_holds @sha256:3b3ca161ec62 -->
- **a-topic-search-reads-doc-bodies#matches-that-need-a-body-are-bounded** — `context --topic` SHALL list every match that does not need body prose, then at most eight matches that do, and SHALL report how many more needed it and their ids, in the plain output and in the JSON. (provenance: code; [RFC](../rfcs/a-topic-search-reads-doc-bodies.md))
  <!-- anchor: src/irminsul/context.py#_bound_topic_matches @sha256:60d7090f8ddc -->
  <!-- anchor: tests/test_cli_context.py#test_context_topic_caps_only_the_matches_that_need_the_body @sha256:04ba8d67e9b5 -->
- **a-change-re-asks-the-sentences-that-name-its-code#packet-names-docs-naming-a-file** — `irminsul context <path>` SHALL list, under `named_by`, each live doc, decision record and guidance file with a sentence whose code span names anything Irminsul resolves to code in that path, other than the path itself, with the number of such sentences, the eight docs with the most in the plain output with a count of the rest, and every doc in the JSON. An option SHALL count only when its sentence names the command that declares it, or one command alone declares it. (provenance: code; [RFC](../rfcs/a-change-re-asks-the-sentences-that-name-its-code.md))
  <!-- anchor: src/irminsul/context.py#_named_by @sha256:06d48241ea4e -->
  <!-- anchor: src/irminsul/listing/review.py#docs_naming @sha256:7f253536007f -->
  <!-- anchor: tests/test_cli_context.py#test_a_packet_names_the_docs_that_name_code_in_the_file @sha256:ff7117d60505 -->
  <!-- anchor: tests/test_cli_context.py#test_named_by_counts_a_typescript_export @sha256:1ef8ec6045fc -->
  <!-- anchor: tests/test_cli_context.py#test_the_plain_packet_lists_eight_docs_and_counts_the_rest @sha256:f78856282a79 -->
  <!-- anchor: tests/test_cli_context.py#test_an_option_two_commands_declare_counts_only_beside_its_command @sha256:31f54dc7e6eb -->
- **claim-evidence-names-a-part#review-matches-evidence-by-path** — `irminsul context` and `irminsul list review` SHALL match an evidence entry to a file by its path. In after-change mode, an entry that names a part SHALL keep its claim only when the part hashes differently at the base than in the working tree, resolves on one side only, or could not be read on a side. (provenance: code; [RFC](../rfcs/claim-evidence-names-a-part.md))
  <!-- anchor: src/irminsul/context.py#claim_reviews_for_paths @sha256:eb101cc2588c -->
  <!-- anchor: src/irminsul/evidence.py#EvidenceReader.part_changed @sha256:fd4f652e2d13 -->
  <!-- anchor: tests/test_part_review.py#test_a_change_to_another_part_of_the_file_asks_nothing @sha256:b421a6d4e2e0 -->
  <!-- anchor: tests/test_part_review.py#test_a_change_to_the_cited_part_asks_and_names_it @sha256:1208f377d45c -->
  <!-- anchor: tests/test_part_review.py#test_before_an_edit_a_file_lists_the_claims_on_its_parts @sha256:d42a082c68ee -->
  <!-- anchor: tests/test_part_review.py#test_a_part_that_is_there_at_one_end_only_asks @sha256:3a21727ec992 -->
  <!-- anchor: tests/test_part_review.py#test_a_part_that_cannot_be_read_asks_whenever_its_file_changes @sha256:36ec10860ac7 -->
- **decision-records-govern-what-they-decide#context-names-the-governing-record** — `irminsul context <path>` SHALL list, for each input file, every stable decision record with an item in that file, naming each part it governs, and for `irminsul.toml` every stable record that governs a setting, naming each setting or table its `governs:` lists. JSON output SHALL also give the `governs:` entry that covers each item. It SHALL say when no record governs the file. (provenance: code; [RFC](../rfcs/decision-records-govern-what-they-decide.md))
  <!-- anchor: src/irminsul/governs.py#governing_file @sha256:a3c3970fc248 -->
  <!-- anchor: src/irminsul/path_decisions.py#_setting_records @sha256:b3ba1a64c2f9 -->
  <!-- anchor: tests/test_path_decisions.py#test_each_record_is_listed_with_the_part_it_governs @sha256:60c79ff797ab -->
  <!-- anchor: tests/test_path_decisions.py#test_the_config_file_names_the_record_of_each_governed_setting @sha256:8bcf209fbe0b -->
  <!-- anchor: tests/test_path_decisions.py#test_a_path_no_record_governs_says_so_and_exits_0 @sha256:1995dce83f80 -->
- **decision-records-govern-what-they-decide#context-lists-sign-offs** — `irminsul context <path>` SHALL list the `Irminsul-Reviewed` trailers that name each input file or its owning doc, on the commits that changed the file, newest first, at most five with the count of the rest, each with its commit and date, and with its code, subject and reason, or as written when it does not parse, read from git history on every call. (provenance: code; [RFC](../rfcs/decision-records-govern-what-they-decide.md))
  <!-- anchor: src/irminsul/path_decisions.py#decisions_on @sha256:9d68f0e4db7d -->
  <!-- anchor: tests/test_path_decisions.py#test_the_newest_five_sign_offs_are_listed_and_the_rest_counted @sha256:15553222c8b2 -->
  <!-- anchor: tests/test_path_decisions.py#test_a_trailer_that_does_not_parse_is_shown_as_written @sha256:4c948c51b51b -->
  <!-- anchor: tests/test_path_decisions.py#test_a_setting_raised_is_listed_for_the_config_file @sha256:764a8dcedb6f -->
