"""The paths git lists in a repository's working tree.

They are the files the next commit could hold: tracked, or untracked and not ignored, and
not deleted. A caller names the repositories that answer for themselves; any other that lies
in a folder of one of them is read only where the outer one lists that folder, as it lists a
submodule.
"""

from __future__ import annotations

import os
import posixpath
from collections.abc import Collection, Iterable
from pathlib import Path
from typing import TYPE_CHECKING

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


def nearest(path: Path, folders: Iterable[Path]) -> Path | None:
    """The one of `folders` nearest above `path`, or `path` itself, each as it is spelled:
    `Path`s are equal without regard to letter case on Windows."""
    named = {folder.as_posix() for folder in folders}
    return next((at for at in (path, *path.parents) if at.as_posix() in named), None)


def repository_of(git: GitReader, directory: Path) -> Path | None:
    """The root, resolved, of the working tree git finds `directory` in, whether a `.git`
    above it or `GIT_DIR` names the repository; None where git finds none."""
    top = git.text(directory, "rev-parse", "--show-toplevel")
    return None if top is None else Path(top.rstrip("\r\n")).resolve()


def git_lists(git: GitReader, path: Path, own: Collection[Path]) -> bool | None:
    """Whether git lists `path`, or a file under it.

    `own` holds the roots, resolved, of the repositories that answer for themselves. The one
    of them nearest above `path` is asked, and from it the question goes into a repository
    below only where the outer one lists that folder. It goes through no link, a Windows
    junction included: a repository behind one is another checkout on this machine, which a
    clone does not bring.

    None where `path` lies in none of them or git cannot list the one it has to ask, so git
    has no answer. `path` is compared as it is spelled, letter case included, whatever the
    disk's own rule is.
    """
    top = nearest(path, own)
    if top is None:
        return None
    at = top
    for part in path.relative_to(top).parts:
        at /= part
        if os.path.islink(at) or os.path.isjunction(at):
            break
        if not os.path.exists(at / ".git"):
            continue
        listed = _holds(git, top, path)
        if listed is not False:
            return listed
        entered = _holds(git, top, at)
        if not entered:
            return entered
        top = at
    return _holds(git, top, path)


def listed_under(git: GitReader, directory: Path) -> frozenset[str] | None:
    """The files git lists below `directory`, relative to it; None where git has no answer."""
    directory = directory.resolve()
    root = repository_of(git, directory)
    if root is None or not directory.is_relative_to(root):
        return None
    files = _listed(git, root)
    if files is None or root == directory:
        return files
    prefix = f"{directory.relative_to(root).as_posix()}/"
    return frozenset(file.removeprefix(prefix) for file in files if file.startswith(prefix))


def _listed(git: GitReader, root: Path) -> frozenset[str] | None:
    """The files git lists from `root`, asked of git once for the life of `git`."""

    def read() -> frozenset[str] | None:
        held = git.text_live(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        deleted = git.text_live(root, "ls-files", "-z", "--deleted")
        if held is None or deleted is None:
            return None
        files = {entry.rstrip("/") for entry in held.split("\0") if entry}
        return frozenset(files.difference(deleted.split("\0")))

    return git.remember(("listed-files", os.fspath(root)), read)


def _holds(git: GitReader, root: Path, path: Path) -> bool | None:
    """Whether the listing of the repository at `root` has `path`, a file or a directory."""
    files = _listed(git, root)
    if files is None:
        return None
    held = git.remember(("listed-paths", os.fspath(root)), lambda: with_directories(files))
    relative = path.relative_to(root)
    return (relative.as_posix() if relative.parts else "") in held
