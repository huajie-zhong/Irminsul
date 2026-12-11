"""Tests for RequirementGrammarCheck."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from irminsul.checks import pipeline
from irminsul.checks.base import Finding, Severity
from irminsul.checks.requirement_grammar import RequirementGrammarCheck
from irminsul.cli import app

from .conftest import load_graph, run_check, set_rfc_tasks


def _findings(repo: Path) -> list[Finding]:
    return run_check(RequirementGrammarCheck, repo)


def _kinds(findings: list[Finding], doc_id: str) -> list[str]:
    return sorted(f.code.split("/", 1)[1] for f in findings if f.doc_id == doc_id)


@pytest.fixture
def repo(fixture_repo: Callable[[str], Path]) -> Path:
    return fixture_repo("soft-change-binding")


def test_well_formed_requirements_are_silent(repo: Path) -> None:
    findings = _findings(repo)
    assert _kinds(findings, "0001-accepted-good") == []
    assert _kinds(findings, "0004-draft-ready") == []


def test_disposition_is_silent(repo: Path) -> None:
    findings = _findings(repo)
    assert _kinds(findings, "0007-draft-disposition") == []


def test_docs_without_section_are_silent(repo: Path) -> None:
    findings = _findings(repo)
    assert _kinds(findings, "0003-draft-unknown-component") == []


def test_bad_grammar_kinds(repo: Path) -> None:
    findings = _findings(repo)
    assert _kinds(findings, "0005-draft-bad-grammar") == [
        "duplicate-id",
        "incomplete-scenario",
        "invalid-id",
        "invalid-provenance",
        "missing-behavior",
        "missing-id",
        "missing-provenance",
        "missing-scenario",
        "task-duplicate-id",
        "task-unresolved-component",
        "task-unresolved-req",
    ]
    reported = pipeline.run_check(RequirementGrammarCheck, load_graph(repo))
    on_draft = {f.severity for f in reported if f.doc_id == "0005-draft-bad-grammar"}
    assert on_draft == {Severity.warning}


def test_well_formed_tasks_are_silent(repo: Path) -> None:
    findings = _findings(repo)
    assert not [
        f
        for f in findings
        if f.code.startswith("requirement-grammar/task-") and f.doc_id == "0001-accepted-good"
    ]


@pytest.mark.parametrize(
    "items",
    [
        (
            "- [x] `T1` One. (req: sso-login)",
            "- [ ] `T2` Two. (req: sso-login)",
            "- [X] `T3` Three. (component: auth)",
        ),
        (
            "- [x] `T1` One. (req: sso-login)",
            "- [ ] `T2` Two. (req: sso-login)",
            "- `T3` Three. (component: auth)",
        ),
        (
            "- `T1` One. (req: sso-login)",
            "- `T2` Two. (req: sso-login)",
            "- `T3` Three. (component: auth)",
        ),
    ],
    ids=["a-box-on-every-item", "a-mixed-list", "no-box-on-any-item"],
)
def test_a_task_list_is_silent_whether_or_not_its_items_carry_a_box(
    repo: Path, items: tuple[str, ...]
) -> None:
    set_rfc_tasks(repo, "0001-accepted-good", *items)
    assert _kinds(_findings(repo), "0001-accepted-good") == []


def test_a_box_without_an_id_is_a_task_missing_its_id(repo: Path) -> None:
    set_rfc_tasks(
        repo,
        "0001-accepted-good",
        "- `T1` One. (req: sso-login)",
        "- [x] Write the parser.",
    )
    [finding] = [f for f in _findings(repo) if f.doc_id == "0001-accepted-good"]
    assert finding.code == "requirement-grammar/task-missing-id"
    assert "[x] Write the parser." in finding.message


def test_the_example_that_answers_a_missing_id_is_a_task_with_its_box(repo: Path) -> None:
    """An item with a box and no id is answered by the suggestion's example. Written with the
    id before the box, it would read as a task with no box."""
    set_rfc_tasks(
        repo, "0001-accepted-good", "- `T1` One. (req: sso-login)", "- [x] Write the parser."
    )
    [finding] = [f for f in _findings(repo) if f.doc_id == "0001-accepted-good"]
    assert finding.suggestion is not None
    example = finding.suggestion.split("`` ")[1].split(" ``")[0]

    set_rfc_tasks(repo, "0001-accepted-good", example)

    assert _kinds(_findings(repo), "0001-accepted-good") == []
    [task] = load_graph(repo).tasks["0001-accepted-good"].tasks
    assert (task.task_id, task.done) == ("T1", False)


_REFERENCE_CODES = [
    "task-empty-reference",
    "task-misplaced-reference",
    "task-multiple-references",
    "task-unresolved-component",
    "task-unresolved-req",
]


def test_each_explanation_about_a_tasks_reference_says_what_ties_a_task() -> None:
    explanations = RequirementGrammarCheck.explanations
    for kind in _REFERENCE_CODES:
        text = explanations[f"requirement-grammar/{kind}"]
        assert "Only `(req: <id>)` or `(component: <id>)` at the end of a task ties it" in text
        assert "a parenthesis of another kind, such as `(checks)` or `(requirement: x)`" in text
        assert "any other parenthesis" not in text


def test_the_other_task_explanations_do_not_say_it() -> None:
    explanations = RequirementGrammarCheck.explanations
    others = [
        code
        for code in explanations
        if code.startswith("requirement-grammar/task-") or code.endswith("/empty-tasks")
    ]
    others = [code for code in others if code.split("/")[1] not in _REFERENCE_CODES]
    assert sorted(others) == [
        "requirement-grammar/empty-tasks",
        "requirement-grammar/task-duplicate-id",
        "requirement-grammar/task-missing-id",
    ]
    for code in others:
        assert "ties it" not in explanations[code]


def test_explain_says_what_ties_a_task() -> None:
    result = CliRunner().invoke(app, ["explain", "requirement-grammar/task-unresolved-req"])
    assert result.exit_code == 0, result.output
    assert " ".join(result.output.split()).count("at the end of a task ties it") == 1


def test_task_unresolved_req_names_reference(repo: Path) -> None:
    findings = _findings(repo)
    [finding] = [
        f
        for f in findings
        if f.doc_id == "0005-draft-bad-grammar"
        and f.code == "requirement-grammar/task-unresolved-req"
    ]
    assert "'ghost-req'" in finding.message


def test_unparseable_task_list_is_reported(repo: Path) -> None:
    findings = _findings(repo)
    assert _kinds(findings, "0008-draft-unparseable-tasks") == [
        "empty-tasks",
        "task-missing-id",
        "task-missing-id",
    ]


def test_misreferenced_tasks_are_reported(repo: Path) -> None:
    findings = _findings(repo)
    assert _kinds(findings, "0009-draft-misreferenced-tasks") == [
        "task-misplaced-reference",
        "task-multiple-references",
    ]


def test_incomplete_scenario_names_missing_keyword(repo: Path) -> None:
    findings = _findings(repo)
    [incomplete] = [
        f
        for f in findings
        if f.doc_id == "0005-draft-bad-grammar"
        and f.code == "requirement-grammar/incomplete-scenario"
    ]
    assert "missing THEN" in incomplete.message
    assert "missing WHEN" not in incomplete.message


def test_mixed_disposition_flagged(repo: Path) -> None:
    findings = _findings(repo)
    assert "mixed-disposition" in _kinds(findings, "0006-draft-mixed")


def test_disposition_after_requirements_flagged(repo: Path) -> None:
    findings = _findings(repo)
    assert _kinds(findings, "0010-draft-late-disposition") == ["mixed-disposition"]


def test_quoted_grammar_declares_nothing(repo: Path) -> None:
    graph = load_graph(repo)
    section = graph.requirements["0012-draft-quoting"]
    assert section.requirements == ()
    assert section.disposition is not None
    assert _kinds(RequirementGrammarCheck().run(graph), "0012-draft-quoting") == []


def test_unbalanced_fence_does_not_swallow_the_section(repo: Path) -> None:
    graph = load_graph(repo)
    section = graph.requirements["0013-draft-tilde-fence"]
    assert [r.req_id for r in section.requirements] == ["session-timeout"]
    assert _kinds(RequirementGrammarCheck().run(graph), "0013-draft-tilde-fence") == []


def test_h1_closes_the_section(repo: Path) -> None:
    graph = load_graph(repo)
    section = graph.requirements["0011-draft-appendix"]
    assert [r.req_id for r in section.requirements] == ["rate-limit"]
    assert _kinds(RequirementGrammarCheck().run(graph), "0011-draft-appendix") == []


def test_findings_carry_lines(repo: Path) -> None:
    findings = _findings(repo)
    assert all(f.line is not None for f in findings if f.doc_id == "0005-draft-bad-grammar")
