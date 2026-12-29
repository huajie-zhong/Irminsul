"""Whether a code span names a file, and whether the repository holds a file by that name."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path, PurePosixPath

from irminsul.docgraph import DocGraph
from irminsul.git.listed import git_lists, listed_under
from irminsul.git.mtime import git_root_for
from irminsul.languages import LANGUAGE_REGISTRY

_EXTENSION_RE = re.compile(r"\.[A-Za-z0-9]+")
_CONFIG_SUFFIXES = frozenset({".md", ".toml", ".yml", ".yaml", ".json"})


def _skipped(directory: Path) -> bool:
    """Whether the file index leaves `directory` out: git's own, one a language's tools write
    to or install other projects' code in, or an installed environment, each as a profile
    lists it."""
    name = directory.name
    return name == ".git" or any(
        name in profile.cache_dirs
        or name in profile.dependency_dirs
        or any((directory / marker).exists() for marker in profile.environment_markers)
        for profile in LANGUAGE_REGISTRY.values()
    )


def path_suffixes(enabled_languages: Iterable[str]) -> frozenset[str]:
    """The extensions that make a bare name, one without a `/`, read as a file path."""
    return _CONFIG_SUFFIXES | {
        suffix
        for name in enabled_languages
        if name in LANGUAGE_REGISTRY
        for suffix in LANGUAGE_REGISTRY[name].suffixes
    }


def named_path(span: str, suffixes: frozenset[str]) -> str | None:
    """The file path `span` is written as, or None when it is not written like one.

    A path has no whitespace, glob or URL scheme, and either a `/` before a last segment that
    ends in an extension of letters and digits, or is a bare name ending in one of `suffixes`.
    A string literal's quotes, as a config table writes a default value, are not part of it.
    """
    text = span.strip()
    if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1]
    if not text or any(c.isspace() for c in text) or "*" in text or "://" in text:
        return None
    suffix = PurePosixPath(text.rsplit("/", 1)[-1]).suffix
    if not _EXTENSION_RE.fullmatch(suffix):
        return None
    return text if "/" in text or suffix in suffixes else None


def external_roots(repo_root: Path, roots: Sequence[str]) -> list[Path]:
    """The absolute path of each of `roots` that lies outside the repository."""
    repo_abs = repo_root.resolve()
    absolute = [(repo_root / root).resolve() for root in roots]
    return [root for root in absolute if not root.is_relative_to(repo_abs)]


def path_exists(graph: DocGraph, path: Path) -> bool:
    """Whether a path a doc names, made absolute, exists.

    In a git repository it does when git lists it or a file under it, or when the walk of
    the source roots holds it. That it is on disk is no reason there, because a file git
    ignores is on one machine and not on the next. Outside one the disk answers: for every
    path of a project git lists no file of, which its repository at most happens to
    enclose, and for a path no repository holds under a configured root outside the project.
    """
    assert graph.repo_root is not None and graph.config is not None
    if graph.source.holds(path):
        return True
    root = graph.repo_root.resolve()
    held = _git_holds_project(graph)
    if not held and path.is_relative_to(root):
        return path.exists()
    listed = git_lists(graph.git, path, _own_repositories(graph))
    if listed is not None:
        return listed
    paths = graph.config.paths
    outside = external_roots(root, [*paths.source_roots, *paths.test_roots])
    if held and not any(path.is_relative_to(at) for at in (root, *outside)):
        return False
    return path.exists()


def _git_holds_project(graph: DocGraph) -> bool:
    """Whether git lists a file of the project."""
    assert graph.repo_root is not None
    return bool(git_lists(graph.git, graph.repo_root.resolve(), _own_repositories(graph)))


def _own_repositories(graph: DocGraph) -> frozenset[Path]:
    """The repositories that answer for themselves: the project's, as git finds it, and the
    one that holds each configured source or test root."""
    assert graph.repo_root is not None and graph.config is not None
    root = graph.repo_root.resolve()
    paths = graph.config.paths

    def find() -> frozenset[Path]:
        found = {git_root_for(root / at) for at in (*paths.source_roots, *paths.test_roots)}
        top = graph.git.text(root, "rev-parse", "--show-toplevel")
        if top is not None:
            found.add(Path(top.rstrip("\r\n")).resolve())
        return frozenset(at for at in found if at is not None)

    return graph.git.remember(("own-repositories", os.fspath(root)), find)


class FileIndex:
    """The files a repository holds, under every spelling a doc may use for one.

    A file counts under its repo-relative path and under each tail of it, so `links.py` and
    `checks/links.py` both name `src/irminsul/checks/links.py`. The files are the ones git
    lists, or every file on disk where git has no answer, and the walked source and test
    files, which a root outside the repository spells its own way.
    """

    def __init__(self, graph: DocGraph) -> None:
        assert graph.repo_root is not None
        self._graph = graph
        self._root = graph.repo_root.resolve()
        listed = listed_under(graph.git, self._root)
        self._tails: set[str] = set()
        self._add(listed or self._walk())
        self._add(display for _, display in graph.source.files)
        self._add(graph.source.test_displays)

    def holds(self, span: str, doc_dir: str) -> bool:
        """Whether a file is named by `span`, written in a doc in `doc_dir` (repo-relative).

        An absolute path is one machine's, so in a git repository it names nothing.
        """
        if span in self._tails:
            return True
        if Path(span).anchor and _git_holds_project(self._graph):
            return False
        return any(
            path_exists(self._graph, Path(os.path.normpath(self._root / base / span)))
            for base in ("", doc_dir)
        )

    def _add(self, displays: Iterable[str]) -> None:
        for display in displays:
            parts = display.split("/")
            self._tails.update("/".join(parts[i:]) for i in range(len(parts)))

    def _walk(self) -> Iterator[str]:
        """Every file under the root outside `.git`, dependency and virtual-env directories."""
        for directory, names, files in os.walk(self._root):
            names[:] = [n for n in names if not _skipped(Path(directory) / n)]
            for name in files:
                yield (Path(directory) / name).relative_to(self._root).as_posix()
