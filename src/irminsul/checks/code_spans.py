"""Code spans in a doc body, and whole-token matching of identities inside them."""

from __future__ import annotations

import re
from dataclasses import dataclass

from irminsul.config import IrminsulConfig, in_layer
from irminsul.docgraph import DocNode
from irminsul.fences import FenceTracker
from irminsul.frontmatter import StatusEnum

_INLINE_SPAN_RE = re.compile(r"(`+)(.+?)\1", re.DOTALL)
_SPAN_OR_COMMENT_RE = re.compile(r"(`+)(.+?)\1|<!--|-->", re.DOTALL)
_LINE_BREAK_RE = re.compile(r"\s*\n\s*")
_QUOTE_PREFIX_RE = re.compile(r"^\s*(?:>\s?)*")
LIST_MARKER_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
# A dot is a boundary so `protected_paths` is named by `checks.schema_leak.protected_paths`;
# a hyphen is not, so `--format` is not named by `--format-json`.
_TOKEN_EDGE = r"A-Za-z0-9_-"


def mention_regex(pattern: re.Pattern[str]) -> re.Pattern[str]:
    return re.compile(rf"(?<![{_TOKEN_EDGE}])(?:{pattern.pattern})(?![{_TOKEN_EDGE}])")


@dataclass(frozen=True)
class CodeSpan:
    body_line: int
    text: str
    fenced: bool = False
    """Whether the text is a line of a fenced block rather than an inline span."""


class CommentTracker:
    """Whether a line of a body lies in an HTML comment, fed one line outside fences at a
    time. A comment marker quoted in a code span is prose and opens or closes nothing, so
    `<!-- anchor: path#symbol -->` written as an example does not hide the lines after it."""

    __slots__ = ("inside",)

    def __init__(self) -> None:
        self.inside = False

    def read(self, line: str) -> tuple[bool, list[str]]:
        """Feed one line: whether it began inside a comment, and the text of each code span
        on it that lies outside every comment."""
        began_inside = self.inside
        return began_inside, [text for _, text in self.read_spans(line)]

    def read_spans(self, text: str) -> list[tuple[int, str]]:
        """Feed a line or a paragraph: the offset and text of each code span in it that lies
        outside every comment."""
        spans: list[tuple[int, str]] = []
        for match in _SPAN_OR_COMMENT_RE.finditer(text):
            token = match.group(0)
            if self.inside:
                self.inside = token != "-->"
            elif token == "<!--":
                self.inside = True
            elif match.group(1):
                spans.append((match.start(), match.group(2)))
        return spans


def code_spans(body: str, *, skip_comments: bool = False) -> list[CodeSpan]:
    """Each code span of `body`, a line of a fenced block counted as one. A span may wrap
    over a line break within its paragraph, and stands on the line it opens on. With
    `skip_comments`, a span inside an HTML comment is left out: what a scaffold's guiding
    comment shows is not something the doc names."""
    spans: list[CodeSpan] = []
    fence = FenceTracker()
    comments = CommentTracker()
    paragraph: list[str] = []
    first_line = 0

    def flush() -> None:
        if not paragraph:
            return
        text = "\n".join(paragraph)
        if skip_comments:
            found = comments.read_spans(text)
        else:
            found = [(m.start(), m.group(2)) for m in _INLINE_SPAN_RE.finditer(text)]
        for start, span_text in found:
            spans.append(
                CodeSpan(
                    first_line + text.count("\n", 0, start), _LINE_BREAK_RE.sub(" ", span_text)
                )
            )
        paragraph.clear()

    for lineno, line in enumerate(body.splitlines(), start=1):
        if paragraph and line.lstrip().startswith(("```", "~~~")):
            flush()
        if not comments.inside:
            kind = fence.classify(line)
            if kind != "outside":
                flush()
                if kind == "content":
                    spans.append(CodeSpan(lineno, line, fenced=True))
                continue
        stripped = line.lstrip()
        if not stripped:
            flush()
            continue
        is_marker = LIST_MARKER_RE.match(line) is not None
        is_quote = stripped.startswith(">")
        quoted = bool(paragraph) and paragraph[0].lstrip().startswith(">")
        if paragraph and (
            is_marker or stripped.startswith(("#", "|", "<!--")) or (is_quote and not quoted)
        ):
            flush()
        if not paragraph:
            first_line = lineno
            paragraph.append(line)
        else:
            paragraph.append(_QUOTE_PREFIX_RE.sub("", line))
        alone = stripped.startswith(("#", "|")) or (
            stripped.startswith("<!--") and "-->" in stripped
        )
        if alone or (len(line) - len(stripped) >= 4 and not is_marker and len(paragraph) == 1):
            flush()
    flush()
    return spans


def token_pattern(identity: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![{_TOKEN_EDGE}]){re.escape(identity)}(?![{_TOKEN_EDGE}])")


def names_token(spans: list[CodeSpan], identity: str) -> bool:
    pattern = token_pattern(identity)
    return any(pattern.search(span.text) for span in spans)


def is_guidance(node: DocNode, config: IrminsulConfig | None) -> bool:
    """Neither an RFC record nor a decision record, which say what held when written."""
    config = config or IrminsulConfig()
    return not in_layer(config, node.path, "rfcs") and not in_layer(config, node.path, "decisions")


def is_live_doc(node: DocNode, config: IrminsulConfig | None) -> bool:
    """Current guidance: stable, and neither an RFC record nor a decision record."""
    return node.frontmatter.status == StatusEnum.stable and is_guidance(node, config)
