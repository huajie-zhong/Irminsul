"""Tests for AdrStructureCheck."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from irminsul.change.gate import gate_run
from irminsul.checks.adr_structure import AdrStructureCheck
from irminsul.checks.base import Finding, Severity

from .conftest import (
    by_doc,
    config_toml,
    line_of,
    load_graph,
    run_check,
    write,
    write_config,
    write_doc,
)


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
        f"---\nid: pick\ntitle: Pick\nstatus: stable\ngoverns: [irminsul.toml]\n---\n\n# Pick\n\n{sections}\n",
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
        f"---\nid: pick\ntitle: Pick\nstatus: stable\ngoverns: [irminsul.toml]\n---\n\n# Pick\n\n{sections}\n",
        encoding="utf-8",
    )

    assert by_doc(_findings(repo), "pick") == []


def _record(root: Path, doc_id: str, *frontmatter: str, status: str = "stable") -> None:
    write(root, "irminsul.toml", config_toml())
    write_doc(
        root,
        f"docs/decisions/{doc_id}.md",
        doc_id=doc_id,
        body="\n\n".join(
            f"## {name}\n\nText." for name in ("Status", "Context", "Decision", "Consequences")
        )
        + "\n\n## Alternatives Considered\n\nNone.\n",
        status=status,
        frontmatter_extra=list(frontmatter),
    )


@pytest.mark.parametrize(
    "governs",
    [
        (),
        ("governs: []",),
        ("governs:", "  - '!irminsul.toml'"),
        ("governs:", "  - irminsul.toml", "  - '!irminsul.toml'"),
        ("governs:", "  - app.toml#t.k", "  - '!app.toml#t.k'"),
    ],
    ids=["no-field", "empty", "exclusion-alone", "file-excluded", "part-excluded"],
)
def test_a_stable_record_with_no_list_is_reported(tmp_path: Path, governs: tuple[str, ...]) -> None:
    write(tmp_path, "app.toml", "[t]\nk = 1\n")
    _record(tmp_path, "pick", *governs)

    [finding] = _findings(tmp_path)

    assert (finding.code, finding.severity) == ("adr-structure/missing-governs", Severity.error)


def test_a_draft_with_no_list_is_warned_and_a_superseded_record_is_not_asked(
    tmp_path: Path,
) -> None:
    _record(tmp_path, "draft", status="draft")
    _record(tmp_path, "old", "governs: [gone.py]", status="deprecated")

    findings = gate_run(load_graph(tmp_path)).run.findings

    assert [
        (f.doc_id, f.code, f.severity) for f in findings if f.code.startswith("adr-structure/")
    ] == [("draft", "adr-structure/missing-governs", Severity.warning)]


def test_a_record_whose_only_entry_names_nothing_is_not_also_said_to_have_no_list(
    tmp_path: Path,
) -> None:
    _record(tmp_path, "pick", "governs: [gone.py]")

    assert [finding.code for finding in _findings(tmp_path)] == ["adr-structure/unresolved-governs"]


def test_an_entry_that_names_nothing_is_reported_on_its_line(tmp_path: Path) -> None:
    write(tmp_path, "src/checks.py", "_SEALS = 1\n")
    _record(tmp_path, "pick", "governs:", "  - irminsul.toml", "  - src/checks.py#_SEAL")

    [finding] = _findings(tmp_path)

    assert finding.code == "adr-structure/unresolved-governs"
    assert finding.message.startswith(
        "governs entry 'src/checks.py#_SEAL' names no part of 'src/checks.py'"
    )
    assert "_SEALS" in finding.message
    assert finding.line == line_of(tmp_path, "docs/decisions/pick.md", "#_SEAL")
