"""`changed_since`: what differs between the merge base of a ref and `HEAD`, and the working tree."""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul.git.changes import (
    changed_line_numbers,
    changed_since,
    has_revision,
    is_ancestor,
    merge_base,
    renamed_paths,
)
from irminsul.git.reader import GitReader

from .conftest import commit_all, commit_file, git, git_init, write

_DAY = "2026-01-{day:02d}T12:00:00"


def _at(day: int) -> str:
    return _DAY.format(day=day)


def _seed(root: Path) -> str:
    git_init(root, branch="main")
    write(root, "a.py", "a = 1\n")
    write(root, "b.py", "b = 1\n")
    write(root, "docs/notes.md", "# notes\n")
    return commit_all(root, "base", when=_at(1))


def _since(root: Path, base: str, *, committed_only: bool = False):
    return changed_since(GitReader(), root, base, committed_only=committed_only)


def _three_dot(root: Path, base: str) -> set[str]:
    """What git itself says `<base>...HEAD` changed, for a tree with nothing uncommitted."""
    return set(git(root, "diff", "--name-only", "--find-renames", f"{base}...HEAD").splitlines())


def test_a_clean_tree_gives_the_three_dot_range(tmp_path: Path) -> None:
    root = tmp_path / "r"
    base = _seed(root)
    git(root, "checkout", "-q", "-b", "feature")
    commit_file(root, "a.py", "a = 2\n", "edit", when=_at(2))
    commit_file(root, "c.py", "c = 1\n", "add", when=_at(3))
    git(root, "rm", "-q", "b.py")
    commit_all(root, "delete", when=_at(4))
    git(root, "mv", "docs/notes.md", "docs/renamed.md")
    commit_all(root, "rename", when=_at(5))

    since = _since(root, base)

    assert since is not None
    assert since.changed == _three_dot(root, base)
    assert since.changed == {"a.py", "b.py", "c.py", "docs/renamed.md"}
    assert since.uncommitted == frozenset()
    assert since.merge_base == base


def test_the_base_branch_moving_on_is_not_part_of_the_change(tmp_path: Path) -> None:
    root = tmp_path / "r"
    base = _seed(root)
    git(root, "checkout", "-q", "-b", "feature")
    commit_file(root, "a.py", "a = 2\n", "feature work", when=_at(2))
    git(root, "checkout", "-q", "main")
    commit_file(root, "b.py", "b = 2\n", "someone else's work", when=_at(3))
    git(root, "checkout", "-q", "feature")

    since = _since(root, "main")

    assert since is not None
    assert since.merge_base == base
    assert since.changed == {"a.py"}
    assert since.changed == _three_dot(root, "main")


def test_a_detached_merge_commit_checkout_gives_the_same_range(tmp_path: Path) -> None:
    """`pull_request` events check out a merge of the branch into the base's tip."""
    root = tmp_path / "r"
    _seed(root)
    git(root, "checkout", "-q", "-b", "feature")
    commit_file(root, "a.py", "a = 2\n", "feature work", when=_at(2))
    git(root, "checkout", "-q", "main")
    commit_file(root, "b.py", "b = 2\n", "base moves on", when=_at(3))
    git(root, "checkout", "-q", "--detach", "main")
    git(root, "merge", "-q", "--no-ff", "-m", "merge the pull request", "feature", when=_at(4))

    since = _since(root, "main")

    assert since is not None
    assert since.changed == {"a.py"}
    assert since.changed == _three_dot(root, "main")
    assert since.uncommitted == frozenset()


def test_staged_unstaged_deleted_and_untracked_work_all_count(tmp_path: Path) -> None:
    root = tmp_path / "r"
    base = _seed(root)
    git(root, "checkout", "-q", "-b", "feature")
    commit_file(root, "a.py", "a = 2\n", "committed", when=_at(2))
    write(root, "a.py", "a = 3\n")
    write(root, "staged.py", "s = 1\n")
    git(root, "add", "staged.py")
    (root / "b.py").unlink()
    write(root, "untracked.py", "u = 1\n")

    since = _since(root, base)

    assert since is not None
    assert since.changed == {"a.py", "b.py", "staged.py", "untracked.py"}
    assert since.uncommitted == {"a.py", "b.py", "staged.py", "untracked.py"}


