"""Indexes layered on top of `DocGraph`.

`build_graph` builds these once, at its end:

- `inbound_strong` — for each doc id, the set of doc ids whose frontmatter names it through
  `depends_on`, `implements` or `resolved_by`: an RFC whose `resolved_by` names a decision
  record is inbound to that record.
- `inbound_weak` — for each doc id, the set of doc ids whose body contains a
  markdown link resolving to that doc.
- `headings` — for each doc id, the ordered list of headings in its body.
- `requirements` — for each doc with a `## Requirements` section, the parsed
  requirement/scenario structure. One parser, one representation: every reader
  takes it from this index instead of running its own regexes over the body.
- `tasks` — for each doc with a `## Tasks` section, the static implementation
  task list: ordinary list items with stable ids and requirement or
  component references, never mutable status records.

`DocNode.links` lives on the node rather than the graph: a body's links, read once from its
tokens by `links_of`. Every reader of a link takes its target, anchor and line from there
and resolves it with `resolve_href`.

Builders are pure: they take only the inputs they read and return new dicts. A body's
markdown comes from `DocNode.tokens`, the tokens of `DocNode.layout`, parsed once per node
through `parse_with_environment`.
`docgraph.build_graph` calls them; checks consume the populated fields.
"""

from __future__ import annotations

import html
import posixpath
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote, urlparse

from markdown_it import MarkdownIt, rules_block, rules_inline
from markdown_it.rules_block import StateBlock
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token

from irminsul.docgraph import DocNode, declared_path

if TYPE_CHECKING:
    from irminsul.markdown_layout import Layout


@dataclass(frozen=True)
class Heading:
    level: int
    text: str
    slug: str
    """What the heading's text slugs to, which is how a section is matched by name."""
    line: int
    anchor: str
    """The fragment that links to this heading: `slug`, numbered when an earlier heading of
    the body has the same slug."""


def slugify(text: str) -> str:
    """The slug GitHub gives a heading's text: lower case, punctuation dropped, each space a hyphen.

    Nothing collapses or trims, so `Scope & Limitations` is `scope--limitations`: the `&` goes
    and the two spaces around it stay. Letters, digits, combining marks, `_` and `-` are kept.
    """
    return "".join(
        "-" if char == " " else char
        for char in text.strip().lower()
        if char in " -" or char.isalnum() or unicodedata.category(char) in _KEPT_CATEGORIES
    )


_KEPT_CATEGORIES = frozenset({"Pc", "Mn", "Mc", "Me"})


def build_inbound_strong(nodes: dict[str, DocNode]) -> dict[str, set[str]]:
    by_path = {node.path: node for node in nodes.values()}
    inbound: dict[str, set[str]] = {doc_id: set() for doc_id in nodes}
    for src_id, node in nodes.items():
        for target_id in node.frontmatter.depends_on:
            inbound.setdefault(target_id, set()).add(src_id)
        for target_id in node.frontmatter.implements:
            inbound.setdefault(target_id, set()).add(src_id)
        if node.frontmatter.resolved_by is not None:
            target = by_path.get(declared_path(node.frontmatter.resolved_by))
            if target is not None:
                inbound.setdefault(target.id, set()).add(src_id)
    return inbound


_SPAN_KEY = "irminsul-span"

_InlineRule = Callable[[StateInline, bool], bool]


def _recording(rule: _InlineRule, own: str) -> _InlineRule:
    """`rule`, noting on the token of type `own` that it pushes the offsets of the source it
    consumed. The other tokens it pushes are not its own: the text flushed before it, and for a
    link the tokens of its label, which another rule or no rule located."""

    def recorded(state: StateInline, silent: bool) -> bool:
        start = state.pos
        before = len(state.tokens)
        matched = rule(state, silent)
        if matched and not silent:
            for token in state.tokens[before:]:
                if token.type == own:
                    token.meta.setdefault(_SPAN_KEY, (start, state.pos))
        return matched

    return recorded


