"""The layout a text's one parse gives: its lines, code spans, comments, headings and sections.

`PROBES` holds small Markdown files, each a text the parser reads in a way a line-by-line
reader gets wrong, and `GOLDEN` what the layout reads of each, so that a version of
`markdown-it-py` that reads one differently fails the test of that file. Run this file as a
script with `--write` to write `GOLDEN` again once the diff is read and right.
"""

from __future__ import annotations

import json
import re
import sys
from itertools import pairwise
from pathlib import Path

import pytest
from markdown_it.token import Token

from irminsul.markdown_layout import InlineItem, Layout, file_body, layout_of

PROBES = Path(__file__).resolve().parent / "fixtures" / "markdown"
GOLDEN = PROBES / "layout.golden.txt"
NAMES = sorted(path.stem for path in PROBES.glob("*.md"))


def _probe(name: str) -> str:
    return (PROBES / f"{name}.md").read_bytes().decode("utf-8")


def _where(item: InlineItem) -> str:
    return f"{item.line}:{item.column}-{item.end_line}:{item.end_column}"


def _quoted(text: str) -> str:
    return json.dumps(text)


def _render(layout: Layout) -> str:
    rows = [f"kinds: {' '.join(layout.kinds)}"]
    for block in layout.code_blocks:
        what = (
            f"fenced info={_quoted(block.info)} closed={block.closed}"
            if block.fenced
            else "indented"
        )
        rows.append(f"code-block: {block.first}-{block.last} {what}")
    rows += [f"span: {_where(item)} {_quoted(item.text)}" for item in layout.code_spans]
    rows += [f"comment: {_where(item)} {_quoted(item.text)}" for item in layout.comments]
    rows += [f"comment-span: {_where(item)} {_quoted(item.text)}" for item in layout.comment_spans]
    rows += [
        f"definition: {d.first}-{d.last} {_quoted(d.label)} href={_quoted(d.href)}"
        f" title={_quoted(d.title)}{' duplicate' if d.duplicate else ''}"
        for d in layout.definitions
    ]
    rows += [
        f"heading: line {s.heading.line} level {s.heading.level} {_quoted(s.heading.text)}"
        f" slug={_quoted(s.heading.slug)} anchor={_quoted(s.heading.anchor)}"
        f" section {s.first}-{s.last}"
        for s in layout.sections
    ]
    return "\n".join(rows)


def _golden_text() -> str:
    return "".join(f"== {name}\n{_render(layout_of(_probe(name)))}\n" for name in NAMES)


def _golden() -> dict[str, str]:
    text = GOLDEN.read_text(encoding="utf-8")
    parts = re.split(r"^== (.+)\n", text, flags=re.MULTILINE)
    return {parts[i]: parts[i + 1].rstrip("\n") for i in range(1, len(parts), 2)}


def _source_of(layout: Layout, item: InlineItem) -> str:
    """The source from an item's start to its end, a container's markers taken off the
    lines after the first."""
    lines = layout.lines
    if item.line == item.end_line:
        return lines[item.line - 1][item.column : item.end_column]
    middle = [re.sub(r"^[\s>]*", "", line) for line in lines[item.line : item.end_line - 1]]
    last = re.sub(r"^[\s>]*", "", lines[item.end_line - 1][: item.end_column])
    return "\n".join([lines[item.line - 1][item.column :], *middle, last])


def _words(text: str) -> str:
    return " ".join(text.split())


def _cell_text(layout: Layout, item: InlineItem, source: str) -> str:
    """What a cell of a table reads of its source: a `\\|` is a `|`, as GitHub reads it."""
    return source.replace("\\|", "|") if layout.kind_of(item.line) == "table" else source


def test_the_golden_record_holds_every_probe_and_no_other() -> None:
    assert len(NAMES) >= 100
    assert list(_golden()) == NAMES


@pytest.mark.parametrize("name", NAMES)
def test_the_layout_reads_a_probe_as_pinned(name: str) -> None:
    """A parser that reads a probe differently fails here, naming the probe."""
    assert _render(layout_of(_probe(name))) == _golden()[name], (
        "the layout of this probe changed; if the new reading is right, run"
        " `py -3.12 tests/test_markdown_layout.py --write` and read the diff"
    )


