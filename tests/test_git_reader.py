"""Tests for `GitReader`, one invocation's questions to git."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import irminsul
from irminsul.checks.file_paths import path_exists
from irminsul.git.changes import file_at_ref, working_tree_changed_paths
from irminsul.git.listed import listed_under, repository_of
from irminsul.git.mtime import last_commit_time_any_repo
from irminsul.git.reader import GitReader

from .conftest import (
    commit_all,
    git,
    git_init,
    load_graph,
    remove_git_dir,
    write,
    write_config,
)


def _repo(tmp_path: Path) -> Path:
    write_config(tmp_path, source_roots=["src"])
    write(tmp_path, "src/a.py", "A = 1\n")
    write(tmp_path, "docs/components/a.md", "---\nid: a\ntitle: A\nstatus: stable\n---\n# A\n")
    git_init(tmp_path)
    commit_all(tmp_path, "first", when="2026-01-01T00:00:00+00:00")
    return tmp_path


def test_a_reader_asks_a_history_question_once(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    git = GitReader()

    before = file_at_ref(git, repo, "HEAD", "src/a.py")
    write(repo, "src/a.py", "A = 2\n")
    commit_all(repo, "second", when="2026-01-02T00:00:00+00:00")

    assert before == "A = 1\n"
    assert file_at_ref(git, repo, "HEAD", "src/a.py") == before
    assert file_at_ref(GitReader(), repo, "HEAD", "src/a.py") == "A = 2\n"


def test_a_working_tree_question_is_asked_every_time(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    git = GitReader()

    assert working_tree_changed_paths(git, repo) == []
    write(repo, "src/b.py", "B = 1\n")

    assert working_tree_changed_paths(git, repo) == ["src/b.py"]


def test_building_a_graph_does_not_discard_another_graphs_history(tmp_path: Path) -> None:
    """The base side of `--delta` is a second graph in the same invocation; building it
    used to drop the history the first graph had read."""
    repo = _repo(tmp_path)
    first = load_graph(repo)
    read = last_commit_time_any_repo(first.git, repo / "src" / "a.py", repo)
    write(repo, "src/a.py", "A = 2\n")
    commit_all(repo, "second", when="2026-01-02T00:00:00+00:00")

    second = load_graph(repo)

    assert first.git is not second.git
    assert last_commit_time_any_repo(first.git, repo / "src" / "a.py", repo) == read
    newer = last_commit_time_any_repo(second.git, repo / "src" / "a.py", repo)
    assert read is not None and newer is not None and newer.sha != read.sha


def test_a_hook_in_a_linked_worktree_does_not_answer_for_a_sibling_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Git tells such a hook the repository and the index of the commit being made."""
    main = _repo(tmp_path / "main")
    docs = tmp_path / "docs"
    git(main, "worktree", "add", "-q", str(docs))
    for other in (tmp_path / "code", docs / "vendor"):
        write(other, "src/b.py", "B = 1\n")
        git_init(other)
        commit_all(other, "other", when="2026-01-02T00:00:00+00:00")
        write(other, ".gitignore", "src/\n")
    write(docs, "src/new.py", "N = 1\n")
    vendored = git(docs / "vendor", "rev-parse", "HEAD")
    kept = main / ".git" / "worktrees" / "docs"
    monkeypatch.setenv("GIT_DIR", str(kept))
    monkeypatch.setenv("GIT_INDEX_FILE", str(kept / "index"))
    reader = load_graph(docs).git

    code = tmp_path / "code" / "src"
    assert repository_of(reader, code) == code.parent.resolve()
    assert listed_under(reader, code) == {"b.py"}
    assert listed_under(reader, docs / "vendor") == {".gitignore", "src/b.py"}
    assert listed_under(reader, docs / "src") == {"a.py", "new.py"}
    changed = last_commit_time_any_repo(reader, docs / "vendor" / "src" / "b.py", docs)
    assert changed is not None and changed.sha == vendored


def test_a_hook_in_a_linked_worktree_finds_the_top_of_a_project_in_a_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    main = tmp_path / "main"
    _repo(main / "tool")
    remove_git_dir(main / "tool")
    write(main, "shared/notes.md", "x\n")
    git_init(main)
    commit_all(main, "first", when="2026-01-01T00:00:00+00:00")
    linked = tmp_path / "linked"
    git(main, "worktree", "add", "-q", str(linked))
    write(linked, "tool/src/new.py", "N = 1\n")
    kept = main / ".git" / "worktrees" / "linked"
    monkeypatch.setenv("GIT_DIR", str(kept))
    monkeypatch.setenv("GIT_INDEX_FILE", str(kept / "index"))
    graph = load_graph(linked / "tool")

    assert repository_of(graph.git, linked / "tool") == linked.resolve()
    assert listed_under(graph.git, linked / "shared") == {"notes.md"}
    assert listed_under(graph.git, linked / "tool" / "src") == {"a.py", "new.py"}
    assert path_exists(graph, linked.resolve() / "shared" / "notes.md")


def test_a_folder_beside_the_project_in_one_work_tree_shares_its_named_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tree = tmp_path / "tree"
    _repo(tree / "docs")
    remove_git_dir(tree / "docs")
    write(tree, "code/src/b.py", "B = 1\n")
    git_init(tree)
    commit_all(tree, "first", when="2026-01-01T00:00:00+00:00")
    (tree / ".git").rename(tmp_path / "store.git")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "store.git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(tree))
    reader = load_graph(tree / "docs").git

    assert repository_of(reader, tree / "code") == tree.resolve()
    assert listed_under(reader, tree / "code") == {"src/b.py"}


def test_a_repository_around_the_project_does_not_answer_for_the_one_git_dir_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(tmp_path, ".gitignore", "tool/\n")
    git_init(tmp_path)
    commit_all(tmp_path, "around", when="2026-01-01T00:00:00+00:00")
    tool = _repo(tmp_path / "tool")
    (tool / ".git").rename(tmp_path / "store.git")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "store.git"))

    assert listed_under(load_graph(tool).git, tool / "src") == {"a.py"}


def test_every_reader_is_given_its_project() -> None:
    package = Path(irminsul.__file__).parent
    without = [
        f"{path.relative_to(package).as_posix()}:{call.lineno}"
        for path in sorted(package.rglob("*.py"))
        for call in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Name)
        and call.func.id == "GitReader"
        and not any(keyword.arg == "project" for keyword in call.keywords)
    ]

    assert without == []
