"""The sentences of a doc's prose, with the lines each stands on.

The review queue reads a doc sentence by sentence, and so does every reader that asks what
a doc still says about one thing, so one function decides where a sentence ends.
"""

from __future__ import annotations

import re

from irminsul.checks.code_spans import CommentTracker
from irminsul.fences import FenceTracker
from irminsul.frontmatter_edit import is_frontmatter_delimiter

_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z`\[*(])")
_LIST_MARKER_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_TABLE_SEPARATOR_RE = re.compile(r"^\s*\|?[\s:|-]+\|?\s*$")


def prose_sentences(text_body: str) -> list[tuple[int, int, str]]:
    """(first line, last line, sentence) for each sentence of prose in `text_body`.

    A table row is one sentence, and a fenced block, a heading and a comment line hold none.
    A comment line is one that opens with `<!--` or begins inside a comment an earlier line
    opened, so a scaffold's guiding comment over several lines is not read as prose.
    """
    out: list[tuple[int, int, str]] = []
    block: list[tuple[int, str]] = []

    def flush() -> None:
        if not block:
            return
        start = block[0][0]
        text = "\n".join(line for _, line in block)
        marker = _LIST_MARKER_RE.match(text)
        begin = 0
        ends = [
            (boundary.start(), boundary.end())
            for boundary in _SENTENCE_END_RE.finditer(text, marker.end() if marker else 0)
        ]
        for end, next_begin in [*ends, (len(text), len(text))]:
            piece = text[begin:end]
            sentence = " ".join(piece.split())
            if sentence:
                first = start + text.count("\n", 0, begin)
                out.append((first, first + piece.count("\n"), sentence))
            begin = next_begin
        block.clear()

    fence = FenceTracker()
    comments = CommentTracker()
    for lineno, line in enumerate(text_body.splitlines(), start=1):
        if not comments.inside and fence.consume(line):
            flush()
            continue
        if comments.read(line)[0]:
            flush()
            continue
        if line.lstrip().startswith("|"):
            flush()
            if not _TABLE_SEPARATOR_RE.match(line):
                cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                row = " | ".join(cell for cell in cells if cell)
                if row:
                    out.append((lineno, lineno, row))
            continue
        if not line.strip() or line.lstrip().startswith(("#", "<!--")):
            flush()
            continue
        if _LIST_MARKER_RE.match(line):
            flush()
        block.append((lineno, line))
    flush()
    return out


def body_of(text: str) -> str:
    """`text` with its frontmatter blanked, keeping line numbers."""
    lines = text.splitlines()
    if not lines or not is_frontmatter_delimiter(lines[0]):
        return text
    for index, line in enumerate(lines[1:], start=1):
        if is_frontmatter_delimiter(line):
            return "\n".join([""] * (index + 1) + lines[index + 1 :])
    return text
