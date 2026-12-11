"""What the one Markdown parse of a text says about its lines and its inline items.

`build_layout` reads a parse once: which kind of block each line belongs to, where each code
span and each comment starts and ends in the source, the reference definitions the parse
keeps in its environment, a repeated label's among them, and each heading with the lines of
its section. A reader of a doc asks the layout, held on `DocNode.layout` and
`GuidanceFile.layout`, instead of matching a pattern against the lines; `layout_of` lays out a
text that has neither.

Lines are 1-based and numbered as the parser numbers them (`body_lines`); a column is the
0-based index into the source line, and an end is exclusive, so `lines[line - 1][column:]`
begins at an item. That holds unless a block opens with lines holding only white space that
Python strips and CommonMark does not count as blank, such as a no-break space or a form feed:
the parser strips a block's content as a whole, so every item of that block reads one line
early for each such line. A comment of such a block is left out of comments, and so is any
comment whose text is not the source at its place.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Literal

from markdown_it.rules_block.table import escapedSplit
from markdown_it.token import Token

from irminsul.docgraph_index import (
    Heading,
    body_lines,
    headings_of,
    line_in_block,
    line_starts,
    parse_with_environment,
    recorded_row_column,
    recorded_span,
    section_end,
)
from irminsul.frontmatter_edit import split_frontmatter

LineKind = Literal[
    "blank",
    "prose",
    "heading",
    "fence-marker",
    "fenced-code",
    "indented-code",
    "html",
    "table",
    "definition",
]
"""What a line is: `blank` and `prose` are the lines no block below claims; `fence-marker` is
the opening or closing line of a fence; `html` a line of an HTML block, which a comment on a
line of its own is."""

_FENCED_KINDS: frozenset[LineKind] = frozenset({"fence-marker", "fenced-code"})
_CODE_KINDS: frozenset[LineKind] = frozenset({"fence-marker", "fenced-code", "indented-code"})

_COMMENT_IN_HTML_RE = re.compile(r"<!--.*?(?:-->|(?=\n?\Z))", re.DOTALL)


@dataclass(frozen=True)
class InlineItem:
    """A code span or a comment, from its first character to the one after its last."""

    line: int
    column: int
    end_line: int
    end_column: int
    text: str
    """A code span's content as CommonMark gives it, a line break read as a space; a comment's
    source, markers included."""


@dataclass(frozen=True)
class CodeBlock:
    """A fenced or an indented code block, with every line it takes."""

    first: int
    last: int
    """The block's lines, a fence's marker lines included."""
    fenced: bool
    info: str
    """The info string after a fence's opening marker, stripped; empty for an indented block."""
    closed: bool
    """Whether a fence ends in a closing marker line, which is then `last`; an indented block
    is closed."""


@dataclass(frozen=True)
class Definition:
    """A reference definition, which the parse leaves no token for."""

    label: str
    """The label as the parser matches it, case folded and with its white space collapsed."""
    href: str
    title: str
    first: int
    last: int
    duplicate: bool = False
    """Whether an earlier definition has the label, which a reference then follows."""


@dataclass(frozen=True)
class Section:
    """The lines a heading governs: from the one after it to the line before the next heading
    of its level or a higher one, or to the end of the body. Empty when `last < first`."""

    heading: Heading
    first: int
    last: int


