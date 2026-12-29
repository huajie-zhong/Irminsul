"""Tests for AdrStructureCheck."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from irminsul.checks.adr_structure import AdrStructureCheck
from irminsul.checks.base import Finding, Severity

from .conftest import by_doc, findings_of, run_check, write, write_config


def _findings(repo: Path) -> list[Finding]:
    return run_check(AdrStructureCheck, repo)


@pytest.fixture
def repo(fixture_repo: Callable[[str], Path]) -> Path:
    return fixture_repo("soft-adr-structure")


def test_fully_structured_adr_is_silent(repo: Path) -> None:
    assert by_doc(_findings(repo), "0001-good-adr") == []


def test_missing_status_section_is_an_error(repo: Path) -> None:
    matched = by_doc(_findings(repo), "0002-missing-status")
    assert len(matched) == 1
    assert matched[0].severity == Severity.error
    assert matched[0].code == "adr-structure/missing-section"
    assert "## Status" in matched[0].message


def test_bare_adr_flags_each_missing_section(repo: Path) -> None:
    matched = by_doc(_findings(repo), "0003-bare")
    assert {finding.message for finding in matched} == {
        "ADR is missing a '## Status' section",
        "ADR is missing a '## Alternatives Considered' section",
        "ADR is missing a '## Consequences' section",
    }


def test_heading_match_is_case_insensitive(repo: Path) -> None:
    assert by_doc(_findings(repo), "0004-lowercase-alternatives") == []


def test_duplicate_required_section_warns_at_second_heading(repo: Path) -> None:
    matched = by_doc(_findings(repo), "0005-duplicate-decision")
    assert len(matched) == 1
    assert matched[0].code == "adr-structure/duplicate-section"
    assert matched[0].line is not None


@pytest.mark.parametrize("doc_id", ["0006-empty-decision", "0007-placeholder-decision"])
def test_unreviewable_decision_warns(repo: Path, doc_id: str) -> None:
    matched = by_doc(_findings(repo), doc_id)
    assert len(matched) == 1
    assert matched[0].code == "adr-structure/empty-decision"
    assert matched[0].line is not None


def test_fenced_headings_do_not_satisfy_required_sections(repo: Path) -> None:
    matched = by_doc(_findings(repo), "0008-fenced-headings")
    assert {finding.code for finding in matched} == {"adr-structure/missing-section"}
    assert len(matched) == 5


def test_non_adr_doc_is_ignored(repo: Path) -> None:
    assert by_doc(_findings(repo), "overview") == []


@pytest.mark.parametrize(
    "code",
    ["    use_the_thing = True\n", "```\nuse_the_thing = True\n```\n"],
    ids=["indented", "fenced"],
)
def test_a_decision_holding_only_a_code_block_is_empty(tmp_path: Path, code: str) -> None:
    repo = tmp_path / "r"
    (repo / "docs" / "decisions").mkdir(parents=True)
    write_config(repo)
    sections = "\n\n".join(
        f"## {name}\n\n{text}"
        for name, text in (
            ("Status", "Accepted."),
            ("Context", "Why."),
            ("Decision", code),
            ("Alternatives Considered", "None."),
            ("Consequences", "Some."),
        )
    )
    (repo / "docs" / "decisions" / "pick.md").write_text(
        f"---\nid: pick\ntitle: Pick\nstatus: stable\n---\n\n# Pick\n\n{sections}\n",
        encoding="utf-8",
    )

    assert [f.code for f in by_doc(_findings(repo), "pick")] == ["adr-structure/empty-decision"]


def test_a_decision_is_not_judged_by_its_words(tmp_path: Path) -> None:
    """`TBD` was on a phrase list that read it as no decision. Whether a decision says
    enough is the reader's to judge; only a prompt the template marked is a placeholder."""
    repo = tmp_path / "r"
    (repo / "docs" / "decisions").mkdir(parents=True)
    write_config(repo)
    sections = "\n\n".join(
        f"## {name}\n\n{text}"
        for name, text in (
            ("Status", "Accepted."),
            ("Context", "Why."),
            ("Decision", "TBD."),
            ("Alternatives Considered", "None."),
            ("Consequences", "Some."),
        )
    )
    (repo / "docs" / "decisions" / "pick.md").write_text(
        f"---\nid: pick\ntitle: Pick\nstatus: stable\n---\n\n# Pick\n\n{sections}\n",
        encoding="utf-8",
    )

    assert by_doc(_findings(repo), "pick") == []


