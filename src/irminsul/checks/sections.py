"""The level-2 sections of a record's body, read once for whoever asks about them.

`adr-structure` and `rfc-structure` each list the sections their record needs, and this module
answers the same three questions of either list: which is absent, which is repeated, and which
holds nothing. A decision record's optional `## Changes` is read here too, item by item, for
`adr-structure`, which judges its shape, and `diff-integrity`, which compares its items with
the merge base's.
"""

from __future__ import annotations

import datetime as _dt
import re
import textwrap
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from irminsul.docgraph import DocNode
from irminsul.docgraph_index import extract_section
from irminsul.init.placeholders import placeholder_lines
from irminsul.markdown_layout import Layout

_MARKDOWN_DECORATION_RE = re.compile(r"[\s`*_>#.\-:;!?]+")

CHANGES_SLUG = "changes"
_DAY = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
_OPENING_DATE_RE = re.compile(rf"({_DAY}):")
_OPENING_DAY_RE = re.compile(rf"^{_DAY}:?\s*")


@dataclass(frozen=True)
class RequiredSection:
    slug: str
    """The heading's slug, which is how a heading is matched whatever its case."""
    title: str
    """The heading text a finding names."""
    substantive: bool = False
    """Whether the section must say something beyond comments and marked prompts."""


@dataclass(frozen=True)
class SectionGap:
    section: RequiredSection
    kind: Literal["missing", "duplicate", "empty"]
    line: int | None
    """The body line of the heading at fault: the second of a duplicate, the first of an
    empty one, and none for a section that is absent."""


def section_gaps(node: DocNode, required: Sequence[RequiredSection]) -> list[SectionGap]:
    """What `node`'s body lacks of `required`, in the order `required` lists the sections.

    Only a heading of level 2 that begins a section counts, so a heading in a fence, a comment
    or a block quote satisfies nothing.
    """
    headings = node.layout.section_headings
    gaps: list[SectionGap] = []
    for section in required:
        matches = [h for h in headings if h.level == 2 and h.slug == section.slug]
        if not matches:
            gaps.append(SectionGap(section, "missing", None))
        elif len(matches) > 1:
            gaps.append(SectionGap(section, "duplicate", matches[1].line))
        if matches and section.substantive and not _has_substance(node, section.slug):
            gaps.append(SectionGap(section, "empty", matches[0].line))
    return gaps


def _has_substance(node: DocNode, slug: str) -> bool:
    """Whether the section says anything beyond comments and marked prompts.

    What the words say is the reader's to judge: a prompt counts as one only when the
    template that wrote it marked it.
    """
    layout = node.layout
    section = extract_section(layout, slug)
    if section is None:
        return False
    covered = set(placeholder_lines(layout))
    said = "\n".join(
        layout.without_comments(number) for number, _ in section.lines if number not in covered
    )
    return _says_something(said)


def _says_something(text: str) -> bool:
    return bool(_MARKDOWN_DECORATION_RE.sub(" ", text).strip())


@dataclass(frozen=True)
class ChangesItem:
    """One item of a decision record's `## Changes`: what changed in its Decision, and when."""

    first: int
    last: int
    """The body lines the item takes, a blank line after it left out."""
    date: _dt.date | None
    """The day it opens with, `YYYY-MM-DD:`, or None where it opens with no such day."""
    text: str
    """Its source, a wrapped item's every line, without the list marker and the indent its
    further lines share."""
    blank: bool
    """Whether it holds nothing beyond the day it opens with, comments and punctuation."""


def changes_items(layout: Layout) -> list[ChangesItem]:
    """The items of a record's `## Changes`, in the order they stand.

    An item is a list item of a list that stands in the section itself, so an entry of a list
    nested in an item, or of one in a block quote, is none. Where a record holds the section
    twice, the items of both are read.
    """
    sections = layout.sections_named(CHANGES_SLUG)
    out: list[ChangesItem] = []
    for token in layout.tokens:
        if token.type != "list_item_open" or token.level != 1 or token.map is None:
            continue
        first, last = token.map[0] + 1, token.map[1]
        if not any(section.first <= first <= section.last for section in sections):
            continue
        while last > first and not layout.lines[last - 1].strip():
            last -= 1
        marker = f"{token.info}{token.markup}"
        text = _without_marker(layout.lines[first - 1 : last], marker)
        said = _without_marker(
            [layout.without_comments(number) for number in range(first, last + 1)], marker
        )
        blank = not _says_something(without_opening_day(said))
        out.append(ChangesItem(first, last, _opening_date(text), text, blank))
    return out


def _without_marker(lines: Sequence[str], marker: str) -> str:
    head, _, rest = "\n".join(lines).lstrip().removeprefix(marker).partition("\n")
    return f"{head.strip()}\n{textwrap.dedent(rest)}".strip()


def without_opening_day(words: str) -> str:
    """`words` without the `YYYY-MM-DD` they open with, its colon included, whether or not
    that day exists. What opens with none is returned as it is."""
    return _OPENING_DAY_RE.sub("", words)


def _opening_date(text: str) -> _dt.date | None:
    match = _OPENING_DATE_RE.match(text)
    if match is None:
        return None
    try:
        return _dt.date.fromisoformat(match[1])
    except ValueError:
        return None