def _the_known_miss(name: str) -> object:
    if name == "p07_nbsp_first_line_of_a_paragraph":
        return pytest.param(
            name,
            marks=pytest.mark.xfail(
                strict=True,
                reason="BACKLOG.md a-block-whose-first-line-holds-only-a-no-break-space",
            ),
        )
    return name


@pytest.mark.parametrize("name", [_the_known_miss(name) for name in NAMES])
def test_an_item_the_layout_locates_is_the_source_at_that_place(name: str) -> None:
    layout = layout_of(_probe(name))
    for item in layout.code_spans:
        source = _cell_text(layout, item, _source_of(layout, item))
        found = re.fullmatch(r"(`+)(.*)\1", source, re.DOTALL)
        assert found is not None, (name, item)
        assert _words(found.group(2)) == _words(item.text), (name, item)
    for item in layout.comments:
        source = _source_of(layout, item)
        assert source.startswith("<!--"), (name, item)
        assert _words(source) == _words(item.text), (name, item)
    for item in layout.comment_spans:
        found = re.fullmatch(r"(`+)(.*)\1", _source_of(layout, item), re.DOTALL)
        assert found is not None, (name, item)
        assert _words(found.group(2)) == _words(item.text), (name, item)


def _code_inlines_in(tokens: list[Token]) -> int:
    return sum(
        (token.type == "code_inline") + _code_inlines_in(token.children or []) for token in tokens
    )


@pytest.mark.parametrize("name", NAMES)
def test_every_code_span_the_parse_finds_is_placed_and_no_two_items_share_a_place(
    name: str,
) -> None:
    layout = layout_of(_probe(name))
    places = sorted(layout.offsets(item) for item in (*layout.code_spans, *layout.comments))

    assert len(layout.code_spans) == _code_inlines_in(layout.tokens), name
    for (_, earlier_end), (later_start, _) in pairwise(places):
        assert earlier_end <= later_start, name


def test_the_probes_hold_every_shape_that_broke_a_reader_of_paragraphs() -> None:
    """Each shape is followed by a real code span the layout must still find."""
    for name in (
        "s01_escaped_backtick_then_span",
        "s02_unclosed_double_backtick_then_span",
        "s03_quote_of_two_paragraphs",
        "s04a_heading_underlined_with_equals",
        "s04b_heading_underlined_with_dashes",
        "s05_thematic_break",
        "s06_html_block",
        "s07_multi_line_comment_with_stray_backtick",
    ):
        assert [item.text for item in layout_of(_probe(name)).code_spans] == ["real"], name


def test_an_inline_comment_that_holds_two_dashes_is_a_comment() -> None:
    layout = layout_of(_probe("k11_inline_comment_holding_double_dash"))

    assert [item.text for item in layout.comments] == [
        '<!-- irminsul:ignore x reason="the --diff flag" -->'
    ]
    assert _where(layout.comments[0]) == "1:5-1:56"


def test_a_code_span_inside_a_comment_is_found_by_the_comments_own_parse() -> None:
    layout = layout_of("Run <!-- the `irminsul check` and `--gone` --> then `real`.\n")

    assert [item.text for item in layout.code_spans] == ["real"]
    assert [(_where(item), item.text) for item in layout.comment_spans] == [
        ("1:13-1:29", "irminsul check"),
        ("1:34-1:42", "--gone"),
    ]


def test_a_code_span_that_wraps_inside_a_comment_block_is_placed_on_the_line_it_opens_on() -> None:
    layout = layout_of("<!--\nRun `irminsul\ncheck --gone` here\n-->\n")

    [span] = layout.comment_spans
    assert (_where(span), span.text) == ("2:4-3:13", "irminsul check --gone")
    assert layout.code_spans == ()


def test_the_text_between_the_backticks_of_two_comments_is_no_span() -> None:
    layout = layout_of("<!-- one ` -->\n\ntext `\n\n<!-- two ` -->\n")

    assert layout.comment_spans == ()
    assert layout.code_spans == ()


def test_a_line_without_its_comments_leaves_the_rest_of_the_line() -> None:
    layout = layout_of("keep <!-- a\nb --> and <!-- c --> keep `<!-- d -->`\n")

    assert layout.without_comments(1) == "keep "
    assert layout.without_comments(2) == " and  keep `<!-- d -->`"


def test_the_source_of_a_comment_that_wraps_is_its_lines_joined_by_a_line_feed() -> None:
    layout = layout_of("keep <!-- a\r\nb --> end\n")

    [comment] = layout.comments
    assert layout.source_of(comment) == "<!-- a\nb -->"