def test_only_the_paths_no_commit_holds_are_uncommitted(tmp_path: Path) -> None:
    root = tmp_path / "r"
    base = _seed(root)
    git(root, "checkout", "-q", "-b", "feature")
    commit_file(root, "a.py", "a = 2\n", "committed", when=_at(2))
    write(root, "b.py", "b = 2\n")

    since = _since(root, base)

    assert since is not None
    assert since.changed == {"a.py", "b.py"}
    assert since.uncommitted == {"b.py"}


def test_an_ignored_untracked_file_is_excluded_and_a_plain_one_is_not(tmp_path: Path) -> None:
    root = tmp_path / "r"
    git_init(root, branch="main")
    write(root, ".gitignore", "*.log\n")
    write(root, "a.py", "a = 1\n")
    base = commit_all(root, "base", when=_at(1))
    write(root, "build.log", "noise\n")
    write(root, "notes.txt", "kept\n")

    since = _since(root, base)

    assert since is not None
    assert since.changed == {"notes.txt"}


def test_a_staged_rename_is_listed_once_and_a_hand_move_twice(tmp_path: Path) -> None:
    root = tmp_path / "r"
    base = _seed(root)
    git(root, "mv", "a.py", "moved.py")

    staged = _since(root, base)

    assert staged is not None
    assert staged.changed == {"moved.py"}

    git(root, "reset", "-q")
    by_hand = _since(root, base)

    assert by_hand is not None
    assert by_hand.changed == {"a.py", "moved.py"}


def test_committed_only_leaves_the_working_tree_out(tmp_path: Path) -> None:
    root = tmp_path / "r"
    base = _seed(root)
    git(root, "checkout", "-q", "-b", "feature")
    commit_file(root, "a.py", "a = 2\n", "committed", when=_at(2))
    write(root, "b.py", "b = 2\n")
    write(root, "untracked.py", "u = 1\n")

    since = _since(root, base, committed_only=True)

    assert since is not None
    assert since.changed == {"a.py"}
    assert since.uncommitted == frozenset()


def test_a_ref_git_cannot_resolve_or_a_missing_history_reads_as_none(tmp_path: Path) -> None:
    root = tmp_path / "r"
    _seed(root)

    assert _since(root, "no-such-ref") is None
    assert _since(tmp_path / "elsewhere", "main") is None


@pytest.mark.parametrize("value", ["--independent", "--octopus", "--fork-point"])
@pytest.mark.parametrize("first", [True, False])
def test_merge_base_does_not_hand_git_a_value_it_would_read_as_an_option(
    tmp_path: Path, value: str, first: bool
) -> None:
    """`git merge-base --independent HEAD` prints `HEAD`'s id and exits 0, which reads as a
    merge base."""
    root = tmp_path / "r"
    base = _seed(root)
    git(root, "checkout", "-q", "-b", "feature")
    commit_file(root, "a.py", "a = 2\n", "edit", when=_at(2))
    args = (value, "HEAD") if first else ("HEAD", value)

    assert git(root, "merge-base", *args) != ""
    assert merge_base(GitReader(), root, *args) is None
    assert merge_base(GitReader(), root, "main", "HEAD") == base


@pytest.mark.parametrize("rev", ["--independent", "-R", "--"])
def test_has_revision_does_not_ask_git_about_a_value_it_would_read_as_an_option(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rev: str
) -> None:
    root = tmp_path / "r"
    head = _seed(root)
    assert has_revision(GitReader(), root, head) is True

    def no_git(*args: object, **kwargs: object) -> None:
        raise AssertionError("git was run")

    monkeypatch.setattr(GitReader, "run_live", no_git)

    assert has_revision(GitReader(), root, rev) is False