@dataclass(frozen=True, eq=False)
class Layout:
    tokens: list[Token]
    """The parse's tokens, shared: a reader must not change them."""
    lines: tuple[str, ...]
    kinds: tuple[LineKind, ...]
    """The kind of each line; `kinds[0]` is line 1."""
    code_blocks: tuple[CodeBlock, ...]
    code_spans: tuple[InlineItem, ...]
    comments: tuple[InlineItem, ...]
    """In reading order: one inside a paragraph, a heading or a table cell, or any `<!--`
    inside an HTML block, whatever block that is, a `<script>` included; one that never closes
    runs to the end of its HTML block. One in a cell that holds an escaped pipe is left out."""
    comment_spans: tuple[InlineItem, ...]
    """The code spans of the text inside each comment. Each line of that text is cut from its
    first non-space character, and the lines are then parsed together, so a span that wraps
    over a line break is one span; the spans found are located in the source from the
    comment's start. None of them is in `code_spans`."""
    comment_fenced: tuple[InlineItem, ...]
    """The lines of a fenced block inside a comment, read the same way, one item at the first
    non-space character of each line the block holds, its marker lines left out. The item's
    text is the code line itself."""
    fenced_text: dict[int, str]
    """The code line itself of each line of a fenced block, by line number: what the block
    holds, with the container's markers and the fence's indent taken off."""
    definitions: tuple[Definition, ...]
    headings: tuple[Heading, ...]
    """Every heading, one inside a block quote or a list item included: the anchors a link
    can name."""
    sections: tuple[Section, ...]
    """One for each heading at the top level of the body, in order. A heading inside a block
    quote or a list item begins no section and ends none."""
    starts: tuple[int, ...]
    """The offset in the text at which each line starts, one more when the text ends at a line
    break."""

    def kind_of(self, line: int) -> LineKind:
        if not 1 <= line <= len(self.kinds):
            raise IndexError(f"line {line} is outside the body's {len(self.kinds)} lines")
        return self.kinds[line - 1]

    def is_code(self, line: int) -> bool:
        """Whether CommonMark reads the line as part of a fenced or an indented code block, a
        fence's marker lines included."""
        return self.kind_of(line) in _CODE_KINDS

    def is_fenced(self, line: int) -> bool:
        """Whether the line belongs to a fenced block, its marker lines included."""
        return self.kind_of(line) in _FENCED_KINDS

    def code_block_at(self, line: int) -> CodeBlock | None:
        return next((b for b in self.code_blocks if b.first <= line <= b.last), None)

    def offsets(self, item: InlineItem) -> tuple[int, int]:
        """The offsets in the text this layout was made from at which an item starts and ends."""
        return (
            self.starts[item.line - 1] + item.column,
            self.starts[item.end_line - 1] + item.end_column,
        )

    @property
    def section_headings(self) -> tuple[Heading, ...]:
        """The headings that begin a section, those at the top level of the body: what a reader
        that asks whether a doc has a section, or reads one, goes through. `headings` is every
        heading, a quoted one included, for the readers that want anchors or a place."""
        return tuple(section.heading for section in self.sections)

    def sections_named(self, slug: str, level: int = 2) -> list[Section]:
        """The sections of that level whose heading's rendered text slugs to `slug`, in order."""
        return [s for s in self.sections if s.heading.level == level and s.heading.slug == slug]

    def section_lines(self, accepts: Callable[[Heading], bool]) -> list[str] | None:
        """The lines of the first section whose heading `accepts` takes, or None when none is.

        The section runs to the next heading of the same or a higher level, whatever the
        markers around it, so a line that only looks like a heading inside a fence or a comment
        does not end it. Fences and comments stay in the lines."""
        section = next((s for s in self.sections if accepts(s.heading)), None)
        return None if section is None else list(self.lines[section.first - 1 : section.last])

    def without_comments(self, line: int) -> str:
        """The source line with what a comment covers on it taken out, the whole of the line
        for the middle of a comment that wraps and its start or its end for the lines it opens
        and closes on."""
        return _cut(self.lines[line - 1], self._comment_cuts.get(line, []))

    def source_of(self, item: InlineItem) -> str:
        """The source an item covers, its lines joined by a line feed."""
        if item.line == item.end_line:
            return self.lines[item.line - 1][item.column : item.end_column]
        rows = self.lines[item.line - 1 : item.end_line]
        return "\n".join([rows[0][item.column :], *rows[1:-1], rows[-1][: item.end_column]])

    @cached_property
    def commented_lines(self) -> frozenset[int]:
        """The numbers of the lines a comment covers some of."""
        return frozenset(self._comment_cuts)

    @cached_property
    def _comment_cuts(self) -> dict[int, list[tuple[int, int]]]:
        cuts: dict[int, list[tuple[int, int]]] = {}
        for item in self.comments:
            for number in range(item.line, item.end_line + 1):
                first = item.column if number == item.line else 0
                last = item.end_column if number == item.end_line else len(self.lines[number - 1])
                cuts.setdefault(number, []).append((first, last))
        return cuts

    def heading_at(self, line: int) -> Heading | None:
        """The heading the line belongs to, or None. A heading underlined with `===` or `---`
        takes both its lines."""
        return self._heading_lines.get(line)

    @cached_property
    def _heading_lines(self) -> dict[int, Heading]:
        return {
            number: section.heading
            for section in self.sections
            for number in range(section.heading.line, section.first)
        }


