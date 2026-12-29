"""Whether a code span names a file, and whether the repository holds a file by that name."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path, PurePosixPath

from irminsul.docgraph import DocGraph
from irminsul.git.listed import git_lists, listed_under, repository_of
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
    ignores is on one machine and not on the next.

    The disk answers where git does not hold the place: the project, or a configured root
    outside it, that git lists no file under, such as an extracted tarball or a folder an
    enclosing repository ignores.
    """
    assert graph.repo_root is not None and graph.config is not None
    if graph.source.holds(path):
        return True
    root = graph.repo_root.resolve()
    paths = graph.config.paths
    own = _own_repositories(graph)
    outside = external_roots(root, [*paths.source_roots, *paths.test_roots])
    place = _nearest(path, [root, *outside]) or _nearest(path, own)
    if place is None:
        return not _git_holds_project(graph) and path.exists()
    listed = git_lists(graph.git, path, own)
    if listed or (listed is not None and git_lists(graph.git, place, own)):
        return listed
    return path.exists()


def _nearest(path: Path, directories: Iterable[Path]) -> Path | None:
    """The one of `directories` nearest above `path`, or `path` itself, as they are spelled."""
    named = {at.as_posix() for at in directories}
    return next((at for at in (path, *path.parents) if at.as_posix() in named), None)


def _git_holds_project(graph: DocGraph) -> bool:
    """Whether git lists a file of the project."""
    assert graph.repo_root is not None
    return bool(git_lists(graph.git, graph.repo_root.resolve(), _own_repositories(graph)))


def _own_repositories(graph: DocGraph) -> frozenset[Path]:
    """The repositories that answer for themselves: the project's, and the one that holds
    each configured source or test root outside the project."""
    assert graph.repo_root is not None and graph.config is not None
    root = graph.repo_root.resolve()
    paths = graph.config.paths

    def find() -> frozenset[Path]:
        outside = external_roots(root, [*paths.source_roots, *paths.test_roots])
        found = {repository_of(graph.git, at) for at in (root, *outside)}
        return frozenset(at for at in found if at is not None)

    return graph.git.remember(("own-repositories", os.fspath(root)), find)


class FileIndex:
    """The files a repository holds, under every spelling a doc may use for one.

    A file counts under its repo-relative path and under each tail of it, so `links.py` and
    `checks/links.py` both name `src/irminsul/checks/links.py`. The files are the ones git
    lists or, where it lists none, every file on disk outside the skipped directories; and
    the walked source files and those walked test files that exist by `path_exists`, which
    a root outside the repository spells its own way.
    """

    def __init__(self, graph: DocGraph) -> None:
        assert graph.repo_root is not None
        self._graph = graph
        self._root = graph.repo_root.resolve()
        listed = listed_under(graph.git, self._root)
        self._tails: set[str] = set()
        self._add(listed or files_on_disk(self._root))
        self._add(display for _, display in graph.source.files)
        self._add(
            display for path, display in graph.source.test_walk.files if path_exists(graph, path)
        )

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


def files_on_disk(root: Path) -> Iterator[str]:
    """Every file under `root` outside `.git`, dependency and virtual-env directories."""
    for directory, names, files in os.walk(root):
        names[:] = [n for n in names if not _skipped(Path(directory) / n)]
        base = Path(directory).relative_to(root).as_posix()
        for name in files:
            yield name if base == "." else f"{base}/{name}"