@pytest.mark.parametrize("rev", ["--independent", "-R", "--"])
@pytest.mark.parametrize("first", [True, False])
def test_is_ancestor_does_not_ask_git_about_a_value_it_would_read_as_an_option(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rev: str, first: bool
) -> None:
    root = tmp_path / "r"
    head = _seed(root)
    assert is_ancestor(GitReader(), root, head, "HEAD") is True

    def no_git(*args: object, **kwargs: object) -> None:
        raise AssertionError("git was run")

    monkeypatch.setattr(GitReader, "run_live", no_git)

    assert is_ancestor(GitReader(), root, *((rev, "HEAD") if first else ("HEAD", rev))) is False


def test_a_base_that_reads_as_an_option_is_no_range(tmp_path: Path) -> None:
    root = tmp_path / "r"
    _seed(root)

    assert _since(root, "--independent") is None
    assert _since(root, "--independent", committed_only=True) is None


@pytest.mark.parametrize(
    "setting",
    [None, "diff.noprefix=true", "diff.mnemonicPrefix=true", "diff.relative=true"],
)
def test_changed_lines_are_read_whatever_the_users_diff_settings(
    tmp_path: Path, setting: str | None
) -> None:
    """Each of these settings changes the path git prints for a changed file, and a path the
    parse does not recognise used to leave the change with no lines at all. The project sits
    below the git root, which is where `diff.relative` changes the path."""
    git_init(tmp_path, branch="main")
    project = tmp_path / "project"
    write(project, "docs/notes.md", "one\ntwo\n")
    commit_all(tmp_path, "base", when=_at(1))
    if setting is not None:
        git(tmp_path, "config", *setting.split("="))
    write(project, "docs/notes.md", "one\nchanged\n")

    assert changed_line_numbers(GitReader(), project) == {"docs/notes.md": {2}}


def test_two_edits_are_two_lines_whatever_the_users_hunk_setting(tmp_path: Path) -> None:
    """`diff.interHunkContext` joins nearby hunks, and the lines between two edits then read
    as changed."""
    git_init(tmp_path, branch="main")
    write(tmp_path, "docs/notes.md", "1\n2\n3\n4\n5\n6\n7\n")
    commit_all(tmp_path, "base", when=_at(1))
    git(tmp_path, "config", "diff.interHunkContext", "5")
    write(tmp_path, "docs/notes.md", "1\n2\nthree\n4\n5\nsix\n7\n")

    assert changed_line_numbers(GitReader(), tmp_path) == {"docs/notes.md": {3, 6}}


def test_changed_lines_are_read_in_a_file_whose_name_holds_a_space(tmp_path: Path) -> None:
    """git ends such a name with a tab, which used to be kept as part of the path, so the
    lines were filed under a path no doc has."""
    git_init(tmp_path, branch="main")
    write(tmp_path, "docs/my notes.md", "one\ntwo\n")
    commit_all(tmp_path, "base", when=_at(1))
    write(tmp_path, "docs/my notes.md", "one\nchanged\n")

    assert changed_line_numbers(GitReader(), tmp_path) == {"docs/my notes.md": {2}}


def test_a_rename_below_the_git_root_is_read_whatever_diff_relative_says(tmp_path: Path) -> None:
    git_init(tmp_path, branch="main")
    project = tmp_path / "project"
    write(project, "docs/old.md", "one\ntwo\nthree\n")
    base = commit_all(tmp_path, "base", when=_at(1))
    git(tmp_path, "config", "diff.relative", "true")
    git(tmp_path, "mv", "project/docs/old.md", "project/docs/new.md")
    commit_all(tmp_path, "rename", when=_at(2))

    assert renamed_paths(GitReader(), project, base, "HEAD") == {"docs/old.md": "docs/new.md"}