def layout_of(text: str) -> Layout:
    """Parse `text` and lay it out, for a text no node or guidance file holds."""
    tokens, env = parse_with_environment(text)
    return build_layout(text, tokens, env)


@dataclass(frozen=True)
class FileBody:
    """The body of a file's text as the graph holds it, laid out, and where it stands in the
    file."""

    text: str
    """The body: what follows the frontmatter, without its surrounding white space. The whole
    file's text when it has no frontmatter block."""
    layout: Layout
    offset: int
    """The characters of the file before the body."""
    line: int
    """The lines of the file, as the parser counts them, that end before the body starts."""

    def offsets(self, item: InlineItem) -> tuple[int, int]:
        """Where an item of the layout starts and ends in the file's text."""
        first, last = self.layout.offsets(item)
        return self.offset + first, self.offset + last


def file_body(text: str) -> FileBody:
    """Lay out the body of the file text `text`, which a doc's frontmatter does not belong to:
    a marker written there is not the body's, and a fence opened there does not reach it."""
    try:
        _, rest = split_frontmatter(text)
    except ValueError:
        return FileBody(text, layout_of(text), 0, 0)
    body = rest.strip()
    offset = len(text) - len(rest.lstrip())
    return FileBody(body, layout_of(body), offset, len(line_starts(text[:offset])) - 1)