def test_the_body_of_a_file_is_what_follows_its_frontmatter_and_is_placed_in_the_file() -> None:
    text = "---\nid: a\nsummary: <!-- x -->\n---\n\n  <!-- y -->\n"
    body = file_body(text)

    [comment] = body.layout.comments
    first, last = body.offsets(comment)
    assert (text[first:last], body.line, body.layout.lines) == ("<!-- y -->", 5, ("<!-- y -->",))
    assert file_body("no frontmatter <!-- z -->\n").layout.comments != ()


def test_a_span_is_at_the_offsets_of_its_source_in_the_text() -> None:
    text = "one\r\nrun `a\r\nb` end\n"
    layout = layout_of(text)
    [span] = layout.code_spans

    first, last = layout.offsets(span)

    assert text[first:last] == "`a\r\nb`"


def test_a_code_span_across_a_line_break_is_one_span_with_its_text_read_as_one_line() -> None:
    layout = layout_of("run `irminsul\ncheck --gone` now\n")

    [span] = layout.code_spans
    assert (_where(span), span.text) == ("1:4-2:13", "irminsul check --gone")


def test_a_line_is_of_the_kind_the_block_around_it_gives_it() -> None:
    text = (
        "# Title\n"
        "\n"
        "Text.\n"
        "\n"
        "```python title=x\n"
        "code\n"
        "```\n"
        "\n"
        "    indented\n"
        "\n"
        "<div>\n"
        "raw\n"
        "</div>\n"
        "\n"
        "[ref]: x.md\n"
    )

    layout = layout_of(text)

    assert list(layout.kinds) == [
        "heading",
        "blank",
        "prose",
        "blank",
        "fence-marker",
        "fenced-code",
        "fence-marker",
        "blank",
        "indented-code",
        "blank",
        "html",
        "html",
        "html",
        "blank",
        "definition",
    ]
    assert [layout.is_code(n) for n in range(1, 16)] == [
        False, False, False, False, True, True, True, False, True, False, False, False, False,
        False, False,
    ]  # fmt: skip


def test_a_fence_knows_its_info_string_and_whether_it_closes() -> None:
    layout = layout_of("```python title=x\ncode\n```\n\n~~~\nnever closed\n")

    closed, unclosed = layout.code_blocks
    assert (closed.first, closed.last, closed.info, closed.closed) == (1, 3, "python title=x", True)
    assert (unclosed.first, unclosed.last, unclosed.info, unclosed.closed) == (5, 6, "", False)
    assert layout.code_block_at(2) is closed
    assert layout.code_block_at(4) is None
    assert layout.kind_of(6) == "fenced-code"


@pytest.mark.parametrize(
    ("text", "kinds"),
    [
        pytest.param(
            "prose\n````markdown\n```\ninner\n```\n````\nafter",
            "prose fence-marker fenced-code fenced-code fenced-code fence-marker prose",
            id="a-longer-fence-quotes-a-shorter-one",
        ),
        pytest.param(
            "~~~\n```\nstill inside\n~~~\nafter",
            "fence-marker fenced-code fenced-code fence-marker prose",
            id="a-backtick-run-inside-a-tilde-block",
        ),
        pytest.param(
            "```\nbody\n``` trailing\n```\nafter",
            "fence-marker fenced-code fenced-code fence-marker prose",
            id="a-closing-marker-carries-no-info-string",
        ),
    ],
)
def test_a_fence_closes_on_its_own_character_at_least_as_long_and_with_no_info(
    text: str, kinds: str
) -> None:
    assert list(layout_of(text).kinds) == kinds.split()


def test_a_line_outside_the_body_has_no_kind() -> None:
    layout = layout_of("one\ntwo\n")

    with pytest.raises(IndexError):
        layout.kind_of(0)
    with pytest.raises(IndexError):
        layout.kind_of(3)


def test_a_heading_has_the_lines_of_its_section_up_to_the_next_of_its_level_or_higher() -> None:
    text = "# A\n\n## B\n\ntext\n\n### C\n\nmore\n\n## D\n\nend\n\nTitle\n=====\n\nlast\n"

    sections = layout_of(text).sections

    assert [(s.heading.text, s.heading.level, s.first, s.last) for s in sections] == [
        ("A", 1, 2, 14),
        ("B", 2, 4, 10),
        ("C", 3, 8, 10),
        ("D", 2, 12, 14),
        ("Title", 1, 17, 18),
    ]


