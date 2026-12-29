"""End-to-end tests for the `siblings` layout.

The supported story: an open-source code repository whose Irminsul docs tree
stays private. One layout makes that work — a parent workspace directory
holding two separate git repositories side by side:

    workspace/
      code/     the public repo
      docs/     the private repo; holds irminsul.toml and docs/

`paths.source_roots` reach out through `../code/...`, and git-time lookups
resolve through each file's own nearest enclosing `.git`, which is what lets
every check work across the repository boundary. Files outside the docs repo
carry a source-root-relative display path, so a claim on `../code/src/core.py`
is written `core.py`.

These need real git history, so each test bootstraps both repos in `tmp_path`.
"""

from __future__ import annotations

import datetime as _dt
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from irminsul.cli import app
from irminsul.git.mtime import last_commit_time_any_repo
from irminsul.git.reader import GitReader

from .conftest import (
    commit_all,
    findings_of,
    git,
    reviewed,
    run_check,
    seed_repo,
    write,
    write_config,
)

runner = CliRunner()

_DOC = """---
id: core
title: Core
status: stable
summary: A test doc.
describes:
  - {claim}
recommended_tests:
  - tests/
---

# Core

The core module.

## Scope & Limitations
None.
"""

_INDEX = """---
id: components
title: Components
status: stable
summary: A test doc.
describes: []
recommended_tests:
  - tests/
---

# Components

- [`core`](core.md)

## Scope & Limitations
Index.
"""