_MALFORMED = "adr-structure/malformed-changes"
_RECORD_HEAD = "---\nid: pick\ntitle: Pick\nstatus: draft\n---\n\n# Pick\n\n"
_SECTIONS = "".join(
    f"## {name}\n\nText.\n\n"
    for name in ("Status", "Context", "Decision", "Alternatives Considered", "Consequences")
)


def _record_with(tmp_path: Path, changes: str) -> str:
    write_config(tmp_path, enabled=["adr-structure"])
    body = _RECORD_HEAD + _SECTIONS + changes
    write(tmp_path, "docs/decisions/pick.md", body)
    return body


def _changes_lines(tmp_path: Path, changes: str) -> list[int]:
    """The lines of the record's `## Changes`, the heading being 1, that are reported."""
    _record_with(tmp_path, changes)
    found = by_doc(_findings(tmp_path), "pick")
    assert {f.code for f in found} <= {_MALFORMED}
    first = (_RECORD_HEAD + _SECTIONS).count("\n")
    return sorted(f.line - first for f in found if f.line is not None)


def test_an_undated_changes_item_of_a_draft_is_an_error_on_its_line(tmp_path: Path) -> None:
    body = _record_with(tmp_path, "## Changes\n\n- Raised the cache lifetime.\n")

    [found] = findings_of(tmp_path, _MALFORMED)

    assert (found["severity"], found["line"]) == ("error", body.count("\n"))


@pytest.mark.parametrize(
    ("changes", "lines"),
    [
        ("## Changes\n\n- 2024-13-02: One.\n", [3]),
        ("## Changes\n\n- [2024-01-02](x.md): One.\n- **2024-01-02**: Two.\n", [3, 4]),
        ("## Changes\n\n-\n", [3]),
        ("## Changes\n\n- 2024-01-02: One.\n\n## Notes\n\nx\n", [1]),
        ("## Changes\n\n- 2024-01-02: One.\n\n## Changes\n\n- 2024-01-03: Two.\n", [1]),
        ("## Changes\n\nTwo lines\nof prose.\n\n- 2024-01-02: One.\n\n### 2024\n", [3, 8]),
        ("## Changes\n\n- 2024-01-03: One.\n- 2024-01-02: Two.\n- 2024-01-02: Three.\n", [4]),
        ("## Changes\n\n- 2024-01-02: One.\n<!-- note -->\n", [4]),
        ("## Changes\n\n- 2024-01-02: One [a].\n\n[a]: x.md\n", [5]),
    ],
    ids=[
        "no-such-day",
        "marked-up-date",
        "empty-item",
        "section-after",
        "twice",
        "prose-and-heading",
        "out-of-order",
        "comment",
        "link-definition",
    ],
)
def test_a_changes_section_of_another_shape_is_reported_where_it_breaks(
    tmp_path: Path, changes: str, lines: list[int]
) -> None:
    assert _changes_lines(tmp_path, changes) == lines


@pytest.mark.parametrize(
    "changes",
    [
        "## Changes\n\n- 2024-01-02: One.\n- 2024-01-02: Two.\n",
        "## Changes\n",
        "## Changes\n\n- 2024-01-02: One that\n  wraps.\n\n  And goes on.\n",
        "## Changes\n\n1. 2024-01-02: One.\n2. 2024-01-03: Two.\n",
        "## Changes\r\n\r\n- 2024-01-02: One.\r\n",
        "```\n## Changes\n\nprose\n```\n",
    ],
    ids=["same-day", "empty", "wrapped", "numbered", "crlf", "fenced"],
)
def test_a_changes_section_in_shape_is_silent(tmp_path: Path, changes: str) -> None:
    assert _changes_lines(tmp_path, changes) == []


def test_a_record_with_a_dated_log_is_silent(repo: Path) -> None:
    assert by_doc(_findings(repo), "0009-dated-changes") == []


def test_each_fault_of_a_log_quotes_its_own_item(repo: Path) -> None:
    messages = [f.message for f in by_doc(_findings(repo), "0010-malformed-changes")]

    assert messages == [
        "ADR's '## Changes' holds something that is no list item: "
        '"A sentence that belongs to no item."',
        "ADR's '## Changes' has an item that opens with no `YYYY-MM-DD:` date: "
        '"Did the thing differently."',
        "ADR's '## Changes' lists an item of 2026-01-02 after one of 2026-02-01: "
        '"2026-01-02: Did the thing twice."',
    ]
