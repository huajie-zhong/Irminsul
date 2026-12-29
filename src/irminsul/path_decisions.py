"""What was decided about a path, for the packet `irminsul context <path>` prints.

For each path it lists the commit trailers that name the file or its owning doc, on the
commits that changed the file. They are read from git history on every call.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import asdict, dataclass

from irminsul.anchors import shell_word
from irminsul.checks.acknowledgement import TRAILER_KEY, parse
from irminsul.docgraph import DocGraph, _spelled_from_root
from irminsul.git.changes import trailers_on
from irminsul.parts import split_part
from irminsul.ranked_tests import repository_of

_MAX_SIGN_OFFS = 5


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
    """The newest sign-offs on one input path, a count of the rest, and the command that
    shows the commits."""

    input: str
    sign_offs: list[SignOff]
    omitted: int
    history: str


def decisions_on(graph: DocGraph, inputs: Mapping[str, Collection[str]]) -> list[PathDecisions]:
    """The sign-offs on each file of `inputs`, which gives the paths of its owning docs. A
    folder is left out."""
    assert graph.repo_root is not None
    found: list[PathDecisions] = []
    for path, owners in sorted(inputs.items()):
        if (graph.repo_root / path).is_dir():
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
        found.append(PathDecisions(path, shown, len(signed) - len(shown), history))
    return found


def _naming(graph: DocGraph, commit: str, date: str, value: str, about: set[str]) -> SignOff | None:
    """The sign-off a trailer's `value` writes, or None when it names nothing of `about`: a
    path, or a subject up to its `#`. One that does not parse names whatever its words do."""
    read = parse(value)
    if isinstance(read, str):
        signed = SignOff(commit, date, value)
        words = value.split()
    else:
        path = _spelled_from_root(graph.repo_root, read.path)
        subject = read.subject or path
        signed = SignOff(commit, date, value, read.code, path, subject, read.reason)
        words = [path, subject]
    named = {_spelled_from_root(graph.repo_root, split_part(word)[0] or word) for word in words}
    return signed if named & about else None


def sign_offs_json(found: list[PathDecisions]) -> list[dict[str, object]]:
    return [
        {"input": on.input, "shown": [asdict(s) for s in on.sign_offs], "omitted": on.omitted}
        for on in found
    ]


def decision_lines(found: list[PathDecisions], *, blank_first: bool) -> list[str]:
    """One block for each path that has a sign-off."""
    lines: list[str] = []
    for on in found:
        if not on.sign_offs:
            continue
        if blank_first or lines:
            lines.append("")
        lines.append(f"Decisions about {on.input}:")
        for signed in on.sign_offs:
            lines.append(f"  signed off in {signed.commit} on {signed.date}: {signed.trailer}")
        if on.omitted:
            lines.append(
                f"  … {on.omitted} older sign-off{'' if on.omitted == 1 else 's'}; "
                f"`{on.history}` shows the commits"
            )
    return lines
