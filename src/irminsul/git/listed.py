"""The paths git lists in a repository's working tree.

They are the files the next commit could hold: tracked, or untracked and not ignored, and
not deleted. A repository that lies in another's folder is read only where the outer one
lists that folder, as it lists a submodule, so a clone in an ignored folder adds nothing.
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


def git_lists(git: GitReader, path: Path, own: Collection[Path]) -> bool | None:
    """Whether git lists `path`, or a file under it.

    `own` holds the roots, resolved, of the repositories that answer for themselves. The one
    of them nearest above `path` is asked, and from it the question goes into a repository
    below only where the outer one lists that folder. With none of them above `path`, the
    outermost repository that does not also enclose one of them is asked in its place.

    None where no repository holds `path` or git cannot list the one that does, so git has
    no answer. `path` is compared as it is spelled, letter case included, whatever the
    disk's own rule is.
    """
    named = {root.as_posix() for root in own}
    enclosing = {at.as_posix() for root in own for at in (root, *root.parents)}
    above = [at for at in (path, *path.parents) if at.as_posix() in named or (at / ".git").exists()]
    if not above:
        return None
    apart = [at for at in above if at.as_posix() not in enclosing]
    top = next((at for at in above if at.as_posix() in named), apart[-1] if apart else above[0])
    if not _spelled_as_on_disk(top, enclosing):
        return False
    for nested in reversed(above[: above.index(top)]):
        listed = _holds(git, top, path)
        if listed is not False:
            return listed
        entered = _holds(git, top, nested)
        if not entered:
            return entered
        top = nested
    return _holds(git, top, path)


def listed_under(git: GitReader, directory: Path) -> frozenset[str] | None:
    """The files git lists below `directory`, relative to it; None where git has no answer.

    Where no folder above `directory` holds a `.git`, git is asked from `directory` itself,
    so a repository named by `GIT_DIR` answers too.
    """
    above = (directory, *directory.parents)
    root = next((at for at in above if (at / ".git").exists()), directory)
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


def _spelled_as_on_disk(directory: Path, known: Collection[str]) -> bool:
    """Whether each name in `directory`, up to the first ancestor in `known`, is spelled as
    its parent holds it: a disk that ignores letter case opens other spellings too."""
    for at in (directory, *directory.parents):
        if at.as_posix() in known or at == at.parent:
            break
        try:
            names = os.listdir(at.parent)
        except OSError:
            break
        if at.name not in names:
            return False
    return True
