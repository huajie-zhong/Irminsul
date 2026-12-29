"""What was decided about a path, for the packet `irminsul context <path>` prints.

For each path it names the stable decision records whose `governs:` covers the file or a part of
it, and lists the commit trailers that name the file or its owning doc, on the commits that
changed the file. Both are read on every call, from the graph and from git history.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import asdict, dataclass

from irminsul.anchors import shell_word
from irminsul.checks.acknowledgement import TRAILER_KEY, parse, target_of
from irminsul.config import CONFIG_FILENAME, setting_names
from irminsul.docgraph import DocGraph, _spelled_from_root
from irminsul.git.changes import trailers_on
from irminsul.governs import governing, governing_file, resolve_governs
from irminsul.parts import split_part
from irminsul.ranked_tests import absolute_path, repository_of

_MAX_SIGN_OFFS = 5


@dataclass(frozen=True)
class GoverningRecord:
    """A stable decision record that covers a path, by one entry of its `governs:`."""

    doc_id: str
    path: str
    entry: str
    part: str | None
    """The part of the file it covers, None for the whole file or for a setting."""


@dataclass(frozen=True)
class SignOff:
    """A trailer on a commit that changed the path. `code` and the fields after it are None
    when the trailer does not parse, and `trailer` holds it as written either way."""

    commit: str
    date: str
    trailer: str
    code: str | None = None
    path: str | None = None
    subject: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class PathDecisions:
    """The records that govern one input path, its newest sign-offs, a count of the rest, and
    the command that shows the commits."""

    input: str
    records: list[GoverningRecord]
    sign_offs: list[SignOff]
    omitted: int
    history: str


def decisions_on(graph: DocGraph, inputs: Mapping[str, Collection[str]]) -> list[PathDecisions]:
    """The decisions on each file of `inputs`, which gives the paths of its owning docs. A
    folder is left out."""
    assert graph.repo_root is not None
    found: list[PathDecisions] = []
    for path, owners in sorted(inputs.items()):
        if absolute_path(graph, path).is_dir():
            continue
        held = repository_of(graph, path)
        signed: list[SignOff] = []
        history = f"git log -- {shell_word(path)}"
        if held is not None:
            root, within = held
            signed = [
                sign_off
                for commit, date, value in trailers_on(graph.git, root, within, TRAILER_KEY)
                if (sign_off := _naming(graph, commit, date, value, {path, *owners}))
            ]
            if (root / within).resolve() != (graph.repo_root / path).resolve():
                history = f"git -C {shell_word(root.as_posix())} log -- {shell_word(within)}"
        shown = signed[:_MAX_SIGN_OFFS]
        records = [
            GoverningRecord(node.id, node.path.as_posix(), item.entry, item.part)
            for node, items in governing_file(graph, path)
            for item in items
        ]
        if path == CONFIG_FILENAME:
            records = list(dict.fromkeys([*records, *_setting_records(graph, shown)]))
        found.append(PathDecisions(path, records, shown, len(signed) - len(shown), history))
    return found


def _settings_asked_about(shown: list[SignOff]) -> list[str]:
    """The settings whose records `context` names for the config file: those a listed sign-off
    names as its subject."""
    names = set(setting_names())
    return list(dict.fromkeys(s.subject for s in shown if s.subject in names))


def _setting_records(graph: DocGraph, shown: list[SignOff]) -> list[GoverningRecord]:
    wanted = resolve_governs(graph, _settings_asked_about(shown))
    return [
        GoverningRecord(node.id, node.path.as_posix(), overlap.first.entry, None)
        for node, met in governing(graph, wanted)
        for overlap in met
    ]


def _naming(graph: DocGraph, commit: str, date: str, value: str, about: set[str]) -> SignOff | None:
    """The sign-off a trailer's `value` writes, or None when it names nothing of `about`: a
    path, or a subject up to its `#`. One that does not parse names whatever its words do."""
    read = parse(value)
    if isinstance(read, str):
        signed = SignOff(commit, date, value)
        words = may_hold_a_part = value.split()
    else:
        path, subject = target_of(read, graph)
        signed = SignOff(commit, date, value, read.code, path, subject, read.reason)
        words, may_hold_a_part = [path, subject], [subject]
    words = [*words, *(split_part(word)[0] for word in may_hold_a_part)]
    named = {_spelled_from_root(graph.repo_root, word) for word in words if word}
    return signed if named & about else None


def governing_records_json(found: list[PathDecisions]) -> list[dict[str, object]]:
    return [{"input": on.input, "records": [asdict(r) for r in on.records]} for on in found]


def sign_offs_json(found: list[PathDecisions]) -> list[dict[str, object]]:
    return [
        {"input": on.input, "shown": [asdict(s) for s in on.sign_offs], "omitted": on.omitted}
        for on in found
    ]


def decision_lines(found: list[PathDecisions], *, blank_first: bool) -> list[str]:
    """One block for each path: a line for each record with the parts or settings it covers,
    then the sign-offs."""
    lines: list[str] = []
    for on in found:
        if blank_first or lines:
            lines.append("")
        lines.append(f"Decisions about {on.input}:")
        lines += _record_lines(on.records)
        for signed in on.sign_offs:
            lines.append(f"  signed off in {signed.commit} on {signed.date}: {signed.trailer}")
        if on.omitted:
            lines.append(
                f"  … {on.omitted} older sign-off{'' if on.omitted == 1 else 's'}; "
                f"`{on.history}` shows the commits"
            )
    return lines


def _record_lines(records: list[GoverningRecord]) -> list[str]:
    covered: dict[str, list[str]] = {}
    whole: set[str] = set()
    for record in records:
        line = f"{record.doc_id} ({record.path})"
        names = covered.setdefault(line, [])
        if record.part is not None:
            names.append(f"#{record.part}")
        elif record.entry in setting_names():
            names.append(record.entry)
        else:
            whole.add(line)
    lines = []
    for line, names in covered.items():
        if names and line in whole:
            names = ["whole file", *names]
        lines.append(f"  governing record: {line}{' ' if names else ''}{', '.join(names)}")
    return lines or ["  governing record: (none)"]