def test_a_section_of_an_empty_heading_is_empty() -> None:
    [section] = layout_of("# Only\n").sections

    assert (section.first, section.last) == (2, 1)


def test_a_reference_definition_leaves_the_environment_and_its_lines() -> None:
    layout = layout_of('Intro [rfc].\n\n[RFC]: ../x.md\n  "A title"\n\nAfter.\n')

    [definition] = layout.definitions
    assert (definition.label, definition.href, definition.title) == ("RFC", "../x.md", "A title")
    assert (definition.first, definition.last) == (3, 4)
    assert layout.kinds[2:4] == ("definition", "definition")


def test_a_repeated_label_is_a_definition_that_a_reference_does_not_follow() -> None:
    layout = layout_of('[a]: x.md\n[A]: y.md "T"\n\nSee [a].\n\n[a]: z.md\n')

    assert [
        (d.label, d.href, d.title, d.first, d.last, d.duplicate) for d in layout.definitions
    ] == [
        ("A", "x.md", "", 1, 1, False),
        ("A", "y.md", "T", 2, 2, True),
        ("A", "z.md", "", 6, 6, True),
    ]
    assert [layout.kind_of(n) for n in (1, 2, 4, 6)] == [
        "definition",
        "definition",
        "prose",
        "definition",
    ]


def test_the_parser_records_a_position_only_for_the_token_a_rule_makes() -> None:
    from irminsul.docgraph_index import parse_markdown, recorded_span

    [_, inline, _] = parse_markdown("a `x` b <i> ![m](p.png) [l](a.md) <https://a.example/>\n")
    children = inline.children or []
    own = ("code_inline", "html_inline", "image", "link_open")

    assert [recorded_span(child) for child in children if child.type in own] == [
        (2, 5),
        (8, 11),
        (12, 23),
        (24, 33),
        (34, 54),
    ]
    others = [child for child in children if child.type not in own]
    assert {child.type for child in others} == {"text", "link_close"}
    for token in others:
        with pytest.raises(ValueError, match="recorded no position"):
            recorded_span(token)


def test_a_code_span_in_an_image_description_is_located_in_the_source() -> None:
    layout = layout_of("see ![a `x` b](p.png) and `y`\n")

    assert [(item.column, item.text) for item in layout.code_spans] == [(8, "x"), (26, "y")]


def test_a_table_the_parser_reads_gives_its_lines_the_kind_table() -> None:
    layout = layout_of("| a | b |\n| - | - |\n| 1 | 2 |\n\nafter\n")

    assert layout.kinds == ("table", "table", "table", "blank", "prose")


if __name__ == "__main__":
    if sys.argv[1:] == ["--write"]:
        GOLDEN.write_bytes(_golden_text().encode("utf-8"))
        print(f"wrote {GOLDEN}")
    else:
        sys.exit("usage: py -3.12 tests/test_markdown_layout.py --write")


def test_a_comments_lines_are_each_read_from_their_first_non_space_character() -> None:
    text = "<!-- one `a`\n      two `b`\n\n    three `c` -->\n"
    layout = layout_of(text)

    assert [(_where(item), item.text) for item in layout.comment_spans] == [
        ("1:9-1:12", "a"),
        ("2:10-2:13", "b"),
        ("4:10-4:13", "c"),
    ]
    assert layout.code_spans == ()


def test_the_lines_of_a_fenced_block_inside_a_comment_are_found() -> None:
    layout = layout_of("<!--\n  ```bash\n  tool x\n\n  tool y\n  ```\n-->\n")

    assert [item.line for item in layout.comment_fenced] == [3, 4, 5]
    assert layout.comment_spans == ()


def test_the_offsets_of_an_item_are_not_found_by_scanning_the_text_again(monkeypatch) -> None:
    import irminsul.markdown_layout as module

    text = "run `a\nb` and `c`\n" * 50
    layout = layout_of(text)

    def refuse(_text: str) -> list[int]:
        raise AssertionError("line starts found again")

    monkeypatch.setattr(module, "line_starts", refuse)

    assert [text[slice(*layout.offsets(item))] for item in layout.code_spans[:2]] == [
        "`a\nb`",
        "`c`",
    ]
