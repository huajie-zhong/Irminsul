"""What the entries of a decision record's `governs:` name.

An entry is a path or a glob, `path#part` for one part of a file, `component:<id>`,
`check:<name>` or the dotted name of a setting, and one that starts with `!` takes files, or one
part of a file, out of what the record's other entries name. The checks that judge a record's
list, `context`, `change transition` and `new adr` ask here, so they read an entry by one rule.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

from pathspec.patterns.gitignore import GitIgnorePatternError

from irminsul.config import CONFIG_FILENAME, setting_names
from irminsul.evidence import resolve_entry
from irminsul.parts import split_part

if TYPE_CHECKING:
    from irminsul.docgraph import DocGraph, DocNode

_COMPONENT = "component:"
_CHECK = "check:"
_NOT_A_NAME = frozenset("/#*?[")
_CORRECT = "correct the entry, or remove it when what it named is gone"


@dataclass(frozen=True)
class Item:
    """One thing an entry covers: a whole file, one part of a file, or a setting."""

    entry: str
    """The entry that names it, as the record writes it."""
    path: str | None = None
    """The file's display path, None for a setting."""
    part: str | None = None
    lines: tuple[int, int] | None = None
    """The first and last file line of a part its finder locates by lines: a marked region or
    a heading's section. None for a definition or a key, which its dotted name places."""
    setting: str | None = None
    sole: bool = True
    """Whether its entry covers no other file."""

    @property
    def shown(self) -> str:
        if self.setting is not None:
            return self.setting
        return f"{self.path}#{self.part}" if self.part is not None else f"{self.path}"

    def covers(self, other: Item) -> bool:
        """Whether nothing of `other` is outside this item."""
        if self.setting is not None and other.setting is not None:
            return _holds(self.setting, other.setting)
        if self.path is None or self.path != other.path:
            return False
        if self.part is None or other.part is None:
            return self.part is None
        if self.lines is None or other.lines is None:
            return self.lines is other.lines and _holds(self.part, other.part)
        return self.lines[0] <= other.lines[0] and other.lines[1] <= self.lines[1]

    def shared_with(self, other: Item) -> Item | None:
        """What both items cover: the one inside the other, or `other` for two parts whose
        lines only partly meet; None when they share nothing."""
        if self.covers(other):
            return other
        if other.covers(self):
            return self
        if self.path != other.path or self.lines is None or other.lines is None:
            return None
        meet = max(self.lines[0], other.lines[0]) <= min(self.lines[1], other.lines[1])
        return other if meet else None


@dataclass(frozen=True)
class Unresolved:
    """An entry that names nothing: why, worded to follow the entry, and what to do."""

    entry: str
    why: str
    suggestion: str


@dataclass(frozen=True)
class Governs:
    """What a list of entries covers."""

    items: tuple[Item, ...] = ()
    """Each whole file its exclusions leave, each part and each setting."""
    excluded: tuple[Item, ...] = ()
    """The parts its `!path#part` entries take out."""
    unresolved: tuple[Unresolved, ...] = ()
    patterns: tuple[tuple[str, str], ...] = ()
    """Its gitignore patterns in order, each with its entry, for a file not on disk yet."""


class Overlap(NamedTuple):
    """An item two lists both cover."""

    item: Item
    first: Item
    second: Item


