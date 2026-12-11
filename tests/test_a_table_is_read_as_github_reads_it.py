"""A GitHub table is a table: each cell is prose of its own, and a code span or a comment in a
cell is placed where the cell holds it, whatever else the row holds.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul.anchors import Anchor, parse_anchors, pin_of, resolve, without_anchor_pins
from irminsul.docgraph_index import links_of, parse_markdown, prose_of
from irminsul.markdown_layout import FileBody, Layout, layout_of

from .conftest import invoke, load_graph, write, write_config


def _at(text: str, layout: Layout) -> list[str]:
    items = (*layout.code_spans, *layout.comments)
    return [text[slice(*layout.offsets(item))] for item in items]


def test_each_cell_of_a_table_is_prose_of_its_own_and_the_row_of_dashes_is_none() -> None:
    text = "| Name | Role |\n| --- | :-: |\n| ada | writes `docs` |\n| bo | reads |\n"

    assert prose_of(parse_markdown(text)) == [
        "Name",
        "Role",
        "ada",
        "writes docs",
        "bo",
        "reads",
    ]


def test_a_table_is_prose_of_each_cell_inside_a_list_item_and_a_quote() -> None:
    text = "> - | a | b |\n>   | - | - |\n>   | c | d |\n"

    assert prose_of(parse_markdown(text)) == ["a", "b", "c", "d"]


def test_a_link_in_a_cell_is_reported_on_its_row() -> None:
    text = "| a | b |\n| - | - |\n| x | [y](gone.md) |\n"

    assert [(link.href, link.line) for link in links_of(parse_markdown(text))] == [("gone.md", 3)]


def test_two_equal_spans_of_one_row_are_each_at_their_own_place() -> None:
    text = "| a | b |\n| - | - |\n| `x` | `x` |\n"
    layout = layout_of(text)

    assert [(item.column, item.end_column) for item in layout.code_spans] == [(2, 5), (8, 11)]
    assert _at(text, layout) == ["`x`", "`x`"]
    assert len({layout.offsets(item) for item in layout.code_spans}) == 2


def test_two_equal_comments_of_one_row_are_each_at_their_own_place() -> None:
    text = "| a | b |\n| - | - |\n| <!-- c --> | <!-- c --> |\n"
    layout = layout_of(text)

    assert [(item.column, item.end_column) for item in layout.comments] == [(2, 12), (15, 25)]
    assert _at(text, layout) == ["<!-- c -->", "<!-- c -->"]


def test_a_cell_the_row_repeats_is_found_by_its_number_not_by_its_text() -> None:
    text = "| `x` | `x` | `x` |\n| - | - | - |\n| `x` | `x` | `x` |\n"
    layout = layout_of(text)

    assert [(item.line, item.column) for item in layout.code_spans] == [
        (1, 2),
        (1, 8),
        (1, 14),
        (3, 2),
        (3, 8),
        (3, 14),
    ]


def test_escaped_pipes_in_an_earlier_cell_do_not_move_a_later_span_off_its_source() -> None:
    text = "| a | b |\n| - | - |\n| p \\| q \\| r | `x` |\n"
    layout = layout_of(text)

    [span] = layout.code_spans
    assert (span.column, _at(text, layout)) == (16, ["`x`"])


def test_a_span_that_holds_an_escaped_pipe_reads_it_as_a_pipe_and_ends_after_its_backslash() -> (
    None
):
    text = "| a | b |\n| - | - |\n| `p\\|q` | `x` |\n"
    layout = layout_of(text)

    first, second = layout.code_spans
    assert (first.text, first.column, first.end_column) == ("p|q", 2, 8)
    assert _at(text, layout) == ["`p\\|q`", "`x`"]
    assert (second.column, second.end_column) == (11, 14)


def test_a_pipe_that_is_not_escaped_ends_the_cell_even_inside_backticks() -> None:
    layout = layout_of("| a | b | c |\n| - | - | - |\n| `p|q` | `x` | y |\n")

    assert [item.text for item in layout.code_spans] == ["x"]


def test_a_comment_that_holds_an_escaped_pipe_is_left_out_not_placed_on_other_text() -> None:
    text = "| a | b |\n| - | - |\n| <!-- p \\| q --> | `x` |\n"
    layout = layout_of(text)

    assert layout.comments == ()
    assert _at(text, layout) == ["`x`"]


def test_a_row_without_outer_pipes_and_one_with_colons_are_placed_as_well() -> None:
    bare = "a | b\n--- | ---\n`x` | `y`\n"
    aligned = "| a | b | c |\n|:--|:-:|--:|\n| `l` | `m` | `r` |\n"

    assert _at(bare, layout_of(bare)) == ["`x`", "`y`"]
    assert _at(aligned, layout_of(aligned)) == ["`l`", "`m`", "`r`"]


def test_a_cell_is_placed_in_a_file_whose_lines_end_in_a_carriage_return() -> None:
    text = "| a | b |\r\n| - | - |\r\n| `x` | <!-- c --> |\r\n"
    layout = layout_of(text)

    assert _at(text, layout) == ["`x`", "<!-- c -->"]


def test_a_table_in_a_list_item_and_in_a_quote_is_placed_after_the_container_markers() -> None:
    listed = "- item\n\n  | a | b |\n  | - | - |\n  | `x` | `x` |\n"
    quoted = "> - | a | b |\n>   | - | - |\n>   | `x` | `x` |\n"

    assert _at(listed, layout_of(listed)) == ["`x`", "`x`"]
    assert _at(quoted, layout_of(quoted)) == ["`x`", "`x`"]
    assert [item.column for item in layout_of(listed).code_spans] == [4, 10]
    assert [item.column for item in layout_of(quoted).code_spans] == [6, 12]


def _doc_repo(tmp_path: Path, body: str) -> Path:
    repo = tmp_path / "table"
    write_config(repo, project_name="table", source_roots=["src"])
    write(repo, "src/mod.py", "def alpha():\n    return 1\n")
    text = "---\nid: c\ntitle: C\nstatus: stable\ndescribes: [src/mod.py]\n---\n\n# C\n\n" + body
    path = repo / "docs" / "components" / "c.md"
    path.parent.mkdir(parents=True)
    path.write_bytes(text.encode("utf-8"))
    return repo


def test_a_re_pin_writes_each_of_two_identical_anchors_of_one_row_in_its_own_cell(
    tmp_path: Path,
) -> None:
    marker = "<!-- anchor: src/mod.py#alpha -->"
    repo = _doc_repo(tmp_path, f"| one | two |\n| --- | --- |\n| {marker} | {marker} |\n")
    anchor = Anchor(line=0, raw="", path="src/mod.py", symbol="alpha", pinned=None)
    pin = pin_of(resolve(repo, anchor))
    assert pin is not None
    pinned = f"<!-- anchor: src/mod.py#alpha @{pin} -->"

    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "c")

    text = (repo / "docs" / "components" / "c.md").read_text(encoding="utf-8")
    assert code == 0, output
    assert "re-pinned 2 anchor(s)" in output
    assert text.endswith(f"| one | two |\n| --- | --- |\n| {pinned} | {pinned} |\n")
    assert load_graph(repo).parse_failures == []


def test_a_re_pin_leaves_a_marker_whose_place_another_edit_already_covers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    one = "<!-- anchor: src/mod.py#alpha @sha256:1 -->"
    two = "<!-- anchor: src/mod.py#alpha @sha256:2 -->"
    text = f"{one}\n\n{two}\n"
    first = layout_of(text).comments[0]

    def always_the_first(self: FileBody, item: object) -> tuple[int, int]:
        return self.layout.offsets(first)

    monkeypatch.setattr(FileBody, "offsets", always_the_first)

    assert without_anchor_pins(text) == (f"anchor src/mod.py#alpha\n\n{two}\n")
    assert [a.pinned for a in parse_anchors(layout_of(text))] == ["1", "2"]