def build_layout(text: str, tokens: list[Token], env: Mapping[str, Any]) -> Layout:
    """The layout of `text`, from the `tokens` and the environment `parse_with_environment`
    returned for it."""
    lines = tuple(body_lines(text))
    kinds: list[LineKind] = ["prose" if line.strip() else "blank" for line in lines]
    code_blocks: list[CodeBlock] = []
    spans: list[InlineItem] = []
    comments: list[InlineItem] = []
    comment_spans: list[InlineItem] = []
    comment_fenced: list[InlineItem] = []
    fenced_text: dict[int, str] = {}
    heading_ends: list[tuple[int, bool]] = []

    def mark(first: int, last: int, kind: LineKind) -> None:
        for number in range(first, min(last, len(lines)) + 1):
            kinds[number - 1] = kind

    row: Token | None = None
    earlier: list[str] = []
    in_cell = False

    for token in tokens:
        if token.type == "tr_open":
            row, earlier = token, []
        elif token.type in ("th_open", "td_open"):
            in_cell = True
        if token.map is None:
            continue
        first, last = token.map[0] + 1, token.map[1]
        if token.type == "fence":
            printed = token.content.count("\n") + (
                1 if token.content and not token.content.endswith("\n") else 0
            )
            closed = first + printed < last
            mark(first, first, "fence-marker")
            mark(first + 1, last - 1 if closed else last, "fenced-code")
            if closed:
                mark(last, last, "fence-marker")
            code_blocks.append(CodeBlock(first, last, True, token.info.strip(), closed))
            held = token.content.split("\n")
            for offset, code_line in enumerate(held[:-1] if token.content.endswith("\n") else held):
                if token.content:
                    fenced_text[first + 1 + offset] = code_line
        elif token.type == "code_block":
            mark(first, last, "indented-code")
            code_blocks.append(CodeBlock(first, last, False, "", True))
        elif token.type == "html_block":
            mark(first, last, "html")
            block = _Block(lines, token)
            for match in _COMMENT_IN_HTML_RE.finditer(token.content):
                comment = block.item(match.start(), match.end(), match.group(0))
                if not block.placed or not _is_there(lines, comment):
                    continue
                comments.append(comment)
                found, fenced = _read_comment(block, match.start(), match.group(0))
                comment_spans.extend(found)
                comment_fenced.extend(fenced)
        elif token.type == "heading_open":
            mark(first, last, "heading")
            heading_ends.append((last, token.level == 0))
        elif token.type == "table_open":
            mark(first, last, "table")
        elif token.type == "inline":
            if in_cell and row is not None:
                owner: _Block | None = _cell_block(lines, row, earlier, token)
                earlier.append(token.content)
                in_cell = False
            else:
                owner = _Block(lines, token)
            if owner is None:
                continue
            for child, base in _inline_children(token.children or [], 0):
                if child.type == "code_inline":
                    start, end = recorded_span(child)
                    spans.append(owner.item(base + start, base + end, child.content))
                elif child.type == "html_inline" and child.content.startswith("<!--"):
                    start, end = recorded_span(child)
                    comment = owner.item(base + start, base + end, child.content)
                    if not owner.placed or not _is_there(lines, comment):
                        continue
                    comments.append(comment)
                    found, fenced = _read_comment(owner, base + start, child.content)
                    comment_spans.extend(found)
                    comment_fenced.extend(fenced)

    definitions = tuple(_definitions(env, lines, kinds))
    headings = tuple(headings_of(tokens))
    top = [
        (heading, end)
        for heading, (end, at_top) in zip(headings, heading_ends, strict=True)
        if at_top
    ]
    listed = [heading for heading, _ in top]
    sections = tuple(
        Section(heading, end + 1, section_end(listed, position, len(lines)))
        for position, (heading, end) in enumerate(top)
    )
    return Layout(
        tokens=tokens,
        lines=lines,
        kinds=tuple(kinds),
        code_blocks=tuple(code_blocks),
        code_spans=tuple(sorted(spans, key=_reading_order)),
        comments=tuple(sorted(comments, key=_reading_order)),
        comment_spans=tuple(sorted(comment_spans, key=_reading_order)),
        comment_fenced=tuple(sorted(comment_fenced, key=_reading_order)),
        fenced_text=fenced_text,
        definitions=definitions,
        headings=headings,
        sections=sections,
        starts=tuple(line_starts(text)),
    )


def _cut(text: str, cuts: list[tuple[int, int]]) -> str:
    for first, last in reversed(cuts):
        text = text[:first] + text[last:]
    return text


def _is_there(lines: tuple[str, ...], item: InlineItem) -> bool:
    """Whether the source at an item's place is its own text, a container's marker or indent
    at the front of a later line aside, which the parser also turns a tab in into spaces. A comment that is not is dropped from the layout, so
    no reader reads it and the re-pin never writes at a place that holds something else."""
    if item.end_line > len(lines):
        return False
    rows = item.text.split("\n")
    if len(rows) != item.end_line - item.line + 1:
        return False
    if len(rows) == 1:
        return lines[item.line - 1][item.column : item.end_column] == item.text
    first, last = lines[item.line - 1], lines[item.end_line - 1][: item.end_column]
    return (
        first[item.column :] == rows[0]
        and last.lstrip().endswith(rows[-1].lstrip())
        and all(
            lines[item.line + number - 1].lstrip().endswith(row.lstrip())
            for number, row in enumerate(rows[1:-1], start=1)
        )
    )


