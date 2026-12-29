"""Tests for the listing of a repository's working tree."""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul.git.listed import git_lists, listed_under
from irminsul.git.reader import GitReader

from .conftest import commit_all, git, git_init, link_folder, remove_git_dir, write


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


def _lists(path: Path, *own: Path) -> bool | None:
    return git_lists(GitReader(), path, own)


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
    root = _seed(tmp_path / "r")

    assert _lists(root / path, root) is listed


def test_git_has_no_answer_without_a_repository_it_can_read(tmp_path: Path) -> None:
    root = _seed(tmp_path / "r")
    remove_git_dir(root)
    broken = tmp_path / "broken"
    write(broken, ".git", "gitdir: nowhere\n")

    assert _lists(root / "src/a.py", root) is None
    assert listed_under(GitReader(), root) is None
    assert _lists(broken / "a.py", broken) is None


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
        git_lists(reader, root / path, {root})
    listed_under(reader, root / "src")

    assert [args[-1] for args in asked if args[0] == "ls-files"] == [
        "--exclude-standard",
        "--deleted",
    ]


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
        return [_lists(at / path, at) for path in paths]

    assert answers(root) == [True, True, False]
    assert answers(clone) == [True, False, False]
    assert _lists(root / "Vendor/Lib/lib.py", root) is False


def test_a_repository_in_an_ignored_folder_adds_nothing_to_the_one_around_it(
    tmp_path: Path,
) -> None:
    root = _seed(tmp_path / "r")
    write(root, "gen/clone/lib.py", "x = 1\n")
    git_init(root / "gen" / "clone")
    write(root, "vendored/lib.py", "x = 1\n")
    git_init(root / "vendored")

    assert _lists(root / "gen/clone/lib.py", root) is False
    assert _lists(root / "gen/clone", root) is False
    assert _lists(root / "gen/clone/lib.py", root, root / "gen" / "clone") is True
    assert _lists(root / "vendored/lib.py", root) is True


def test_a_file_the_outer_repository_tracks_is_listed_though_a_nested_one_ignores_it(
    tmp_path: Path,
) -> None:
    root = _seed(tmp_path / "r")
    write(root, "vendored/lib.py", "x = 1\n")
    commit_all(root)
    write(root, "vendored/.gitignore", "lib.py\n")
    git_init(root / "vendored")

    assert _lists(root / "vendored/lib.py", root) is True


def test_a_directory_outside_the_work_tree_git_names_has_no_listing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _seed(tmp_path / "r")
    write(tmp_path, "beside/notes.md", "x\n")
    monkeypatch.setenv("GIT_DIR", str(root / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(root))

    assert listed_under(GitReader(), tmp_path / "beside") is None


def test_a_repository_reached_through_a_link_is_not_asked(tmp_path: Path) -> None:
    """The link is in every clone, and the checkout it leads to is on this machine."""
    root = _seed(tmp_path / "r")
    library = _seed(tmp_path / "elsewhere" / "library")
    link_folder(root / "lib", library)
    link_folder(root / "links" / "all", library.parent)

    assert _lists(root / "lib", root) is True
    assert _lists(root / "lib/src/a.py", root) is False
    assert _lists(root / "links/all/library/src/a.py", root) is False


def test_a_path_under_no_named_repository_has_no_answer(tmp_path: Path) -> None:
    own = _seed(tmp_path / "r")
    code = _seed(tmp_path / "code")

    assert _lists(code / "src/a.py", own) is None
    assert _lists(code / "src/a.py", own, code) is True
    assert _lists(tmp_path / "CODE/src/a.py", own, code) is None


def test_a_repository_nested_in_a_nested_one_is_asked_where_each_is_listed(
    tmp_path: Path,
) -> None:
    root = _seed(tmp_path / "r")
    write(root, "outer/inner/lib.py", "x = 1\n")
    git_init(root / "outer" / "inner")
    git_init(root / "outer")

    assert _lists(root / "outer/inner/lib.py", root) is True
    assert _lists(root / "outer/inner/gone.py", root) is False


def test_git_is_asked_where_it_finds_the_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A work tree may name its repository in the environment and hold no `.git`."""
    git_init(tmp_path)
    write(tmp_path, ".gitignore", "/r/\n")
    root = _seed(tmp_path / "r")
    (root / ".git").rename(tmp_path / "store.git")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "store.git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(root))

    assert listed_under(GitReader(), root) == {".gitignore", "src/a.py", "src/new.py"}
    assert _lists(root / "gen/openapi.json", root) is False