_ROW_KEY = "irminsul-row"

_BlockRule = Callable[[StateBlock, int, int, bool], bool]


def _is_setext_underline(state: StateBlock, line: int) -> bool:
    """Whether the line is a setext underline of dashes: only `-` characters, then spaces or
    tabs. A line indented four spaces is judged here too, before the table rule, which
    refuses it as a delimiter row all the same."""
    text = state.src[state.bMarks[line] + state.tShift[line] : state.eMarks[line]]
    text = text.rstrip(" \t")
    return text != "" and text.strip("-") == ""


def _recording_rows(rule: _BlockRule) -> _BlockRule:
    """The table rule, refusing a table whose delimiter row is a setext underline, which
    GitHub reads before a table so the header row above it is a heading, and noting on each
    row's `tr_open` token the column of the source line at which the row's text starts, once
    a container's markers and the row's indent are past."""

    def recorded(state: StateBlock, start: int, end: int, silent: bool) -> bool:
        if start + 1 < end and _is_setext_underline(state, start + 1):
            return False
        before = len(state.tokens)
        matched = rule(state, start, end, silent)
        if matched and not silent:
            for token in state.tokens[before:]:
                if token.type == "tr_open" and token.map:
                    line = token.map[0]
                    first = state.bMarks[line] + state.tShift[line]
                    token.meta[_ROW_KEY] = first - (state.src.rfind("\n", 0, first) + 1)
        return matched

    return recorded


def _markdown_parser() -> MarkdownIt:
    parser = MarkdownIt("commonmark").enable("table")
    # `at` clears the chains a rule may interrupt, so the table rule's own are given again.
    parser.block.ruler.at(
        "table", _recording_rows(rules_block.table), {"alt": ["paragraph", "reference"]}
    )
    for name, rule, own in (
        ("backticks", rules_inline.backtick, "code_inline"),
        ("html_inline", rules_inline.html_inline, "html_inline"),
        ("link", rules_inline.link, "link_open"),
        ("image", rules_inline.image, "image"),
        ("autolink", rules_inline.autolink, "link_open"),
    ):
        parser.inline.ruler.at(name, _recording(rule, own))
    return parser


_MARKDOWN = _markdown_parser()


_NEWLINE_RE = re.compile(r"\r\n?|\n")


def parse_with_environment(text: str) -> tuple[list[Token], dict[str, Any]]:
    """CommonMark tokens of `text` and the parse's environment, which holds its reference
    definitions under `references`; every reader of a doc body parses through here.

    The parser reads GitHub's tables, each cell an inline token of its own. The inline token of
    a code span, a comment, a link's opening or an image carries the offsets of the source it
    consumed in the content of its block, which `recorded_span` reads, and the `tr_open` token
    of a table row the column its text starts at, which `recorded_row_column` reads."""
    env: dict[str, Any] = {}
    return _MARKDOWN.parse(text, env), env


def parse_markdown(text: str) -> list[Token]:
    """The CommonMark tokens of `text`, for a reader that has no use for the environment."""
    return parse_with_environment(text)[0]


def recorded_span(token: Token) -> tuple[int, int]:
    """The offsets in its block's content, start and end, of the source an inline token consumed.

    Raises for a token that is not one of those the five wrapped rules record: a code span, a
    comment or other inline tag, a link's opening, or an image."""
    span = token.meta.get(_SPAN_KEY)
    if span is None:
        raise ValueError(f"the parser recorded no position for a {token.type} token")
    return int(span[0]), int(span[1])


def recorded_row_column(row: Token) -> int:
    """The column of the source line at which the text of a table row, the `tr_open` token
    `row`, starts: what follows a container's markers and the row's indent."""
    column = row.meta.get(_ROW_KEY)
    if column is None:
        raise ValueError(f"the parser recorded no position for a {row.type} token")
    return int(column)