def _build_siblings(
    tmp_path: Path,
    *,
    doc_when: _dt.datetime | None = None,
    code_when: _dt.datetime | None = None,
) -> Path:
    """A workspace holding a public `code/` repo and a private `docs/` repo.

    Returns the docs repo root — the directory irminsul is invoked from, and
    the one that owns `irminsul.toml`.
    """
    workspace = tmp_path / "workspace"

    src = workspace / "code" / "src"
    src.mkdir(parents=True)
    (src / "core.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    seed_repo(workspace / "code", "public code", when=code_when)

    docs_repo_root = workspace / "docs"
    docs_repo_root.mkdir(parents=True, exist_ok=True)
    write_config(docs_repo_root, project_name="private-docs", source_roots=["../code/src"])
    (docs_repo_root / "tests").mkdir()
    (docs_repo_root / "tests" / ".keep").write_text("", encoding="utf-8")
    components = docs_repo_root / "docs" / "components"
    components.mkdir(parents=True)
    (components / "INDEX.md").write_text(_INDEX, encoding="utf-8")
    (components / "core.md").write_text(_DOC.format(claim="core.py"), encoding="utf-8")
    seed_repo(docs_repo_root, "private docs repo", when=doc_when)
    return docs_repo_root


def _write_claim_doc(repo_root: Path, evidence: str) -> None:
    """A foundation doc whose claim cites a file in the sibling code repo.

    `claim-provenance` only inspects `foundation/` and `architecture/`,
    so the claim has to live there for the evidence spelling to be exercised.
    """
    foundation = repo_root / "docs" / "foundation"
    foundation.mkdir(parents=True, exist_ok=True)
    (foundation / "purpose.md").write_text(
        "\n".join(
            [
                "---",
                "id: purpose",
                "title: Purpose",
                "status: stable",
                "summary: A test doc.",
                "describes: []",
                "claims:",
                "  - id: core-works",
                "    state: implemented",
                "    kind: feature",
                "    claim: The core module exists.",
                "    evidence:",
                f"      - {evidence}",
                "---",
                "",
                "# Purpose",
                "",
                "The core module is real. <!-- claim:core-works -->",
                "",
                "## Scope & Limitations",
                "None.",
            ]
        ),
        encoding="utf-8",
    )


def _claim_findings(repo_root: Path) -> list[str]:
    from irminsul.checks.claim_provenance import ClaimProvenanceCheck

    return [f.message for f in run_check(ClaimProvenanceCheck, repo_root)]


def test_claim_evidence_uses_the_source_root_relative_spelling(tmp_path: Path) -> None:
    """One spelling for the whole tool. `describes:` and the source walk
    address a sibling source file by its source-root-relative
    display path, and `claims[].evidence` now reads the same spelling — so a
    claim on `../code/src/core.py` is written `core.py`, exactly as the doc
    glob writes it."""
    repo_root = _build_siblings(tmp_path)
    _write_claim_doc(repo_root, "core.py")

    assert _claim_findings(repo_root) == []


def test_claim_evidence_rejects_the_dot_dot_escape(tmp_path: Path) -> None:
    """The escape hatch is gone now that the display spelling resolves. It only
    ever worked by accident — nothing validated it — and it contradicted the
    spelling every other subsystem requires."""
    repo_root = _build_siblings(tmp_path)
    _write_claim_doc(repo_root, "../code/src/core.py")

    messages = _claim_findings(repo_root)

    assert any("must not be absolute or escape the tree with '..'" in m for m in messages)


def test_claim_evidence_names_the_sibling_file_the_docs_repo_shadows(tmp_path: Path) -> None:
    """The code repo's package readme under `src/` displays as `README.md`,
    the spelling of the docs repo's own readme. `describes:` and the source
    walk read the sibling file, and evidence has to mean the same one. It used
    to resolve to the docs-repo readme instead, and the only spelling that
    reached the sibling file — `../code/src/README.md` — is the escape the
    checker rejects, so no spelling was right. `globs` reports the collision
    so the root can be narrowed; the claim itself is sound."""
    from irminsul.checks.globs import GlobsCheck

    repo_root = _build_siblings(tmp_path)
    (tmp_path / "workspace" / "code" / "src" / "README.md").write_text("# pkg\n", encoding="utf-8")
    (repo_root / "README.md").write_text("# private docs\n", encoding="utf-8")
    _write_claim_doc(repo_root, "README.md")

    assert _claim_findings(repo_root) == []

    ambiguous = [
        f for f in run_check(GlobsCheck, repo_root) if f.code == "globs/ambiguous-source-display"
    ]
    assert len(ambiguous) == 1
    assert "'README.md' names 2 files" in ambiguous[0].message


def test_claim_evidence_drift_crosses_the_repo_boundary(tmp_path: Path) -> None:
    """Resolution is not only for the exists/does-not-exist gate: the drift scan
    reads the same spelling, so it can pull the evidence's commit time from the
    sibling code repo and compare it against the doc's time in the docs repo.
    Before the spelling was unified this silently found nothing, because
    `repo_root / 'core.py'` does not exist."""
    repo_root = _build_siblings(tmp_path, doc_when=_dt.datetime(2024, 1, 1, tzinfo=_dt.UTC))
    _write_claim_doc(repo_root, "core.py")
    commit_all(repo_root, "claim doc", when=_dt.datetime(2024, 1, 1, tzinfo=_dt.UTC))

    messages = _claim_findings(repo_root)

    assert messages == ["claim 'core-works' cites evidence changed after the doc: 'core.py'"]


def test_sibling_evidence_nobody_changed_has_not_drifted_inside_a_hook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo_root = _build_siblings(tmp_path, code_when=_dt.datetime(2026, 1, 1, tzinfo=_dt.UTC))
    _write_claim_doc(repo_root, "core.py")
    commit_all(repo_root, "claim doc", when=_dt.datetime(2026, 1, 2, tzinfo=_dt.UTC))
    monkeypatch.setenv("GIT_DIR", str(repo_root / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(repo_root / ".git" / "index"))

    assert _claim_findings(repo_root) == []


def test_claim_evidence_that_names_nothing_is_still_an_error(tmp_path: Path) -> None:
    """The mirror: widening the spelling must not make every string resolve."""
    repo_root = _build_siblings(tmp_path)
    _write_claim_doc(repo_root, "gone.py")

    messages = _claim_findings(repo_root)

    assert any("evidence path does not exist: 'gone.py'" in m for m in messages)


def test_a_dotfile_in_the_sibling_repo_is_not_source_evidence(tmp_path: Path) -> None:
    """The source walk excludes dot directories, so a spelling that resolves
    into the sibling repo's `.hidden/` must not read as implementation
    evidence — the in-repo branch refuses the identical spelling, and
    containment alone is not enough."""
    repo_root = _build_siblings(tmp_path)
    hidden = repo_root.parent / "code" / "src" / ".hidden"
    hidden.mkdir(parents=True)
    (hidden / "x.py").write_text("x = 1\n", encoding="utf-8")
    _write_claim_doc(repo_root, ".hidden/x.py")

    messages = _claim_findings(repo_root)

    assert any("no evidence appropriate for state 'implemented'" in m for m in messages)


def test_checks_pass_across_the_repo_boundary(tmp_path: Path) -> None:
    repo_root = _build_siblings(tmp_path)
    result = runner.invoke(app, ["check", "--path", str(repo_root)])
    assert result.exit_code == 0, result.output
    assert "0 errors, 0 warnings" in result.output


def test_claims_resolve_into_the_sibling_code_repo(tmp_path: Path) -> None:
    """A doc's claim is matched against the sibling repo's files, addressed by
    the source-root-relative display path they carry."""
    repo_root = _build_siblings(tmp_path)
    result = runner.invoke(app, ["context", "docs/components/core.md", "--path", str(repo_root)])
    assert result.exit_code == 0, result.output
    assert "owner: core" in result.output
    assert "source claims: core.py" in result.output


def test_a_claim_on_a_missing_sibling_file_is_an_error(tmp_path: Path) -> None:
    """The mirror of the resolving case: the glob really is evaluated against
    the sibling repo, so a claim with nothing behind it still fails."""
    repo_root = _build_siblings(tmp_path)
    doc = repo_root / "docs" / "components" / "core.md"
    doc.write_text(doc.read_text(encoding="utf-8").replace("- core.py", "- gone.py"))

    result = runner.invoke(app, ["check", "--path", str(repo_root)])
    assert result.exit_code == 1, result.output
    assert "'gone.py' matched zero files" in result.output


def test_sibling_source_paths_map_to_their_display_spelling(tmp_path: Path) -> None:
    """`context ../code/src/core.py` — the spelling a shell tab-completes — is
    the real location of a file the tool addresses as `core.py`. An existing
    path under a configured external source root maps to that display spelling
    instead of being refused as outside the repo."""
    repo_root = _build_siblings(tmp_path)
    result = runner.invoke(app, ["context", "../code/src/core.py", "--path", str(repo_root)])
    assert result.exit_code == 0, result.output
    assert "owner: core" in result.output


def test_paths_outside_every_source_root_are_still_refused(tmp_path: Path) -> None:
    """The mirror: the mapping covers configured external roots only. A real
    file outside the repo and outside every root has no display spelling, so
    it is refused exactly as before."""
    repo_root = _build_siblings(tmp_path)
    stray = repo_root.parent / "stray.py"
    stray.write_text("x = 1\n", encoding="utf-8")
    result = runner.invoke(app, ["context", "../stray.py", "--path", str(repo_root)])
    assert result.exit_code == 2
    assert "outside the repo" in result.output


def test_sibling_source_files_answer_to_their_display_spelling(tmp_path: Path) -> None:
    """The spelling that does work, and the one `describes:` and
    `claims[].evidence` already require: source-root-relative. Without it the
    layout had no spelling at all for its own source files — `../code/...` is
    outside the repo, and `core.py` did not exist under the docs repo."""
    repo_root = _build_siblings(tmp_path)
    result = runner.invoke(app, ["context", "core.py", "--path", str(repo_root)])
    assert result.exit_code == 0, result.output
    assert "owner: core" in result.output


def test_a_display_spelling_that_names_nothing_is_reported_as_missing(tmp_path: Path) -> None:
    """The mirror: the fallback resolves real files under a configured root, it
    does not accept any string that happens to look like one. Such a string is a
    file that does not exist, and no doc's glob owns it."""
    repo_root = _build_siblings(tmp_path)
    result = runner.invoke(app, ["context", "gone.py", "--path", str(repo_root)])
    assert result.exit_code == 1
    assert "gone.py: no owning doc found (does not exist)" in result.output


def test_a_sibling_file_git_ignores_is_still_there_when_the_user_types_it(tmp_path: Path) -> None:
    """A doc naming it is reported, but the question is about a file on disk."""
    repo_root = _build_siblings(tmp_path)
    code = repo_root.parent / "code"
    write(code, ".gitignore", "gen/\n")
    write(code, "src/gen/client.py", "x = 1\n")

    result = runner.invoke(app, ["context", "gen/client.py", "--path", str(repo_root)])

    assert "gen/client.py: no owning doc found" in result.output
    assert "does not exist" not in result.output


def test_new_component_does_not_call_an_ignored_sibling_file_missing(tmp_path: Path) -> None:
    repo_root = _build_siblings(tmp_path)
    code = repo_root.parent / "code"
    write(code, ".gitignore", "gen/\n")
    write(code, "src/gen/client.py", "x = 1\n")

    result = runner.invoke(
        app,
        ["new", "component", "g1", "--describes", "gen/client.py", "--path", str(repo_root)],
    )

    assert result.exit_code == 0, result.output
    assert "does not exist" not in result.output


def test_a_new_file_under_a_sibling_root_is_owned_by_the_glob_that_covers_it(
    tmp_path: Path,
) -> None:
    """Before a file is created in the code repository, `context ../code/src/extra.py` maps it to
    the display spelling `extra.py` and names the doc whose `describes:` glob would own it."""
    repo_root = _build_siblings(tmp_path)
    doc = repo_root / "docs" / "components" / "core.md"
    doc.write_text(_DOC.format(claim="'*.py'"), encoding="utf-8")

    result = runner.invoke(app, ["context", "../code/src/extra.py", "--path", str(repo_root)])

    assert result.exit_code == 0, result.output
    assert "owner: core" in result.output
    assert "input: extra.py (does not exist)" in result.output


def test_mtime_uses_the_sibling_code_repos_own_history(tmp_path: Path) -> None:
    repo_root = _build_siblings(tmp_path)
    expected_sha = git(repo_root.parent / "code", "rev-parse", "HEAD")

    git_time = last_commit_time_any_repo(
        GitReader(), repo_root.parent / "code" / "src" / "core.py", repo_root
    )
    assert git_time is not None
    assert git_time.sha == expected_sha


def test_code_edits_invisible_to_the_docs_diff_is_a_known_limit(tmp_path: Path) -> None:
    """Git diff-based views inspect only the repository irminsul was invoked
    from. From the docs repo, changes in the sibling code repo do not appear.
    This pins the documented limitation so a behavior change shows up as a test
    failure rather than silent drift from the doc."""
    repo_root = _build_siblings(tmp_path)
    source = repo_root.parent / "code" / "src" / "core.py"
    source.write_text(source.read_text(encoding="utf-8") + "\n\ndef g():\n    return 2\n")

    result = runner.invoke(app, ["context", "--after-edit", "--path", str(repo_root)])
    assert result.exit_code == 0, result.output
    assert "core.py" not in result.output


_UNREFLECTED = "co-change/unreflected-change"
_CORE_DOC = "docs/components/core.md"
_CORE_2 = "def f():\n    return 2\n"
_CORE_3 = "def f():\n    return 3\n"


def _two_repositories(tmp_path: Path) -> tuple[Path, Path, str]:
    """The docs repository, the code repository, and the code repository's commit before any
    change: the base a pull request there is read from."""
    docs = _build_siblings(tmp_path)
    code = docs.parent / "code"
    return docs, code, git(code, "rev-parse", "HEAD")


def _asked(docs: Path, *args: str) -> list[dict[str, Any]]:
    """What `co-change` asks under `check <args>`, read from this repository."""
    return findings_of(docs, _UNREFLECTED, *args)


def test_a_code_change_in_the_other_repository_asks_the_doc_that_claims_it(tmp_path: Path) -> None:
    """The docs repository's own range is empty in the code repository's pull request, so the
    range `--source-diff` names is the one that says `core.py` changed."""
    docs, code, base = _two_repositories(tmp_path)
    write(code, "src/core.py", _CORE_2)
    commit_all(code, "f returns two")

    [found] = _asked(docs, "--diff", "HEAD", "--source-diff", base)

    assert (found["path"], found["severity"]) == (_CORE_DOC, "warning")
    assert found["message"].endswith("the doc did not: core.py")
    assert f"{_UNREFLECTED} {_CORE_DOC}" in found["suggestion"]
    assert _asked(docs, "--diff", "HEAD") == []


def test_a_trailer_on_a_commit_of_the_code_repository_answers_its_change(tmp_path: Path) -> None:
    """The doc cannot be edited in the code repository's pull request, so a trailer on one of
    its commits is the answer there."""
    docs, code, base = _two_repositories(tmp_path)
    write(code, "src/core.py", _CORE_2)
    trailer = reviewed("co-change", _CORE_DOC, reason="the doc names no return value")
    commit = commit_all(code, f"f returns two\n\n{trailer}")

    [found] = _asked(docs, "--diff", "HEAD", "--source-diff", base)

    assert found["severity"] == "info"
    assert found["message"].endswith(
        f'core.py; acknowledged in {commit[:7]}: "the doc names no return value"'
    )
    assert (
        findings_of(docs, "acknowledgement/unused", "--diff", "HEAD", "--source-diff", base) == []
    )


@pytest.mark.parametrize(
    ("later", "severity"),
    [
        pytest.param("src/core.py", "warning", id="the-claimed-file"),
        pytest.param("src/other.py", "info", id="another-file-of-the-root"),
        pytest.param("README.md", "info", id="a-file-outside-the-root"),
    ],
)
def test_a_later_change_to_the_claimed_file_in_the_code_repository_lapses_its_trailer(
    tmp_path: Path, later: str, severity: str
) -> None:
    docs, code, base = _two_repositories(tmp_path)
    write(code, "src/core.py", _CORE_2)
    signed = commit_all(code, f"f returns two\n\n{reviewed('co-change', _CORE_DOC)}")
    write(code, later, _CORE_3)
    commit_all(code, "a later commit")

    [found] = _asked(docs, "--diff", "HEAD", "--source-diff", base)

    assert found["severity"] == severity
    if severity == "warning":
        assert f"{signed[:7]}, which predates the change to core.py" in found["suggestion"]


def test_uncommitted_work_in_the_code_repository_is_later_than_its_trailer(tmp_path: Path) -> None:
    """As in this repository: work no commit holds lapses every trailer, the finding marks the
    file, and a run that judges commits alone does not read it."""
    docs, code, base = _two_repositories(tmp_path)
    write(code, "src/core.py", _CORE_2)
    commit_all(code, f"f returns two\n\n{reviewed('co-change', _CORE_DOC)}")
    write(code, "src/core.py", _CORE_3)

    [found] = _asked(docs, "--diff", "HEAD", "--source-diff", base)
    [committed] = _asked(docs, "--diff", "HEAD", "--source-diff", base, "--committed-only")

    assert found["severity"] == "warning"
    assert found["message"].endswith("the doc did not: core.py (uncommitted)")
    assert "in the message of the commit that carries core.py" in found["suggestion"]
    assert committed["severity"] == "info"


def test_a_trailer_of_this_repository_does_not_answer_the_other_ones_change(tmp_path: Path) -> None:
    """A commit here is neither before nor after a change there, so nothing shows its writer
    re-read the doc against that change."""
    docs, code, base = _two_repositories(tmp_path)
    docs_base = git(docs, "rev-parse", "HEAD")
    write(code, "src/core.py", _CORE_2)
    commit_all(code, "f returns two")
    write(docs, "tests/.keep", "kept\n")
    signed = commit_all(docs, f"a note\n\n{reviewed('co-change', _CORE_DOC)}")

    [found] = _asked(docs, "--diff", docs_base, "--source-diff", base)

    assert found["severity"] == "warning"
    assert (
        f"{signed[:7]}, which is not a commit of the repository that changed core.py"
        in found["suggestion"]
    )


@pytest.mark.parametrize(
    ("doc_edit", "expected"),
    [
        pytest.param("The core module, which returns two.", [], id="words"),
        pytest.param(
            "The core module.\n",
            ["the doc changed only in pins or whitespace: core.py"],
            id="whitespace-only",
        ),
    ],
)
def test_a_doc_edited_in_this_repositorys_range_ships_with_the_other_ones_change(
    tmp_path: Path, doc_edit: str, expected: list[str]
) -> None:
    """With both ranges given, a doc whose words changed here shipped with the code changed
    there, as in one repository."""
    docs, code, base = _two_repositories(tmp_path)
    docs_base = git(docs, "rev-parse", "HEAD")
    write(code, "src/core.py", _CORE_2)
    commit_all(code, "f returns two")
    doc = docs / _CORE_DOC
    text = doc.read_text(encoding="utf-8")
    assert text.count("The core module.") == 1
    write(docs, _CORE_DOC, text.replace("The core module.", doc_edit))
    commit_all(docs, "the doc follows")

    found = _asked(docs, "--diff", docs_base, "--source-diff", base)

    assert [f["message"].split(" but ", 1)[1] for f in found] == expected


def test_a_doc_that_claims_a_file_in_each_repository_is_asked_once_for_each(tmp_path: Path) -> None:
    """One finding for each repository's range, so each has a trailer that can answer it: the
    one on a commit of the repository whose file it is about."""
    docs, code, base = _two_repositories(tmp_path)
    write_config(docs, project_name="private-docs", source_roots=["../code/src", "scripts"])
    write(docs, "scripts/tool.py", "X = 1\n")
    write(docs, _CORE_DOC, _DOC.format(claim="core.py\n  - scripts/tool.py"))
    docs_base = commit_all(docs, "a root in this repository too")
    write(code, "src/core.py", _CORE_2)
    commit_all(code, "f returns two")
    write(docs, "scripts/tool.py", "X = 2\n")
    commit_all(docs, f"x is two\n\n{reviewed('co-change', _CORE_DOC)}")

    found = _asked(docs, "--diff", docs_base, "--source-diff", base)

    assert sorted(
        (f["message"].split("did not: ", 1)[1].split(";")[0], f["severity"]) for f in found
    ) == [
        ("core.py", "warning"),
        ("scripts/tool.py", "info"),
    ]


def test_a_trailer_of_the_code_repository_does_not_answer_this_ones_change(tmp_path: Path) -> None:
    """The other direction: a commit there is neither before nor after a change here."""
    docs, code, base = _two_repositories(tmp_path)
    write_config(docs, project_name="private-docs", source_roots=["../code/src", "scripts"])
    write(docs, "scripts/tool.py", "X = 1\n")
    write(docs, _CORE_DOC, _DOC.format(claim="core.py\n  - scripts/tool.py"))
    docs_base = commit_all(docs, "a root in this repository too")
    write(docs, "scripts/tool.py", "X = 2\n")
    commit_all(docs, "x is two")
    write(code, "src/core.py", _CORE_2)
    signed = commit_all(code, f"f returns two\n\n{reviewed('co-change', _CORE_DOC)}")

    found = {
        f["message"].split("did not: ", 1)[1].split(";")[0]: f
        for f in _asked(docs, "--diff", docs_base, "--source-diff", base)
    }

    assert found["core.py"]["severity"] == "info"
    assert found["scripts/tool.py"]["severity"] == "warning"
    assert (
        f"{signed[:7]}, which is not a commit of the repository that changed scripts/tool.py"
        in found["scripts/tool.py"]["suggestion"]
    )


def test_a_finding_from_the_other_repository_says_the_doc_is_corrected_here(tmp_path: Path) -> None:
    """In the code repository's pull request the doc cannot ship with the change, so the
    suggestion does not say to update it in the same change."""
    docs, code, base = _two_repositories(tmp_path)
    write(code, "src/core.py", _CORE_2)
    commit_all(code, "f returns two")

    [found] = _asked(docs, "--diff", "HEAD", "--source-diff", base)

    assert found["suggestion"].startswith("re-read the doc, which lives in another repository")
    assert "in the same change" not in found["suggestion"]


def test_a_source_range_is_read_from_its_own_repository_inside_a_hook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from irminsul.adoption import source_ranges
    from irminsul.config import load

    docs, code, base = _two_repositories(tmp_path)
    write(code, "src/core.py", _CORE_2)
    commit_all(code, "the source changes", when="2026-01-02T00:00:00+00:00")
    monkeypatch.setenv("GIT_DIR", str(docs / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(docs / ".git" / "index"))

    ranges, failed = source_ranges(docs, load(docs / "irminsul.toml"), {None: base})

    assert failed == {}
    assert [sorted(found.changed) for found in ranges] == [["core.py"]]


def test_one_repository_holding_two_roots_is_one_range_that_spells_the_files_of_both(
    tmp_path: Path,
) -> None:
    """A source root and a test root of one code repository are read once, each file by the
    path from its own root, so touch-to-own and `co-change` see the files of both."""
    from irminsul.adoption import source_ranges
    from irminsul.config import load

    docs, code, base = _two_repositories(tmp_path)
    (docs / "irminsul.toml").write_text(
        (docs / "irminsul.toml")
        .read_text(encoding="utf-8")
        .replace(
            'source_roots = ["../code/src"]',
            'source_roots = ["../code/src"]\ntest_roots = ["../code/tests"]',
        ),
        encoding="utf-8",
    )
    write(code, "tests/helper.py", "H = 1\n")
    base = commit_all(code, "a test root")
    write(code, "src/core.py", _CORE_2)
    write(code, "tests/helper.py", "H = 2\n")
    write(code, "README.md", "outside every root\n")
    commit_all(code, "both roots change")

    ranges, failed = source_ranges(docs, load(docs / "irminsul.toml"), {None: base})

    assert failed == {}
    assert [(sorted(r.prefixes), sorted(r.changed)) for r in ranges] == [
        (["src", "tests"], ["core.py", "helper.py"])
    ]
