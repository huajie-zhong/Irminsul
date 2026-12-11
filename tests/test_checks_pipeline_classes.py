"""A draft doc may be unfinished; it may not be wrong about something outside it.

`status: draft` used to demote every certain finding that landed on the doc, which made
one word of frontmatter the cheapest way to turn an error into a warning.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import CliRunner

from irminsul.checks import pipeline
from irminsul.checks.base import Finding, Severity
from irminsul.checks.change_binding import ChangeBindingCheck
from irminsul.checks.pipeline import _drafts_exempt, apply_classes

from .conftest import config_toml, git_init, invoke, load_graph

runner = CliRunner()

_CONFIG = config_toml(enabled=["frontmatter", "links", "boundary"])
_INDEX = "---\nid: components\ntitle: Components\nstatus: stable\nsummary: A test doc.\n---\n\n# Components\n\n- [W](w.md)\n"


def _repo(tmp_path: Path, status: str, body: str) -> Path:
    root = tmp_path / "repo"
    (root / "docs" / "components").mkdir(parents=True)
    (root / "irminsul.toml").write_text(_CONFIG, encoding="utf-8")
    (root / "docs" / "components" / "INDEX.md").write_text(_INDEX, encoding="utf-8")
    (root / "docs" / "components" / "w.md").write_text(
        f"---\nid: w\ntitle: W\nstatus: {status}\n---\n\n# W\n\n{body}\n", encoding="utf-8"
    )
    git_init(root)
    return root


_BROKEN_LINK = "See [nothing](nowhere.md).\n\n## Scope & Limitations\n\nNone."
_UNFINISHED = "Still writing this."


@pytest.mark.parametrize("status", ["draft", "stable"])
def test_a_broken_link_fails_the_run_whatever_the_status(tmp_path: Path, status: str) -> None:
    code, output = invoke(_repo(tmp_path, status, _BROKEN_LINK), "check")
    assert "links/broken-link" in output
    assert code == 1, f"{status} silenced a finding about the world outside the doc"


def test_a_draft_is_still_allowed_to_be_unfinished(tmp_path: Path) -> None:
    code, output = invoke(_repo(tmp_path, "draft", _UNFINISHED), "check")
    assert "boundary/missing-scope-limitations" in output
    assert "warning" in output
    assert code == 0


def test_the_same_unfinished_doc_fails_once_stable(tmp_path: Path) -> None:
    code, output = invoke(_repo(tmp_path, "stable", _UNFINISHED), "check")
    assert "boundary/missing-scope-limitations" in output
    assert code == 1


@pytest.mark.parametrize(
    ("status", "code", "picked", "reported"),
    [
        ("draft", "links/broken-link", Severity.warning, Severity.error),
        ("draft", "boundary/missing-scope-limitations", Severity.error, Severity.warning),
        ("stable", "boundary/missing-scope-limitations", Severity.warning, Severity.error),
    ],
)
def test_the_severity_a_check_picks_for_a_certain_finding_is_never_the_last_word(
    tmp_path: Path, status: str, code: str, picked: Severity, reported: Severity
) -> None:
    """Draft leniency is the pipeline's alone: a warning a check chose for a draft's certain
    finding is an error again unless the code is drafts-exempt, and an error it chose for a
    drafts-exempt code on a draft is a warning."""
    graph = load_graph(_repo(tmp_path, status, _UNFINISHED))
    finding = Finding(
        check=code.split("/")[0],
        code=code,
        severity=picked,
        message="planted",
        path=Path("docs/components/w.md"),
        doc_id="w",
    )

    (classed,) = apply_classes([finding], graph)

    assert classed.severity is reported


@pytest.mark.parametrize(
    ("code", "picked", "reported"),
    [
        ("duplicate-block/copied-block", Severity.error, Severity.warning),
        ("duplicate-block/copied-block", Severity.warning, Severity.warning),
        ("glossary-discipline/unlinked-term", Severity.info, Severity.info),
        ("nothing-declares/this-code", Severity.warning, Severity.warning),
        ("nothing-declares/this-code", Severity.error, Severity.error),
    ],
)
def test_a_hint_written_as_an_error_is_reported_as_a_warning_and_an_unknown_code_as_written(
    tmp_path: Path, code: str, picked: Severity, reported: Severity
) -> None:
    graph = load_graph(_repo(tmp_path, "stable", _UNFINISHED))
    finding = Finding(
        check=code.split("/")[0],
        code=code,
        severity=picked,
        message="planted",
        path=Path("docs/components/w.md"),
        doc_id="w",
    )

    (classed,) = apply_classes([finding], graph)

    assert classed.severity is reported


@pytest.mark.parametrize(
    ("status", "code", "reported"),
    [
        ("draft", "code-references/unknown-symbol", False),
        ("stable", "code-references/unknown-symbol", True),
        ("draft", "duplicate-block/copied-block", True),
    ],
)
def test_a_hint_is_dropped_only_about_a_draft_and_only_when_its_code_is_drafts_exempt(
    tmp_path: Path, status: str, code: str, reported: bool
) -> None:
    graph = load_graph(_repo(tmp_path, status, _UNFINISHED))
    finding = Finding(
        check=code.split("/")[0],
        code=code,
        severity=Severity.warning,
        message="planted",
        path=Path("docs/components/w.md"),
        doc_id="w",
    )

    assert bool(apply_classes([finding], graph)) is reported


def test_a_draft_rfc_that_declares_an_unknown_component_is_an_error(
    fixture_repo: Callable[[str], Path],
) -> None:
    graph = load_graph(fixture_repo("soft-change-binding"))

    found = [
        (finding.doc_id, finding.severity)
        for finding in pipeline.run_check(ChangeBindingCheck, graph)
        if finding.code == "change-binding/unknown-component"
    ]

    assert found == [("0003-draft-unknown-component", Severity.error)]


def test_every_draft_exempt_code_is_a_code_some_check_explains() -> None:
    from irminsul.checks.pipeline import finding_sources

    known = {code for cls in finding_sources().values() for code in cls.explanations}
    assert _drafts_exempt(), "no check declares drafts_exempt, so the rule is unreachable"
    assert _drafts_exempt() <= known, sorted(_drafts_exempt() - known)


def test_an_error_with_an_unclassed_code_still_fails_the_run() -> None:
    """A code missing from its check's `classes` map is a mistake, and the failure mode for
    a mistake here has to be loud. Returning None made it print red and exit 0."""
    from pathlib import Path

    from irminsul.checks.base import Finding, FindingClass, Severity
    from irminsul.checks.pipeline import effective_class

    unclassed = Finding(
        check="nowhere",
        code="nowhere/unregistered",
        severity=Severity.error,
        message="something broke",
        path=Path("docs/a.md"),
    )

    assert effective_class(unclassed) is FindingClass.certain
