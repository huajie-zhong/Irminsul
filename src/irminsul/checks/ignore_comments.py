"""Ignore comments — waive a finding answered on its line, where a doc says why.

A doc waives the findings of a hint or time code that declares `line` as its answer, named
by the code or by its check, with an HTML comment:

- `<!-- irminsul:ignore code-references reason="..." -->` covers its own line, or the next
  non-blank line after its last when the comment stands alone, that is when nothing but comments
  is on its line, and every line of a fenced block when that
  line opens one;
- `<!-- irminsul:ignore-start code-references/unknown-symbol reason="..." -->` through the matching
  `irminsul:ignore-end` covers every line between them, fenced lines included.

A comment written inside a fence is part of the example and is never read. A certain finding
cannot be waived this way, and neither can a hint or time finding whose code declares a fix,
a re-pin or a trailer: a comment there would hide the next real mismatch too. `irminsul
check` reports comments that name only certain findings, a code that takes another answer
or nothing known, blocks left open or closed without a start, and comments that suppressed
nothing.
"""

from __future__ import annotations

import re
import weakref
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar, Final

from irminsul.checks.base import AnswerKind, Finding, FindingClass, FindingSource, Severity
from irminsul.docgraph import DocGraph
from irminsul.fences import FenceTracker
from irminsul.markdown_layout import InlineItem, Layout

CHECK_NAME: Final = "ignore-comment"
CODE_CERTAIN_FINDING: Final = "ignore-comment/certain-finding"
CODE_UNKNOWN_CHECK: Final = "ignore-comment/unknown-check"
CODE_UNUSED: Final = "ignore-comment/unused"
CODE_UNCLOSED_BLOCK: Final = "ignore-comment/unclosed-block"
CODE_UNMATCHED_END: Final = "ignore-comment/unmatched-end"
CODE_NO_REASON: Final = "ignore-comment/no-reason"
CODE_WRONG_ANSWER: Final = "ignore-comment/wrong-answer"

_COMMENT_RE = re.compile(
    r"<!--\s*irminsul:ignore(?P<kind>-start|-end)?\s+(?P<names>[a-z0-9/,\s-]*?)"
    r'(?:\s+reason="(?P<reason>[^"]*)")?\s*-->'
)


def comment_for(code: str) -> str:
    """The comment that waives `code` on its line, written in the grammar `_COMMENT_RE` reads."""
    return f'<!-- irminsul:ignore {code} reason="..." -->'


class IgnoreCommentFilter:
    """Ignore comments must name a code answered on its line, give a reason, and suppress something.

    Neither a check nor a pass: it works on the findings the others produced, through
    `apply_ignore_comments`, so it declares its codes and has nothing to run.
    """

    name: ClassVar[str] = CHECK_NAME
    explanations: ClassVar[dict[str, str]] = {
        CODE_CERTAIN_FINDING: (
            "An ignore comment names a certain finding code, or a check whose every code is "
            "certain. Certain findings cannot be silenced from a doc; fix the finding, or "
            "remove the comment."
        ),
        CODE_WRONG_ANSWER: (
            "An ignore comment names a hint or time finding code that is not answered on its "
            "line: the code declares a fix, a re-pin or a commit trailer. A comment there would "
            "hide the next real mismatch too, so it waives nothing and the finding is still "
            "reported. Answer the finding as its code declares, which `irminsul explain <code>` "
            "prints, and remove the comment."
        ),
        CODE_UNKNOWN_CHECK: (
            "An ignore comment names no known check or finding code. Correct the name, or "
            "remove the comment."
        ),
        CODE_UNUSED: (
            "An ignore comment suppressed nothing in this run, so it hides no finding, and "
            "where it names a code a comment can waive it would silently hide a future "
            "one. A comment whose names can waive nothing, as the name of a pass that "
            "judges a change, is reported in every run. Remove it."
        ),
        CODE_UNCLOSED_BLOCK: (
            "An `irminsul:ignore-start` comment has no matching `irminsul:ignore-end` "
            "for the same names. Close the block."
        ),
        CODE_NO_REASON: (
            'An ignore comment carries no `reason="..."`. The reason is the whole '
            "reviewable record of why a finding was judged wrong here, so a comment "
            "without one silences a check and explains nothing. Add the reason, or fix "
            "what the finding reports."
        ),
        CODE_UNMATCHED_END: (
            "An `irminsul:ignore-end` comment has no open `irminsul:ignore-start` for the "
            "same names. Remove it or add the start."
        ),
    }
    classes: ClassVar[dict[str, FindingClass]] = {
        CODE_CERTAIN_FINDING: FindingClass.certain,
        CODE_UNKNOWN_CHECK: FindingClass.certain,
        CODE_UNUSED: FindingClass.certain,
        CODE_UNCLOSED_BLOCK: FindingClass.certain,
        CODE_UNMATCHED_END: FindingClass.certain,
        CODE_NO_REASON: FindingClass.certain,
        CODE_WRONG_ANSWER: FindingClass.certain,
    }


