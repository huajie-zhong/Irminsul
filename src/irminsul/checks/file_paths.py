"""Whether a code span names a file, and whether the repository holds a file by that name."""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path, PurePosixPath

from irminsul.docgraph import DocGraph
from irminsul.git.listed import git_lists, listed_under, nearest, repository_of
from irminsul.git.reader import GitReader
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
        or any(os.path.exists(directory / marker) for marker in profile.environment_markers)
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

    The disk answers under a place `_repositories` gives no repository, for a path outside
    every place where the project is one of those, and where git cannot read the repository.
    """
    path = _past_links(graph, path)
    if graph.source.holds(path):
        return True
    places = _repositories(graph)
    own = {top for top in places.values() if top is not None}
    place = nearest(path, {*places, *own})
    if place is None:
        return not _git_holds_project(graph) and os.path.exists(path)
    listed = None if places.get(place, place) is None else git_lists(graph.git, path, own)
    return os.path.exists(path) if listed is None else listed


def _past_links(graph: DocGraph, path: Path) -> Path:
    """`path`, with what a link leads to in place of the link, where the config spells the way
    to a source or test root outside the project through it."""
    assert graph.repo_root is not None and graph.config is not None
    root = graph.repo_root.resolve()
    paths = graph.config.paths

    def find() -> dict[Path, Path]:
        spelled = [
            Path(os.path.normpath(root / entry))
            for entry in (*paths.source_roots, *paths.test_roots)
            if external_roots(root, [entry])
        ]
        return {at: at.resolve() for way in spelled for at in (way, *way.parents)}

    leads = graph.git.remember(("ways-to-external-roots", os.fspath(root)), find)
    at = nearest(path, leads)
    return path if at is None else leads[at] / path.relative_to(at)


def _git_holds_project(graph: DocGraph) -> bool:
    """Whether git lists a file of the project."""
    assert graph.repo_root is not None
    return _repositories(graph)[graph.repo_root.resolve()] is not None


def _repositories(graph: DocGraph) -> dict[Path, Path | None]:
    """The project and each configured source or test root outside it, with the repository
    that answers for it: the one git finds it in, also where that one ignores it. None where
    git finds none, or finds only one around the project that lists no file of the project or
    of the place, as a home folder's repository may."""
    assert graph.repo_root is not None and graph.config is not None
    root = graph.repo_root.resolve()
    paths = graph.config.paths

    def find() -> dict[Path, Path | None]:
        found: dict[Path, Path | None] = {}
        for place in (root, *external_roots(root, [*paths.source_roots, *paths.test_roots])):
            top = repository_of(graph.git, place)
            if top is not None and top != found.get(root) and root.is_relative_to(top):
                top = top if git_lists(graph.git, place, {top}) else None
            found[place] = top
        return found

    return graph.git.remember(("repositories-of-places", os.fspath(root)), find)


class FileIndex:
    """The files a repository holds, under every spelling a doc may use for one.

    A file counts under its repo-relative path and under each tail of it, so `links.py` and
    `checks/links.py` both name `src/irminsul/checks/links.py`. The files are those of
    `files_held`, the walked source files, and those walked test files that exist by
    `path_exists`, which a root outside the repository spells its own way.
    """

    def __init__(self, graph: DocGraph) -> None:
        assert graph.repo_root is not None
        self._graph = graph
        self._root = graph.repo_root.resolve()
        held = files_held(graph.git, self._root)
        self._tails: set[str] = set()
        self._add(held)
        self._add(display for _, display in graph.source.files)
        self._add(
            display
            for path, display in graph.source.test_walk.files
            if display not in held and path_exists(graph, path)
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


def files_held(git: GitReader, root: Path) -> frozenset[str]:
    """The files git lists below `root` or, where it lists none, every file on disk outside
    the skipped directories."""
    return listed_under(git, root) or frozenset(files_on_disk(root))


def files_on_disk(root: Path) -> Iterator[str]:
    """Every file under `root` outside `.git`, dependency and virtual-env directories."""
    for directory, names, files in os.walk(root):
        names[:] = [n for n in names if not _skipped(Path(directory) / n)]
        base = Path(directory).relative_to(root).as_posix()
        for name in files:
            yield name if base == "." else f"{base}/{name}"
