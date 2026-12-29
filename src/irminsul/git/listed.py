"""The paths git lists in a repository's working tree.

They are the files the next commit could hold: tracked, or untracked and not ignored, and
not deleted. A fresh clone of that commit holds the same ones, so what this module answers for
a repository does not depend on the ignored files one machine holds.
"""

from __future__ import annotations

import os
import posixpath
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from irminsul.git.mtime import nearest_git_root

if TYPE_CHECKING:
    from irminsul.git.reader import GitReader


def with_directories(files: Iterable[str]) -> frozenset[str]:
    """`files`, POSIX paths, and every directory above one; `""` is above every relative one."""
    held: set[str] = set()
    for file in files:
        while file not in held:
            held.add(file)
            file = posixpath.dirname(file)
    return frozenset(held)


def git_lists(git: GitReader, path: Path) -> bool | None:
    """Whether the repository nearest above `path` lists it, or lists a file under it.

    None where no repository holds `path` or git cannot list the one that does, so git has
    no answer. `path` is compared as it is spelled, letter case included, whatever the
    disk's own rule is.
    """
    root = nearest_git_root(path)
    files = None if root is None else _listed(git, root)
    if root is None or files is None:
        return None
    held = git.remember(("listed-paths", os.fspath(root)), lambda: with_directories(files))
    relative = path.relative_to(root)
    return (relative.as_posix() if relative.parts else "") in held


def listed_under(git: GitReader, directory: Path) -> frozenset[str] | None:
    """The files git lists below `directory`, relative to it; None where git has no answer."""
    root = nearest_git_root(directory)
    files = None if root is None else _listed(git, root)
    if root is None or files is None or directory == root:
        return files
    prefix = f"{directory.relative_to(root).as_posix()}/"
    return frozenset(file.removeprefix(prefix) for file in files if file.startswith(prefix))


def _listed(git: GitReader, root: Path) -> frozenset[str] | None:
    """The files of the repository at `root`, asked of git once for the life of `git`."""

    def read() -> frozenset[str] | None:
        held = git.text_live(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        deleted = git.text_live(root, "ls-files", "-z", "--deleted")
        if held is None or deleted is None:
            return None
        files = {entry.rstrip("/") for entry in held.split("\0") if entry}
        return frozenset(files.difference(deleted.split("\0")))

    return git.remember(("listed-files", os.fspath(root)), read)
