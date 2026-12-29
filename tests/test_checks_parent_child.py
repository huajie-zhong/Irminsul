"""Tests for ParentChildCheck."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from irminsul.checks.base import Severity
from irminsul.checks.parent_child import ParentChildCheck

from .conftest import check_findings, findings_of, run_check, write, write_config


def _findings(repo: Path) -> list:
    return run_check(ParentChildCheck, repo)


def test_an_index_over_its_length_threshold_is_reported_once(
    fixture_repo: Callable[[str], Path],
) -> None:
    """Its body is two lines over the fixture's threshold, and its wildcard claim, with two
    sibling docs beside it, is nobody's concern: `uniqueness` judges a claim that overlaps."""
    [finding] = _findings(fixture_repo("soft-parent-child"))

    assert (finding.code, finding.severity) == ("parent-child/index-too-long", Severity.warning)


def test_index_auto_owns_siblings_no_warnings(tmp_path: Path) -> None:
    """INDEX auto-owns all siblings; no warnings are emitted for sibling presence."""
    repo = tmp_path / "r"
    repo.mkdir()
    write_config(repo, source_roots=["app"], enabled=["parent-child"])
    (repo / "app").mkdir()
    docs = repo / "docs" / "components" / "thing"
    docs.mkdir(parents=True)
    (docs / "INDEX.md").write_text(
        "---\nid: thing\ntitle: Thing\n"
        "status: stable\n"
        "describes: []\n---\n\n# Thing\n\n- [`sibling`](sibling.md) — a sibling\n",
        encoding="utf-8",
    )
    (docs / "sibling.md").write_text(
        "---\nid: sibling\ntitle: Sibling\nstatus: stable\n---\n\n# Sibling\n",
        encoding="utf-8",
    )

    findings = run_check(ParentChildCheck, repo)
    warnings = [f for f in findings if f.severity == Severity.warning]
    assert not any("sibling" in f.message for f in warnings)


def test_an_index_need_not_link_its_siblings(tmp_path: Path) -> None:
    """The folder is the list: the agent manifest names every doc with its summary, so an
    INDEX that links none of its siblings is complete."""
    repo = tmp_path / "r"
    docs = repo / "docs" / "guides"
    docs.mkdir(parents=True)
    write_config(repo)
    (docs / "INDEX.md").write_text(
        "---\nid: guides\ntitle: Guides\nstatus: stable\n---\n\n# Guides\n\nHow-tos.\n",
        encoding="utf-8",
    )
    (docs / "unlinked.md").write_text(
        "---\nid: unlinked\ntitle: Unlinked\nstatus: stable\n---\n\n# x\n", encoding="utf-8"
    )

    assert _findings(repo) == []


_INDEX_TOO_LONG = "parent-child/index-too-long"
_FRONTMATTER = "---\nid: guides\ntitle: Guides\nstatus: stable\n---\n"
_LONG = "- one\n- two\n- three\n- four\n"


def _index_repo(tmp_path: Path, body: str) -> Path:
    repo = tmp_path / "r"
    write_config(repo, extra="[checks.parent_child]\nlength_warning_lines = 6\n")
    write(repo, "docs/guides/INDEX.md", _FRONTMATTER + body)
    return repo


def test_a_long_index_is_reported_on_the_line_of_its_first_heading(tmp_path: Path) -> None:
    repo = _index_repo(tmp_path, f"\nHow-tos.\n\n# Guides\n\n## More\n\n{_LONG}")

    (found,) = findings_of(repo, _INDEX_TOO_LONG)

    assert (found["path"], found["line"], found["severity"]) == (
        "docs/guides/INDEX.md",
        9,
        "warning",
    )


def test_a_long_index_with_no_heading_is_reported_on_its_first_line(tmp_path: Path) -> None:
    repo = _index_repo(tmp_path, f"How-tos.\n\nMore of them.\n\n{_LONG}")

    assert [found["line"] for found in findings_of(repo, _INDEX_TOO_LONG)] == [6]


def test_a_comment_above_the_first_heading_answers_a_long_index_while_it_is_long(
    tmp_path: Path,
) -> None:
    comment = f'<!-- irminsul:ignore {_INDEX_TOO_LONG} reason="one page lists every guide" -->\n'
    repo = _index_repo(tmp_path, f"\n{comment}# Guides\n\nHow-tos.\n\n{_LONG}")

    assert not {"ignore-comment", "parent-child"} & {f["check"] for f in check_findings(repo)}

    write(repo, "docs/guides/INDEX.md", f"{_FRONTMATTER}\n{comment}# Guides\n\nHow-tos.\n")

    assert [f["code"] for f in check_findings(repo) if f["check"] == "ignore-comment"] == [
        "ignore-comment/unused"
    ]
