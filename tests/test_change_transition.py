"""Unit tests for change transitions."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from irminsul.change.report import ChangeError
from irminsul.change.transition import TransitionPlan, plan_transition
from irminsul.checks.pipeline import run_check
from irminsul.checks.rfc_follow_through import RfcFollowThroughCheck
from irminsul.config import IrminsulConfig
from irminsul.docgraph import DocGraph, build_graph
from irminsul.fix import apply_fixes

from .conftest import DECISIONS_INDEX, file_bytes, load_graph, replace_text, write, write_doc

_ADR = "docs/decisions/0001-adr.md"


@pytest.fixture
def repo(fixture_repo: Callable[[str], Path]) -> Path:
    return fixture_repo("soft-change-binding")


def _graph(repo: Path) -> tuple[DocGraph, IrminsulConfig]:
    graph = load_graph(repo)
    return graph, graph.config


def test_accept_without_adr_blocks(repo: Path) -> None:
    graph, config = _graph(repo)
    plan = plan_transition(graph, config, "0004-draft-ready", "accepted")
    assert any(b.code == "missing-adr" for b in plan.blockers)
    assert plan.fixes == ()


def test_accept_with_unresolvable_adr_blocks(repo: Path) -> None:
    graph, config = _graph(repo)
    plan = plan_transition(
        graph, config, "0004-draft-ready", "accepted", resolved_by="docs/decisions/none.md"
    )
    assert any(b.code == "rfc-lifecycle/dangling-resolved-by" for b in plan.blockers)


def test_accept_without_affects_blocks(repo: Path) -> None:
    path = repo / "docs" / "rfcs" / "0004-draft-ready.md"
    text = path.read_text(encoding="utf-8").replace("affects:\n  - auth\n", "")
    path.write_text(text, encoding="utf-8")

    graph, config = _graph(repo)
    plan = plan_transition(graph, config, "0004-draft-ready", "accepted", resolved_by=_ADR)
    assert any(b.code == "change-binding/missing-affects" for b in plan.blockers)


def test_accept_plan_contains_coupled_edits(repo: Path) -> None:
    graph, config = _graph(repo)
    plan = plan_transition(graph, config, "0004-draft-ready", "accepted", resolved_by=_ADR)
    assert plan.blockers == ()
    descriptions = " | ".join(fix.description for fix in plan.fixes)
    assert "rfc_state: accepted" in descriptions
    assert "status: stable" in descriptions
    assert "resolved_by" in descriptions
    assert "required_updates" in descriptions
    assert "Resolution" in descriptions
    assert all(fix.requires_confirm for fix in plan.fixes)


def test_accept_note_names_the_keys_of_a_required_update(repo: Path) -> None:
    """The plan wrote `required_updates: []` beside "(list downstream docs if any)", and a
    list of path strings then failed to parse."""
    graph, config = _graph(repo)
    plan = plan_transition(graph, config, "0004-draft-ready", "accepted", resolved_by=_ADR)

    assert (
        "required_updates starts empty; list each downstream doc as a mapping with the keys "
        "path, optional reason, optional kind (create, update or review; update by default)"
    ) in plan.notes
    assert "(list downstream docs if any)" not in " ".join(f.description for f in plan.fixes)


def test_invalid_transition_blocks(repo: Path) -> None:
    graph, config = _graph(repo)
    plan = plan_transition(graph, config, "0001-accepted-good", "accepted")
    assert any(b.code == "invalid-transition" for b in plan.blockers)


def test_implemented_target_rejected(repo: Path) -> None:
    graph, config = _graph(repo)
    with pytest.raises(ChangeError) as exc:
        plan_transition(graph, config, "0001-accepted-good", "implemented")
    assert exc.value.code == 2
    assert "finalize" in str(exc.value)


def test_reject_plan_adds_rationale_stub(repo: Path) -> None:
    graph, config = _graph(repo)
    plan = plan_transition(graph, config, "0004-draft-ready", "rejected")
    assert plan.blockers == ()
    descriptions = " | ".join(fix.description for fix in plan.fixes)
    assert "rfc_state: rejected" in descriptions
    assert "Rejection Rationale" in descriptions
    assert "required_updates" not in descriptions


def test_accept_without_requirements_section_blocks(repo: Path) -> None:
    path = repo / "docs" / "rfcs" / "0004-draft-ready.md"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.split("## Requirements")[0], encoding="utf-8")

    graph, config = _graph(repo)
    plan = plan_transition(graph, config, "0004-draft-ready", "accepted", resolved_by=_ADR)
    assert any(b.code == "missing-requirements" for b in plan.blockers)


def test_accept_with_grammar_findings_blocks(repo: Path) -> None:
    graph, config = _graph(repo)
    plan = plan_transition(graph, config, "0005-draft-bad-grammar", "accepted", resolved_by=_ADR)
    codes = {b.code for b in plan.blockers}
    assert "requirement-grammar/missing-id" in codes
    assert "requirement-grammar/duplicate-id" in codes
    assert plan.fixes == ()


def test_accept_with_disposition_passes_requirements_gate(repo: Path) -> None:
    graph, config = _graph(repo)
    plan = plan_transition(graph, config, "0007-draft-disposition", "accepted", resolved_by=_ADR)
    assert plan.blockers == ()


def test_reject_does_not_require_requirements(repo: Path) -> None:
    graph, config = _graph(repo)
    plan = plan_transition(graph, config, "0003-draft-unknown-component", "rejected")
    assert plan.blockers == ()


def test_reject_with_resolved_by_blocks(repo: Path) -> None:
    graph, config = _graph(repo)
    plan = plan_transition(graph, config, "0004-draft-ready", "rejected", resolved_by=_ADR)
    assert any(b.code == "unsupported-resolved-by" for b in plan.blockers)
    assert plan.fixes == ()


def test_accept_apply_end_to_end(repo: Path) -> None:
    graph, config = _graph(repo)
    plan = plan_transition(graph, config, "0004-draft-ready", "accepted", resolved_by=_ADR)
    result = apply_fixes(repo, list(plan.fixes), dry_run=False, confirm=True)
    assert result.errors == []

    updated = build_graph(repo, config).nodes["0004-draft-ready"]
    fm = updated.frontmatter
    assert fm.rfc_state is not None and fm.rfc_state.value == "accepted"
    assert fm.status.value == "stable"
    assert fm.resolved_by == _ADR
    assert fm.required_updates == []
    assert "## Resolution" in updated.body


_RFC = "docs/rfcs/0004-draft-ready.md"
_ITEM = "- 2026-11-02: Accepted [Draft RFC ready for a decision](../rfcs/0004-draft-ready.md)."
_HEAD = (
    "---\nid: 0001-adr\ntitle: T\nstatus: stable\nsummary: T.\ngoverns: [{governs}]\n---\n\n# T\n\n"
)
_DECIDED = "Resolves [RFC-0001](../rfcs/0001-accepted-good.md).\n\n## Decision\n\nIt is so.\n"


def _record_text(tail: str = "", governs: str = _ADR) -> str:
    return _HEAD.format(governs=governs) + _DECIDED + tail


def _accept(repo: Path, resolved_by: str | None = _ADR) -> TransitionPlan:
    graph = load_graph(repo, now=date(2026, 11, 2))
    return plan_transition(
        graph, graph.config, "0004-draft-ready", "accepted", resolved_by=resolved_by
    )


def _apply(repo: Path, plan: TransitionPlan) -> None:
    assert plan.blockers == ()
    result = apply_fixes(repo, list(plan.fixes), dry_run=False, confirm=True)
    assert result.errors == []


def test_accepting_appends_a_dated_item_that_links_the_rfc(repo: Path) -> None:
    before = (repo / _ADR).read_text(encoding="utf-8")

    _apply(repo, _accept(repo))

    assert (repo / _ADR).read_text(
        encoding="utf-8"
    ) == f"{before.rstrip()}\n\n## Changes\n\n{_ITEM}\n"
    findings = run_check(RfcFollowThroughCheck, load_graph(repo))
    assert not [
        f
        for f in findings
        if f.code == "rfc-follow-through/adr-missing-rfc-link" and "0004" in f.message
    ]


@pytest.mark.parametrize(
    "resolved_by", ["docs/components/auth.md", "docs/decisions/INDEX.md", _RFC]
)
def test_a_doc_that_is_no_decision_record_is_refused_and_nothing_is_planned(
    repo: Path, resolved_by: str
) -> None:
    write(repo, "docs/decisions/INDEX.md", DECISIONS_INDEX)

    plan = _accept(repo, resolved_by)

    [blocker] = plan.blockers
    assert blocker.code == "not-a-decision-record"
    assert (
        blocker.message
        == f"`resolved_by` must name a decision record, and '{resolved_by}' is not one"
    )
    assert plan.fixes == ()


def test_a_record_named_in_the_rfcs_own_frontmatter_is_judged_too(repo: Path) -> None:
    replace_text(
        repo,
        _RFC,
        "rfc_state: draft\n",
        "rfc_state: draft\nresolved_by: docs/components/auth.md\n",
    )

    plan = _accept(repo, None)

    assert [b.code for b in plan.blockers] == ["not-a-decision-record"]


def test_a_record_named_in_the_rfcs_own_frontmatter_takes_the_item_too(repo: Path) -> None:
    replace_text(repo, _RFC, "rfc_state: draft\n", f"rfc_state: draft\nresolved_by: {_ADR}\n")

    _apply(repo, _accept(repo, None))

    assert (repo / _ADR).read_text(encoding="utf-8").endswith(f"## Changes\n\n{_ITEM}\n")


def test_a_record_that_links_the_rfc_in_its_context_still_gains_the_item(repo: Path) -> None:
    link = "[Draft RFC ready for a decision](../rfcs/0004-draft-ready.md)"
    write(repo, _ADR, _record_text(f"\n## Context\n\nIt answers {link}.\n"))

    _apply(repo, _accept(repo))

    assert (repo / _ADR).read_text(encoding="utf-8").endswith(f"## Changes\n\n{_ITEM}\n")


@pytest.mark.parametrize(
    ("tail", "expected"),
    [
        pytest.param("", f"\n## Changes\n\n{_ITEM}\n", id="no-section"),
        pytest.param(
            "\n## Changes\n\n- 2026-01-01: One.\n  wrapped.\n\n\n",
            f"\n## Changes\n\n- 2026-01-01: One.\n  wrapped.\n{_ITEM}\n",
            id="after-the-last",
        ),
        pytest.param(
            "\n## Changes\n\n- 2026-01-01: One.",
            f"\n## Changes\n\n- 2026-01-01: One.\n{_ITEM}\n",
            id="no-final-newline",
        ),
        pytest.param("\n## Changes\n", f"\n## Changes\n{_ITEM}\n", id="empty-section"),
        pytest.param(
            "\n## Changes\n\n- 2026-01-01: One.\n\nLater\n-----\n\nx\n",
            f"\n## Changes\n\n- 2026-01-01: One.\n{_ITEM}\n\nLater\n-----\n\nx\n",
            id="not-last",
        ),
        pytest.param(
            "\n```\n## Changes\n```\n",
            f"\n```\n## Changes\n```\n\n## Changes\n\n{_ITEM}\n",
            id="fenced-heading",
        ),
        pytest.param(
            "\nA\fB\u2028C\n\n## Changes\n\n- 2026-01-01: One.\n\n## Later\n\nx\n",
            f"\nA\fB\u2028C\n\n## Changes\n\n- 2026-01-01: One.\n{_ITEM}\n\n## Later\n\nx\n",
            id="form-feed-above",
        ),
    ],
)
def test_the_item_goes_after_the_last_one(repo: Path, tail: str, expected: str) -> None:
    write(repo, _ADR, _record_text(tail))

    _apply(repo, _accept(repo))

    assert (repo / _ADR).read_text(encoding="utf-8") == _record_text(expected)


def test_an_item_already_written_is_not_written_again_on_a_later_day(repo: Path) -> None:
    [item] = [fix for fix in _accept(repo).fixes if fix.path.as_posix() == _ADR]
    apply_fixes(repo, [item], dry_run=False, confirm=True)
    graph = load_graph(repo, now=date(2026, 11, 3))

    _apply(
        repo,
        plan_transition(graph, graph.config, "0004-draft-ready", "accepted", resolved_by=_ADR),
    )

    assert (repo / _ADR).read_text(encoding="utf-8").endswith(f"## Changes\n\n{_ITEM}\n")


def test_a_record_keeps_its_line_endings(repo: Path) -> None:
    text = _record_text("\n## Changes\n\n- 2026-01-01: One.\n")
    (repo / _ADR).write_bytes(text.replace("\n", "\r\n").encode())

    _apply(repo, _accept(repo))

    assert (repo / _ADR).read_bytes() == f"{text}{_ITEM}\n".replace("\n", "\r\n").encode()


@pytest.mark.parametrize(
    ("title", "written"),
    [
        (r"'A [b] c\d]'", r"A \[b\] c\\d\]"),
        ("|\n  Two\n  lines", "Two lines"),
    ],
)
def test_a_title_with_a_bracket_or_a_line_break_still_links(
    repo: Path, title: str, written: str
) -> None:
    replace_text(repo, _RFC, "title: Draft RFC ready for a decision", f"title: {title}")
    write(repo, _ADR, _record_text())

    _apply(repo, _accept(repo))

    text = (repo / _ADR).read_text(encoding="utf-8")
    assert text.endswith(f"- 2026-11-02: Accepted [{written}](../rfcs/0004-draft-ready.md).\n")
    assert load_graph(repo).inbound_weak["0004-draft-ready"] >= {"0001-adr"}


def test_an_rfc_whose_file_name_has_a_space_is_still_linked(repo: Path) -> None:
    (repo / _RFC).rename(repo / "docs/rfcs/draft (ready).md")

    _apply(repo, _accept(repo))

    text = (repo / _ADR).read_text(encoding="utf-8")
    assert text.endswith("](<../rfcs/draft (ready).md>).\n")
    assert "0001-adr" in load_graph(repo).inbound_weak["0004-draft-ready"]


def test_the_plan_names_the_item_and_writes_nothing(repo: Path) -> None:
    before = file_bytes(repo)

    plan = _accept(repo)
    result = apply_fixes(repo, list(plan.fixes), dry_run=True, confirm=True)

    assert f"add a `## Changes` item in {_ADR}" in [fix.description for fix in result.planned]
    assert file_bytes(repo) == before


def test_a_record_that_governs_none_of_the_affected_files_is_noted_with_those_that_do(
    repo: Path,
) -> None:
    write(
        repo,
        "docs/decisions/sessions.md",
        _record_text(governs="app/auth/session.py").replace("0001-adr", "sessions"),
    )

    plan = _accept(repo)

    assert (
        f"{_ADR} governs no file of the components the RFC affects (auth); "
        "these records do: docs/decisions/sessions.md"
    ) in plan.notes


def test_a_note_says_when_no_record_governs_the_affected_files(repo: Path) -> None:
    plan = _accept(repo)

    assert (
        f"{_ADR} governs no file of the components the RFC affects (auth); no record does"
    ) in plan.notes


@pytest.mark.parametrize("governs", ["app/auth/login.py", "component:auth"])
def test_a_record_that_governs_an_affected_file_draws_no_note(repo: Path, governs: str) -> None:
    write(repo, _ADR, _record_text(governs=governs))

    plan = _accept(repo)

    assert plan.blockers == ()
    assert not [note for note in plan.notes if "governs no file" in note]


@pytest.mark.parametrize("affects", ["affects: []\n", "affects:\n  - undescribed\n"])
def test_affected_components_that_describe_no_file_draw_no_note(repo: Path, affects: str) -> None:
    write_doc(repo, "docs/components/undescribed.md", doc_id="undescribed", body="# U\n")
    replace_text(repo, _RFC, "affects:\n  - auth\n", affects)

    plan = _accept(repo)

    assert plan.blockers == ()
    assert not [note for note in plan.notes if "governs no file" in note]


def test_a_draft_record_takes_the_item_and_is_asked_what_it_governs(repo: Path) -> None:
    write(repo, _ADR, _record_text().replace("status: stable", "status: draft"))

    plan = _accept(repo)
    _apply(repo, plan)

    assert (repo / _ADR).read_text(encoding="utf-8").endswith(f"## Changes\n\n{_ITEM}\n")
    assert [note for note in plan.notes if "governs no file" in note]


def test_a_rejection_writes_no_item(repo: Path) -> None:
    write(
        repo,
        _RFC,
        (repo / _RFC)
        .read_text(encoding="utf-8")
        .replace("rfc_state: draft\n", f"rfc_state: draft\nresolved_by: {_ADR}\n"),
    )
    graph, config = _graph(repo)

    plan = plan_transition(graph, config, "0004-draft-ready", "rejected")

    assert plan.blockers == ()
    assert [fix for fix in plan.fixes if fix.path.as_posix() == _ADR] == []
    assert not [note for note in plan.notes if "governs no file" in note]
