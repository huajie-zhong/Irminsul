"""Tests for the SchemaLeakCheck."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from irminsul.checks import Severity
from irminsul.checks.schema_leak import SchemaLeakCheck

from .conftest import check_findings, invoke, run_check, write, write_config


def _run(repo: Path) -> list:
    return run_check(SchemaLeakCheck, repo)


def test_good_fixture_has_no_schema_leak_findings(
    fixture_repo: Callable[[str], Path],
) -> None:
    findings = _run(fixture_repo("good"))
    assert findings == []


def test_bad_schema_leak_flags_class_in_components(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = fixture_repo("bad-schema-leak")
    findings = _run(repo)
    assert {f.severity for f in findings} == {Severity.warning}
    leaky_findings = [f for f in findings if f.path and "leaky.md" in f.path.as_posix()]

    # Should flag at least the Pydantic class line and the TS interface line.
    assert len(leaky_findings) >= 2
    doc_lines = (repo / "docs/components/leaky.md").read_text(encoding="utf-8").splitlines()
    flagged = {doc_lines[f.line - 1] for f in leaky_findings if f.line is not None}
    assert "class Thing(BaseModel):" in flagged
    assert "interface Thing {" in flagged


def test_bad_schema_leak_does_not_flag_outside_protected_glob(
    fixture_repo: Callable[[str], Path],
) -> None:
    """guides/thing.md contains the same class def, but lives outside the
    protected glob (docs/components/**) — must NOT be flagged."""
    findings = _run(fixture_repo("bad-schema-leak"))
    outside_findings = [f for f in findings if f.path and "guides" in f.path.as_posix()]
    assert outside_findings == []


def test_bad_schema_leak_ignores_toml_fenced_block(
    fixture_repo: Callable[[str], Path],
) -> None:
    """A ```toml fenced block in leaky.md mentions `class` and `interface` —
    fence-aware scanning should skip it."""
    findings = _run(fixture_repo("bad-schema-leak"))
    messages = [f.message for f in findings]
    # The toml block has `class = "ok"` which should never trigger a finding.
    # Hard to assert exactly which line was skipped, but we can assert the
    # total count corresponds only to the python+ts blocks (2 findings),
    # not 3+.
    leaky_count = len([f for f in findings if f.path and "leaky.md" in f.path.as_posix()])
    assert leaky_count == 2, f"expected 2 findings, got {leaky_count}: {messages}"


_MODEL = "```python\nclass Settings(BaseModel):\n    name: str\n```\n"
_WAIVER = '<!-- irminsul:ignore schema-leak/pattern-match reason="what a user writes" -->\n'


def _model_repo(tmp_path: Path, body: str) -> Path:
    repo = tmp_path / "r"
    write_config(repo, enabled=["schema-leak"])
    front = "---\nid: settings\ntitle: Settings\nstatus: stable\nsummary: Settings.\n---\n\n"
    write(repo, "docs/components/settings.md", f"{front}# Settings\n\nA user writes:\n\n{body}")
    return repo


def test_a_model_in_a_fence_is_a_hint_that_fails_a_run_only_under_fail_on_hint(
    tmp_path: Path,
) -> None:
    repo = _model_repo(tmp_path, _MODEL)

    assert [(f["code"], f["severity"], f["line"]) for f in check_findings(repo)] == [
        ("schema-leak/pattern-match", "warning", 13)
    ]
    assert invoke(repo, "check")[0] == 0
    assert invoke(repo, "check", "--fail-on", "hint")[0] == 1


def test_an_ignore_comment_above_the_fence_answers_a_users_model(tmp_path: Path) -> None:
    assert check_findings(_model_repo(tmp_path, _WAIVER + _MODEL)) == []


def test_an_ignore_comment_answers_a_model_after_a_line_separator_in_the_doc(
    tmp_path: Path,
) -> None:
    """U+2028 is no line break to the parser or to git, so the comment's line is the finding's."""
    assert (
        check_findings(
            _model_repo(tmp_path, "One\u2028two.\n\n" + _WAIVER + "class Settings(BaseModel):\n")
        )
        == []
    )