def _reading_order(item: InlineItem) -> tuple[int, int]:
    return item.line, item.column


def _read_comment(
    block: _Block, start: int, text: str
) -> tuple[list[InlineItem], list[InlineItem]]:
    """The code spans and the fenced lines inside a comment, placed through `block`: `start`
    is where the comment opens in the block's content.

    Each line of the text between the markers is read from its first non-space character, so
    an indent that would make a line code in a document of its own does not, and the whole is
    parsed as a document. An item found is moved back by the indent its line lost."""
    inner = text[4:-3] if len(text) >= 7 and text.endswith("-->") else text[4:]
    if "`" not in inner and "~~~" not in inner:
        return [], []
    original = inner.split("\n")
    indents = [len(line) - len(line.lstrip(" \t")) for line in original]
    layout = layout_of("\n".join(line[at:] for line, at in zip(original, indents, strict=True)))
    starts = line_starts(inner)

    def at(line: int, column: int) -> int:
        return start + 4 + starts[line - 1] + indents[line - 1] + column

    spans = [
        block.item(at(item.line, item.column), at(item.end_line, item.end_column), item.text)
        for item in layout.code_spans
    ]
    fenced = [
        block.item(at(number, 0), at(number, 0), layout.fenced_text.get(number, ""))
        for number, kind in enumerate(layout.kinds, start=1)
        if kind == "fenced-code"
    ]
    return spans, fenced


def _definitions(
    env: Mapping[str, Any], lines: tuple[str, ...], kinds: list[LineKind]
) -> list[Definition]:
    out: list[Definition] = []
    entries = [(label, entry, False) for label, entry in env.get("references", {}).items()]
    entries += [(entry["label"], entry, True) for entry in env.get("duplicate_refs", [])]
    for label, entry, duplicate in entries:
        start, end = entry["map"]
        first, last = start + 1, min(end, len(lines))
        for number in range(first, last + 1):
            kinds[number - 1] = "definition"
        out.append(Definition(label, entry["href"], entry["title"], first, last, duplicate))
    return sorted(out, key=lambda definition: definition.first)


def _inline_children(children: list[Token], base: int) -> Iterator[tuple[Token, int]]:
    """Each inline token with the offset to add to its recorded span to get one in the block's
    content: an image's description is parsed on its own, from just after its `![`."""
    for child in children:
        if child.type == "image":
            yield from _inline_children(child.children or [], base + recorded_span(child)[0] + 2)
        else:
            yield child, base


@dataclass(frozen=True)
class _Block:
    """A leaf block's content, in which an offset is turned into a place in the source."""

    lines: tuple[str, ...]
    token: Token
    """An inline or HTML block token, whose `content` the offsets are in."""
    column_of: Callable[[int], int] | None = None
    """For a table cell, the column of the source line at which an offset of the content
    stands, which a `\\|` makes later than the content alone would."""
    first_line: int = field(init=False)
    content_lines: list[str] = field(init=False)
    tails: dict[int, int] = field(init=False, default_factory=dict)
    """The column each content line starts at, by its row, found when first asked."""

    def __post_init__(self) -> None:
        assert self.token.map is not None
        object.__setattr__(self, "first_line", self.token.map[0])
        object.__setattr__(self, "content_lines", self.token.content.split("\n"))

    @property
    def placed(self) -> bool:
        """Whether the block's first content line stands on the first line of the block.

        The parser strips a block's content as a whole, and Python's strip takes a line of
        white space CommonMark keeps, as a no-break space or a form feed, so the items of such
        a block are placed on the wrong lines. Nothing here repairs that; a reader of
        comments skips the block. A table cell is placed by the row's own split."""
        if self.column_of is not None:
            return True
        first = self.content_lines[0].strip()
        source = self.lines[self.first_line] if self.first_line < len(self.lines) else ""
        return first in _as_parsed(source)

    def item(self, start: int, end: int, text: str) -> InlineItem:
        line, column = self._locate(start)
        if self.column_of is not None:
            end_line, end_column = line, self.column_of(end)
        elif "\n" in self.token.content[start:end]:
            end_line, end_column = self._locate(end)
        else:
            end_line, end_column = line, column + end - start
        return InlineItem(line, column, end_line, end_column, text)

    def _locate(self, offset: int) -> tuple[int, int]:
        """The 1-based line and the column in the source of `offset` in the content.

        A content line is a source line with its container markers and indent taken off the
        front, so it is a tail of its source line and the column is where the tail starts."""
        line = line_in_block(self.token, offset)
        if self.column_of is not None:
            return line, self.column_of(offset)
        row = line - 1 - self.first_line
        in_line = offset - (self.token.content.rfind("\n", 0, offset) + 1)
        if row not in self.tails:
            source = self.lines[line - 1] if line <= len(self.lines) else ""
            self.tails[row] = _tail_start(source, self.content_lines[row])
        return line, self.tails[row] + in_line


