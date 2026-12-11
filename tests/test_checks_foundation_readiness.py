"""Tests for the foundation-readiness check."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from irminsul.checks.foundation_readiness import FoundationReadinessCheck
from irminsul.init.placeholders import placeholder_lines
from irminsul.markdown_layout import layout_of

from .conftest import run_check, write_config, write_doc


def _flagged_ids(repo: Path) -> set[str]:
    return {f.doc_id for f in run_check(FoundationReadinessCheck, repo)}


def test_scaffold_placeholders_flagged(fixture_repo: Callable[[str], Path]) -> None:
    repo = fixture_repo("soft-foundation-fresh")
    flagged = _flagged_ids(repo)
    assert "principles" in flagged
    assert "overview" in flagged


def test_scaffold_placeholders_flagged_when_docs_root_is_repo_root(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "foundation").mkdir(parents=True)
    (repo / "architecture").mkdir()
    (repo / "irminsul.toml").write_text(
        'project_name = "root-docs"\n[paths]\ndocs_root = "."\nsource_roots = []\n',
        encoding="utf-8",
    )
    (repo / "foundation" / "principles.md").write_text(
        """---
id: principles
title: Principles
status: draft
---

# Principles

Replace this paragraph with your own principle. <!-- irminsul:placeholder -->
""",
        encoding="utf-8",
    )
    (repo / "architecture" / "overview.md").write_text(
        """---
id: overview
title: Overview
status: draft
---

# Overview

Replace the diagram and prose to match your system. <!-- irminsul:placeholder -->
""",
        encoding="utf-8",
    )

    assert _flagged_ids(repo) == {"principles", "overview"}


def test_real_foundation_content_not_flagged(fixture_repo: Callable[[str], Path]) -> None:
    """`laws` quotes the marker in a code span and a fence, which mark nothing."""
    repo = fixture_repo("soft-foundation-fresh")
    assert "laws" not in _flagged_ids(repo)


def test_a_finding_points_at_the_first_marked_prompt(fixture_repo: Callable[[str], Path]) -> None:
    repo = fixture_repo("soft-foundation-fresh")
    principles = next(
        f for f in run_check(FoundationReadinessCheck, repo) if f.doc_id == "principles"
    )
    lines = (repo / "docs/foundation/principles.md").read_text(encoding="utf-8").splitlines()
    assert principles.line is not None
    assert lines[principles.line - 1].startswith("> _Replace this paragraph")


def test_a_marker_alone_on_its_line_covers_the_block_after_it() -> None:
    body = "\n".join(
        [
            "Intro.",
            "",
            "<!-- irminsul:placeholder -->",
            "```mermaid",
            "graph TD",
            "",
            "  a --> b",
            "```",
            "",
            "Authored. `<!-- irminsul:placeholder -->` is an example.",
            "- _A prompt._ <!-- irminsul:placeholder -->",
        ]
    )
    assert placeholder_lines(layout_of(body)) == [3, 4, 5, 6, 7, 8, 11]


def test_component_layer_not_scoped(fixture_repo: Callable[[str], Path]) -> None:
    """A component doc quoting a scaffold phrase is outside the check's scope."""
    repo = fixture_repo("soft-foundation-fresh")
    assert "widget" not in _flagged_ids(repo)


def test_findings_carry_a_suggestion(fixture_repo: Callable[[str], Path]) -> None:
    repo = fixture_repo("soft-foundation-fresh")
    findings = run_check(FoundationReadinessCheck, repo)
    principles = next(f for f in findings if f.doc_id == "principles")
    assert principles.suggestion is not None
    assert "irminsul seed" in principles.suggestion


def _flagged_by_body(tmp_path: Path, body: str) -> bool:
    write_config(tmp_path)
    write_doc(tmp_path, "docs/foundation/principles.md", doc_id="principles", body=body)
    return "principles" in _flagged_ids(tmp_path)


def test_a_marker_at_the_end_of_a_line_is_a_marker(tmp_path: Path) -> None:
    assert _flagged_by_body(tmp_path, "Replace this. <!-- irminsul:placeholder -->\n")


def test_a_marker_inside_a_code_span_that_wraps_is_an_example(tmp_path: Path) -> None:
    body = "Write `a marker\nword <!-- irminsul:placeholder --> as an example` and stop.\n"
    assert not _flagged_by_body(tmp_path, body)


def test_a_marker_in_an_indented_code_block_is_an_example(tmp_path: Path) -> None:
    body = "Write it like this:\n\n    <!-- irminsul:placeholder -->\n\nAnd stop.\n"
    assert not _flagged_by_body(tmp_path, body)


def test_a_marker_inside_a_fence_in_a_quote_is_an_example(tmp_path: Path) -> None:
    body = "> ```\n> <!-- irminsul:placeholder -->\n> ```\n"
    assert not _flagged_by_body(tmp_path, body)
