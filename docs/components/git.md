---
id: git
title: Git helpers
status: stable
summary: Git helpers for the base a change starts from, the paths it changed, the paths a repository lists, commit times, and blame.
depends_on:
  - user-errors
describes:
  - src/irminsul/git/**
owns_tests:
  - tests/test_git_blame.py
  - tests/test_git_changed_since.py
  - tests/test_git_listed.py
  - tests/test_git_mtime.py
  - tests/test_git_reader.py
  - tests/test_mtime_cross_repo.py
---

# Git helpers

The git lookups that checks and reports share live in this package, so those consumers
agree on what "last changed" and "the current change" mean. One command reads git on
its own: `check --delta` checks out the base revision in a temporary worktree.

`mtime.py` answers when a file last changed, for the checks that compare commit times,
such as `claim-provenance` and `stale-reaper`. A lookup walks up from the file's resolved
path to its nearest `.git`, so a source file in a sibling repository reports that
repository's history, and a path with no history returns an empty time instead of raising.
A path that `git status` lists, whether staged, unstaged, or untracked and not ignored,
reads as one pending instant instead of its last commit: the end of the run's day, later
than every commit made by then and equal to itself, so an uncommitted edit counts as the
commit it will become and a doc and the file it cites that were both edited are changed
together, neither after the other. A graph built with `committed_only` has no pending
instant, and every reader of history returns to commits alone.
<!-- anchor: src/irminsul/docgraph.py#DocGraph.committed_only @sha256:f2bca604de9b -->

`changes.py` holds `changed_since`, the one answer to what changed since a base ref
([A change is judged from its merge base to the working tree](../decisions/a-change-is-judged-from-its-merge-base-to-the-working-tree.md)),
and `resolve_change_base`, the one rule for which base that is. `check --diff`, the refs
of a `--source-diff`, `context --after-edit`, `change status`, `verify` and `finalize`, the
MCP tools that wrap them, and `list review` all ask the rule, so the commands that compare a
change agree on where it starts. The rest of the module answers questions
at a ref (a file's content, whether it exists, every tracked path, a merge base, renames,
the trailers of a range or of the commits that changed one path, the commits before it that changed a file) and lists the working tree's staged,
unstaged and untracked files. For a command
run with no base it can also say how many commits `HEAD` holds that the default branch's
remote ref lacks, `unmerged_branch_commits`, so that command can name the base it did not use.
`changed_line_numbers`, which gives the review queue the lines a change touched, tells git which
path prefixes to print, keeps paths relative to the git root and asks for one hunk per edit, so a
`diff.noprefix`, `diff.mnemonicPrefix`, `diff.relative` or `diff.interHunkContext` in the user's
git settings changes nothing it reads. It also drops the tab git puts after a file name that
holds a space. `renamed_paths` keeps paths relative to the git root in the same way.

`resolve_change_base` answers a `ChangeBase` or a `RefusedBase`. A base it is given is read as
written. With none it reads `IRMINSUL_BASE_REF` and then `GITHUB_BASE_REF`, the first that is
set and not blank, as written and then as `origin/<name>`, so a job that names its base once
is read the same by `list review`, `context --after-edit` and the `change` commands, while
`check --diff` takes its base as its value and reads no variable; with neither, the base is
the uncommitted work against `HEAD`. A `ChangeBase` holds the ref that resolved, which of the
three named it (`BaseOrigin`), the merge base of that ref and `HEAD`, and `changed_since`'s
answer from it. A base is refused, one sentence per cause, each with the repair that fits
it, which `base_refusal` words and every command prints alike:

- an empty value: pass a ref or omit it;
- a value that begins with a dash: `option_refusal`'s sentence;
- a range such as `HEAD~1..HEAD` or `trunk...HEAD`: a change starts from one commit, so name it;
- a repository with no commit: there is no history to measure against;
- a value git resolves to nothing, an unknown name or a full id no object has: pass a ref that
  exists here or fetch it first (`missing_ref_repair`);
- a tree or a blob, such as a file read at `HEAD`: name the commit the change starts from;
- a commit that shares none with `HEAD`, as a shallow clone's `origin/trunk` does when it was fetched
  with a depth of one: there is no merge base, so fetch the full history (`fetch-depth: 0` in CI)
  or name a base this branch was cut from.

A base that resolves in a project below its git root gives no changed paths, because
`changed_since` answers for a project that is its own git root alone; `check --diff` and
`context --after-edit` there print the sentence for a repository with no commit, that there
is no history to measure a change against, though `list review --base-ref`, which needs only
a merge base, reads the same history. When git fails to list the paths in a project that is
its own root, `unmeasured_reason` says that git failed.

Each command shows a refusal its documented way: `check --diff`, the ref of a
`--source-diff` and `list review` exit 2 with the sentence, and a `--source-diff` refusal also
names the source repository it could not read; `context --after-edit` puts it as
the reason its change validation was not run, and `change status`, `verify` and the MCP tools
put it in the `unknown-baseline` blocker, after the words that say no implementation evidence
can be derived. A `list review` header names a merge base only for a base that resolved.
<!-- anchor: tests/test_git_changed_since.py#test_every_command_that_compares_a_change_resolves_a_base_the_same_way @sha256:5e9135e74f2f -->
<!-- anchor: tests/test_cli_list.py#test_a_base_ref_that_names_no_commit_is_refused_with_the_sentence_check_diff_prints @sha256:cecbd2e0cdca -->
<!-- anchor: tests/test_cli_list.py#test_a_base_ref_with_no_shared_history_is_refused_and_no_merge_base_is_named @sha256:f9f249dcb281 -->
<!-- anchor: tests/test_cli_list.py#test_a_base_ref_where_head_names_no_commit_is_refused_for_having_no_history @sha256:ce31a7dd06be -->
<!-- anchor: tests/test_cli_list.py#test_a_base_ref_unknown_to_a_repository_rooted_above_the_project_gets_the_repair @sha256:100f8e4485d8 -->
<!-- anchor: tests/test_cli_cochange.py#test_cochange_empty_diff_ref_exits_2 @sha256:4d989f08f195 -->
<!-- anchor: tests/test_git_changed_since.py#test_a_base_the_environment_names_resolves_as_origin_slash_the_name_when_only_that_exists @sha256:56dee0e6bfba -->

A value that begins with a dash is not handed to git as a ref, because git reads it as an
option: `git diff --output=<path>` writes a file there, and `git merge-base --independent`
prints the id of `HEAD`, which reads as a merge base with nothing changed.
`reads_as_option` says whether a value is one, and `option_refusal` is the one sentence that
says why and that a ref with such a name can be written in full, as `refs/heads/-name`.
A bare `-` is refused as well, though `git worktree add` would read it as the branch
checked out before, which `@{-1}` names.
`merge_base` returns None for it without running git, and `resolve_change_base` refuses it
with that sentence before it asks git anything, so `check --diff`, the ref of a
`--source-diff`, `list review --base-ref`, `context --after-edit`, the `change` commands and
the MCP tools print it, the last three as the reason or blocker of their report, and
`--delta-base` prints it from its own check. `changed_line_numbers` raises `GitChangesError` with that sentence before it
runs git, and `has_revision` and `is_ancestor` answer False without running git. The other
helpers here take `HEAD`, a commit id git printed, a recorded revision that `has_revision`
held, or a base that `resolve_change_base` resolved: `list review` hands its merge base to
`changed_line_numbers`, `file_at_ref`, `tracked_paths_at_ref` and `renamed_paths`.
`resolve_ref` puts `refs/` before a declared ref, so none of them is asked about a value
that begins with a dash.
<!-- anchor: tests/test_cli_change.py#test_a_base_ref_that_begins_with_a_dash_leaves_the_baseline_unknown @sha256:ae0010f9a228 -->
<!-- anchor: tests/test_context_validation_states.py#test_a_base_that_begins_with_a_dash_is_unresolved_and_no_base_is_checked_out @sha256:9626ed885c93 -->
<!-- anchor: tests/test_mcp_server.py#test_the_change_tools_read_a_base_that_begins_with_a_dash_as_an_unknown_ref @sha256:2ec261e08112 -->
<!-- anchor: tests/test_git_changed_since.py#test_has_revision_does_not_ask_git_about_a_value_it_would_read_as_an_option @sha256:b7923b8c6cf2 -->
<!-- anchor: tests/test_git_changed_since.py#test_is_ancestor_does_not_ask_git_about_a_value_it_would_read_as_an_option @sha256:c02cef4b6aa7 -->
<!-- anchor: tests/test_git_changed_since.py#test_merge_base_does_not_hand_git_a_value_it_would_read_as_an_option @sha256:91522e9fa1d9 -->
<!-- anchor: tests/test_cli_list.py#test_a_base_ref_that_begins_with_a_dash_never_reaches_git @sha256:2c88ac4e1fd4 -->
<!-- anchor: tests/test_cli_cochange.py#test_cochange_a_base_that_begins_with_a_dash_is_refused_and_not_read_as_an_option @sha256:4ff2c2dfd605 -->
<!-- anchor: tests/test_adoption_siblings.py#test_a_source_ref_that_begins_with_a_dash_is_refused_and_not_read_as_an_option @sha256:d06449d86c3b -->
<!-- anchor: tests/test_cli_check_delta.py#test_delta_base_that_begins_with_a_dash_is_refused_before_a_worktree_is_made @sha256:cc162fcf75ed -->

`listed.py` answers which paths a repository holds in its working tree: the files git
tracks and the untracked ones it does not ignore, without those deleted from disk, which
is what the next commit could hold. `git_lists` is told which repositories answer for
themselves, the project's and one that holds a configured root outside it, and goes from
one into a repository in a folder below only where the outer one lists that folder and not the
path itself. A submodule that is checked out is therefore asked for its files, one that is not
is one entry, and a clone in an ignored folder adds nothing. A link is not entered: git lists a symlink to a
folder as one entry, so a path through it is not listed. Git reads a Windows junction as a
folder and lists the files under it, but `git_lists` asks no repository behind one, as it
asks none behind a symlink, because either leads to another checkout on this machine. So it
lists no file of a submodule whose folder was replaced by a junction, where a clone that checks
the submodule out has them listed. A directory is listed when a file under it is. Letter case
counts, in the folders that lead to a repository as below it, so a path spelled in
another case than git's is not listed on Windows and macOS either. Where the path lies
in none of those repositories, or git cannot read the one it has to ask, there is no answer,
and the caller decides. `repository_of` asks git where a directory's working tree starts, so
one named by `GIT_DIR` is found whatever lies above it, and `listed_under` gives the files
below a directory, relative to it, from that repository's listing, and has no answer where the
directory lies outside the work tree git names.
<!-- anchor: tests/test_git_listed.py#test_a_file_the_outer_repository_tracks_is_listed_though_a_nested_one_ignores_it @sha256:c7b3c55111e7 -->
<!-- anchor: tests/test_git_listed.py#test_a_directory_outside_the_work_tree_git_names_has_no_listing @sha256:0999cde65fd7 -->
<!-- anchor: tests/test_git_listed.py#test_the_listing_holds_what_the_next_commit_could @sha256:c4f32d96a372 -->
<!-- anchor: tests/test_git_listed.py#test_a_path_is_listed_as_git_spells_it @sha256:e45341ba0d66 -->
<!-- anchor: tests/test_git_listed.py#test_a_submodule_is_one_entry_and_its_files_are_asked_of_it @sha256:6079bc051a76 -->
<!-- anchor: tests/test_git_listed.py#test_git_has_no_answer_without_a_repository_it_can_read @sha256:4a1ea16e9f68 -->
<!-- anchor: tests/test_git_listed.py#test_a_repository_in_an_ignored_folder_adds_nothing_to_the_one_around_it @sha256:cacace658fab -->
<!-- anchor: tests/test_git_listed.py#test_a_repository_reached_through_a_link_is_not_asked @sha256:29e125c2e8d9 -->
<!-- anchor: tests/test_git_listed.py#test_a_path_under_no_named_repository_has_no_answer @sha256:1d5cf9fa30f3 -->
<!-- anchor: tests/test_git_listed.py#test_a_repository_nested_in_a_nested_one_is_asked_where_each_is_listed @sha256:a59215928351 -->
<!-- anchor: tests/test_git_listed.py#test_git_is_asked_where_it_finds_the_repository @sha256:667d319f56f0 -->

`reader.py` holds `GitReader`, which every helper here asks through. It runs a git command
at most once per reader and keeps the answers a run cannot change (what a commit, a ref or
the history holds), while a command about the working tree runs every time it is asked,
because writing a file changes its answer. Two answers that read the working tree are kept
for the life of the reader all the same, through `GitReader.remember`, because many callers
in one run ask for them: when each path last changed, and the files `listed.py` lists. A
graph owns one, `graph.git`, so a run's checks share answers and the next graph asks again;
a command with no graph makes its own. A git hook names the project's repository or index in
`GIT_DIR`, `GIT_WORK_TREE` and `GIT_INDEX_FILE`, and git would answer from that one in a
sibling repository too. A reader that is given its project, as a graph's is and the one
`source_ranges` in `src/irminsul/adoption.py` makes, therefore asks without the three in a
directory outside the project's work tree, or in one that a `.git` below that tree's root
holds. In a linked worktree a hook is given `GIT_DIR` without `GIT_WORK_TREE`, and git then
takes the folder it is asked in for the top of the work tree. Inside the project's work tree
the reader leaves `GIT_DIR` out where git finds the same repository without it, so a project in
a sub-folder is answered as it is outside the hook.
<!-- anchor: tests/test_git_reader.py#test_a_hook_in_a_linked_worktree_does_not_answer_for_a_sibling_repository @sha256:7a7964adb2d1 -->
<!-- anchor: tests/test_git_reader.py#test_a_hook_in_a_linked_worktree_finds_the_top_of_a_project_in_a_folder @sha256:ad7c3a490868 -->
<!-- anchor: tests/test_git_reader.py#test_a_folder_beside_the_project_in_one_work_tree_shares_its_named_repository @sha256:792cbeabb5f6 -->
<!-- anchor: tests/test_private_docs_siblings.py#test_a_source_range_is_read_from_its_own_repository_inside_a_hook @sha256:38ee2ae8f180 -->
<!-- anchor: tests/test_private_docs_siblings.py#test_sibling_evidence_nobody_changed_has_not_drifted_inside_a_hook @sha256:3d385f7bc09b -->
<!-- anchor: tests/test_git_listed.py#test_a_repository_is_listed_once_for_every_path_asked @sha256:c7594e275875 -->

`blame.py` answers when each line of a file last changed, for the review queue's
per-definition freshness; an uncommitted line reads as changed at the reader's pending
instant.

## Scope & Limitations

The helpers read history; they never write to a repository. They do not fetch, so a
shallow clone reports only the history it has. Line times come from blame over the
current file, so a deletion inside a range that leaves the remaining lines untouched is
not seen as a change.
