---
id: git
title: Git helpers
status: stable
summary: Git helpers for changed paths, commit times, and blame.
depends_on:
  - user-errors
describes:
  - src/irminsul/git/**
owns_tests:
  - tests/test_git_blame.py
  - tests/test_git_changed_since.py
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
([A change is judged from its merge base to the working tree](../decisions/a-change-is-judged-from-its-merge-base-to-the-working-tree.md)).
`check --diff`, `--source-diff`, `context --after-edit`, `change status` and `verify` all
ask it, so the commands that judge a change agree. The rest of the module answers questions
at a ref (a file's content, whether it exists, every tracked path, a merge base, renames,
trailers, the commits before it that changed a file) and lists the working tree's staged,
unstaged and untracked files. For a command
run with no base it can also say how many commits `HEAD` holds that the default branch's
remote ref lacks, `unmerged_branch_commits`, so that command can name the base it did not use.
`changed_line_numbers`, which gives the review queue the lines a change touched, tells git which
path prefixes to print, keeps paths relative to the git root and asks for one hunk per edit, so a
`diff.noprefix`, `diff.mnemonicPrefix`, `diff.relative` or `diff.interHunkContext` in the user's
git settings changes nothing it reads. It also drops the tab git puts after a file name that
holds a space. `renamed_paths` keeps paths relative to the git root in the same way.

`changed_line_numbers` reports a failed diff with what git printed, or `git diff failed`
when it printed nothing. Where a base was given that does not begin with a dash, `HEAD`
resolves, and `git cat-file -e` finds no object under the base as written, it adds on a
line of its own the repair `missing_ref_repair` words, which `check --diff` names too: pass
a ref that exists here, or fetch this one first. So `list review --base-ref` given a ref
this checkout does not hold, or an id a shallow clone lacks, says what to do about it
after git's `fatal:` line.
<!-- anchor: tests/test_cli_list.py#test_a_base_ref_the_repository_holds_no_object_for_gets_the_repair_after_gits_words @sha256:9d7359a8d331 -->
<!-- anchor: tests/test_cli_list.py#test_a_base_ref_git_cannot_diff_for_another_reason_gets_gits_words_alone @sha256:36f9993c4069 -->
<!-- anchor: tests/test_cli_list.py#test_a_base_ref_where_head_names_no_commit_gets_gits_words_alone @sha256:a653febde07d -->
<!-- anchor: tests/test_cli_list.py#test_a_base_ref_unknown_to_a_repository_rooted_above_the_project_gets_the_repair @sha256:100f8e4485d8 -->

`reader.py` holds `GitReader`, which every helper here asks through. It runs a git command
at most once per reader and keeps only the answers a run cannot change (what a commit, a
ref or the history holds), while what the working tree holds is asked every time, because
writing a file changes it. A graph owns one, `graph.git`, so a run's checks share answers
and the next graph asks again; a command with no graph makes its own.

`blame.py` answers when each line of a file last changed, for the review queue's
per-definition freshness; an uncommitted line reads as changed at the reader's pending
instant.

## Scope & Limitations

The helpers read history; they never write to a repository. They do not fetch, so a
shallow clone reports only the history it has. Line times come from blame over the
current file, so a deletion inside a range that leaves the remaining lines untouched is
not seen as a change.