def line_in_block(block: Token, offset: int) -> int:
    """The 1-based line of the body that `offset` in the content of the inline token `block`
    falls on: the block's first line, plus the line breaks that precede the offset."""
    first = block.map[0] + 1 if block.map else 1
    return first + block.content.count("\n", 0, offset)


@dataclass(frozen=True)
class Link:
    """One link in a body, as the tokens carry it."""

    href: str
    line: int
    """1-based, in the body it was read from."""
    target: str
    """The path part of `href` as written; empty for a link within the same file."""
    anchor: str | None
    """The fragment after `#`; None when there is none or it is empty."""


_SKIP_SCHEMES = {"http", "https", "mailto", "tel", "ftp", "ftps", "data"}
_TAG_HREF_RE = re.compile(
    r"""<a\s[^>]*?(?<![\w-])href\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))""",
    re.IGNORECASE,
)


def is_external(href: str) -> bool:
    """Return True for absolute URLs we don't validate (http, mailto, etc.)."""
    if not href:
        return True
    return urlparse(href).scheme.lower() in _SKIP_SCHEMES


def split_href(href: str) -> tuple[str, str | None]:
    """The path part of `href` and its anchor, which is None when empty or absent."""
    target, _, anchor = href.partition("#")
    return target, unquote(anchor) or None


def resolve_href(source: str, target: str, root: str | None = "") -> Path | None:
    """Where the path `target`, written in the file at `source`, points, or None.

    The rules are GitHub's: percent-escapes are decoded, a leading `/` starts at `root`,
    and `..` cannot climb above it: such a target answers None rather than being clamped
    to the root. `source` and `root` are spelled relative to the same base, which is the
    repository root for a doc; a file in a sibling repository passes the root of its own,
    such as `../code`. A `root` of None sets no limit.
    """
    decoded = unquote(target)
    if decoded.startswith("/"):
        joined = posixpath.join(root or "", decoded.lstrip("/"))
    else:
        joined = posixpath.join(posixpath.dirname(source), decoded)
    resolved = posixpath.normpath(joined)
    if root is not None:
        base = posixpath.normpath(root) if root else "."
        inside = (
            resolved != ".." and not resolved.startswith("../")
            if base == "."
            else resolved == base or resolved.startswith(f"{base}/")
        )
        if not inside:
            return None
    return Path(resolved)


def _tag_links(markup: str, line: int) -> list[Link]:
    out: list[Link] = []
    for match in _TAG_HREF_RE.finditer(markup):
        group = match.lastindex or 1
        href = html.unescape(match.group(group))
        target, anchor = split_href(href)
        out.append(
            Link(
                href=href,
                line=line + markup.count("\n", 0, match.start(group)),
                target=target,
                anchor=anchor,
            )
        )
    return out


def links_of(tokens: list[Token]) -> list[Link]:
    """Every link in a parsed body, the `href` of an `<a>` tag among them.

    A link's line is where the source it consumed starts, from the offset `parse_markdown`
    recorded for it, so a line break anywhere before it in its block counts, one inside a
    code span or an image's title included.
    """
    out: list[Link] = []
    for token in tokens:
        if token.type != "inline" or not token.children:
            continue
        for child in token.children:
            if child.type == "link_open":
                href = child.attrGet("href")
                if isinstance(href, str):
                    target, anchor = split_href(href)
                    line = line_in_block(token, recorded_span(child)[0])
                    out.append(Link(href=href, line=line, target=target, anchor=anchor))
            elif child.type == "html_inline":
                line = line_in_block(token, recorded_span(child)[0])
                out.extend(_tag_links(child.content, line))
    return out


def linked_path(source: str, link: Link, root: str | None = "") -> Path | None:
    """The path a link in the file at `source` points at, or None for an external or same-file one.

    `source` and `root` are spelled as `resolve_href` takes them.
    """
    if not link.target or is_external(link.href):
        return None
    return resolve_href(source, link.target, root)


