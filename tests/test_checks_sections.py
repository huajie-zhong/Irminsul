"""Tests for the section reader `adr-structure` and `rfc-structure` share."""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul.checks.sections import RequiredSection, changes_items, section_gaps
from irminsul.markdown_layout import layout_of

from .conftest import load_graph, write_config, write_doc

_REQUIRED = (
    RequiredSection("summary", "Summary", substantive=True),
    RequiredSection("problem", "Problem"),
)


def _gaps(tmp_path: Path, body: str) -> list[tuple[str, str, int | None]]:
    repo = tmp_path / "r"
    write_config(repo)
    write_doc(repo, "docs/rfcs/pick.md", doc_id="pick", body=body)
    graph = load_graph(repo)
    node = graph.nodes["pick"]
    return [(gap.section.slug, gap.kind, gap.line) for gap in section_gaps(node, _REQUIRED)]


def test_each_required_section_present_once_has_no_gap(tmp_path: Path) -> None:
    assert _gaps(tmp_path, "## Summary\n\nSays it.\n\n## Problem\n") == []


def test_an_absent_section_is_missing(tmp_path: Path) -> None:
    assert _gaps(tmp_path, "## Summary\n\nSays it.\n") == [("problem", "missing", None)]


def test_a_repeated_section_is_a_duplicate_at_its_second_heading(tmp_path: Path) -> None:
    gaps = _gaps(tmp_path, "## Summary\n\nSays it.\n\n## Problem\n\n## Problem\n")

    assert [(slug, kind) for slug, kind, _ in gaps] == [("problem", "duplicate")]
    assert gaps[0][2] is not None


def test_only_a_substantive_section_must_say_something(tmp_path: Path) -> None:
    body = "## Summary\n\n<!-- the gain -->\n\n## Problem\n\n<!-- the example -->\n"
    gaps = _gaps(tmp_path, body)

    assert [(slug, kind) for slug, kind, _ in gaps] == [("summary", "empty")]
    assert gaps[0][2] is not None


def test_a_marked_placeholder_is_not_substance(tmp_path: Path) -> None:
    body = "## Summary\n\nWhat changes. <!-- irminsul:placeholder -->\n\n## Problem\n"

    assert [(slug, kind) for slug, kind, _ in _gaps(tmp_path, body)] == [("summary", "empty")]


def test_a_heading_in_a_fence_is_not_a_section(tmp_path: Path) -> None:
    body = "```\n## Summary\n```\n\n## Problem\n"

    assert [(slug, kind) for slug, kind, _ in _gaps(tmp_path, body)] == [("summary", "missing")]


def test_changes_items_are_the_entries_of_a_list_in_the_section() -> None:
    body = (
        "## Changes\n\n- 2024-01-02: One\n  wraps.\n  - 2024-01-09: nested\n\n"
        "1. 2024-01-03: Two.\n\n> - 2024-01-04: quoted\n\n- 2024-13-45: no day\n"
    )

    items = changes_items(layout_of(body))

    assert [(i.first, i.last, str(i.date), i.text) for i in items] == [
        (3, 5, "2024-01-02", "2024-01-02: One\nwraps.\n- 2024-01-09: nested"),
        (7, 7, "2024-01-03", "2024-01-03: Two."),
        (11, 11, "None", "2024-13-45: no day"),
    ]
    assert not any(item.blank for item in items)


@pytest.mark.parametrize(
    "item",
    [
        "- 2024-01-02:",
        "- 2024-01-02: ...",
        "- 2024-01-02: \u2014",
        "- 2024-01-02: <!-- say\n  what -->",
        "1. 2024-01-02",
        "-",
    ],
    ids=["date", "dots", "dash", "comment", "numbered", "nothing"],
)
def test_an_item_that_says_nothing_beyond_its_day_is_blank(item: str) -> None:
    [found] = changes_items(layout_of(f"## Changes\n\n{item}\n"))

    assert found.blank


@pytest.mark.parametrize("said", ["\u6539", "5", "[x](a.md)", "\n  - One."])
def test_an_item_that_holds_a_letter_or_a_digit_after_its_day_is_not_blank(said: str) -> None:
    [found] = changes_items(layout_of(f"## Changes\n\n- 2024-01-02: {said}\n"))

    assert not found.blank
