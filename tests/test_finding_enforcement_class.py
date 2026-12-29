"""What a finding enforces as, and that every surface answers the same way.

The draft exemption demotes a certain finding to a warning. Before this was pinned, the
three surfaces disagreed about what that demoted finding then was: the JSON said
`certain`, the exit code treated it as a hint, and the ignore-comment rule kept treating
it as certain. Those tests fix the relationship rather than any one surface: a demoted
finding enforces as nothing, and the exit code, the JSON and the ignore rule agree.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from irminsul.checks.base import Finding, FindingClass, Severity
from irminsul.checks.pipeline import effective_class, failing_findings
from irminsul.cli import app

from .conftest import write, write_config

runner = CliRunner()

_ADR = """---
id: {slug}
title: "ADR: {slug}"
status: {status}
describes: []
governs: [irminsul.toml]
---

# ADR: {slug}

## Context

Some situation prompted a decision.

## Decision

We will do the thing.
"""


def _repo(root: Path, status: str) -> Path:
    write_config(
        root, project_name="t", source_roots=["app"], enabled=["frontmatter", "adr-structure"]
    )
    write(root, "app/.gitkeep", "")
    write(root, "docs/decisions/0001-bare.md", _ADR.format(slug="0001-bare", status=status))
    return root


def _findings(root: Path, *extra: str) -> tuple[int, list[dict[str, str]]]:
    result = runner.invoke(app, ["check", "--format", "json", "--path", str(root), *extra])
    payload = json.loads(result.output)
    return result.exit_code, [f for f in payload["findings"] if f["check"] == "adr-structure"]


def _exit(root: Path, *extra: str) -> int:
    return runner.invoke(app, ["check", "--path", str(root), *extra]).exit_code


@pytest.mark.parametrize(
    ("status", "enforced", "severity"),
    [("draft", None, "warning"), ("stable", "certain", "error")],
)
def test_a_finding_reports_its_declared_and_its_effective_class(
    tmp_path: Path, status: str, enforced: str | None, severity: str
) -> None:
    """`class` stays the code's own, so `explain` and the ignore rule still recognise it;
    `effective_class` is what this occurrence enforces as: nothing while a draft is excused
    it, and certain on a stable doc."""
    root = _repo(tmp_path, status)

    _, findings = _findings(root)

    assert findings
    for finding in findings:
        assert finding["code"] == "adr-structure/missing-section"
        assert finding["class"] == "certain"
        assert finding["effective_class"] == enforced
        assert finding["severity"] == severity


def test_failing_on_hints_fails_on_a_hint_and_not_on_what_a_draft_is_excused() -> None:
    demoted = Finding(
        check="frontmatter",
        code="frontmatter/missing-summary",
        severity=Severity.warning,
        message="planted",
    )
    hint = Finding(
        check="code-references",
        code="code-references/unknown-symbol",
        severity=Severity.warning,
        message="planted",
    )

    assert effective_class(demoted) is None
    assert effective_class(hint) is FindingClass.hint
    assert failing_findings([demoted, hint], {FindingClass.hint}) == [hint]


def test_a_fresh_draft_rfc_and_decision_record_do_not_fail_a_run_that_fails_on_hints(
    tmp_path: Path,
) -> None:
    """An RFC in flight on the main branch is a normal state, and its unfinished sections
    are what a draft is excused."""
    root = tmp_path / "r"
    write_config(
        root,
        enabled=["frontmatter", "rfc-structure", "adr-structure", "requirement-grammar"],
    )
    (root / "docs").mkdir()
    for kind, title in (("rfc", "Export rows"), ("adr", "Adopt rows")):
        made = runner.invoke(app, ["new", kind, title, "--path", str(root)])
        assert made.exit_code == 0, made.output

    result = runner.invoke(
        app, ["check", "--format", "json", "--fail-on", "hint", "--path", str(root)]
    )
    warnings = [f for f in json.loads(result.output)["findings"] if f["severity"] == "warning"]

    assert warnings
    assert {(f["class"], f["effective_class"]) for f in warnings} == {("certain", None)}
    assert result.exit_code == 0, result.output


@pytest.mark.parametrize(("status", "exits"), [("draft", [0, 0, 0, 0]), ("stable", [1, 1, 1, 1])])
def test_the_effective_class_predicts_the_exit_code(
    tmp_path: Path, status: str, exits: list[int]
) -> None:
    root = _repo(tmp_path, status)

    runs = [(), ("--fail-on", "certain"), ("--fail-on", "hint"), ("--fail-on", "hint,time")]
    assert [_exit(root, *extra) for extra in runs] == exits


def test_severity_is_the_effective_class_in_the_older_vocabulary(tmp_path: Path) -> None:
    """The two must not drift: an error is exactly an effectively-certain finding."""
    for status in ("draft", "stable"):
        root = _repo(tmp_path / status, status)
        _, findings = _findings(root)
        assert findings
        for finding in findings:
            errored = finding["severity"] == "error"
            assert errored == (finding["effective_class"] == "certain")


def test_a_demoted_finding_is_still_not_silenceable(tmp_path: Path) -> None:
    """Suppression reads the declared class, because a comment names a code and cannot
    depend on the status of the doc it happens to land in. Demotion is not a way in."""
    root = _repo(tmp_path, "draft")
    doc = root / "docs" / "decisions" / "0001-bare.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace(
            "# ADR: 0001-bare",
            "# ADR: 0001-bare\n\n<!-- irminsul:ignore adr-structure/missing-section "
            'reason="it is only a draft" -->',
        ),
        encoding="utf-8",
    )

    _, findings = _findings(root)

    assert [f["code"] for f in findings] == ["adr-structure/missing-section"] * 3
