"""The marker `irminsul init` writes beside each prompt it scaffolds.

A prompt is text the scaffold expects a person to replace, so the scaffold marks it rather
than anything recognising its wording: `foundation-readiness` reports a doc that still
carries a marker, and `seed` replaces only the text a marker covers.

A marker at the end of a line covers that line. A marker alone on its line covers that line
and the block after it, up to the next blank line outside a code block, which is how a prompt
that is a fenced diagram is marked without writing inside the fence. A marker is read only
from an HTML comment the parse finds, so one inside a code span or a fenced or indented code
block is an example of the syntax and covers nothing.
"""

from __future__ import annotations

import re

from irminsul.markdown_layout import Layout

PLACEHOLDER_MARKER = "<!-- irminsul:placeholder -->"

_MARKER_RE = re.compile(r"<!--\s*irminsul:placeholder\s*-->")


def placeholder_lines(layout: Layout) -> list[int]:
    """The 1-based line numbers of a body that marked placeholder text covers.

    A marker is an HTML comment the body's parse finds, so one in a code span or a code block
    is an example."""
    marked = {comment.line for comment in layout.comments if _MARKER_RE.fullmatch(comment.text)}
    covered: list[int] = []
    open_block = False
    for number, line in enumerate(layout.lines, start=1):
        if layout.is_code(number):
            if open_block:
                covered.append(number)
            continue
        if not line.strip():
            open_block = False
            continue
        if number in marked:
            covered.append(number)
            open_block = open_block or not _MARKER_RE.sub("", line).strip()
        elif open_block:
            covered.append(number)
    return covered


def without_marker(line: str) -> str:
    """`line` with its placeholder markers removed, for quoting the prompt it marks."""
    return " ".join(_MARKER_RE.sub("", line).split())
