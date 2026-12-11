"""`changed_since`: what differs between the merge base of a ref and `HEAD`, and the working tree."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from irminsul.cli import app
from irminsul.config import load
from irminsul.git import changes as git_changes
from irminsul.git.changes import (
    changed_line_numbers,
    changed_since,
    has_revision,
    is_ancestor,
    merge_base,
    option_refusal,
    renamed_paths,
)
from irminsul.git.reader import GitReader

from .conftest import cli_output, commit_all, commit_file, git, git_init, write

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


@dataclass(frozen=True)
class _Said:
    """What one command did with a base: the sentence that refused it, or the ref it used."""

    refusal: str | None
    ref: str | None


_TRUNK_ONLY = ("trunk", "lone", "--independent", "no-such-ref")


def _base_repo(tmp_path: Path) -> Path:
    """`feature` has a commit and a dirty file; `trunk` moved on after it was cut; `lone` is a
    commit with no parent, so it shares no history with `HEAD`."""
    root = tmp_path / "soft-change-binding"
    shutil.copytree(Path(__file__).parent / "fixtures" / "repos" / "soft-change-binding", root)
    git_init(root, branch="trunk")
    commit_all(root, "seed", when=_at(1))
    git(root, "checkout", "-q", "-b", "feature")
    commit_file(root, "app/auth/login.py", "LOGIN = 2\n", "feature work", when=_at(2))
    git(root, "checkout", "-q", "trunk")
    commit_file(root, "app/billing/ledger.py", "LEDGER = 2\n", "trunk moves on", when=_at(3))
    git(root, "checkout", "-q", "feature")
    tree = git(root, "rev-parse", "HEAD^{tree}")
    git(root, "branch", "lone", git(root, "commit-tree", tree, "-m", "no parent", when=_at(4)))
    write(root, "app/auth/session.py", "SESSION = 2\n")
    return root


def _words(text: str) -> str:
    return " ".join(text.split())


def _said_by_a_cli_run(result: object, ref_of: Callable[[str], str | None]) -> _Said:
    from typer.testing import Result

    assert isinstance(result, Result)
    if result.exit_code == 2:
        return _Said(_words(cli_output(result)), None)
    return _Said(None, ref_of(_json_stdout(result)))


def _json_stdout(result: object) -> str:
    from typer.testing import Result

    assert isinstance(result, Result)
    return result.stdout


def _check_diff(root: Path, ref: str, via: str) -> _Said:
    result = CliRunner().invoke(app, ["check", "--diff", ref, "--path", str(root)])
    return _said_by_a_cli_run(result, lambda _: ref)


def _list_review(root: Path, ref: str, via: str) -> _Said:
    flags = ["--base-ref", ref] if via == "flag" else []
    result = CliRunner().invoke(
        app, ["list", "review", "--changed", *flags, "--format", "json", "--path", str(root)]
    )
    return _said_by_a_cli_run(result, lambda out: json.loads(out)["base"])


def _context(root: Path, ref: str, via: str) -> _Said:
    flags = ["--base-ref", ref] if via == "flag" else []
    result = CliRunner().invoke(
        app, ["context", "--after-edit", *flags, "--format", "json", "--path", str(root)]
    )
    assert result.exit_code in (0, 1), result.output
    return _context_said(json.loads(result.stdout))


def _context_said(report: dict[str, Any]) -> _Said:
    change = report["validation"]["change"]
    if change["state"] == "not_run":
        return _Said(_words(change["reason"]), None)
    return _Said(None, change["baseline"])


def _change_report(root: Path, command: str, ref: str, via: str) -> _Said:
    flags = ["--base-ref", ref] if via == "flag" else []
    result = CliRunner().invoke(
        app,
        ["change", command, "0001-accepted-good", *flags, "--format", "json", "--path", str(root)],
    )
    assert result.exit_code == 0, result.output
    return _change_said(json.loads(result.stdout))


def _change_said(report: dict[str, Any]) -> _Said:
    if report["baseline"]["source"] == "unknown":
        return _Said(" ".join(b["message"] for b in report["blockers"]), None)
    return _Said(None, report["baseline"]["ref"])


def _mcp_context(root: Path, ref: str, via: str) -> _Said:
    from irminsul import mcp_server

    report = mcp_server.context_after_edit_json(
        root, load(root / "irminsul.toml"), ref if via == "flag" else None
    )
    return _context_said(json.loads(report))


def _mcp_verify(root: Path, ref: str, via: str) -> _Said:
    from irminsul import mcp_server

    report = mcp_server.change_verify_json(
        root, load(root / "irminsul.toml"), "0001-accepted-good", ref if via == "flag" else None
    )
    return _change_said(json.loads(report))


def _mcp_status(root: Path, ref: str, via: str) -> _Said:
    from irminsul import mcp_server

    report = mcp_server.change_status_json(root, load(root / "irminsul.toml"), "0001-accepted-good")
    return _change_said(json.loads(report))


_COMMANDS = {
    "check --diff": (_check_diff, ("flag", "env")),
    "list review --changed": (_list_review, ("flag", "env")),
    "context --after-edit": (_context, ("flag", "env")),
    "change status": (lambda r, ref, via: _change_report(r, "status", ref, via), ("flag", "env")),
    "change verify": (lambda r, ref, via: _change_report(r, "verify", ref, via), ("flag", "env")),
    "mcp context_after_edit": (_mcp_context, ("flag", "env")),
    "mcp change_verify": (_mcp_verify, ("flag", "env")),
    "mcp change_status": (_mcp_status, ("env",)),
}

_FETCH = (
    "Pass a ref that exists here, such as the base commit or `HEAD~1`, or fetch `{ref}` first "
    "(`fetch-depth: 0` in CI)"
)
_NO_COMMON_COMMIT = (
    "`{ref}` and HEAD share no commit, so there is no merge base to measure the change from. "
    "In a shallow clone, fetch the full history (`fetch-depth: 0` in CI); otherwise name a "
    "base that this branch was cut from"
)
_RANGE = (
    "`{ref}` is a range, which names two commits, and a change starts from one: name the "
    "commit it starts from, such as `origin/main`"
)
_NOT_A_COMMIT = (
    "`{ref}` names a tree or a blob and not a commit: name the commit the change starts "
    "from, such as `origin/main`"
)
_REFUSED = {
    "": "a base ref was given an empty value; pass a git ref or omit it",
    "--independent": option_refusal("--independent"),
    "no-such-ref": "`no-such-ref` is not a ref or a commit this repository holds. " + _FETCH,
    "lone": _NO_COMMON_COMMIT,
    "HEAD~1..HEAD": _RANGE,
    "trunk...HEAD": _RANGE,
    "HEAD^{tree}": _NOT_A_COMMIT,
}


def _refusal(ref: str) -> str:
    """The sentence for each cause, each with the repair that fits it."""
    return _REFUSED[ref].format(ref=ref)


@pytest.mark.parametrize(
    ("ref", "via"),
    [
        *[(ref, "flag") for ref in ("trunk", *_REFUSED)],
        *[(ref, "env") for ref in _TRUNK_ONLY],
    ],
)
def test_every_command_that_compares_a_change_resolves_a_base_the_same_way(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ref: str, via: str
) -> None:
    """One rule for where a change starts: with the same base, every command compares from the
    merge base git names, or refuses with the same sentence."""
    root = _base_repo(tmp_path)
    monkeypatch.delenv("IRMINSUL_BASE_REF", raising=False)
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    if via == "env":
        monkeypatch.setenv("GITHUB_BASE_REF", ref)
    asked: list[tuple[str, str | None]] = []
    real = git_changes.merge_base

    def recording(g: GitReader, r: Path, first: str, second: str) -> str | None:
        found = real(g, r, first, second)
        if second == "HEAD":
            asked.append((first, found))
        return found

    monkeypatch.setattr(git_changes, "merge_base", recording)

    said = {name: run(root, ref, via) for name, (run, vias) in _COMMANDS.items() if via in vias}

    if ref in _REFUSED:
        assert {n: s.ref for n, s in said.items()} == dict.fromkeys(said)
        for name, outcome in said.items():
            assert outcome.refusal is not None, name
            assert _words(_refusal(ref)) in outcome.refusal, name
    else:
        assert {n: s.refusal for n, s in said.items()} == dict.fromkeys(said)
        assert {s.ref for s in said.values()} == {ref}
        expected = git(root, "merge-base", ref, "HEAD")
        assert {found for first, found in asked if first == ref} == {expected}
        assert expected != git(root, "rev-parse", ref)


@pytest.mark.parametrize("name", ["IRMINSUL_BASE_REF", "GITHUB_BASE_REF"])
def test_a_base_the_environment_names_resolves_as_origin_slash_the_name_when_only_that_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    root = _base_repo(tmp_path)
    git(root, "update-ref", "refs/remotes/origin/remote-only", git(root, "rev-parse", "trunk"))
    monkeypatch.delenv("IRMINSUL_BASE_REF", raising=False)
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    resolved = git_changes.resolve_change_base(GitReader(), root, None, env={name: "remote-only"})

    assert isinstance(resolved, git_changes.ChangeBase)
    assert resolved.ref == "origin/remote-only"
    assert resolved.origin.value == name
    assert resolved.merge_base == git(root, "merge-base", "trunk", "HEAD")

    monkeypatch.setenv(name, "remote-only")
    said = _list_review(root, "unused", "env")
    assert said == _Said(None, "origin/remote-only")