@dataclass
class _Comment:
    path: Path
    doc_id: str | None
    line: int
    names: tuple[str, ...]
    reason: str = ""
    lines: set[int] = field(default_factory=set)
    used: bool = False

    def covers(self, finding: Finding) -> bool:
        return (
            finding.path == self.path
            and finding.line in self.lines
            and (finding.check in self.names or finding.code in self.names)
        )


def apply_ignore_comments(
    findings: list[Finding], graph: DocGraph, *, ran: Collection[str] | None = None
) -> list[Finding]:
    """`findings` without the waived ones: those of a code `_waivable` allows that a comment
    covers.

    With `ran`, the names of the checks whose findings were passed, the result also
    reports misused comments: one naming a certain code or an all-certain check, one
    naming a hint or time code that takes another answer, one naming nothing known, an
    unbalanced block, and one that suppressed nothing where each name it holds either
    names a check that ran or can waive nothing, whichever checks ran: a certain code, a
    code that takes another answer, or a check with no code answered on its line, as
    every pass is. A comment whose every known name can waive time codes alone is never
    called unused, since a run may lack a finding that comes from elapsed time. A
    comment that names a whole check applies code by code, so it waives the codes of
    that check that are answered on their line and no other.
    """
    from irminsul.checks.pipeline import answer_of, finding_sources

    comments, problems = _collect(graph)
    kept: list[Finding] = []
    for finding in findings:
        covering = [c for c in comments if c.covers(finding)] if _waivable(finding.code) else []
        for comment in covering:
            comment.used = True
        if not covering:
            kept.append(finding)
    if ran is None:
        return kept

    known_checks = finding_sources()
    for comment in comments:
        if not comment.reason:
            problems.append(
                _finding(
                    comment,
                    CODE_NO_REASON,
                    f"ignore comment for {', '.join(comment.names)} gives no reason",
                )
            )
        known: list[str] = []
        for name in comment.names:
            check = known_checks.get(name.split("/", 1)[0])
            if check is None or ("/" in name and name not in check.classes):
                problems.append(
                    _finding(
                        comment, CODE_UNKNOWN_CHECK, f"'{name}' is not a check or finding code"
                    )
                )
                continue
            known.append(name)
            classes = [check.classes[name]] if "/" in name else list(check.classes.values())
            if all(c is FindingClass.certain for c in classes):
                problems.append(
                    _finding(
                        comment,
                        CODE_CERTAIN_FINDING,
                        f"'{name}' reports only certain findings, which cannot be ignored",
                    )
                )
            elif "/" in name and not _waivable(name):
                declared = answer_of(name).kind.value
                problems.append(
                    _finding(
                        comment,
                        CODE_WRONG_ANSWER,
                        f"'{name}' declares `{declared}` as its answer, so an ignore comment "
                        "waives nothing",
                        f"remove the comment and answer the finding by `{declared}`, as "
                        f"`irminsul explain {name}` says",
                    )
                )
        if (
            known
            and not comment.used
            and all(
                n.split("/", 1)[0] in ran or not _waivable_codes(known_checks, n) for n in known
            )
            and not all(_time_only(known_checks, n) for n in known)
        ):
            problems.append(
                _finding(
                    comment,
                    CODE_UNUSED,
                    f"ignore comment for {', '.join(known)} suppressed nothing",
                    "Remove it.",
                )
            )
    return kept + problems


def _waivable(code: str) -> bool:
    """Whether an ignore comment may waive a finding of `code`: the code declares `line` as
    its answer, which only a hint or time code does. A code that declares a fix, a re-pin or
    a trailer is answered that way alone, since a comment would go on hiding it after the
    answer was due again."""
    from irminsul.checks.pipeline import answer_of

    return answer_of(code).kind is AnswerKind.line


def _waivable_codes(checks: dict[str, type[FindingSource]], name: str) -> list[str]:
    """The codes a comment naming `name`, a code or a whole check, can waive. None means
    the comment waives nothing in any run, so it is unused whether or not its check ran."""
    codes = [name] if "/" in name else list(checks[name.split("/", 1)[0]].classes)
    return [code for code in codes if _waivable(code)]


def _time_only(checks: dict[str, type[FindingSource]], name: str) -> bool:
    """Whether every finding a name can waive comes from elapsed time, which may be absent
    from any one run, so a comment for it cannot be called unused."""
    check = checks[name.split("/", 1)[0]]
    waivable = _waivable_codes(checks, name)
    return bool(waivable) and all(check.classes[code] is FindingClass.time for code in waivable)


@dataclass(frozen=True)
class _Scanned:
    comments: list[_Comment]
    problems: list[Finding]
    coverable: dict[Path, frozenset[int]]


_collect_cache: dict[int, _Scanned] = {}


def _scanned(graph: DocGraph) -> _Scanned:
    """`_scan_all` for this graph, scanned once.

    A command that runs checks one at a time, such as `irminsul context`, comes here once
    per enabled check, and a scan reads every doc body and every guidance file.
    """
    key = id(graph)
    cached = _collect_cache.get(key)
    if cached is None:
        cached = _scan_all(graph)
        _collect_cache[key] = cached
        # Keyed by identity, so the entry has to die with the graph: `id()` is reused
        # once an object is collected, and a stale entry would answer for a later graph.
        weakref.finalize(graph, _collect_cache.pop, key, None)
    return cached


