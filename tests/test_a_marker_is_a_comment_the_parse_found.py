"""A marker is an HTML comment the parse of a Markdown file finds, of its body when it is a doc.

One shown in a code span, a code block or the frontmatter is an example, a claim named bare in
prose is no marker, and the re-pin writes a marker where the checks read it and nothing else.
"""

from __future__ import annotations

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
def test_a_re_pin_changes_no_byte_but_the_pins_it_writes(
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


def test_an_ignore_comment_in_an_indented_code_block_is_an_example(tmp_path: Path) -> None:
    def codes(body: str) -> list[str]:
        root = tmp_path / str(abs(hash(body)))
        write_config(root, source_roots=["src"], enabled=["frontmatter", "code-references"])
        write(root, "src/app.py", "HOME = 1\n")
        write(
            root,
            "docs/components/store.md",
            f"---\nid: store\ntitle: Store\nstatus: stable\nsummary: A doc.\n---\n\n# Store\n\n{body}",
        )
        return check_codes(root)

    comment = '<!-- irminsul:ignore code-references reason="quoted" -->'

    assert codes(f"Text.\n\n    {comment}\n") == []
    assert "ignore-comment/unused" in codes(f"Text.\n\n{comment}\n")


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


def test_a_pin_is_left_out_of_a_marker_the_parse_found_and_of_no_other() -> None:
    text = (
        "<!-- anchor: a.py#one @sha256:0a1b2c -->\n\n`<!-- anchor: b.py#two @sha256:0a1b2c -->`\n"
    )

    assert without_pins(text) == "anchor a.py#one\n\n`<!-- anchor: b.py#two @sha256:0a1b2c -->`\n"
    assert with_pins_of(text, text) == text


def test_the_checks_and_the_re_pin_read_the_same_markers() -> None:
    from irminsul.anchors import _markers
    from irminsul.markdown_layout import file_body

    text = (
        "---\nid: a\nsummary: |\n  ```\n---\n\n"
        "`<!-- anchor: q`<!--anchor:a.py#one-->\n\n    <!-- anchor: b.py#two -->\n\n"
        "<!-- anchor: c.py#three -->\n"
    )

    assert [a.target for a in _markers(text)] == ["a.py#one", "c.py#three"]
    assert [a.target for a in parse_anchors(file_body(text).layout)] == [
        a.target for a in _markers(text)
    ]