def _as_parsed(source: str) -> str:
    """A source line as the parser reads it: it replaces a NUL with U+FFFD before anything else."""
    return source.replace("\0", "\ufffd")


def _cell_block(
    lines: tuple[str, ...], row: Token, earlier: list[str], cell: Token
) -> _Block | None:
    """The block of the next cell of `row`, whose inline token is `cell` and whose earlier
    cells hold the contents `earlier`, or None when its place in the source cannot be told.

    The row's text is split into cells by the parser's own function, `escapedSplit`, so the
    cell is found by its number and a text that stands in two cells is not mistaken for the
    first. That split reads `\\|` as `|` and the parser then trims each cell, so an offset in
    the cell's content is the column of its cell plus the pipes escaped before it. A row whose
    split does not give back the content of every cell up to this one is left unplaced: the
    parser and this reader may trim a row's edge differently, which shifts the cell numbers."""
    assert cell.map is not None
    if cell.map[0] >= len(lines):
        return None
    source = _as_parsed(lines[cell.map[0]])
    at = recorded_row_column(row)
    text = source[at:]
    cells = escapedSplit(text.strip())
    shift = 1 if cells and cells[0] == "" else 0
    index = len(earlier) + shift
    if index >= len(cells):
        return None
    for held, content in zip(cells[shift:index], earlier, strict=True):
        if _lead_of(held, content) is None:
            return None
    lead = _lead_of(cells[index], cell.content)
    if lead is None:
        return None
    raw = cells[index]
    cell_start = at + len(text) - len(text.lstrip())
    cell_start += sum(len(held) + held.count("|") + 1 for held in cells[:index])

    def column_of(offset: int) -> int:
        inside = lead + offset
        return cell_start + inside + raw.count("|", 0, inside)

    return _Block(lines, cell, column_of)


def _lead_of(raw: str, content: str) -> int | None:
    """Where `content` begins in the cell `raw` the row's split gave, or None when `raw` is
    more than `content` and white space around it."""
    lead = raw.find(content) if content else 0
    if lead < 0 or raw[:lead].strip() or raw[lead + len(content) :].strip():
        return None
    return lead


def _tail_start(source: str, content_line: str) -> int:
    """The column of the source line at which `content_line` starts, leading white space
    aside, which a tab can make differ in length.

    The parser replaces a NUL with U+FFFD before it reads, so the source is compared with that
    done to it. A content line that is no tail of its source is found by searching for it,
    which serves an ATX heading whose closing `#` sequence the content leaves off. A table
    cell is not found this way, since a text can stand twice in a row: `_cell_block` places it."""
    text = content_line.rstrip()
    body = text.lstrip()
    if not body:
        return 0
    source = _as_parsed(source)
    end = len(source.rstrip())
    start = end - len(body) if source[:end].endswith(body) else max(source.find(body), 0)
    return start - (len(text) - len(body))
