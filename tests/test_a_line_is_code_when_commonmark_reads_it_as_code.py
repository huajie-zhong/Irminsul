"""A reader that skips code skips the lines CommonMark reads as a fenced or an indented code block.

A line of three backticks indented four spaces opens no fence, and an indented block is code.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul.checks.duplicate_block import (
    CODE_REPEATED_BLOCK,
    DuplicateBlockCheck,
)
from irminsul.config import IrminsulConfig
from irminsul.docgraph_index import extract_section, parse_requirements
from irminsul.init.placeholders import placeholder_lines
from irminsul.listing.review import _decision_prose, _reviewed_text
from irminsul.markdown_layout import layout_of
from irminsul.seed.command import _sections
from irminsul.sentences import body_of, prose_sentences

from .conftest import check_findings, run_check, write, write_config

_REQUIREMENT = (
    "## Requirements\n\n### Requirement: Real\nID: real\nProvenance: code\n\n"
    "It SHALL happen.\n\n#### Scenario: Real\n- **WHEN** x\n- **THEN** y\n"
)


@pytest.mark.parametrize("lead", ["A paragraph.", "- A list item."])
def test_three_backticks_indented_four_spaces_hide_no_requirement(lead: str) -> None:
    body = f"# RFC\n\n## Design detail\n\n{lead}\n\n    ```\n\n{_REQUIREMENT}"

    section = parse_requirements(layout_of(body))

    assert section is not None
    assert [requirement.req_id for requirement in section.requirements] == ["real"]


def test_a_section_holds_no_line_of_an_indented_code_block() -> None:
    body = (
        "# RFC\n\n## Requirements\n\nkept\n\n    code line\n\n    ### Requirement: Shown\n"
        "    ID: shown\n\nalso kept\n\n### Requirement: Real\nID: real\nProvenance: code\n\n"
        "It SHALL happen.\n\n#### Scenario: Real\n- **WHEN** x\n- **THEN** y\n"
    )
    layout = layout_of(body)

    section = extract_section(layout, "requirements")
    parsed = parse_requirements(layout)

    assert section is not None
    assert [text for _, text in section.lines if text.strip()][:2] == ["kept", "also kept"]
    assert parsed is not None
    assert [requirement.req_id for requirement in parsed.requirements] == ["real"]


def test_a_placeholder_marker_covers_an_indented_block_as_it_covers_a_fenced_one() -> None:
    indented = layout_of("<!-- irminsul:placeholder -->\n    one\n\n    two\n\nafter\n")
    fenced = layout_of("<!-- irminsul:placeholder -->\n```\none\n\ntwo\n```\n\nafter\n")

    assert placeholder_lines(indented) == [1, 2, 3, 4]
    assert placeholder_lines(fenced) == [1, 2, 3, 4, 5, 6]


_SEPARATORS = [chr(0x2028), chr(0x2029), "\f", "\v", "\x1c", "\x1d", "\x1e", "\x85"]


@pytest.mark.parametrize("separator", _SEPARATORS, ids=[hex(ord(s)) for s in _SEPARATORS])
def test_a_character_the_parse_does_not_break_a_line_at_numbers_the_sentences_as_it_does(
    separator: str,
) -> None:
    body = f"First half.{separator}Second.\n\nThird one.\n"
    framed = f"---\nid: x\ntitle: X\nstatus: stable\n---\n\n{body}"

    assert [(a, b, s) for a, b, s in prose_sentences(body_of(body))] == [
        (1, 1, "First half."),
        (1, 1, "Second."),
        (3, 3, "Third one."),
    ]
    assert [(a, b, s) for a, b, s in prose_sentences(body_of(framed))] == [
        (7, 7, "First half."),
        (7, 7, "Second."),
        (9, 9, "Third one."),
    ]


@pytest.mark.parametrize("separator", _SEPARATORS, ids=[hex(ord(s)) for s in _SEPARATORS])
def test_a_paragraph_of_seed_keeps_a_character_the_parse_does_not_break_a_line_at(
    separator: str,
) -> None:
    preamble, sections = _sections(f"Intro{separator}line.\n\n## Next\n\nText.\n")

    assert preamble == [[f"Intro{separator}line."]]
    assert sections == [("## Next", [["Text."]])]


def test_a_guidance_file_is_numbered_as_a_doc_is() -> None:
    body = f"# Title\n\nFirst half.{chr(0x2028)}Second.\n\nThird one.\n"

    as_doc = prose_sentences(body_of(body))
    as_guidance = prose_sentences(
        _reviewed_text(body, "README.md", {"README.md"}, IrminsulConfig())
    )

    assert as_doc == [(3, 3, "First half."), (3, 3, "Second."), (5, 5, "Third one.")]
    assert as_guidance == as_doc


def test_the_decision_the_queue_reads_leaves_out_an_indented_code_block() -> None:
    body = "## Decision\n\nWe pick it.\n\n    use_the_thing = True\n\n## Next\n\nOther.\n"

    assert prose_sentences(_decision_prose(body)) == [(3, 3, "We pick it.")]


def test_a_frontmatter_ending_at_a_carriage_return_blanks_as_many_lines() -> None:
    text = "---\r\nid: x\r\n---\r\n\r\nOne sentence here.\r\n"

    assert prose_sentences(body_of(text)) == [(5, 5, "One sentence here.")]


def test_an_indented_fence_hides_no_sentence_after_it() -> None:
    text = "Intro here.\n\n    ```\n\nA later sentence. And another one.\n"

    assert [sentence for _, _, sentence in prose_sentences(text)] == [
        "Intro here.",
        "A later sentence.",
        "And another one.",
    ]


def test_an_indented_code_block_holds_no_sentence() -> None:
    text = "Intro here.\n\n    First code line. Second code line.\n\nAfter it.\n"

    assert prose_sentences(text) == [(1, 1, "Intro here."), (5, 5, "After it.")]


def test_a_fence_in_a_block_quote_holds_no_sentence() -> None:
    text = "> ```\n> A quoted sentence.\n> ```\n\nAfter it.\n"

    assert prose_sentences(text) == [(5, 5, "After it.")]


def test_the_lines_inside_a_comment_the_parse_found_hold_no_sentence() -> None:
    text = "<!-- A note. Another\nsentence here. -->\nThe real one.\n"

    assert [sentence for _, _, sentence in prose_sentences(text)] == ["The real one."]


def test_a_comment_marker_in_a_code_span_or_never_closed_hides_nothing() -> None:
    text = "Write `<!--` first.\n\nText <!-- never closed\n\nThe second paragraph.\n"

    assert [sentence for _, _, sentence in prose_sentences(text)] == [
        "Write `<!--` first.",
        "Text <!-- never closed",
        "The second paragraph.",
    ]


_LONG = "A repeated paragraph that is long enough to count as a block of its own, twice over."


def _blocks_repo(tmp_path: Path, body: str) -> Path:
    repo = tmp_path / "r"
    write_config(repo, enabled=["duplicate-block"])
    front = "---\nid: page\ntitle: Page\nstatus: stable\nsummary: A page.\n---\n\n# Page\n\n"
    write(repo, "docs/components/page.md", front + body)
    return repo


def test_an_indented_fence_hides_no_repeated_block(tmp_path: Path) -> None:
    repo = _blocks_repo(tmp_path, f"Intro.\n\n    ```\n\n{_LONG}\n\n{_LONG}\n")

    codes = [finding.code for finding in run_check(DuplicateBlockCheck, repo)]

    assert codes == [CODE_REPEATED_BLOCK]


def test_an_indented_code_block_is_no_repeated_block(tmp_path: Path) -> None:
    repo = _blocks_repo(tmp_path, f"Intro.\n\n    {_LONG}\n\n    {_LONG}\n")

    assert run_check(DuplicateBlockCheck, repo) == []


def test_an_indented_fence_ends_no_paragraph_and_hides_no_section() -> None:
    preamble, sections = _sections("Intro.\n    ```\n\n## Next\n\nText.\n")

    assert preamble == [["Intro.", "    ```"]]
    assert sections == [("## Next", [["Text."]])]


def test_an_indented_code_block_with_a_blank_line_is_one_paragraph() -> None:
    preamble, _ = _sections("Intro.\n\n    one\n\n    two\n")

    assert preamble == [["Intro."], ["    one", "", "    two"]]


_MODEL = "class Settings(BaseModel):"


def _model_repo(tmp_path: Path, body: str) -> Path:
    repo = tmp_path / "r"
    write_config(repo, enabled=["schema-leak"])
    front = "---\nid: settings\ntitle: Settings\nstatus: stable\nsummary: Settings.\n---\n\n"
    write(repo, "docs/components/settings.md", f"{front}# Settings\n\nA user writes:\n\n{body}")
    return repo


def _leaks(repo: Path) -> list[int]:
    return [finding["line"] for finding in check_findings(repo)]


def test_an_indented_fence_with_a_label_skips_no_line_after_it(tmp_path: Path) -> None:
    repo = _model_repo(tmp_path, f"Then:\n\n    ```text\n\n{_MODEL}\n")

    assert _leaks(repo) == [16]


def test_a_fence_labelled_with_no_scanned_language_is_skipped(tmp_path: Path) -> None:
    repo = _model_repo(tmp_path, f"```text\n{_MODEL}\n```\n\n```python\n{_MODEL}\n```\n")

    assert _leaks(repo) == [17]


def test_an_indented_code_block_is_read_as_an_unlabelled_fence_is(tmp_path: Path) -> None:
    repo = _model_repo(tmp_path, f"    {_MODEL}\n")

    assert _leaks(repo) == [12]


_WAIVER = '<!-- irminsul:ignore schema-leak/pattern-match reason="what a user writes" -->\n'


def test_a_comment_above_an_indented_code_block_covers_every_line_of_it(tmp_path: Path) -> None:
    repo = _model_repo(tmp_path, f"{_WAIVER}    first\n    {_MODEL}\n\n{_MODEL}\n")

    assert _leaks(repo) == [16]
    assert "ignore-comment/unused" not in [f["code"] for f in check_findings(repo)]


def test_a_comment_above_an_indented_block_after_a_blank_line_covers_it(tmp_path: Path) -> None:
    repo = _model_repo(tmp_path, f"{_WAIVER}\n    first\n    {_MODEL}\n")

    assert check_findings(repo) == []


def test_a_block_of_comments_covers_an_indented_code_block(tmp_path: Path) -> None:
    repo = _model_repo(
        tmp_path,
        '<!-- irminsul:ignore-start schema-leak reason="what a user writes" -->\n'
        f"    {_MODEL}\n<!-- irminsul:ignore-end schema-leak -->\n",
    )

    assert check_findings(repo) == []
