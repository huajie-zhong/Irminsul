"""Tests for the listing of a repository's working tree."""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul.git.listed import git_lists, listed_under
from irminsul.git.reader import GitReader

from .conftest import commit_all, git, git_init, remove_git_dir, write


def _seed(root: Path) -> Path:
    write(root, "src/a.py", "x = 1\n")
    write(root, "src/gone.py", "x = 1\n")
    write(root, ".gitignore", "gen/\n")
    git_init(root)
    commit_all(root)
    (root / "src" / "gone.py").unlink()
    write(root, "src/new.py", "x = 1\n")
    write(root, "gen/openapi.json", "{}\n")
    return root


def test_the_listing_holds_what_the_next_commit_could(tmp_path: Path) -> None:
    root = _seed(tmp_path / "r")

    assert listed_under(GitReader(), root) == {".gitignore", "src/a.py", "src/new.py"}
    assert listed_under(GitReader(), root / "src") == {"a.py", "new.py"}


@pytest.mark.parametrize(
    ("path", "listed"),
    [
        ("src/a.py", True),
        ("src/new.py", True),
        ("src", True),
        ("", True),
        ("src/gone.py", False),
        ("gen/openapi.json", False),
        ("gen", False),
        ("src/A.py", False),
    ],
)
def test_a_path_is_listed_as_git_spells_it(tmp_path: Path, path: str, listed: bool) -> None:
    assert git_lists(GitReader(), _seed(tmp_path / "r") / path) is listed


def test_git_has_no_answer_without_a_repository_it_can_read(tmp_path: Path) -> None:
    root = _seed(tmp_path / "r")
    remove_git_dir(root)
    broken = tmp_path / "broken"
    write(broken, ".git", "gitdir: nowhere\n")

    assert git_lists(GitReader(), root / "src/a.py") is None
    assert listed_under(GitReader(), root) is None
    assert git_lists(GitReader(), broken / "a.py") is None


def test_a_repository_is_listed_once_for_every_path_asked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _seed(tmp_path / "r")
    reader = GitReader()
    asked: list[tuple[str, ...]] = []
    run_live = reader.run_live
    monkeypatch.setattr(
        reader, "run_live", lambda at, *args: asked.append(args) or run_live(at, *args)
    )

    for path in ("src/a.py", "src/new.py", "gen", "src"):
        git_lists(reader, root / path)
    listed_under(reader, root / "src")

    assert [args[-1] for args in asked] == ["--exclude-standard", "--deleted"]


def test_a_submodule_is_one_entry_and_its_files_are_asked_of_it(tmp_path: Path) -> None:
    library = tmp_path / "library"
    write(library, "lib.py", "x = 1\n")
    git_init(library)
    commit_all(library)
    root = _seed(tmp_path / "r")
    git(
        root,
        "-c",
        "protocol.file.allow=always",
        "submodule",
        "add",
        "-q",
        str(library),
        "vendor/lib",
    )
    commit_all(root, "add the submodule")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(root), str(clone))

    def answers(at: Path) -> list[bool | None]:
        paths = ("vendor/lib", "vendor/lib/lib.py", "vendor/lib/gone.py")
        return [git_lists(GitReader(), at / path) for path in paths]

    assert answers(root) == [True, True, False]
    assert answers(clone) == [True, False, False]
