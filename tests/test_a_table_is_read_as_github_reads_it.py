"""A GitHub table is a table: each cell is prose of its own, and a code span or a comment in a
cell is placed where the cell holds it, whatever else the row holds.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul import markdown_layout
from irminsul.anchors import Anchor, pin_of, resolve, without_anchor_pins
from irminsul.docgraph_index import links_of, parse_markdown, prose_of
from irminsul.markdown_layout import FileBody, InlineItem, Layout, layout_of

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


@pytest.mark.parametrize(
    "text",
    [
        "| Usage |\n---\n\nbody\n\n## Next\n",
        "Usage |\n---\n\nbody\n\n## Next\n",
        "| Usage |\n   ---\t\n\nbody\n\n## Next\n",
    ],
)
def test_a_header_row_over_a_line_of_dashes_is_a_heading_whose_section_is_read(text: str) -> None:
    layout = layout_of(text)

    first, _ = layout.sections
    assert (first.heading.level, first.heading.text.endswith("Usage |")) == (2, True)
    assert layout.kinds[:2] == ("heading", "heading")
    assert layout.section_lines(lambda heading: heading.slug == first.heading.slug) == [
        "",
        "body",
        "",
    ]


@pytest.mark.parametrize(
    "text",
    [
        "| a |\n| --- |\n| b |\n",
        "| a |\n:---\n| b |\n",
        "a | b\n--- | ---\nc | d\n",
        "| a |\n|---|\n| b |\n",
    ],
)
def test_a_delimiter_row_that_is_no_setext_underline_still_makes_a_table(text: str) -> None:
    assert set(layout_of(text).kinds) == {"table"}
    assert layout_of(text).sections == ()


def test_a_span_in_the_header_row_of_a_table_opening_a_list_item_is_placed_after_its_marker() -> (
    None
):
    text = "- | `x` |\n  | - |\n  | `y` |\n"

    assert [(item.line, item.column) for item in layout_of(text).code_spans] == [(1, 4), (3, 4)]
    assert _at(text, layout_of(text)) == ["`x`", "`y`"]


@pytest.mark.parametrize("edge", ["\x85", "\x1c", "\x1f"])
def test_a_row_that_starts_with_a_character_the_parser_and_python_trim_differently_is_never_misplaced(
    edge: str,
) -> None:
    text = f"| a | b |\n| - | - |\n{edge}| `x` | `x` |\n"
    layout = layout_of(text)

    assert [item.column for item in layout.code_spans] in ([], [3], [3, 9])


def test_a_row_whose_split_disagrees_with_an_earlier_cell_places_no_later_cell(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The cell's own text is found where the split puts it, but the cell before it is not what
    the parser read, so the numbers are off and nothing in the row is placed."""
    real = markdown_layout.escapedSplit

    def shifted(row: str) -> list[str]:
        cells = real(row)
        return [cells[0], " b ", *cells[2:]]

    monkeypatch.setattr(markdown_layout, "escapedSplit", shifted)

    layout = layout_of("| a | b |\n| - | - |\n| `x` | `x` |\n")

    assert layout.code_spans == ()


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


def _every_marker_at_the_first_one(monkeypatch: pytest.MonkeyPatch) -> None:
    placed = FileBody.offsets

    def always_the_first(self: FileBody, item: InlineItem) -> tuple[int, int]:
        return placed(self, self.layout.comments[0])

    monkeypatch.setattr(FileBody, "offsets", always_the_first)


def test_a_re_pin_leaves_a_marker_whose_place_another_edit_already_covers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    one = "<!-- anchor: src/mod.py#alpha @sha256:1 -->"
    two = "<!-- anchor: src/mod.py#alpha @sha256:2 -->"
    text = f"{one}\n\n{two}\n"
    _every_marker_at_the_first_one(monkeypatch)

    assert without_anchor_pins(text) == (f"anchor src/mod.py#alpha\n\n{two}\n")


def test_a_re_pin_counts_and_names_only_what_it_wrote(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = "<!-- anchor: src/mod.py#alpha -->"
    repo = _doc_repo(tmp_path, f"{marker}\n\nA second paragraph.\n{marker}\n")
    path = repo / "docs" / "components" / "c.md"
    second = [n for n, line in enumerate(path.read_text("utf-8").split("\n"), 1) if line == marker][
        1
    ]
    _every_marker_at_the_first_one(monkeypatch)

    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "c")

    assert code == 0, output
    assert "re-pinned 1 anchor(s)" in output
    assert (
        f"not written, another edit covers its place: anchor src/mod.py#alpha on line {second}\n"
        in (output)
    )
    assert path.read_text(encoding="utf-8").count("@sha256:") == 1