def linked_node(node: DocNode, link: Link, by_path: dict[Path, DocNode]) -> DocNode | None:
    """The doc a link in `node` points at, or None for an external, same-file or non-doc one."""
    resolved = linked_path(node.path.as_posix(), link)
    return None if resolved is None else by_path.get(resolved)


def build_inbound_weak(
    nodes: dict[str, DocNode],
    by_path: dict[Path, DocNode],
) -> dict[str, set[str]]:
    inbound: dict[str, set[str]] = {doc_id: set() for doc_id in nodes}
    for src_id, node in nodes.items():
        for link in node.links:
            target = linked_node(node, link, by_path)
            if target is not None and target.id != src_id:
                inbound.setdefault(target.id, set()).add(src_id)
    return inbound


@dataclass(frozen=True)
class Scenario:
    """A `#### Scenario:` block inside a requirement."""

    name: str
    line: int
    has_when: bool
    has_then: bool


@dataclass(frozen=True)
class Requirement:
    """A `### Requirement:` block inside a `## Requirements` section."""

    title: str
    line: int
    req_id: str | None
    provenance: str | None
    text: str
    """The requirement prose outside scenarios — the behavioral invariant that
    finalization promotes into the owning component doc."""
    has_behavior_keyword: bool
    """Whether the requirement text (outside scenarios) contains SHALL or MUST."""
    scenarios: tuple[Scenario, ...]


def global_requirement_id(rfc_id: str, req_id: str) -> str:
    """`<rfc-id>#<requirement-id>`, the id a requirement keeps once promoted into a claim."""
    return f"{rfc_id}#{req_id}"


@dataclass(frozen=True)
class RequirementsSection:
    """The parsed `## Requirements` section of one doc."""

    line: int
    disposition: str | None
    """The explicit no-new-behavior sentence, when the section declares one."""
    requirements: tuple[Requirement, ...]


class _ScenarioDraft:
    def __init__(self, name: str, line: int) -> None:
        self.name = name
        self.line = line
        self.has_when = False
        self.has_then = False

    def build(self) -> Scenario:
        return Scenario(
            name=self.name, line=self.line, has_when=self.has_when, has_then=self.has_then
        )


class _RequirementDraft:
    def __init__(self, title: str, line: int) -> None:
        self.title = title
        self.line = line
        self.req_id: str | None = None
        self.provenance: str | None = None
        self.text_lines: list[str] = []
        self.scenarios: list[Scenario] = []

    def build(self) -> Requirement:
        text = "\n".join(self.text_lines).strip()
        return Requirement(
            title=self.title,
            line=self.line,
            req_id=self.req_id,
            provenance=self.provenance,
            text=text,
            has_behavior_keyword=bool(_BEHAVIOR_RE.search(text)),
            scenarios=tuple(self.scenarios),
        )


_REQUIREMENT_PREFIX = "Requirement:"
_SCENARIO_PREFIX = "Scenario:"
_ID_LINE_RE = re.compile(r"^ID:\s*(?P<id>\S+)\s*$")
_PROVENANCE_LINE_RE = re.compile(r"^Provenance:\s*(?P<value>\S+)\s*$")
# `\b` treats `_` as a word character, so `_SHALL_` (underscore emphasis)
# would not match; the lookarounds exclude alphanumerics only.
_BEHAVIOR_RE = re.compile(r"(?<![A-Za-z0-9])(SHALL|MUST)(?![A-Za-z0-9])")
_WHEN_RE = re.compile(r"(?<![A-Za-z0-9])WHEN(?![A-Za-z0-9])")
_THEN_RE = re.compile(r"(?<![A-Za-z0-9])THEN(?![A-Za-z0-9])")
_DISPOSITION_RE = re.compile(r"^no new behavioral requirements\b", re.IGNORECASE)


@dataclass(frozen=True)
class SectionBody:
    """The content lines of a `## <slug>` section, with code blocks removed."""

    line: int
    lines: tuple[tuple[int, str], ...]
    """`(line number, text)` for every line under the heading that is no code."""


