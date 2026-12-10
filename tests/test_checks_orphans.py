"""Tests for `OrphansCheck`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from irminsul.checks.orphans import OrphansCheck

from .conftest import run_check, write_config, write_doc


def test_orphan_doc_flagged(fixture_repo: Callable[[str], Path]) -> None:
    repo = fixture_repo("soft-orphans")

    findings = run_check(OrphansCheck, repo)
    flagged_ids = {f.doc_id for f in findings}
    assert "stranded" in flagged_ids


def test_an_index_is_placed_by_its_own_folder(tmp_path: Path) -> None:
    """Nothing links to either index: each is the index of its own folder, which places it."""
    write_config(tmp_path)
    write_doc(tmp_path, "docs/components/INDEX.md", doc_id="components", body="Index.")
    write_doc(tmp_path, "docs/components/widget/INDEX.md", doc_id="widget", body="Index.")
    write_doc(tmp_path, "docs/guides/INDEX.md", doc_id="guides", body="Index.")

    assert run_check(OrphansCheck, tmp_path) == []


def test_a_doc_in_a_sub_folder_with_an_inbound_link_is_not_an_orphan(tmp_path: Path) -> None:
    write_config(tmp_path)
    write_doc(
        tmp_path,
        "docs/components/core/hub.md",
        doc_id="hub",
        body="Back to the [overview](../../architecture/core/overview.md).",
    )
    write_doc(
        tmp_path,
        "docs/architecture/core/overview.md",
        doc_id="overview",
        body="See the [hub](../../components/core/hub.md).",
    )
    write_doc(tmp_path, "docs/components/core/lone.md", doc_id="lone", body="Nothing links here.")

    flagged = {f.doc_id for f in run_check(OrphansCheck, tmp_path)}

    assert flagged == {"lone"}


def test_sibling_of_index_not_orphan(fixture_repo: Callable[[str], Path]) -> None:
    repo = fixture_repo("soft-orphans")

    findings = run_check(OrphansCheck, repo)
    flagged_ids = {f.doc_id for f in findings}
    assert "widget-internals" not in flagged_ids


def test_finding_has_suggestion(fixture_repo: Callable[[str], Path]) -> None:
    repo = fixture_repo("soft-orphans")

    findings = run_check(OrphansCheck, repo)
    stranded = next(f for f in findings if f.doc_id == "stranded")
    assert stranded.suggestion is not None
    assert "INDEX" in stranded.suggestion or "link" in stranded.suggestion.lower()


def test_an_rfc_in_a_sub_folder_placed_only_by_its_own_resolved_by_is_an_orphan(
    tmp_path: Path,
) -> None:
    """Nothing links to the RFC and the record does not link back: its own `resolved_by`
    places it no more than an RFC that names no doc."""
    write_config(tmp_path)
    write_doc(tmp_path, "docs/decisions/record.md", doc_id="record", body="Decides.")
    write_doc(
        tmp_path,
        "docs/rfcs/old/resolved.md",
        doc_id="resolved",
        body="Proposes.",
        frontmatter_extra=["rfc_state: implemented", "resolved_by: docs/decisions/record.md"],
    )
    write_doc(tmp_path, "docs/rfcs/old/open.md", doc_id="open", body="Proposes.")

    flagged = {f.doc_id for f in run_check(OrphansCheck, tmp_path)}

    assert flagged == {"resolved", "open"}


def test_a_decision_record_in_a_sub_folder_with_nothing_placing_it_is_an_orphan(
    tmp_path: Path,
) -> None:
    write_config(tmp_path)
    write_doc(tmp_path, "docs/decisions/old/a-record.md", doc_id="a-record", body="Decides.")
    write_doc(tmp_path, "docs/decisions/kept.md", doc_id="kept", body="Decides.")

    findings = run_check(OrphansCheck, tmp_path)

    assert [(f.code, f.doc_id) for f in findings] == [("orphans/orphan-doc", "a-record")]


def test_a_decision_record_in_a_sub_folder_is_placed_by_a_link(tmp_path: Path) -> None:
    write_config(tmp_path)
    write_doc(tmp_path, "docs/decisions/old/a-record.md", doc_id="a-record", body="Decides.")
    write_doc(
        tmp_path,
        "docs/decisions/kept.md",
        doc_id="kept",
        body="See [the old record](old/a-record.md).",
    )

    assert run_check(OrphansCheck, tmp_path) == []


def test_a_first_doc_directly_in_a_layers_folder_is_placed_with_no_index(tmp_path: Path) -> None:
    write_config(tmp_path)
    write_doc(tmp_path, "docs/components/widget.md", doc_id="widget", body="Nothing links here.")

    assert run_check(OrphansCheck, tmp_path) == []


def test_a_doc_directly_in_a_layers_folder_is_placed_beside_an_index(tmp_path: Path) -> None:
    write_config(tmp_path)
    write_doc(tmp_path, "docs/components/INDEX.md", doc_id="components", body="Index.")
    write_doc(tmp_path, "docs/components/widget.md", doc_id="widget", body="Nothing links here.")

    assert run_check(OrphansCheck, tmp_path) == []


@pytest.mark.parametrize(
    ("layer_path", "folder"),
    [("parts", "docs/parts"), ("sys/parts", "docs/sys/parts")],
)
def test_a_layer_at_another_path_places_the_docs_directly_in_its_folder(
    tmp_path: Path, layer_path: str, folder: str
) -> None:
    write_config(tmp_path, extra=f'[layers.components]\npath = "{layer_path}"\n')
    write_doc(tmp_path, f"{folder}/widget.md", doc_id="widget", body="Nothing links here.")
    write_doc(tmp_path, f"{folder}/inner/refunds.md", doc_id="refunds", body="Nor here.")
    write_doc(tmp_path, "docs/components/stray.md", doc_id="stray", body="No layer's folder.")

    flagged = {f.doc_id for f in run_check(OrphansCheck, tmp_path)}

    assert flagged == {"refunds", "stray"}


def test_a_doc_in_a_sub_folder_of_a_layer_with_nothing_placing_it_is_an_orphan(
    tmp_path: Path,
) -> None:
    write_config(tmp_path)
    write_doc(
        tmp_path, "docs/components/payments/refunds.md", doc_id="refunds", body="Nothing links."
    )

    findings = run_check(OrphansCheck, tmp_path)

    assert [(f.code, f.doc_id) for f in findings] == [("orphans/orphan-doc", "refunds")]


def test_a_sub_folder_with_an_index_places_its_docs(tmp_path: Path) -> None:
    write_config(tmp_path)
    write_doc(tmp_path, "docs/components/payments/INDEX.md", doc_id="payments", body="Index.")
    write_doc(
        tmp_path, "docs/components/payments/refunds.md", doc_id="refunds", body="Nothing links."
    )

    assert run_check(OrphansCheck, tmp_path) == []


@pytest.mark.parametrize(
    ("source", "extra", "target"),
    [
        ("docs/components/user.md", "depends_on: [target]", "docs/components/inner/target.md"),
        ("docs/rfcs/user.md", "implements: [target]", "docs/components/inner/target.md"),
        (
            "docs/rfcs/user.md",
            "resolved_by: docs/decisions/inner/target.md",
            "docs/decisions/inner/target.md",
        ),
    ],
)
def test_a_doc_in_a_sub_folder_is_placed_by_a_field_of_another_doc(
    tmp_path: Path, source: str, extra: str, target: str
) -> None:
    write_config(tmp_path)
    write_doc(tmp_path, target, doc_id="target", body="Named by one field.")
    write_doc(tmp_path, source, doc_id="user", body="Names it.", frontmatter_extra=[extra])
    write_doc(tmp_path, "docs/components/inner/lone.md", doc_id="lone", body="Nothing names it.")

    flagged = {f.doc_id for f in run_check(OrphansCheck, tmp_path)}

    assert flagged == {"lone"}
