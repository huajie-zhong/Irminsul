"""What the entries of a decision record's `governs:` name.

An entry is a path or a glob, `path#part` for one part of a file, `component:<id>`,
`check:<name>` or the dotted name of a setting, and one that starts with `!` takes files, or one
part of a file, out of what the record's other entries name. The checks that judge a record's
list, `change transition` and `new adr` ask here, so they read an entry by one rule.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, NamedTuple

from irminsul.config import CONFIG_FILENAME, setting_names
from irminsul.declared_tests import readable_pattern
from irminsul.evidence import resolve_entry
from irminsul.parts import split_part

if TYPE_CHECKING:
    from irminsul.docgraph import DocGraph, DocNode

_COMPONENT = "component:"
_CHECK = "check:"
_NOT_A_NAME = frozenset("/#*?[")
_PATTERN_CHARS = frozenset("\\*?[]")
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
    doubled: bool = False
    """Whether another entry of its record covers it too."""
    cut: bool = False
    """Whether its record has an entry that starts with `!`."""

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
        elif not negated and spelled in setting_names():
            found = Item(entry, setting=spelled)
        else:
            found = [spelled] if _matches(spelled, listed) else _no_file(graph, entry)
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
    for path, entry in named.items():
        matched = files[path][0][1]
        doubled = any(other != entry for pattern, other in patterns if pattern in matched)
        items.append(Item(entry, path, sole=covered[entry] == 1, doubled=doubled))
    items = [item for item in items if not any(out.covers(item) for out in excluded)]
    cut = any(is_exclusion(entry) for entry in entries)
    return Governs(tuple(_as_listed(items, cut)), tuple(excluded), tuple(failed), tuple(patterns))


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
    the whole file, or the parts of it. A file not on disk yet is one a glob would cover."""
    from irminsul.checks.uniqueness import claims_for

    out: list[tuple[DocNode, list[Item]]] = []
    for node, governs in stable_records(graph):
        entry_of = dict(governs.patterns)
        whole = claims_for([(None, [p for p, _ in governs.patterns])], [path]).get(path, [])
        items = [Item(entry_of[whole[0][1][-1]], path=path)] if whole else []
        items += [item for item in governs.items if item.path == path and item.part is not None]
        if items:
            out.append((node, items))
    return out


def give_up(mine: Item, other: Item, shared: Item, ours: Governs, theirs: Governs) -> str:
    """What the record that lists `mine` writes so that `shared` is left to the record that
    lists `other`: the edit of its own list. Where the other record takes out a part of `shared`
    that this one governs, it also says how that part stays governed: this record lists it by
    name, or, where the edit adds a `!` entry that would take a listed part out as well, the
    other record removes its own `!` entry."""
    from irminsul.checks.uniqueness import excluding, only_pattern, quoted

    names = {shared.shown}
    if shared.path is not None and shared.part is None:
        names.add(only_pattern(shared.path).removeprefix("/"))
    named = mine.sole and mine.entry.removeprefix("/") in names
    removes = not mine.doubled and (named or (mine.entry == other.entry and not other.cut))
    if removes:
        edit = f"remove `{mine.entry}`"
    elif shared.path is None:
        return (
            "list the settings that stay in place of each entry that covers "
            f"`{shared.shown}`, `{mine.entry}` among them"
        )
    else:
        out = excluding(shared.path) if shared.part is None else quoted(f"!{shared.shown}")
        edit = f"add `{out}` after `{mine.entry}`"
    left = [
        part
        for part in theirs.excluded
        if shared.covers(part) and not any(out.covers(part) for out in ours.excluded)
    ]
    if not removes and shared.part is not None:
        taken = " and ".join(f"`{part.entry}`" for part in left)
        return f"{edit}, and remove {taken} from the record that keeps it" if left else edit
    named_elsewhere = [i for i in ours.items if i.entry != mine.entry and i.part is not None]
    listed = " and ".join(
        f"`{part.shown}`" for part in left if not any(i.covers(part) for i in named_elsewhere)
    )
    return f"{edit}, and list {listed} by name" if listed else edit


def _as_listed(items: Sequence[Item], cut: bool) -> list[Item]:
    """`items`, each marked with what the rest of its record's list does to it."""
    by_path: dict[str | None, list[Item]] = defaultdict(list)
    for item in items:
        by_path[item.path].append(item)
    return [
        replace(
            item,
            cut=cut,
            doubled=item.doubled
            or any(o.entry != item.entry and o.covers(item) for o in by_path[item.path]),
        )
        for item in items
    ]


def _holds(outer: str, inner: str) -> bool:
    return inner == outer or inner.startswith(f"{outer}.")


def _matches(pattern: str, listed: Sequence[str]) -> bool:
    """Whether a gitignore pattern names any of `listed`; one git cannot read names nothing."""
    from irminsul.checks.uniqueness import claims_for

    return readable_pattern(pattern) and bool(claims_for([(None, [pattern])], listed))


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
    roots = [*graph.config.paths.source_roots, *graph.config.paths.test_roots]
    found = resolve_entry(graph.repo_root, roots, spelled, graph.source).found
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
    files = [_as_pattern(path) for path in graph.present_files]
    if spelled in graph.present_files:
        offered = f" (did you mean '{_as_pattern(spelled)}'?)"
    elif _NOT_A_NAME & set(spelled) or spelled != entry:
        offered = did_you_mean(spelled, files)
    else:
        offered = did_you_mean(spelled, [*setting_names(), *files])
    if _NOT_A_NAME & set(spelled) or spelled != entry:
        return Unresolved(entry, f"matches no file{offered}", _CORRECT)
    return Unresolved(entry, f"names no setting and matches no file{offered}", _CORRECT)


def _as_pattern(path: str) -> str:
    """`path` as an entry that matches it, which is the path itself unless it holds a character
    a pattern reads."""
    from irminsul.checks.uniqueness import only_pattern

    return only_pattern(path) if _PATTERN_CHARS & set(path) else path