def extract_section(
    layout: Layout, slug: str, *, skip_comments: bool = False
) -> SectionBody | None:
    """Collect the lines belonging to the level-2 section of a doc body whose heading's
    rendered text slugs to `slug`.

    A section begins at a heading CommonMark reads and ends at the next heading of level 1
    or 2, and code blocks, fenced or indented, are dropped, so quoted grammar never contributes headings,
    ids, or keywords. A repeated heading of that name continues the section. With
    `skip_comments`, a line that holds nothing but HTML comments is dropped as well: what a
    scaffold's example comment shows is not declared by the doc.
    """
    named = layout.sections_named(slug)
    if not named:
        return None
    lines: list[tuple[int, str]] = []
    for section in named:
        for lineno in range(section.first, section.last + 1):
            line = layout.lines[lineno - 1]
            if layout.is_code(lineno):
                continue
            if (
                skip_comments
                and lineno in layout.commented_lines
                and line.strip()
                and not layout.without_comments(lineno).strip()
            ):
                continue
            lines.append((lineno, line))
    return SectionBody(line=named[0].heading.line, lines=tuple(lines))


def _heading_title(layout: Layout, lineno: int, level: int, prefix: str) -> str | None:
    """What follows `prefix` in the heading of `level` that starts on `lineno`, or None when
    the line is no such heading or nothing follows."""
    heading = layout.heading_at(lineno)
    if heading is None or heading.line != lineno or heading.level != level:
        return None
    if not heading.text.startswith(prefix):
        return None
    return heading.text[len(prefix) :].strip() or None


def parse_requirements(layout: Layout) -> RequirementsSection | None:
    """Parse the `## Requirements` section of a doc body, if present.

    Fence-aware: fenced code blocks never contribute headings,
    ids, or keywords, so an RFC can *quote* requirement grammar without
    declaring requirements.
    """
    section = extract_section(layout, "requirements", skip_comments=True)
    if section is None:
        return None

    disposition: str | None = None
    requirements: list[Requirement] = []

    current_req: _RequirementDraft | None = None
    current_scenario: _ScenarioDraft | None = None

    def close_scenario() -> None:
        nonlocal current_scenario
        if current_scenario is not None and current_req is not None:
            current_req.scenarios.append(current_scenario.build())
        current_scenario = None

    def close_requirement() -> None:
        nonlocal current_req
        close_scenario()
        if current_req is not None:
            requirements.append(current_req.build())
        current_req = None

    for lineno, line in section.lines:
        req_title = _heading_title(layout, lineno, 3, _REQUIREMENT_PREFIX)
        if req_title is not None:
            close_requirement()
            current_req = _RequirementDraft(req_title, lineno)
            continue

        scenario_name = _heading_title(layout, lineno, 4, _SCENARIO_PREFIX)
        if scenario_name is not None:
            close_scenario()
            current_scenario = _ScenarioDraft(scenario_name, lineno)
            continue

        # Checked before the requirement/scenario branches consume the line: a
        # disposition appended after the blocks is the contradiction to report.
        if disposition is None and _DISPOSITION_RE.match(line.strip()):
            disposition = line.strip()
            continue

        if current_scenario is not None:
            plain = line.replace("*", "")
            if _WHEN_RE.search(plain):
                current_scenario.has_when = True
            if _THEN_RE.search(plain):
                current_scenario.has_then = True
            continue

        if current_req is not None:
            id_match = _ID_LINE_RE.match(line)
            if id_match is not None and current_req.req_id is None:
                current_req.req_id = id_match.group("id")
                continue
            provenance_match = _PROVENANCE_LINE_RE.match(line)
            if provenance_match is not None and current_req.provenance is None:
                current_req.provenance = provenance_match.group("value")
                continue
            current_req.text_lines.append(line)

    close_requirement()

    return RequirementsSection(
        line=section.line,
        disposition=disposition,
        requirements=tuple(requirements),
    )