def resolve_governs(graph: DocGraph, entries: Sequence[str]) -> Governs:
    """What `entries` cover in this tree, over the files that are there."""
    from irminsul.checks.globs import is_exclusion
    from irminsul.checks.uniqueness import claims_for

    assert graph.repo_root is not None and graph.config is not None
    listed = sorted(graph.present_files)
    items: list[Item] = []
    excluded: list[Item] = []
    failed: list[Unresolved] = []
    patterns: list[tuple[str, str]] = []
    for entry in entries:
        negated = is_exclusion(entry)
        spelled = entry.removeprefix("!")
        found: list[str] | Item | Unresolved
        if not negated and spelled.startswith((_COMPONENT, _CHECK)):
            found = _named_files(graph, entry, listed)
        elif "#" in spelled:
            found = _part(graph, entry, spelled)
        elif not negated and not _NOT_A_NAME & set(spelled) and spelled in setting_names():
            found = Item(entry, setting=spelled)
        else:
            matched = _matches(spelled, listed)
            found = [spelled] if matched else _no_file(graph, entry)
            if matched is False and _matches(entry, ()) is not None:
                patterns.append((entry, entry))
        if isinstance(found, Unresolved):
            failed.append(found)
        elif isinstance(found, Item):
            (excluded if negated else items).append(found)
        else:
            patterns += [(f"!{pattern}" if negated else pattern, entry) for pattern in found]
    entry_of = dict(patterns)
    files = claims_for([(None, [pattern for pattern, _ in patterns])], listed)
    named = {path: entry_of[files[path][0][1][-1]] for path in sorted(files)}
    covered = Counter(named.values())
    items += [Item(entry, path, sole=covered[entry] == 1) for path, entry in named.items()]
    items = [item for item in items if not any(out.covers(item) for out in excluded)]
    return Governs(tuple(items), tuple(excluded), tuple(failed), tuple(patterns))


def overlaps(first: Governs, second: Governs) -> list[Overlap]:
    """Each item both lists cover and neither excludes, once, in the order `first` holds them."""
    others: dict[str | None, list[Item]] = defaultdict(list)
    for item in second.items:
        others[item.path].append(item)
    excluded = (*first.excluded, *second.excluded)
    found: dict[str, Overlap] = {}
    for mine in first.items:
        for other in others[mine.path]:
            shared = mine.shared_with(other)
            if shared is not None and not any(out.covers(shared) for out in excluded):
                found.setdefault(shared.shown, Overlap(shared, mine, other))
    return list(found.values())


def stable_records(graph: DocGraph) -> list[tuple[DocNode, Governs]]:
    """Each decision record in force with what it covers, by the record's path."""
    from irminsul.docgraph import is_stable_decision

    return [
        (node, governs) for node, governs in graph.governs if is_stable_decision(node, graph.config)
    ]


def governing(graph: DocGraph, wanted: Governs) -> list[tuple[DocNode, list[Overlap]]]:
    """The stable records that cover any of `wanted`, by path, each with what it covers."""
    return [
        (node, met) for node, governs in stable_records(graph) if (met := overlaps(governs, wanted))
    ]


def governing_file(graph: DocGraph, path: str) -> list[tuple[DocNode, list[Item]]]:
    """The stable records with an item in the file at `path`, by path, each with those items:
    the whole file, or the parts of it. A file that is not on disk is matched by the paths and
    globs as written, and a part entry whose part is not found in the file is still listed,
    unless the file is the config file."""
    from irminsul.checks.globs import locate_display
    from irminsul.checks.uniqueness import claims_for

    assert graph.repo_root is not None and graph.config is not None
    records = stable_records(graph)
    if not records:
        return []
    file = locate_display(graph.repo_root, graph.config, path)
    held = path in graph.present_files or path in graph.source.test_displays
    if not held and file is not None and file.is_file():
        return []
    out: list[tuple[DocNode, list[Item]]] = []
    for node, governs in records:
        entry_of = dict(governs.patterns)
        patterns = [pattern for pattern, _ in governs.patterns]
        whole = claims_for([(None, patterns)], [path]).get(path, [])
        items = [Item(entry_of[whole[0][1][-1]], path=path)] if whole else []
        items += [item for item in governs.items if item.path == path and item.part is not None]
        if path != CONFIG_FILENAME:
            items += [
                Item(lost.entry, path=path, part=part)
                for lost in governs.unresolved
                for named, part in [split_part(lost.entry)]
                if named == path and part
            ]
        if items:
            out.append((node, items))
    return out


def give_up(mine: Item, other: Item, shared: Item) -> str:
    """What the record that lists `mine` writes so that `shared` is left to the record that
    lists `other`."""
    from irminsul.checks.uniqueness import excluding, only_pattern, quoted

    names = {shared.shown}
    if shared.path is not None and shared.part is None:
        names.add(only_pattern(shared.path).removeprefix("/"))
    if mine.entry == other.entry or (mine.sole and mine.entry.removeprefix("/") in names):
        return f"remove `{mine.entry}`"
    if shared.path is None:
        return f"list the settings under `{mine.entry}` that stay, in place of it"
    out = excluding(shared.path) if shared.part is None else quoted(f"!{shared.shown}")
    return f"add `{out}` after `{mine.entry}`"


