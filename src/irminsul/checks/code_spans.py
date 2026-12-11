"""Code spans in a doc body, and whole-token matching of identities inside them."""

from __future__ import annotations

import re
from dataclasses import dataclass

from irminsul.config import IrminsulConfig, in_layer
from irminsul.docgraph import DocNode
from irminsul.frontmatter import StatusEnum
from irminsul.markdown_layout import Layout

_SPAN_OR_COMMENT_RE = re.compile(r"(`+).+?\1|<!--|-->")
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

    def read(self, line: str) -> bool:
        """Feed one line: whether it began inside a comment."""
        began_inside = self.inside
        for match in _SPAN_OR_COMMENT_RE.finditer(line):
            token = match.group(0)
            if self.inside:
                self.inside = token != "-->"
            elif token == "<!--":
                self.inside = True
        return began_inside


def code_spans(layout: Layout, *, skip_comments: bool = False) -> list[CodeSpan]:
    """Each code span of a laid-out text as CommonMark reads it, a line of a fenced block
    counted as one, in reading order. A span that wraps over a line break is one span, on the
    line it opens on. A fenced line is the code line itself, without a quote's marker. The
    spans and fenced lines inside an HTML comment are those of the comment's lines, each cut
    from its first non-space character and the lines then parsed; with `skip_comments` they
    are left out: what a scaffold's guiding comment shows is not something the doc names."""
    found = [(item.line, item.column, CodeSpan(item.line, item.text)) for item in layout.code_spans]
    if not skip_comments:
        found += [
            (item.line, item.column, CodeSpan(item.line, item.text))
            for item in layout.comment_spans
        ]
        found += [
            (item.line, item.column, CodeSpan(item.line, item.text, fenced=True))
            for item in layout.comment_fenced
        ]
    found += [
        (
            number,
            0,
            CodeSpan(number, layout.fenced_text.get(number, layout.lines[number - 1]), True),
        )
        for number, kind in enumerate(layout.kinds, start=1)
        if kind == "fenced-code"
    ]
    return [span for _, _, span in sorted(found, key=lambda entry: entry[:2])]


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