@dataclass(frozen=True)
class Task:
    """One `## Tasks` list item: `` - [x] `T1` text (req: id) ``, the box optional."""

    task_id: str
    line: int
    text: str
    req_ref: str | None
    component_ref: str | None
    done: bool | None = None
    """True for `[x]` or `[X]`, False for `[ ]`, None when the item has no box."""

    @property
    def is_open(self) -> bool:
        """Whether the task is not ticked done; one with no box counts as open."""
        return self.done is not True


@dataclass(frozen=True)
class MalformedTask:
    """A `## Tasks` bullet that does not parse as a task.

    Recorded rather than dropped: a task list that silently loses items is
    indistinguishable from a plan that was never written.
    """

    line: int
    text: str
    reason: str
    """missing-id | multiple-references | misplaced-reference | empty-reference"""


@dataclass(frozen=True)
class TasksSection:
    """The parsed `## Tasks` section of one doc."""

    line: int
    tasks: tuple[Task, ...]
    malformed: tuple[MalformedTask, ...]

    @property
    def tracked(self) -> bool:
        """Whether at least one task carries a checkbox."""
        return any(task.done is not None for task in self.tasks)

    @property
    def done_count(self) -> int:
        """The tasks ticked done; a task with no box counts as open."""
        return sum(1 for task in self.tasks if not task.is_open)

    @property
    def all_done(self) -> bool:
        """Whether there is a task, no item failed to parse, and every task is ticked."""
        return bool(self.tasks) and not self.malformed and self.done_count == len(self.tasks)


_TASK_BULLET_RE = re.compile(r"^[-*+]\s+(?P<body>\S.*?)\s*$")
_TASK_BOX_RE = re.compile(r"^\[(?P<mark>[ xX])\]\s+(?P<rest>.*)$")
_TASK_ID_RE = re.compile(r"^`(?P<id>[^`]+)`\s*(?P<rest>.*)$")
_TASK_REF_RE = re.compile(r"\((?P<kind>req|component):\s*(?P<value>[^)]*?)\s*\)")


def _parse_task_bullet(body: str, lineno: int) -> Task | MalformedTask:
    box = _TASK_BOX_RE.match(body)
    done = None if box is None else box.group("mark") != " "
    id_match = _TASK_ID_RE.match(body if box is None else box.group("rest"))
    if id_match is None:
        return MalformedTask(line=lineno, text=body, reason="missing-id")

    task_id = id_match.group("id").strip()
    rest = id_match.group("rest")
    refs = list(_TASK_REF_RE.finditer(rest))
    if len(refs) > 1:
        return MalformedTask(line=lineno, text=body, reason="multiple-references")
    if not refs:
        return Task(
            task_id=task_id,
            line=lineno,
            text=rest.strip(),
            req_ref=None,
            component_ref=None,
            done=done,
        )

    ref = refs[0]
    if rest[ref.end() :].strip():
        return MalformedTask(line=lineno, text=body, reason="misplaced-reference")
    value = ref.group("value").strip()
    if not value:
        return MalformedTask(line=lineno, text=body, reason="empty-reference")
    is_req = ref.group("kind") == "req"
    return Task(
        task_id=task_id,
        line=lineno,
        text=rest[: ref.start()].strip(),
        req_ref=value if is_req else None,
        component_ref=None if is_req else value,
        done=done,
    )


def parse_tasks(layout: Layout) -> TasksSection | None:
    """Parse the `## Tasks` section of a doc body, if present.

    Returns None when the doc has no section. Bullets that do not match the
    task grammar are kept as `malformed` so the grammar check can report them
    instead of the plan quietly shrinking.
    """
    section = extract_section(layout, "tasks", skip_comments=True)
    if section is None:
        return None

    tasks: list[Task] = []
    malformed: list[MalformedTask] = []
    for lineno, line in section.lines:
        bullet = _TASK_BULLET_RE.match(line)
        if bullet is None:
            continue
        parsed = _parse_task_bullet(bullet.group("body"), lineno)
        if isinstance(parsed, Task):
            tasks.append(parsed)
        else:
            malformed.append(parsed)

    return TasksSection(line=section.line, tasks=tuple(tasks), malformed=tuple(malformed))