def coverable_lines(graph: DocGraph) -> Mapping[Path, frozenset[int]]:
    """The lines of each file an ignore comment can cover: the body lines of every doc and
    every line of each guidance file outside the graph, fenced lines included. A finding of
    a code that answers on its line has to sit on one of them."""
    return _scanned(graph).coverable


def _collect(graph: DocGraph) -> tuple[list[_Comment], list[Finding]]:
    """The comments and malformed markers of this graph, handed out fresh each call.

    The callers mutate what they get back: `_Comment.used` is set when a comment
    suppresses something, and `problems` is appended to. So the cache holds the scan and
    each call gets its own copies: a comment's `used` flag starts false on every call,
    and one pass never sees what another suppressed.
    """
    cached = _scanned(graph)
    comments, problems = cached.comments, cached.problems
    fresh = [
        _Comment(
            path=comment.path,
            doc_id=comment.doc_id,
            line=comment.line,
            names=comment.names,
            reason=comment.reason,
            lines=set(comment.lines),
        )
        for comment in comments
    ]
    return fresh, list(problems)


def _scan_all(graph: DocGraph) -> _Scanned:
    """Comments in every doc and in the guidance files outside the graph, such as the README."""
    comments: list[_Comment] = []
    problems: list[Finding] = []
    coverable: dict[Path, frozenset[int]] = {}

    def scan(path: Path, doc_id: str | None, layout: Layout, first_line: int) -> None:
        lines: set[int] = set()
        _scan(path, doc_id, layout, first_line, comments, problems, lines)
        coverable[path] = frozenset(lines)

    for node in graph.nodes.values():
        scan(node.path, node.id, node.layout, node.file_line(1))
    for guidance in graph.guidance_files:
        if Path(guidance.display) in graph.by_path or guidance.text is None:
            continue
        scan(Path(guidance.display), None, guidance.layout, 1)
    return _Scanned(comments, problems, coverable)


def _scan(
    path: Path,
    doc_id: str | None,
    layout: Layout,
    first_line: int,
    comments: list[_Comment],
    problems: list[Finding],
    coverable: set[int],
) -> None:
    """Read the comments of one file into `comments`, and every line a comment could cover
    into `coverable`.

    A fenced line is covered by the standalone comment whose next non-blank line opens the
    fence, or by an open block, and never holds a comment of its own: a comment in an
    example is part of the example.
    """
    open_blocks: dict[tuple[str, ...], _Comment] = {}
    pending: _Comment | None = None
    above_fence: _Comment | None = None
    # A toggle on any three backticks would read a four-backtick example that quotes a fenced
    # block as closing early, so an ignore comment in the example would become a live one.
    fence = FenceTracker()
    written: dict[int, list[InlineItem]] = {}
    for item in layout.comments:
        written.setdefault(item.line, []).append(item)
    pending_after = 0
    for number, line in enumerate(layout.lines, start=1):
        file_line = first_line + number - 1
        reading = fence.classify(line)
        if reading != "outside":
            if reading == "marker" and fence.inside:
                above_fence, pending = pending, None
            for comment in (above_fence, *open_blocks.values()):
                if comment is not None:
                    comment.lines.add(file_line)
            coverable.add(file_line)
            if not fence.inside:
                above_fence = None
            continue
        coverable.add(file_line)
        if pending is not None and line.strip() and number > pending_after:
            pending.lines.add(file_line)
            pending = None
        for block in open_blocks.values():
            block.lines.add(file_line)
        for item in written.get(number, ()):
            match = _COMMENT_RE.fullmatch(layout.source_of(item))
            if match is None:
                continue
            names = tuple(n for n in re.split(r"[,\s]+", match.group("names")) if n)
            if not names:
                continue
            reason = (match.group("reason") or "").strip()
            comment = _Comment(path, doc_id, file_line, names, reason, {file_line})
            kind = match.group("kind")
            if kind == "-start":
                open_blocks[names] = comment
                comments.append(comment)
            elif kind == "-end":
                if open_blocks.pop(names, None) is None:
                    problems.append(
                        _finding(
                            comment, CODE_UNMATCHED_END, "ignore-end without an open ignore-start"
                        )
                    )
            else:
                comments.append(comment)
                if not layout.without_comments(number).strip():
                    pending, pending_after = comment, item.end_line
    for block in open_blocks.values():
        comments.remove(block)
        problems.append(
            _finding(block, CODE_UNCLOSED_BLOCK, "ignore-start without a matching ignore-end")
        )


def _finding(comment: _Comment, code: str, message: str, suggestion: str | None = None) -> Finding:
    return Finding(
        check=CHECK_NAME,
        code=code,
        severity=Severity.error,
        message=message,
        path=comment.path,
        doc_id=comment.doc_id,
        line=comment.line,
        suggestion=suggestion or IgnoreCommentFilter.explanations[code].split(". ", 1)[-1],
    )