def _holds(outer: str, inner: str) -> bool:
    return inner == outer or inner.startswith(f"{outer}.")


def _matches(pattern: str, listed: Sequence[str]) -> bool | None:
    """Whether a gitignore pattern names any of `listed`, or None where git cannot read it."""
    from irminsul.checks.uniqueness import claims_for

    try:
        return bool(claims_for([(None, [pattern])], listed))
    except GitIgnorePatternError:
        return None


def _named_files(graph: DocGraph, entry: str, listed: Sequence[str]) -> list[str] | Unresolved:
    """The files a `component:` or a `check:` entry stands for, each as the pattern that
    matches that file alone, so a `!` entry takes one out as it takes one out of a glob."""
    from irminsul.checks.base import did_you_mean
    from irminsul.checks.pipeline import finding_sources
    from irminsul.checks.uniqueness import claims_for, only_pattern

    kind, _, name = entry.partition(":")
    files: Collection[str]
    if kind == "component":
        node = graph.nodes.get(name)
        if node is None:
            return Unresolved(entry, f"names no doc{did_you_mean(name, graph.nodes)}", _CORRECT)
        files = claims_for([(entry, node.frontmatter.describes)], listed)
        if not files:
            return Unresolved(entry, "names a doc whose `describes:` matches no file", _CORRECT)
    else:
        source = finding_sources().get(name)
        if source is None:
            why = f"names no check{did_you_mean(name, finding_sources())}"
            return Unresolved(entry, why, _CORRECT)
        module = f"/{source.__module__.replace('.', '/')}.py"
        files = [path for path in listed if f"/{path}".endswith(module)]
        if not files:
            return Unresolved(
                entry,
                "names a check whose module this repository does not hold",
                "name the setting the record decides about, such as `checks.enabled`",
            )
    return [only_pattern(path) for path in sorted(files)]


def _part(graph: DocGraph, entry: str, spelled: str) -> Item | Unresolved:
    from irminsul.checks.base import closest, did_you_mean

    assert graph.repo_root is not None and graph.config is not None
    path, part = split_part(spelled)
    if path == CONFIG_FILENAME:
        named = f"`{part}`" if part in setting_names() else "such as `checks.enabled`"
        return Unresolved(
            entry, "names a setting as a part of the file", f"write its dotted name, {named}"
        )
    if path not in graph.present_files:
        why = f"names a part of '{path}', which is no file here"
        return Unresolved(entry, f"{why}{did_you_mean(path, graph.present_files)}", _CORRECT)
    found = resolve_entry(
        graph.repo_root, graph.config.paths.source_roots, spelled, graph.source
    ).found
    if found is not None and part and found.status == "ok":
        return Item(entry, path=path, part=part, lines=found.lines)
    if found is None or not part:
        return Unresolved(
            entry,
            "ends at its `#` and names no part",
            "write the part's name after the `#`, or drop the `#` for the whole file",
        )
    if found.status == "unreadable":
        return Unresolved(
            entry,
            f"names a part of '{path}', which could not be read",
            "repair the file so that it parses",
        )
    if found.status == "unsupported":
        return Unresolved(
            entry,
            f"names a part of '{path}', and no finder reads that type of file"
            f"{closest(part, found.known)}",
            f"mark the lines with `irminsul:part {part}` and `irminsul:end {part}` in comments "
            "of the file, or name the whole file",
        )
    reason = f": {found.why}" if found.why else ""
    return Unresolved(
        entry, f"names no part of '{path}'{reason}{closest(part, found.known)}", _CORRECT
    )


def _no_file(graph: DocGraph, entry: str) -> Unresolved:
    from irminsul.checks.base import did_you_mean

    spelled = entry.removeprefix("!")
    if _NOT_A_NAME & set(spelled) or spelled != entry:
        return Unresolved(
            entry, f"matches no file{did_you_mean(spelled, graph.present_files)}", _CORRECT
        )
    known = [*setting_names(), *graph.present_files]
    return Unresolved(
        entry, f"names no setting and matches no file{did_you_mean(spelled, known)}", _CORRECT
    )
