"""Tests for the GlobsCheck."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

import irminsul.source_tree as source_tree_module
from irminsul.checks import Severity
from irminsul.checks.globs import GlobsCheck, SourceWalkIssue, SourceWalkResult

from .conftest import component_doc, findings_of, run_check, write, write_config


def _run(repo: Path) -> list:
    return run_check(GlobsCheck, repo)


def test_good_fixture_has_no_glob_findings(
    fixture_repo: Callable[[str], Path],
) -> None:
    findings = _run(fixture_repo("good"))
    assert [f for f in findings if f.severity == Severity.error] == []


def test_bad_globs_fixture_flags_each_unmatched_pattern(
    fixture_repo: Callable[[str], Path],
) -> None:
    findings = _run(fixture_repo("bad-globs"))
    error_messages = [f.message for f in findings if f.severity == Severity.error]

    # The real pattern (app/real.py) should NOT be flagged.
    assert not any("app/real.py" in m for m in error_messages)
    # The two dead patterns should both be flagged.
    assert any("app/missing/*.py" in m for m in error_messages)
    assert any("lib/ghost.py" in m for m in error_messages)


def test_missing_source_root_warns(tmp_path: Path) -> None:
    (tmp_path / "irminsul.toml").write_text(
        'project_name = "missing-root"\n\n'
        '[paths]\ndocs_root = "docs"\nsource_roots = ["does-not-exist"]\n',
        encoding="utf-8",
    )
    (tmp_path / "docs" / "components").mkdir(parents=True)
    (tmp_path / "docs" / "components" / "x.md").write_text(
        "---\nid: x\ntitle: X\nstatus: stable\n---\nbody\n",
        encoding="utf-8",
    )
    findings = run_check(GlobsCheck, tmp_path)

    assert any(f.severity == Severity.warning and "does-not-exist" in f.message for f in findings)


def test_source_walk_issues_become_glob_findings(
    fixture_repo: Callable[[str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = fixture_repo("good")
    result = SourceWalkResult(
        files=[(repo / "app" / "composer.py", "app/composer.py")],
        missing_roots=[],
        issues=[
            SourceWalkIssue(
                kind="source-root-escape",
                root="app",
                path="app/escape.py",
                message="escape",
            ),
            SourceWalkIssue(
                kind="broken-symlink",
                root="app",
                path="app/broken.py",
                message="broken",
            ),
        ],
    )
    monkeypatch.setattr(source_tree_module, "walk_configured_source_files", lambda *_: result)

    findings = _run(repo)

    by_code = {finding.code: finding for finding in findings}
    assert by_code["globs/source-root-escape"].severity == Severity.error
    assert by_code["globs/broken-symlink"].severity == Severity.error


def test_a_glob_whose_files_its_doc_leaves_out_is_reported_and_the_exclusion_is_not(
    tmp_path: Path,
) -> None:
    """The doc's exclusions are given as the cause only where they are: another glob of that doc
    matches no file with or without them. An exclusion that matches no file is not reported."""
    write_config(tmp_path, source_roots=["app"], enabled=["globs"])
    write(tmp_path, "app/a.py", "A = 1\n")
    entries = ("app/*.py", "app/none.py", "!app/a.py", "!app/gone.py")
    write(tmp_path, "docs/components/x.md", component_doc("x", *entries))

    found = findings_of(tmp_path, "globs/empty-describes-pattern")

    assert [f["message"] for f in found] == [
        "describes pattern 'app/*.py' matched zero files: the doc's own `!` entries leave out "
        "every file it would match",
        "describes pattern 'app/none.py' matched zero files",
    ]


@pytest.mark.parametrize("unreadable", ["app/[z-a].py", "app/b.py\\"])
def test_a_glob_that_does_not_compile_matches_no_file_and_says_why(
    tmp_path: Path, unreadable: str
) -> None:
    write_config(tmp_path, source_roots=["app"], enabled=["globs", "uniqueness"])
    write(tmp_path, "app/a.py", "A = 1\n")
    in_yaml = unreadable.replace("\\", "\\\\")
    write(tmp_path, "docs/components/x.md", component_doc("x", "app/a.py", in_yaml))

    found = findings_of(tmp_path, "globs/empty-describes-pattern")

    assert [f["message"] for f in found] == [
        f"describes pattern '{unreadable}' matched zero files: "
        "it does not compile as a gitignore pattern"
    ]
    assert findings_of(tmp_path, "uniqueness/undocumented-file") == []


def test_an_exclusion_that_does_not_compile_leaves_out_nothing(tmp_path: Path) -> None:
    write_config(tmp_path, source_roots=["app"], enabled=["globs", "uniqueness"])
    write(tmp_path, "app/a.py", "A = 1\n")
    write(tmp_path, "docs/components/x.md", component_doc("x", "app/*.py", "!"))

    assert findings_of(tmp_path, "globs/empty-describes-pattern") == []
    assert findings_of(tmp_path, "uniqueness/undocumented-file") == []