def build_tasks(nodes: dict[str, DocNode]) -> dict[str, TasksSection]:
    """Parse the `## Tasks` section of every doc that has one."""
    out: dict[str, TasksSection] = {}
    for doc_id, node in nodes.items():
        section = parse_tasks(node.layout)
        if section is not None:
            out[doc_id] = section
    return out


def build_requirements(nodes: dict[str, DocNode]) -> dict[str, RequirementsSection]:
    """Parse the `## Requirements` section of every doc that has one."""
    out: dict[str, RequirementsSection] = {}
    for doc_id, node in nodes.items():
        section = parse_requirements(node.layout)
        if section is not None:
            out[doc_id] = section
    return out


def _rendered_text(children: list[Token]) -> str:
    """What a reader sees of inline markdown: its text, code and image descriptions, no markup."""
    parts: list[str] = []
    for child in children:
        if child.type in ("text", "code_inline"):
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append(" ")
        elif child.type == "image":
            parts.append(_rendered_text(child.children or []))
    return "".join(parts)


def prose_of(tokens: list[Token]) -> list[str]:
    """The prose of a parsed body as a reader sees it, one string for each paragraph, heading,
    list item, quote and table cell, the row of dashes under a table's header giving none: its
    text, its code spans and the descriptions of its images. A code
    block, a comment, the lines of a raw HTML block and a link's destination are not prose
    and are left out. A URL written out, bare or as an autolink, is text."""
    return [_rendered_text(token.children or []) for token in tokens if token.type == "inline"]


def headings_of(tokens: list[Token]) -> list[Heading]:
    """Every heading in a parsed body, in reading order.

    A heading's anchor is GitHub's: the slug of the text a reader sees, then `-1`, `-2` and so
    on when the slug (or the numbered form of an earlier one) is already taken in the body.
    """
    out: list[Heading] = []
    taken: dict[str, int] = {}
    for index, token in enumerate(tokens[:-1]):
        # The next inline token holds the heading text.
        if token.type == "heading_open" and tokens[index + 1].type == "inline":
            inline = tokens[index + 1]
            level = int(token.tag[1:]) if token.tag.startswith("h") else 0
            line = (token.map[0] + 1) if token.map else 0
            slug = slugify(_rendered_text(inline.children or []))
            anchor = slug
            while anchor in taken:
                taken[slug] += 1
                anchor = f"{slug}-{taken[slug]}"
            taken[anchor] = 0
            out.append(
                Heading(level=level, text=inline.content, slug=slug, line=line, anchor=anchor)
            )
    return out


def build_headings(nodes: dict[str, DocNode]) -> dict[str, list[Heading]]:
    return {doc_id: headings_of(node.tokens) for doc_id, node in nodes.items()}


def body_lines(body: str) -> list[str]:
    """The lines of a body as the Markdown parser numbers them: one ends at a line feed or
    a carriage return and nowhere else, so a heading's `line` indexes this list. A body that
    ends at a line break has no line after it."""
    lines = _NEWLINE_RE.split(body)
    return lines[:-1] if lines[-1] == "" else lines


def line_starts(text: str) -> list[int]:
    """The offset in `text` at which each of its lines starts, numbered as `body_lines`
    numbers them; one more entry follows when the text ends at a line break."""
    return [0, *(match.end() for match in _NEWLINE_RE.finditer(text))]


def section_end(headings: list[Heading], index: int, last: int) -> int:
    """The index of the line after the section of `headings[index]`: where the next heading
    of its level or a higher one starts, or `last` when none follows."""
    level = headings[index].level
    return next((h.line - 1 for h in headings[index + 1 :] if h.level <= level), last)
