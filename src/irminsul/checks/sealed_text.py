"""Whether two versions of a sealed doc differ in nothing but the comments of its body."""

from __future__ import annotations

import re
from dataclasses import dataclass

from irminsul.markdown_layout import LineKind, file_body

_SPACES_RE = re.compile(r"[ \t]+")
_LINE_BREAK_RE = re.compile(r"\r\n?|\n")


@dataclass(frozen=True)
class _Line:
    """A line of the body that shows something, or the end of the body, and the gap above it.

    A line of quote marks alone shows nothing, so it is a blank line of its quote."""

    raw: str
    shown: str
    """The line without its comments, with one space for each run of them after its indent."""
    kind: LineKind | None
    """None for the end of the body."""
    commented: bool
    blank_above: tuple[str, ...]
    comment_above: bool
    """Whether a comment stands in the gap on a line of its own."""


def same_but_comments(old: str, new: str) -> bool:
    """Whether `new` is `old` with comments of its body added, edited or taken out.

    Every other character counts, the white space that ends the text aside. Only beside a
    comment may the spacing differ, since taking one out leaves some: the spaces of a line that
    holds one, and the blank lines around one on a line of its own, where one of them stays if
    there were any and a line follows. A comment that turns another line into something else is a
    change, as one between two rows ends a table. So is one put at the front of a line, which
    makes the line HTML; taking one out from there lets the line read as Markdown again, and is
    not.
    """
    if old == new:
        return True
    old_head, was = _read(old)
    new_head, now = _read(new)
    return (
        old_head == new_head
        and len(was) == len(now)
        and all(_alike(a, b) for a, b in zip(was, now, strict=True))
    )


def _alike(old: _Line, new: _Line) -> bool:
    beside = old.commented or new.commented
    return (
        (old.raw == new.raw or (beside and old.shown == new.shown))
        and (old.kind == new.kind or (old.commented and old.kind == "html"))
        and _same_gap(old, new)
    )


def _same_gap(old: _Line, new: _Line) -> bool:
    if old.comment_above and new.comment_above:
        return True
    if not (old.comment_above or new.comment_above):
        return old.blank_above == new.blank_above
    held, plain = (old, new) if old.comment_above else (new, old)
    return bool(plain.blank_above) or not held.blank_above or held.kind is None


def _read(text: str) -> tuple[str, list[_Line]]:
    """The frontmatter block of `text` as written, and the lines of its body, laid out as the
    graph and the re-pin lay it out, so that a comment is the same thing to all three."""
    body = file_body(text)
    layout = body.layout
    head = text[: body.offset]
    first, *gap = _LINE_BREAK_RE.split(head[len(head.rstrip()) :])
    lines: list[_Line] = []
    blank = gap[:-1]
    comment = False
    for number, line in enumerate(layout.lines, start=1):
        raw = gap[-1] + line if gap and number == 1 else line
        commented = number in layout.commented_lines
        cut = layout.without_comments(number)
        if not layout.is_code(number) and not cut.strip(" \t>"):
            if commented:
                comment = True
            else:
                blank.append(raw)
            continue
        indent = raw[: len(raw) - len(raw.lstrip(" \t"))]
        shown = indent + _SPACES_RE.sub(" ", cut).strip(" ")
        lines.append(_Line(raw, shown, layout.kind_of(number), commented, tuple(blank), comment))
        blank, comment = [], False
    lines.append(_Line("", "", None, False, tuple(blank), comment))
    return head.rstrip() + first, lines
