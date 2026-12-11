"""A marker is an HTML comment the parse of a Markdown file finds, of its body when it is a doc.

One shown in a code span, a code block or the frontmatter is an example, a claim named bare in
prose is no marker, and the re-pin writes a marker where the checks read it and nothing else.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from irminsul.anchors import (
    Anchor,
    claim_markers,
    file_pin,
    parse_anchors,
    pin_of,
    resolve,
    with_pins_of,
    without_pins,
)
from irminsul.checks.claim_anchor import ClaimAnchorCheck
from irminsul.checks.claim_provenance import CODE_UNKNOWN_CLAIM_REF, ClaimProvenanceCheck
from irminsul.markdown_layout import layout_of
from irminsul.marked_region import find_region
from irminsul.parts import markers

from .conftest import (
    check_codes,
    invoke,
    load_graph,
    run_check,
    write,
    write_config,
)

_SEPARATOR = chr(0x2028)
_START = "<!-- region-start -->"
_END = "<!-- region-end -->"


def _doc_repo(tmp_path: Path, body: str, frontmatter: str = "") -> Path:
    repo = tmp_path / "markers"
    write_config(repo, project_name="markers", source_roots=["src"])
    write(repo, "src/mod.py", "def alpha():\n    return 1\n")
    text = (
        "---\nid: c\ntitle: C\nstatus: stable\ndescribes: [src/mod.py]\n"
        + frontmatter
        + "---\n\n# C\n\n"
        + body
    )
    _doc(repo).parent.mkdir(parents=True)
    _doc(repo).write_bytes(text.encode("utf-8"))
    return repo


def _doc(repo: Path) -> Path:
    return repo / "docs" / "components" / "c.md"


def _unknown_refs(repo: Path) -> list[int | None]:
    return [
        finding.line
        for finding in run_check(ClaimProvenanceCheck, repo)
        if finding.code == CODE_UNKNOWN_CLAIM_REF
    ]


def _anchor_findings(repo: Path) -> list[str]:
    return [finding.message for finding in run_check(ClaimAnchorCheck, repo)]


def _alpha_pin(repo: Path) -> str:
    anchor = Anchor(line=0, raw="", path="src/mod.py", symbol="alpha", pinned=None)
    pin = pin_of(resolve(repo, anchor))
    assert pin is not None
    return pin.removeprefix("sha256:")


def test_a_claim_marker_in_an_indented_code_block_is_an_example(tmp_path: Path) -> None:
    shown = _doc_repo(tmp_path / "shown", "Text.\n\n    <!-- claim:ghost -->\n")
    written = _doc_repo(tmp_path / "written", "Text. <!-- claim:ghost -->\n")

    assert _unknown_refs(shown) == []
    assert _unknown_refs(written) == [10]


def test_an_anchor_in_a_fence_inside_a_quote_is_an_example(tmp_path: Path) -> None:
    shown = _doc_repo(tmp_path / "shown", "> ```\n> <!-- anchor: src/nowhere.py#run -->\n> ```\n")
    written = _doc_repo(tmp_path / "written", "<!-- anchor: src/nowhere.py#run -->\n")

    assert _anchor_findings(shown) == []
    assert len(_anchor_findings(written)) == 1


@pytest.mark.parametrize(
    "summary",
    [
        "summary: 'Shown as <!-- anchor: src/mod.py#alpha -->'\n",
        "summary: Uses <!--anchor:src/mod.py#alpha--> as an example.\n",
    ],
)
def test_an_anchor_in_the_frontmatter_is_not_pinned_by_a_re_pin(
    tmp_path: Path, summary: str
) -> None:
    repo = _doc_repo(tmp_path, "Alpha.\n<!-- anchor: src/mod.py#alpha -->\n", summary)

    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "c")

    text = _doc(repo).read_text(encoding="utf-8")
    assert code == 0, output
    assert "re-pinned 1 anchor(s)" in output
    assert summary in text
    assert f"<!-- anchor: src/mod.py#alpha @sha256:{_alpha_pin(repo)} -->" in text
    assert load_graph(repo).parse_failures == []
    assert [anchor.target for anchor in parse_anchors(load_graph(repo).nodes["c"].layout)] == [
        "src/mod.py#alpha"
    ]


def test_a_bare_claim_reference_in_prose_is_no_marker(tmp_path: Path) -> None:
    bare = _doc_repo(tmp_path / "bare", "The words claim:undeclared are prose.\n")
    marked = _doc_repo(tmp_path / "marked", "A sentence. <!-- claim:undeclared -->\n")

    assert _unknown_refs(bare) == []
    assert _unknown_refs(marked) == [10]
    assert [m.id for m in claim_markers(load_graph(marked).nodes["c"].layout)] == ["undeclared"]


def test_a_fence_opened_in_the_frontmatter_does_not_reach_the_body(tmp_path: Path) -> None:
    repo = _doc_repo(
        tmp_path,
        "Alpha.\n<!-- anchor: src/mod.py#alpha -->\n",
        "summary: |\n  ```\n  an example\n",
    )
    assert len(_anchor_findings(repo)) == 1

    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "c")

    assert code == 0, output
    assert "re-pinned 1 anchor(s)" in output
    assert _anchor_findings(repo) == []


def test_a_marker_after_a_code_span_that_opens_one_is_read_as_the_parse_reads_it(
    tmp_path: Path,
) -> None:
    line = "`<!-- anchor: q`<!--anchor:src/mod.py#alpha @sha256:000000000000-->\n"
    repo = _doc_repo(tmp_path, "Alpha.\n" + line)
    [anchor] = parse_anchors(load_graph(repo).nodes["c"].layout)
    assert anchor.target == "src/mod.py#alpha"

    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "c")

    assert code == 0, output
    assert "re-pinned 1 anchor(s)" in output
    written = f"`<!-- anchor: q`<!-- anchor: src/mod.py#alpha @sha256:{_alpha_pin(repo)} -->\n"
    assert _doc(repo).read_text(encoding="utf-8").endswith("Alpha.\n" + written)


def test_a_rewrite_in_place_leaves_a_line_separator_in_a_value_where_it_was(
    tmp_path: Path,
) -> None:
    repo = _doc_repo(
        tmp_path,
        "Alpha.\n<!-- anchor: src/mod.py#alpha -->\n",
        f"summary: One{_SEPARATOR}two\n",
    )
    doc = _doc(repo)
    before = doc.read_bytes()

    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "c")

    after = doc.read_bytes()
    assert code == 0, output
    assert f"summary: One{_SEPARATOR}two\n".encode() in after
    pin = f" @sha256:{_alpha_pin(repo)}"
    assert after == before.replace(b"#alpha -->", b"#alpha" + pin.encode() + b" -->")
    assert load_graph(repo).parse_failures == []


_TEMPLATE = (
    "---\nid: rules\ntitle: Rules\nstatus: stable\ndescribes: []\nclaims:\n"
    "  - id: alpha-works\n    state: implemented\n    kind: invariant\n"
    "    claim: Alpha returns a number.\n    evidence:\n"
    "      - src/mod.py\n---\n\n# Rules\n\n"
    "Alpha returns a number. <!-- claim:alpha-works -->\n"
    "<!-- anchor: src/mod.py#alpha -->\n"
    "Tail words"
)


@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
@pytest.mark.parametrize("final", ["\n", ""], ids=["final-break", "no-final-break"])
@pytest.mark.parametrize(
    "selector",
    [(), ("--anchor", "src/mod.py#alpha"), ("--claim", "alpha-works")],
    ids=["bare", "anchor", "claim"],
)
def test_a_re_pin_with_one_line_ending_changes_only_the_pins_it_writes(
    tmp_path: Path, ending: str, final: str, selector: tuple[str, ...]
) -> None:
    repo = tmp_path / "endings"
    write_config(repo, project_name="endings", source_roots=["src"])
    write(repo, "src/mod.py", "def alpha():\n    return 1\n")
    doc = write(repo, "docs/foundation/rules.md", "")
    lf = _TEMPLATE + final
    doc.write_bytes(lf.replace("\n", ending).encode("utf-8"))
    anchor_pin = _alpha_pin(repo)
    claim_pin = file_pin(repo / "src" / "mod.py")
    expected = lf
    if selector != ("--claim", "alpha-works"):
        expected = expected.replace("#alpha -->", f"#alpha @sha256:{anchor_pin} -->")
    if selector != ("--anchor", "src/mod.py#alpha"):
        expected = expected.replace(
            "      - src/mod.py\n",
            f"      - src/mod.py\n    pinned:\n      src/mod.py: {claim_pin}\n",
        )

    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "rules", *selector)

    assert code == 0, output
    assert doc.read_bytes() == expected.replace("\n", ending).encode("utf-8")


@pytest.mark.parametrize("ending", ["\n", "\r\n"], ids=["lf", "crlf"])
@pytest.mark.parametrize("selector", [(), ("--anchor", "src/mod.py#alpha")], ids=["bare", "anchor"])
@pytest.mark.parametrize(
    "blank", [chr(0xA0), chr(0x3000), "\x0c", _SEPARATOR], ids=["nbsp", "ideographic", "feed", "ls"]
)
def test_a_marker_in_a_block_the_parse_places_wrongly_is_not_read_or_written(
    tmp_path: Path, blank: str, selector: tuple[str, ...], ending: str
) -> None:
    """A block that opens with a line of white space only Python strips has its items placed
    a line early, and the second marker is longer than the line it lands on. No marker of it
    is read and the re-pin writes nothing there; the one in the next block is pinned."""
    body = (
        f"{blank}\nAlpha <!-- anchor: src/mod.py#alpha -->\n"
        "Alpha <!-- anchor: src/mod.py#alpha_two -->\nAlpha <!-- anchor: src/mod.py#alpha_two -->\nTail words\n\n"
        "Later <!-- anchor: src/mod.py#alpha -->\n"
    )
    repo = _doc_repo(tmp_path, body)
    doc = _doc(repo)
    before = doc.read_bytes().replace(b"\n", ending.encode())
    doc.write_bytes(before)
    assert [a.line for a in parse_anchors(load_graph(repo).nodes["c"].layout)] == [9]

    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "c", *selector)

    assert code == 0, output
    assert "re-pinned 1 anchor(s)" in output
    later = b"Later <!-- anchor: src/mod.py#alpha"
    pinned = later + f" @sha256:{_alpha_pin(repo)}".encode()
    assert doc.read_bytes() == before.replace(later, pinned)


def test_a_marker_written_over_two_lines_is_read_and_written_back_on_one(tmp_path: Path) -> None:
    repo = _doc_repo(
        tmp_path, "Alpha.\n<!-- anchor:\n  src/mod.py#alpha -->\nA claim. <!--\nclaim:ghost\n-->\n"
    )
    layout = load_graph(repo).nodes["c"].layout
    assert [a.target for a in parse_anchors(layout)] == ["src/mod.py#alpha"]
    assert [m.id for m in claim_markers(layout)] == ["ghost"]

    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "c")

    assert code == 0, output
    pinned = f"<!-- anchor: src/mod.py#alpha @sha256:{_alpha_pin(repo)} -->\nA claim."
    assert pinned in _doc(repo).read_text(encoding="utf-8")


def test_a_file_that_holds_carriage_returns_and_one_newline_keeps_them_through_a_re_pin(
    tmp_path: Path,
) -> None:
    repo = _doc_repo(tmp_path, "Alpha.<!-- anchor: src/mod.py#alpha -->\n")
    doc = _doc(repo)
    lines = doc.read_bytes().decode("utf-8").rstrip("\n").split("\n")
    before = "\r".join(lines).encode("utf-8") + b"\n"
    doc.write_bytes(before)

    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "c")

    assert code == 0, output
    pin = f" @sha256:{_alpha_pin(repo)}".encode()
    assert doc.read_bytes() == before.replace(b"#alpha -->", b"#alpha" + pin + b" -->")


@pytest.mark.parametrize(
    ("file_ending", "odd", "kept"),
    [("\r\n", b"\n", b"\r\n"), ("\n", b"\r\n", b"\n")],
    ids=["a-crlf-file-gains-a-carriage-return", "an-lf-file-loses-one"],
)
def test_a_re_pin_writes_a_file_with_the_line_ending_most_of_its_lines_had(
    tmp_path: Path, file_ending: str, odd: bytes, kept: bytes
) -> None:
    """The text is read with LF endings and written back with the ending most lines used, so
    the one line that ended the other way comes out like the rest."""
    repo = _doc_repo(tmp_path, "Alpha.\n<!-- anchor: src/mod.py#alpha -->\nTail words\nEnd\n")
    doc = _doc(repo)
    lines = doc.read_bytes().split(b"\n")
    ending = file_ending.encode()
    before = ending.join(lines[:-1]) + ending + lines[-1]
    index = before.index(b"Tail words")
    before = before[:index] + b"Tail words" + odd + before[index + 10 + len(ending) :]
    doc.write_bytes(before)

    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "c")

    assert code == 0, output
    after = doc.read_bytes()
    assert after.count(kept) == after.count(b"\n")
    assert after.replace(kept, b"\n") == before.replace(b"\r\n", b"\n").replace(
        b"#alpha -->", f"#alpha @sha256:{_alpha_pin(repo)} -->".encode()
    )


def test_a_comment_is_there_only_where_the_source_holds_its_own_text() -> None:
    from irminsul.markdown_layout import InlineItem, _is_there

    lines = ("Alpha <!-- a -->", "> <!-- b", "> c -->")

    assert _is_there(lines, InlineItem(1, 6, 1, 16, "<!-- a -->"))
    assert not _is_there(lines, InlineItem(1, 5, 1, 15, "<!-- a -->"))
    assert not _is_there(lines, InlineItem(1, 6, 4, 3, "<!-- a -->"))
    assert _is_there(lines, InlineItem(2, 2, 3, 7, "<!-- b\nc -->"))


def test_a_comment_over_two_lines_in_a_list_item_is_there_whatever_indents_its_second_line() -> (
    None
):
    for second in ("\tb -->", "  b -->", "    b -->"):
        layout = layout_of(f"- item <!-- a\n{second}\n")

        assert [layout.source_of(c) for c in layout.comments] == [f"<!-- a\n{second}"]


def test_a_part_marker_in_markdown_is_a_comment_of_its_body() -> None:
    text = (
        "---\nsummary: <!-- irminsul:part front -->\n---\n\n"
        "Prose with irminsul:part bare and `<!-- irminsul:part span -->` shown.\n\n"
        "```\n<!-- irminsul:part fenced -->\n```\n\n"
        "    <!-- irminsul:part indented -->\n\n"
        "<!-- irminsul:part real -->\nlines\n<!-- irminsul:end real -->\n"
    )

    assert markers(".md", text) == {"real": 13}
    assert markers(".txt", text) == {
        "front": 2,
        "bare": 5,
        "span": 5,
        "fenced": 8,
        "indented": 11,
        "real": 13,
    }


def test_a_region_marker_counts_only_as_a_comment_of_the_text() -> None:
    shown = f"Write `{_START}` and `{_END}`.\n\n    {_START}\n    {_END}\n"
    written = f"keep\n{_START}\nbody\n{_END}\n"

    assert find_region(shown, _START, _END) is None
    region = find_region(written, _START, _END)
    assert region is not None
    assert written[region.start : region.end] == f"{_START}\nbody\n"
    assert (region.start_line, region.end_line) == (1, 3)


def _store_codes(tmp_path: Path, name: str, body: str) -> list[str]:
    root = tmp_path / name
    write_config(root, source_roots=["src"], enabled=["frontmatter", "code-references"])
    write(
        root,
        "src/app.py",
        'import os\n\nHOME = os.environ.get("APP_HOME")\n\n\ndef run():\n    return HOME\n',
    )
    write(
        root,
        "docs/components/store.md",
        f"---\nid: store\ntitle: Store\nstatus: stable\nsummary: A doc.\n---\n\n# Store\n\n{body}",
    )
    return check_codes(root)


_IGNORE = 'irminsul:ignore code-references reason="quoted"'
_CLOSES = "It closes with `close_store()`.\n"


def test_an_ignore_comment_in_an_indented_code_block_is_an_example(tmp_path: Path) -> None:
    comment = f"<!-- {_IGNORE} -->"

    assert _store_codes(tmp_path, "shown", f"Text.\n\n    {comment}\n") == []
    assert "ignore-comment/unused" in _store_codes(tmp_path, "written", f"Text.\n\n{comment}\n")


def test_an_ignore_comment_beside_a_code_span_is_trailing_and_covers_its_own_line(
    tmp_path: Path,
) -> None:
    body = f"It opens `STORE_PATH` <!-- {_IGNORE} -->\n\n{_CLOSES}"

    assert _store_codes(tmp_path, "beside-a-span", body) == ["code-references/unknown-symbol"]


def test_an_ignore_comment_beside_another_comment_stands_alone(tmp_path: Path) -> None:
    body = f"<!-- {_IGNORE} --><!-- a note -->\n\n{_CLOSES}"

    assert _store_codes(tmp_path, "beside-a-comment", body) == []


def test_an_ignore_comment_written_over_two_lines_is_read(tmp_path: Path) -> None:
    body = f'<!-- irminsul:ignore code-references\nreason="quoted" -->\n\n{_CLOSES}'

    assert _store_codes(tmp_path, "over-two-lines", body) == []


def test_the_anchors_of_a_body_are_the_comments_the_layout_found() -> None:
    layout = layout_of(
        "<!-- anchor: a.py#one -->\n\n`<!-- anchor: b.py#two -->`\n\n"
        "```\n<!-- anchor: c.py#three -->\n```\n\n    <!-- anchor: d.py#four -->\n\n"
        "- <!-- anchor: e.py#five @sha256:0a1b2c -->\n"
    )

    assert [(anchor.target, anchor.pinned, anchor.line) for anchor in parse_anchors(layout)] == [
        ("a.py#one", None, 1),
        ("e.py#five", "0a1b2c", 11),
    ]


def test_an_anchor_quoted_in_a_longer_fence_is_not_read() -> None:
    """Documenting the anchor syntax needs a four-backtick fence around a three-backtick
    example, and the inner marker line closes nothing."""
    body = (
        "How an anchor looks:\n\n"
        "````markdown\n"
        "```\n"
        "<!-- anchor: src/nowhere.py#run @sha256:deadbeefcafe -->\n"
        "```\n"
        "````\n\n"
        "And a live one:\n\n"
        "<!-- anchor: src/real.py#run -->\n"
    )

    assert [anchor.path for anchor in parse_anchors(layout_of(body))] == ["src/real.py"]


def test_a_pin_is_left_out_of_a_marker_the_parse_found_and_of_no_other() -> None:
    text = (
        "<!-- anchor: a.py#one @sha256:0a1b2c -->\n\n`<!-- anchor: b.py#two @sha256:0a1b2c -->`\n"
    )

    assert without_pins(text) == "anchor a.py#one\n\n`<!-- anchor: b.py#two @sha256:0a1b2c -->`\n"
    assert with_pins_of(text, text) == text


def test_the_checks_and_the_re_pin_read_the_same_markers(tmp_path: Path) -> None:
    """The anchors `claim-anchor` finds missing, read from the graph's own layout of the body,
    are the ones the re-pin's walk visits in the file text."""
    from irminsul.anchors import _markers

    repo = _doc_repo(
        tmp_path,
        "`<!-- anchor: q`<!--anchor:one.py#one-->\n\n    <!-- anchor: two.py#two -->\n\n"
        "<!-- anchor: three.py#three -->\n",
        "summary: |\n  ```\n",
    )

    reported = [
        match["path"]
        for finding in run_check(ClaimAnchorCheck, repo)
        if (match := re.search(r"file '(?P<path>[^']+)'", finding.message))
    ]
    walked = [anchor.path for anchor in _markers(_doc(repo).read_text(encoding="utf-8"))]
    assert reported == walked == ["one.py", "three.py"]


def test_a_comment_that_holds_a_marker_among_other_text_is_no_marker(tmp_path: Path) -> None:
    repo = _doc_repo(tmp_path, "<!-- written as <!-- anchor: src/nowhere.py#run --> -->\n")

    assert _anchor_findings(repo) == []
    assert find_region(f"<!-- see {_START} -->\n", _START, _END) is None
