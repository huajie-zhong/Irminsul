"""Tests for `irminsul context`."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

import irminsul.git.changes as changes_module
from irminsul.cli import app
from irminsul.git.reader import GitReader

from .conftest import git, invoke, replace_text, seed_repo, write, write_config, write_doc

runner = CliRunner()


def _make_context_repo(
    tmp_path: Path,
    *,
    configured_soft: bool = True,
    claim_count: int = 1,
) -> Path:
    repo = tmp_path / "ctx"
    repo.mkdir()
    checks = "" if configured_soft else "\n[checks]\nenabled = []\n"
    (repo / "irminsul.toml").write_text(
        "\n".join(
            [
                'project_name = "ctx"',
                "[paths]",
                'docs_root = "docs"',
                'source_roots = ["src"]',
                checks,
                "",
            ]
        ),
        encoding="utf-8",
    )

    src = repo / "src" / "mylib"
    src.mkdir(parents=True)
    (src / "core.py").write_text("from mylib import helper\n\ndef run(): pass\n", encoding="utf-8")
    (src / "core_extra.py").write_text("def run_more(): pass\n", encoding="utf-8")
    (src / "helper.py").write_text("def help(): pass\n", encoding="utf-8")

    tests = repo / "tests"
    tests.mkdir()
    (tests / "test_core.py").write_text("def test_core(): pass\n", encoding="utf-8")
    (tests / "test_helper.py").write_text("def test_helper(): pass\n", encoding="utf-8")

    docs = repo / "docs" / "components"
    docs.mkdir(parents=True)
    claim_lines = ["claims:"]
    for index in range(claim_count):
        claim_lines.extend(
            [
                f"  - id: core-contract-{index + 1}",
                "    state: implemented",
                "    kind: invariant",
                f"    claim: Core invariant {index + 1} remains true.",
                "    evidence:",
                "      - src/mylib/core.py",
            ]
        )
    (docs / "core.md").write_text(
        "\n".join(
            [
                "---",
                "id: core",
                'title: "Core"',
                "status: stable",
                "summary: A test doc.",
                "depends_on:",
                "  - helper",
                *claim_lines,
                "describes:",
                "  - src/mylib/core.py",
                "  - src/mylib/core_extra.py",
                "recommended_tests:",
                "  - tests/test_core.py",
                "---",
                "",
                "# Core",
                "",
                "Owns the core module.",
                "",
                "## Scope & Limitations",
                "",
                "Does not own the helper.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (docs / "helper.md").write_text(
        "\n".join(
            [
                "---",
                "id: helper",
                'title: "Helper"',
                "status: stable",
                "summary: A test doc.",
                "describes:",
                "  - src/mylib/helper.py",
                "recommended_tests:",
                "  - tests/test_helper.py",
                "---",
                "",
                "# Helper",
                "",
                "Owns the helper module.",
                "",
                "## Scope & Limitations",
                "",
                "Does not own the core.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (docs / "notes").mkdir()
    (docs / "notes" / "core-note.md").write_text(
        "\n".join(
            [
                "---",
                "id: core-note",
                'title: "Core Note"',
                "status: draft",
                "summary: A test doc.",
                "describes: []",
                "---",
                "",
                "# Core Note",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return repo


def _make_topic_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "topic"
    repo.mkdir()
    (repo / "irminsul.toml").write_text(
        "\n".join(
            [
                'project_name = "topic"',
                "[paths]",
                'docs_root = "docs"',
                'source_roots = ["src"]',
                "",
            ]
        ),
        encoding="utf-8",
    )

    docs = repo / "docs" / "components"
    docs.mkdir(parents=True)
    (docs / "widget.md").write_text(
        "\n".join(
            [
                "---",
                "id: widget",
                'title: "Widget assembly"',
                "status: stable",
                "summary: Deterministic pipeline for building widgets.",
                "describes: []",
                "---",
                "",
                "# Widget assembly",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (docs / "pipeline.md").write_text(
        "\n".join(
            [
                "---",
                "id: pipeline",
                'title: "Batch runner"',
                "status: stable",
                "summary: Executes each stage in order.",
                "tags:",
                "  - widget",
                "describes: []",
                "---",
                "",
                "# Batch runner",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (docs / "combo.md").write_text(
        "\n".join(
            [
                "---",
                "id: combo",
                'title: "Combo doc"',
                "status: stable",
                "summary: Uses a widget pipeline for staging.",
                "describes: []",
                "---",
                "",
                "# Combo doc",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return repo


def _add_active_rfc(repo: Path) -> None:
    rfcs = repo / "docs" / "rfcs"
    rfcs.mkdir(parents=True)
    # Core links the RFC: `test_context_paths_group_and_surface_active_change` reads that
    # sentence in core's boundary text.
    core = repo / "docs" / "components" / "core.md"
    core.write_text(
        core.read_text(encoding="utf-8") + "\nSee [retry semantics](../rfcs/0001-retry.md).\n",
        encoding="utf-8",
    )
    (rfcs / "0001-retry.md").write_text(
        "\n".join(
            [
                "---",
                "id: 0001-retry",
                'title: "Retry semantics"',
                "status: draft",
                "summary: A test doc.",
                "describes: []",
                "rfc_state: draft",
                "affects:",
                "  - core",
                "---",
                "",
                "# Retry semantics",
                "",
                "## Requirements",
                "",
                "### Requirement: Bounded retries",
                "ID: bounded-retries",
                "Provenance: code",
                "",
                "The client MUST stop after the configured retry limit.",
                "",
            ]
        ),
        encoding="utf-8",
    )


def _link_core(repo: Path) -> None:
    """Link the two docs to each other, so the repo reports no errors.

    Being a draft does not excuse `core-note` from being an orphan: an orphan is a
    statement about the tree around a doc, not about the doc being unfinished.
    """
    docs = repo / "docs" / "components"
    note = docs / "notes" / "core-note.md"
    note.write_text(
        note.read_text(encoding="utf-8") + "\nSee [core](../core.md).\n", encoding="utf-8"
    )
    core = docs / "core.md"
    core.write_text(
        core.read_text(encoding="utf-8") + "\nSee [the note](notes/core-note.md).\n",
        encoding="utf-8",
    )


def test_context_source_path_json_returns_owner_tests_and_dependencies(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)

    result = runner.invoke(
        app,
        ["context", "src/mylib/core.py", "--format", "json", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert set(data) == {
        "version",
        "mode",
        "results",
        "unmatched",
        "claim_reviews",
        "governing_records",
        "sign_offs",
        "named_by",
        "next_actions",
    }
    assert data["version"] == 2
    assert data["mode"] == "path"
    assert data["unmatched"] == []
    [context] = data["results"]
    assert context["owner"]["id"] == "core"
    assert context["source_claims"] == ["src/mylib/core.py"]
    assert context["entrypoint"] == "src/mylib/core.py"
    assert context["tests"] == ["tests/test_core.py"]
    assert [doc["id"] for doc in context["depends_on"]] == ["helper"]
    # The packet runs no checks, so it carries no findings and no hints derived from them.
    assert "findings" not in context
    assert "hints" not in context


def _commit_then_edit(repo: Path, rel: str) -> None:
    """Commit the tree, then append to one file, so `--after-edit` has a change to map."""
    seed_repo(repo, "initial")
    target = repo / rel
    target.write_text(target.read_text(encoding="utf-8") + "\n", encoding="utf-8")


def test_context_after_edit_offers_the_fix_for_a_fixable_finding(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = fixture_repo("soft-glossary")
    _commit_then_edit(repo, "docs/components/composer.md")

    result = runner.invoke(
        app,
        ["context", "--after-edit", "--committed-only", "--format", "json", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    fixes = {
        finding["fix_command"]
        for finding in json.loads(result.output)["findings"]
        if finding["code"] == "glossary-discipline/unlinked-term" and "fix_command" in finding
    }
    assert fixes == {"irminsul fix --only glossary-discipline --confirm"}


_UNLINKED_TERM = "glossary-discipline/unlinked-term"
_UNLINKED_FIX = "irminsul fix --only glossary-discipline --confirm"


def _composer_gains_an_unlinked_term(repo: Path) -> str:
    """Commit the glossary fixture clean, then give composer a term no link names: the
    finding is caused by this edit, so a compared run reports it. Returns the base commit."""
    base = seed_repo(repo, "initial")
    composer = repo / "docs" / "components" / "composer.md"
    composer.write_text(
        composer.read_text(encoding="utf-8") + "\nA Planner keeps the order.\n", encoding="utf-8"
    )
    return base


def test_a_caused_finding_in_a_compared_run_carries_its_fix_command(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = fixture_repo("soft-glossary")
    base = _composer_gains_an_unlinked_term(repo)

    data = _after_edit(repo, "--base-ref", base)

    caused = [
        finding
        for finding in data["findings"]
        if finding["code"] == _UNLINKED_TERM and finding["path"] == "docs/components/composer.md"
    ]
    assert caused, data["findings"]
    assert {finding["fix_command"] for finding in caused} == {_UNLINKED_FIX}


def test_plain_after_edit_gives_the_fix_under_each_caused_finding(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = fixture_repo("soft-glossary")
    base = _composer_gains_an_unlinked_term(repo)

    code, output = invoke(repo, "context", "--after-edit", "--base-ref", base)

    assert code == 0, output
    lines = output.splitlines()
    finding = next(
        index
        for index, line in enumerate(lines)
        if f"[{_UNLINKED_TERM}] docs/components/composer.md" in line
    )
    assert f"    fix: {_UNLINKED_FIX}" in lines[finding : finding + 3]


def test_an_error_the_change_inherited_is_left_to_irminsul_check(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    helper = repo / "docs" / "components" / "helper.md"
    helper.write_text(
        helper.read_text(encoding="utf-8") + "\nSee [gone](no-such-page.md).\n", encoding="utf-8"
    )
    base = seed_repo(repo, "initial")
    git(repo, "checkout", "-q", "-b", "feature")
    write(repo, "src/mylib/core.py", "def run(): return 1\n")

    data = _after_edit(repo, "--base-ref", base)

    assert data["validation"]["repository"]["state"] == "failed"
    assert data["validation"]["change"]["state"] == "passed"
    assert "links/broken-link" not in _finding_codes(data)
    [check] = [action for action in data["next_actions"] if action["command"] == "irminsul check"]
    assert check["reason"] == "The repository has errors to resolve; they are not this change's."


def test_context_after_edit_carries_no_hints(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    _commit_then_edit(repo, "src/mylib/core.py")

    result = runner.invoke(
        app,
        ["context", "--after-edit", "--format", "json", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert "hints" not in data
    assert "hints" not in data["results"][0]


def test_context_doc_path_plain_returns_doc_metadata(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)

    result = runner.invoke(app, ["context", "docs/components/core.md", "--path", str(repo)])

    assert result.exit_code == 0, result.output
    assert "owner: core (docs/components/core.md)" in result.output
    assert "source claims: src/mylib/core.py" in result.output
    assert "tests: tests/test_core.py" in result.output
    assert "depends_on: helper (docs/components/helper.md)" in result.output


def test_context_paths_group_and_surface_active_change(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    _add_active_rfc(repo)
    _link_core(repo)

    result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/core.py",
            "src/mylib/core_extra.py",
            "--format",
            "json",
            "--path",
            str(repo),
        ],
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["mode"] == "path"
    # Nothing was checked, so there is no verdict to read as clean.
    assert "validation" not in data
    [context] = data["results"]
    assert context["input"] == ["src/mylib/core.py", "src/mylib/core_extra.py"]
    assert context["owner"]["id"] == "core"
    assert context["source_claims"] == ["src/mylib/core.py", "src/mylib/core_extra.py"]
    assert context["active_changes"] == {
        "shown": [
            {
                "id": "0001-retry",
                "title": "Retry semantics",
                "path": "docs/rfcs/0001-retry.md",
                "state": "draft",
                "requirements": [{"id": "bounded-retries", "title": "Bounded retries"}],
            }
        ],
        "omitted": 0,
        "omitted_ids": [],
        "retrieve": None,
    }
    assert context["content"] == {
        "included": [
            {
                "category": "owner",
                "doc_id": "core",
                "path": "docs/components/core.md",
                "title": "Core",
                "text": "Owns the core module.",
                "reason": "Owns the requested path through document 'core'.",
                "truncated": False,
            },
            {
                "category": "boundary",
                "doc_id": "core",
                "path": "docs/components/core.md",
                "title": "Scope & Limitations (Core)",
                "text": (
                    "Does not own the helper.\n\n"
                    "See [retry semantics](../rfcs/0001-retry.md).\n\n"
                    "See [the note](notes/core-note.md)."
                ),
                "reason": "What the owning document says this component does not do.",
                "truncated": False,
            },
            # core-contract-1 cites src/mylib/core.py, one of the requested paths, so it
            # is queued under claim_reviews and not excerpted here as well.
            {
                "category": "requirements",
                "doc_id": "0001-retry",
                "path": "docs/rfcs/0001-retry.md",
                "title": "Requirement bounded-retries: Bounded retries",
                "text": "The client MUST stop after the configured retry limit.",
                "reason": "Active RFC '0001-retry' explicitly affects owner 'core'.",
                "truncated": False,
            },
        ],
        "omitted": {"owner": 0, "boundary": 0, "claims": 0, "requirements": 0},
    }
    assert [review["claim_id"] for review in data["claim_reviews"]] == ["core-contract-1"]
    assert data["next_actions"] == [
        {
            "command": "irminsul context docs/components/core.md",
            "reason": (
                "These paths are evidence for claim 'core-contract-1'; read the document "
                "that declares it and decide whether claim and code still agree."
            ),
        },
        {
            "command": "irminsul change status 0001-retry",
            "reason": "Active RFC explicitly affects component 'core'.",
        },
        {
            "command": "irminsul context --after-edit",
            "reason": "Validate the working tree and affected repository knowledge after editing.",
        },
    ]
    # Absent, not `[]`: the packet ran no checks, and an empty list would read as a
    # clean bill of health for a file nobody has looked at yet.
    assert all("findings" not in item for item in data["results"])


def test_context_paths_plain_packet(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    _add_active_rfc(repo)

    result = runner.invoke(
        app,
        ["context", "src/mylib/core.py", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    assert "findings:" not in result.output
    assert "0001-retry [draft]" in result.output
    assert "requirements: bounded-retries" in result.output
    assert "[owner] Core (docs/components/core.md)" in result.output
    assert "Owns the core module." in result.output
    assert "The client MUST stop after the configured retry limit." in result.output
    assert "irminsul context --after-edit" in result.output


def test_context_include_expands_dependencies_on_primitive_lookup(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)

    result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/core.py",
            "--include",
            "owner,dependencies",
            "--format",
            "json",
            "--path",
            str(repo),
        ],
    )

    assert result.exit_code == 0, result.output
    [context] = json.loads(result.output)["results"]
    assert [item["category"] for item in context["content"]["included"]] == [
        "owner",
        "dependencies",
    ]
    assert context["content"]["included"][1]["doc_id"] == "helper"
    assert context["content"]["included"][1]["text"] == "Owns the helper module."


def test_context_include_none_and_unknown_category(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)

    none_result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/core.py",
            "--include",
            "none",
            "--format",
            "json",
            "--path",
            str(repo),
        ],
    )
    assert none_result.exit_code == 0, none_result.output
    [context] = json.loads(none_result.output)["results"]
    assert context["content"] == {"included": [], "omitted": {}}

    invalid_result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/core.py",
            "--include",
            "semantic-ranking",
            "--path",
            str(repo),
        ],
    )
    assert invalid_result.exit_code == 2
    assert "unknown --include categories" in invalid_result.output
    assert "all" not in invalid_result.output
    assert "none" not in invalid_result.output


def test_context_content_reports_fixed_count_omissions(tmp_path: Path) -> None:
    # core_extra.py has the same owner but is cited by none of the claims, so they stay
    # content excerpts and the count bound is what decides which survive.
    repo = _make_context_repo(tmp_path, claim_count=10)

    result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/core_extra.py",
            "--include",
            "claims",
            "--format",
            "json",
            "--path",
            str(repo),
        ],
    )

    assert result.exit_code == 0, result.output
    [context] = json.loads(result.output)["results"]
    assert len(context["content"]["included"]) == 8
    assert context["content"]["omitted"] == {"claims": 2}


def test_context_after_edit_runs_global_hard_validation(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    seed_repo(repo, "initial")
    (repo / "docs" / "components" / "broken.md").write_text(
        "# Missing frontmatter\n", encoding="utf-8"
    )

    result = runner.invoke(
        app,
        ["context", "--after-edit", "--format", "json", "--path", str(repo)],
    )

    assert result.exit_code == 1, result.output
    data = json.loads(result.output)
    assert data["mode"] == "after-edit"
    assert data["results"] == []
    assert data["validation"]["repository"]["state"] == "failed"
    assert data["validation"]["repository"]["errors"] > 0
    # The broken doc is this edit's, so the change verdict names it rather than leaving
    # the agent to work out which half of the repository's errors it is answerable for.
    assert data["validation"]["change"]["state"] == "failed"
    assert data["validation"]["change"]["new_errors"] > 0
    # The untracked doc is a change judged against HEAD, so that is the run to repeat.
    assert data["next_actions"][-1] == {
        "command": "irminsul check --diff HEAD",
        "reason": "This change introduced errors.",
    }
    assert all(
        action["command"] != "irminsul list undocumented --all" for action in data["next_actions"]
    )


def test_context_after_edit_routes_declared_test_changes(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    _link_core(repo)
    seed_repo(repo, "initial")
    (repo / "tests" / "test_core.py").write_text("def test_core_more(): pass\n", encoding="utf-8")

    result = runner.invoke(
        app,
        ["context", "--after-edit", "--format", "json", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["unmatched"] == []
    [context] = data["results"]
    assert context["owner"]["id"] == "core"
    assert context["input"] == ["tests/test_core.py"]


def test_context_path_routes_a_declared_test_to_its_doc(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)

    code, output = invoke(repo, "context", "tests/test_core.py", "--format", "json")

    assert code == 0, output
    data = json.loads(output)
    assert data["unmatched"] == []
    [context] = data["results"]
    assert context["owner"]["id"] == "core"
    assert context["input"] == ["tests/test_core.py"]


def test_context_routes_a_test_to_its_owner_though_the_owner_recommends_others(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "owns"
    write_config(repo, source_roots=["src"], extra='test_roots = ["tests"]\n')
    write(repo, "tests/test_core.py", "def test_core():\n    pass\n")
    write(repo, "tests/test_extra.py", "def test_extra():\n    pass\n")
    write_doc(
        repo,
        "docs/components/core.md",
        doc_id="core",
        body="Core.\n",
        frontmatter_extra=[
            "summary: Core.",
            "owns_tests:",
            "  - tests/test_core.py",
            "  - tests/test_extra.py",
            "recommended_tests:",
            "  - tests/test_core.py",
        ],
    )
    seed_repo(repo, "initial")
    write(repo, "tests/test_extra.py", "def test_extra():\n    assert True\n")

    _, path_output = invoke(repo, "context", "tests/test_extra.py", "--format", "json")
    _, edit_output = invoke(repo, "context", "--after-edit", "--format", "json")

    for output in (path_output, edit_output):
        data = json.loads(output)
        assert data["unmatched"] == []
        assert [result["owner"]["id"] for result in data["results"]] == ["core"]


def test_context_topic_sorts_exact_id_first(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)

    result = runner.invoke(
        app,
        ["context", "--topic", "core", "--format", "json", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert [item["owner"]["id"] for item in data["results"]][:2] == ["core", "core-note"]


def test_context_plain_findings_render_code_as_identity(tmp_path: Path) -> None:
    """Plain findings carry the `[<code>]` identity `irminsul explain` accepts,
    with severity kept visible — the same convention `irminsul check` prints —
    not the old `[severity/check]` bracket."""
    repo = _make_context_repo(tmp_path)
    _commit_then_edit(repo, "src/mylib/core.py")

    result = runner.invoke(
        app, ["context", "--after-edit", "--committed-only", "--path", str(repo)]
    )

    # Not compared, so every finding of the run is listed, the orphan among them. The
    # repository has errors, and an edit that was not compared reports the repository's verdict.
    assert result.exit_code == 1, result.output
    assert re.search(r"(?m)^\s+error\s+\[orphans/orphan-doc\] ", result.output), result.output
    assert "[warning/orphans]" not in result.output


def test_context_after_edit_groups_by_owner_and_reports_unmatched(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    seed_repo(repo, "initial")

    (repo / "src" / "mylib" / "core.py").write_text("from mylib import helper\n", encoding="utf-8")
    (repo / "src" / "mylib" / "helper.py").write_text("def help_more(): pass\n", encoding="utf-8")
    git(repo, "add", "src/mylib/helper.py")
    (repo / "src" / "mylib" / "new.py").write_text("def new(): pass\n", encoding="utf-8")

    result = runner.invoke(
        app, ["context", "--after-edit", "--format", "json", "--path", str(repo)]
    )

    # The edit drops core's import of helper, which `depends_on` still declares.
    assert result.exit_code == 1, result.output
    data = json.loads(result.output)
    assert data["mode"] == "after-edit"
    assert [item["owner"]["id"] for item in data["results"]] == ["core", "helper"]
    assert data["unmatched"] == [
        {
            "path": "src/mylib/new.py",
            "reason": "no owning doc found",
            "candidates": [],
            "governed_by": [],
            "recorded_debt": None,
            "missing": False,
        }
    ]


def test_context_after_edit_normalizes_monorepo_subfolder_paths(tmp_path: Path) -> None:
    mono = tmp_path / "mono"
    mono.mkdir()
    repo = _make_context_repo(mono)
    (mono / "outside.py").write_text("print('outside')\n", encoding="utf-8")
    seed_repo(mono, "initial")

    (repo / "src" / "mylib" / "core.py").write_text("def run(): pass\n", encoding="utf-8")
    (mono / "outside.py").write_text("print('changed outside')\n", encoding="utf-8")

    result = runner.invoke(
        app, ["context", "--after-edit", "--format", "json", "--path", str(repo)]
    )

    # The edit drops core's import of helper, which `depends_on` still declares.
    assert result.exit_code == 1, result.output
    data = json.loads(result.output)
    assert data["unmatched"] == []
    [context] = data["results"]
    assert context["owner"]["id"] == "core"
    assert context["input"] == ["src/mylib/core.py"]


def test_git_changed_paths_parses_nul_porcelain_special_paths(tmp_path: Path, monkeypatch) -> None:
    class Result:
        def __init__(self, stdout: str) -> None:
            self.returncode = 0
            self.stdout = stdout
            self.stderr = ""

    def fake_run(args, **kwargs):
        if args[-1] == "--show-prefix":
            return Result("")
        assert "-z" in args
        assert args[-2:] == ["--", "."]
        return Result(
            " M src/tab\tfile.py\0?? src/back\\slash.py\0R  src/new name.py\0src/old name.py\0"
        )

    monkeypatch.setattr(changes_module.subprocess, "run", fake_run)

    assert changes_module.working_tree_changed_paths(GitReader(), tmp_path) == [
        "src/back\\slash.py",
        "src/new name.py",
        "src/tab\tfile.py",
    ]


def test_git_changed_paths_strips_worktree_prefix(tmp_path: Path, monkeypatch) -> None:
    class Result:
        def __init__(self, stdout: str) -> None:
            self.returncode = 0
            self.stdout = stdout
            self.stderr = ""

    def fake_run(args, **kwargs):
        if args[-1] == "--show-prefix":
            return Result("project/docs/\n")
        return Result(
            " M project/docs/src/mylib/core.py\0"
            "?? project/docs/src/mylib/new.py\0"
            " M other-project/outside.py\0"
        )

    monkeypatch.setattr(changes_module.subprocess, "run", fake_run)

    assert changes_module.working_tree_changed_paths(GitReader(), tmp_path) == [
        "src/mylib/core.py",
        "src/mylib/new.py",
    ]


def test_git_changed_paths_reports_missing_git(tmp_path: Path, monkeypatch) -> None:
    def fake_run(args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(changes_module.subprocess, "run", fake_run)

    with pytest.raises(changes_module.GitChangesError, match="git command not found"):
        changes_module.working_tree_changed_paths(GitReader(), tmp_path)


def test_context_after_edit_reports_rename_destination_only(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    seed_repo(repo, "initial")
    git(repo, "mv", "src/mylib/core.py", "src/mylib/core-renamed.py")

    result = runner.invoke(
        app, ["context", "--after-edit", "--format", "json", "--path", str(repo)]
    )

    # The renamed file has no owner, and the doc that claimed it now claims nothing.
    assert result.exit_code == 1, result.output
    data = json.loads(result.output)
    assert data["unmatched"] == [
        {
            "path": "src/mylib/core-renamed.py",
            "reason": "no owning doc found",
            "candidates": [],
            "governed_by": [],
            "recorded_debt": None,
            "missing": False,
        }
    ]


def test_context_rejects_invalid_combinations(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)

    result = runner.invoke(
        app, ["context", "src/mylib/core.py", "--topic", "core", "--path", str(repo)]
    )

    assert result.exit_code == 2
    assert "choose exactly one input mode" in result.output

    no_input = runner.invoke(app, ["context", "--path", str(repo)])
    assert no_input.exit_code == 2
    assert "choose exactly one input mode" in no_input.output

    after_with_target = runner.invoke(
        app,
        ["context", "--after-edit", "src/mylib/core.py", "--path", str(repo)],
    )
    assert after_with_target.exit_code == 2
    assert "choose exactly one input mode" in after_with_target.output

    base_without_after_edit = runner.invoke(
        app,
        ["context", "src/mylib/core.py", "--base-ref", "HEAD", "--path", str(repo)],
    )
    assert base_without_after_edit.exit_code == 2
    assert "--base-ref applies to --after-edit only" in base_without_after_edit.output


def test_context_takes_several_paths(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)

    result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/core.py",
            "src/mylib/helper.py",
            "--format",
            "json",
            "--path",
            str(repo),
        ],
    )

    assert result.exit_code == 0, result.output
    owners = [item["owner"]["id"] for item in json.loads(result.output)["results"]]
    assert owners == ["core", "helper"]


def test_a_missing_path_no_doc_would_own_is_reported_and_not_refused(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)

    result = runner.invoke(app, ["context", "src/mylib/missing.py", "--path", str(repo)])

    assert result.exit_code == 1
    assert "src/mylib/missing.py: no owning doc found (does not exist)" in result.output


def test_a_doc_that_does_not_parse_is_said_to_be_not_loaded(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    doc = "docs/components/broken.md"
    (repo / doc).write_text("---\nid: [broken\n---\n\n# Broken\n", encoding="utf-8")

    result = runner.invoke(app, ["context", doc, "--format", "json", "--path", str(repo)])

    [unmatched] = json.loads(result.output)["unmatched"]
    assert unmatched["path"] == doc
    assert unmatched["reason"].startswith("not loaded: its frontmatter does not parse")


def test_two_docs_that_claim_one_file_are_both_named_as_its_owners(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    helper = repo / "docs" / "components" / "helper.md"
    helper.write_text(
        helper.read_text(encoding="utf-8").replace("describes:\n", "describes:\n  - src/**\n"),
        encoding="utf-8",
    )

    result = runner.invoke(
        app, ["context", "src/mylib/core.py", "--format", "json", "--path", str(repo)]
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["unmatched"] == []
    assert [(item["owner"]["id"], item["source_claims"]) for item in data["results"]] == [
        ("core", ["src/mylib/core.py"]),
        ("helper", ["src/**"]),
    ]


def test_a_file_that_does_not_exist_yet_is_answered_with_the_doc_that_would_own_it(
    tmp_path: Path,
) -> None:
    repo = _make_context_repo(tmp_path)
    core = repo / "docs" / "components" / "core.md"
    core.write_text(
        core.read_text(encoding="utf-8").replace(
            "  - src/mylib/core_extra.py\n", "  - src/mylib/core_extra.py\n  - src/mylib/new/*.py\n"
        ),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/new/fresh.py",
            "src/mylib/helper.py",
            "src/mylib/ghost.py",
            "--format",
            "json",
            "--path",
            str(repo),
        ],
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    by_owner = {item["owner"]["id"]: item for item in data["results"]}
    assert sorted(by_owner) == ["core", "helper"]
    assert by_owner["core"]["input"] == ["src/mylib/new/fresh.py"]
    assert by_owner["core"]["missing_inputs"] == ["src/mylib/new/fresh.py"]
    assert by_owner["core"]["source_claims"] == ["src/mylib/new/*.py"]
    assert by_owner["helper"]["missing_inputs"] == []
    [ghost] = data["unmatched"]
    assert (ghost["path"], ghost["missing"]) == ("src/mylib/ghost.py", True)

    plain = runner.invoke(
        app, ["context", "src/mylib/new/fresh.py", "src/mylib/ghost.py", "--path", str(repo)]
    )
    assert "owner: core (docs/components/core.md)" in plain.output
    assert "input: src/mylib/new/fresh.py (does not exist)" in plain.output
    assert "src/mylib/ghost.py: no owning doc found (does not exist)" in plain.output


def test_a_missing_path_outside_the_repo_is_still_refused(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)

    result = runner.invoke(app, ["context", "../nowhere.py", "--path", str(repo)])

    assert result.exit_code == 2
    assert "path is outside the repo" in result.output


def test_context_no_topic_matches_returns_empty_json(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)

    result = runner.invoke(
        app,
        ["context", "--topic", "absent", "--format", "json", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["mode"] == "topic"
    assert data["results"] == []
    assert data["unmatched"] == []


def test_context_topic_multi_word_matches_terms_across_fields(tmp_path: Path) -> None:
    repo = _make_topic_repo(tmp_path)

    result = runner.invoke(
        app,
        ["context", "--topic", "widget pipeline", "--format", "json", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    # "pipeline" doc only carries "widget" via its tags and "pipeline" via its
    # id/path, so it only matches when terms are allowed to hit different fields.
    assert "pipeline" in {item["owner"]["id"] for item in data["results"]}


def test_context_topic_multi_word_missing_term_returns_none(tmp_path: Path) -> None:
    repo = _make_topic_repo(tmp_path)

    result = runner.invoke(
        app,
        ["context", "--topic", "widget zzz-nope", "--format", "json", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["results"] == []


def test_context_topic_multi_word_ranks_phrase_hit_then_field_breadth(tmp_path: Path) -> None:
    repo = _make_topic_repo(tmp_path)

    result = runner.invoke(
        app,
        ["context", "--topic", "widget pipeline", "--format", "json", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    # "combo" wins on its literal "widget pipeline" phrase hit in summary;
    # "widget" then outranks "pipeline" on distinct-field breadth (4 vs 3).
    assert [item["owner"]["id"] for item in data["results"]] == ["combo", "widget", "pipeline"]


def test_context_topic_normalizes_whitespace_without_changing_ranking(tmp_path: Path) -> None:
    repo = _make_topic_repo(tmp_path)

    normal = runner.invoke(
        app,
        ["context", "--topic", "widget pipeline", "--format", "json", "--path", str(repo)],
    )
    spaced = runner.invoke(
        app,
        ["context", "--topic", "widget  pipeline", "--format", "json", "--path", str(repo)],
    )

    assert normal.exit_code == 0, normal.output
    assert spaced.exit_code == 0, spaced.output
    normal_ids = [item["owner"]["id"] for item in json.loads(normal.output)["results"]]
    spaced_ids = [item["owner"]["id"] for item in json.loads(spaced.output)["results"]]
    assert spaced_ids == normal_ids


def test_context_topic_ranks_separator_equivalent_id_first(tmp_path: Path) -> None:
    repo = _make_topic_repo(tmp_path)
    doc = repo / "docs" / "components" / "widget-pipeline.md"
    doc.write_text(
        "\n".join(
            [
                "---",
                "id: widget-pipeline",
                'title: "Assembly flow"',
                "status: stable",
                "summary: A test doc.",
                "describes: []",
                "---",
                "",
                "# Assembly flow",
                "",
            ]
        ),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        ["context", "--topic", "widget pipeline", "--format", "json", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["results"][0]["owner"]["id"] == "widget-pipeline"


def _make_heading_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "headings"
    write_config(repo, project_name="headings", source_roots=["src"])
    write_doc(
        repo,
        "docs/components/refs.md",
        doc_id="refs",
        body="## Inbound backlinks\n\nWho points here.\n",
    )
    write_doc(
        repo,
        "docs/components/aaa-flow.md",
        doc_id="aaa-flow",
        body="## Alpha beta flow\n\nWhere the pair is named.\n",
    )
    write_doc(
        repo,
        "docs/components/zzz-notes.md",
        doc_id="zzz-notes",
        body="Notes.\n",
        frontmatter_extra=["summary: Mentions beta only.", "tags:", "  - alpha"],
    )
    return repo


def _topic_json(repo: Path, query: str) -> dict[str, Any]:
    code, output = invoke(repo, "context", "--topic", query, "--format", "json")
    assert code == 0, output
    return json.loads(output)


def test_context_topic_finds_a_doc_by_a_heading_its_metadata_lacks(tmp_path: Path) -> None:
    repo = _make_heading_repo(tmp_path)

    data = _topic_json(repo, "backlinks")

    assert [item["owner"]["id"] for item in data["results"]] == ["refs"]
    assert data["suggestion"] is None


def test_context_topic_ranks_a_metadata_hit_above_a_heading_only_phrase_hit(
    tmp_path: Path,
) -> None:
    repo = _make_heading_repo(tmp_path)

    data = _topic_json(repo, "alpha beta")

    # "aaa-flow" holds the whole phrase in a heading and sorts first by path, but only a
    # heading holds it; "zzz-notes" holds both terms in its metadata.
    assert [item["owner"]["id"] for item in data["results"]] == ["zzz-notes", "aaa-flow"]


def _make_body_repo(tmp_path: Path) -> Path:
    """Docs that say "budget" in a heading, in body prose alone, and only where a reader of
    the prose does not see it, and one whose body names a command in a code span."""
    repo = tmp_path / "bodies"
    write_config(repo, project_name="bodies", source_roots=["src"])
    write_doc(
        repo,
        "docs/foundation/principles.md",
        doc_id="principles",
        body="## What this will not do\n\nCost dashboards and **budgets** are out of scope.\n",
    )
    write_doc(
        repo,
        "docs/guides/zzz-planning.md",
        doc_id="zzz-planning",
        body="## Setting a budget\n\nHow a team plans.\n",
    )
    write_doc(
        repo,
        "docs/components/aaa-hidden.md",
        doc_id="aaa-hidden",
        body="See [the plan](budget.md).\n\n<!-- budget -->\n\n```text\nbudget\n```\n",
    )
    write_doc(
        repo,
        "docs/components/machine-form.md",
        doc_id="machine-form",
        body="Run `list --json` for the output a script reads.\n",
    )
    return repo


def _owner_ids(data: dict[str, Any]) -> list[str]:
    return [item["owner"]["id"] for item in data["results"]]


def test_context_topic_finds_a_doc_by_a_word_only_its_body_holds(tmp_path: Path) -> None:
    """The foundation names budgets as a non-goal in its prose and nowhere else, and a search
    for "budget" used to answer `(none)`."""
    repo = _make_body_repo(tmp_path)

    data = _topic_json(repo, "budget")

    assert {item["owner"]["id"]: item["needs_body"] for item in data["results"]} == {
        "zzz-planning": False,
        "principles": True,
    }
    assert data["suggestion"] is None
    assert (data["omitted"], data["omitted_ids"], data["retrieve"]) == (0, [], None)


def test_context_topic_ranks_a_heading_match_above_a_match_that_needs_the_body(
    tmp_path: Path,
) -> None:
    repo = _make_body_repo(tmp_path)

    data = _topic_json(repo, "budget")

    # "principles" sorts first by path, but only its body holds the word.
    assert _owner_ids(data) == ["zzz-planning", "principles"]


def test_context_topic_marks_a_match_split_between_metadata_and_body(tmp_path: Path) -> None:
    """One word of the query is in the doc's title and the other only in its body. The match
    needed the body and is not the body's alone, so the mark says the first and not the
    second, and the doc still ranks below one that matches without its body."""
    repo = tmp_path / "split"
    write_config(repo, project_name="split", source_roots=["src"])
    write_doc(repo, "docs/components/quarterly.md", doc_id="quarterly", body="A zebra count.\n")
    write_doc(
        repo,
        "docs/components/zzz-plan.md",
        doc_id="zzz-plan",
        body="## The quarterly zebra\n\nA heading holds both words.\n",
    )

    data = _topic_json(repo, "quarterly zebra")
    _, plain = invoke(repo, "context", "--topic", "quarterly zebra")

    # "quarterly" sorts first by path and its title holds a word, but it needs its body.
    assert [(item["owner"]["id"], item["needs_body"]) for item in data["results"]] == [
        ("zzz-plan", False),
        ("quarterly", True),
    ]
    assert "body_only" not in data["results"][0]
    assert plain.count("  matched: needs body prose") == 1
    assert "alone" not in plain


def test_context_topic_reads_the_prose_a_reader_sees(tmp_path: Path) -> None:
    """A code span is prose. A fenced block, a comment and a link's target are not, so
    "aaa-hidden", which holds the word only in those, is not a match."""
    repo = _make_body_repo(tmp_path)

    assert _owner_ids(_topic_json(repo, "list --json")) == ["machine-form"]
    assert "aaa-hidden" not in _owner_ids(_topic_json(repo, "budget"))


def test_context_topic_reads_a_written_url_and_no_raw_html_block(tmp_path: Path) -> None:
    """The limits the component doc states. A link's destination is not prose, but a URL
    written out, bare or as an autolink, is text a reader sees. The lines of a raw HTML block
    are not prose, and a paragraph set between its tags by blank lines is."""
    repo = tmp_path / "limits"
    write_config(repo, project_name="limits", source_roots=["src"])
    bodies = {
        "autolink": "See <https://example.test/zebra-auto> here.\n",
        "bare-url": "See https://example.test/zebra-bare here.\n",
        "destination": "See [the plan](https://example.test/zebra-destination) here.\n",
        "html-block": (
            "<details>\n<summary>zebra-summary</summary>\n\nzebra-inside a paragraph.\n\n"
            "</details>\n"
        ),
        "indented": "A paragraph.\n\n    zebra-indented\n",
    }
    for doc_id, body in bodies.items():
        write_doc(repo, f"docs/components/{doc_id}.md", doc_id=doc_id, body=body)

    def found(term: str) -> list[str]:
        return _owner_ids(_topic_json(repo, term))

    assert found("zebra-auto") == ["autolink"]
    assert found("zebra-bare") == ["bare-url"]
    assert found("zebra-destination") == []
    assert found("zebra-summary") == []
    assert found("zebra-inside") == ["html-block"]
    assert found("zebra-indented") == []


def test_context_topic_caps_only_the_matches_that_need_the_body(tmp_path: Path) -> None:
    """A match through the other fields is always listed, as before bodies were read. The
    matches that need the body can be most of the tree, so the packet lists eight of them and
    counts and names the rest, in the JSON as in plain output: the JSON is what an MCP caller
    gets, and it bounds the active RFCs the same way."""
    repo = tmp_path / "many"
    write_config(repo, project_name="many", source_roots=["src"])
    named = [f"quota-{index:02}" for index in range(10)]
    prose = [f"note-{index:02}" for index in range(11)]
    for doc_id in named:
        write_doc(repo, f"docs/components/{doc_id}.md", doc_id=doc_id, body="Limits.\n")
    for doc_id in prose:
        write_doc(
            repo, f"docs/components/{doc_id}.md", doc_id=doc_id, body="A quota applies here.\n"
        )

    data = _topic_json(repo, "quota")
    code, plain = invoke(repo, "context", "--topic", "quota")

    assert _owner_ids(data) == [*named, *prose[:8]]
    assert [item["needs_body"] for item in data["results"]] == [False] * 10 + [True] * 8
    assert data["omitted"] == 3
    assert data["omitted_ids"] == prose[8:]
    assert data["retrieve"] == "irminsul context --topic <doc-id>"
    assert code == 0
    assert re.findall(r"^owner: (\S+)", plain, flags=re.MULTILINE) == _owner_ids(data)
    assert plain.count("  matched: needs body prose") == 8
    assert plain.rstrip().endswith(
        "… 3 more need body prose: note-08, note-09, note-10; "
        "see `irminsul context --topic <doc-id>`"
    )
    # The command the packet names finds an omitted doc, through its id.
    assert _owner_ids(_topic_json(repo, "note-09"))[0] == "note-09"


def test_context_topic_miss_names_the_fields_searched_and_what_to_try(tmp_path: Path) -> None:
    repo = _make_heading_repo(tmp_path)

    code, plain = invoke(repo, "context", "--topic", "prose-file-reference")
    data = _topic_json(repo, "prose-file-reference")

    assert code == 0
    first, _, rest = plain.partition("\n")
    assert first == "(none)"
    assert (
        "id, title, path, describes, tests, tags, summary, headings and body prose" in rest
        and "try fewer words" in rest
        and "`irminsul explain <name>`" in rest
    )
    assert data["results"] == []
    assert data["suggestion"] == rest.strip()


def test_context_topic_miss_does_not_send_the_reader_to_search_bodies(tmp_path: Path) -> None:
    """Bodies are searched, so a miss means no doc holds the words anywhere it is read."""
    repo = _make_heading_repo(tmp_path)

    _, plain = invoke(repo, "context", "--topic", "prose-file-reference")
    data = _topic_json(repo, "prose-file-reference")

    for text in (plain, data["suggestion"]):
        assert "search them directly" not in text
        assert "doc bodies" not in text


def test_context_topic_help_describes_quoted_keyword_search() -> None:
    result = runner.invoke(app, ["context", "--help"], terminal_width=160)

    assert result.exit_code == 0, result.output
    # Rich may colour and wrap the help whatever width is asked for, as it does in CI.
    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.output)
    text = " ".join(re.sub(r"[│╭╮╰╯─]", " ", plain).split())
    assert "quoted topic" in text
    assert "keywords; every" in text
    assert re.search(r"whitespace-\s*separated term", text)
    assert "must match" in text


def test_context_after_edit_help_says_what_waits_for_the_commits_trailer() -> None:
    result = runner.invoke(app, ["context", "--help"], terminal_width=160)

    assert result.exit_code == 0, result.output
    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.output)
    text = " ".join(re.sub(r"[│╭╮╰╯─]", " ", plain).split())
    assert "A certain finding that a commit trailer answers" in text
    assert "does not fail the run" in text
    assert "until a commit carries the trailer" in text


def test_context_help_says_a_path_packet_names_the_docs_that_name_code_in_each_path() -> None:
    result = runner.invoke(app, ["context", "--help"], terminal_width=160)

    assert result.exit_code == 0, result.output
    plain = re.sub(r"\x1b\[[0-9;]*m", "", result.output)
    text = " ".join(re.sub(r"[│╭╮╰╯─]", " ", plain).split())
    assert "the docs that name code in each path" in text
    assert "how many sentences of each do" in text


_UNREFLECTED = "co-change/unreflected-change"


def _dirty_claimed_file_on_a_fresh_branch(tmp_path: Path) -> tuple[Path, str]:
    """A feature branch with nothing committed yet and a claimed source file edited; returns
    the repository and the commit the branch was cut from."""
    repo = _make_context_repo(tmp_path)
    base = seed_repo(repo, "initial")
    git(repo, "checkout", "-q", "-b", "feature")
    write(repo, "src/mylib/core.py", "def run(): return 1\n")
    return repo, base


def _after_edit(repo: Path, *args: str) -> dict[str, Any]:
    code, output = invoke(repo, "context", "--after-edit", "--format", "json", *args)
    assert code == 0, output
    return json.loads(output)


def _core(data: dict[str, Any]) -> dict[str, Any]:
    return next(item for item in data["results"] if item["owner"]["id"] == "core")


def _finding_codes(data: dict[str, Any]) -> list[str]:
    return [finding["code"] for finding in data["findings"]]


def test_context_after_edit_with_a_base_reports_co_change_for_uncommitted_work(
    tmp_path: Path,
) -> None:
    repo, base = _dirty_claimed_file_on_a_fresh_branch(tmp_path)

    data = _after_edit(repo, "--base-ref", base)

    [found] = [f for f in data["findings"] if f["code"] == _UNREFLECTED]
    assert found["path"] == "docs/components/core.md"
    assert "src/mylib/core.py (uncommitted)" in found["message"]


def test_context_after_edit_committed_only_leaves_uncommitted_work_out(tmp_path: Path) -> None:
    repo, base = _dirty_claimed_file_on_a_fresh_branch(tmp_path)

    data = _after_edit(repo, "--base-ref", base, "--committed-only")

    assert data["results"] == []


def test_context_after_edit_takes_the_base_from_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, base = _dirty_claimed_file_on_a_fresh_branch(tmp_path)
    explicit = _after_edit(repo, "--base-ref", base)

    for variable in ("IRMINSUL_BASE_REF", "GITHUB_BASE_REF"):
        monkeypatch.setenv(variable, base)
        from_environment = _after_edit(repo)
        monkeypatch.delenv(variable)
        assert from_environment == explicit
        assert _UNREFLECTED in _finding_codes(from_environment)


def test_context_after_edit_without_a_base_judges_uncommitted_work_against_head(
    tmp_path: Path,
) -> None:
    repo, _ = _dirty_claimed_file_on_a_fresh_branch(tmp_path)

    data = _after_edit(repo)

    [found] = [f for f in data["findings"] if f["code"] == _UNREFLECTED]
    assert "src/mylib/core.py (uncommitted)" in found["message"]
    assert data["validation"]["change"]["baseline"] == "HEAD"
    assert data == _after_edit(repo, "--base-ref", "HEAD")


def test_context_after_edit_without_a_base_judges_nothing_on_a_clean_tree(
    tmp_path: Path,
) -> None:
    repo, _ = _dirty_claimed_file_on_a_fresh_branch(tmp_path)
    git(repo, "commit", "-qam", "edit core")

    # The change was not compared, so the repository's own errors decide the exit code.
    _, output = invoke(repo, "context", "--after-edit", "--format", "json")
    data = json.loads(output)

    assert data["results"] == []
    assert data["validation"]["change"]["state"] == "not_run"
    assert _UNREFLECTED not in _finding_codes(data)


def test_context_after_edit_reports_the_work_a_branch_committed(tmp_path: Path) -> None:
    repo, base = _dirty_claimed_file_on_a_fresh_branch(tmp_path)
    git(repo, "commit", "-qam", "edit core")

    data = _after_edit(repo, "--base-ref", base)

    [found] = [f for f in data["findings"] if f["code"] == _UNREFLECTED]
    assert "src/mylib/core.py" in found["message"]
    assert "(uncommitted)" not in found["message"]


def test_context_has_no_co_change_notion_of_its_own(tmp_path: Path) -> None:
    repo, base = _dirty_claimed_file_on_a_fresh_branch(tmp_path)

    data = _after_edit(repo)
    assert "doc_co_changed" not in _core(data)
    assert all("was not updated in this change" not in a["reason"] for a in data["next_actions"])
    for base_args in ([], ["--base-ref", base]):
        _, plain = invoke(repo, "context", "--after-edit", *base_args)
        assert "owning doc not updated" not in plain
        assert f"[{_UNREFLECTED}]" in plain

    # Updating the owning doc in the same change closes the gap.
    doc = repo / "docs" / "components" / "core.md"
    doc.write_text(doc.read_text(encoding="utf-8") + "\nUpdated.\n", encoding="utf-8")
    assert _UNREFLECTED not in _finding_codes(_after_edit(repo, "--base-ref", base))


def test_context_after_edit_committed_only_without_a_base_judges_no_change(
    tmp_path: Path,
) -> None:
    repo, _ = _dirty_claimed_file_on_a_fresh_branch(tmp_path)

    _, output = invoke(repo, "context", "--after-edit", "--committed-only", "--format", "json")
    data = json.loads(output)

    assert data["results"] == []
    change = data["validation"]["change"]
    assert change["state"] == "not_run"
    assert "nothing uncommitted is read" in change["reason"]
    assert _after_edit(repo)["results"]


def test_context_after_edit_committed_only_reads_no_working_tree_for_an_unresolved_base(
    tmp_path: Path,
) -> None:
    repo, _ = _dirty_claimed_file_on_a_fresh_branch(tmp_path)
    args = ["context", "--after-edit", "--base-ref", "no-such-ref", "--format", "json"]

    _, uncommitted = invoke(repo, *args)
    _, committed = invoke(repo, *args, "--committed-only")

    assert json.loads(uncommitted)["results"]
    assert json.loads(committed)["results"] == []


@pytest.mark.parametrize("mode", [["src/mylib/core.py"], ["--topic", "core"]])
def test_context_accepts_committed_only_in_every_mode(tmp_path: Path, mode: list[str]) -> None:
    repo, _ = _dirty_claimed_file_on_a_fresh_branch(tmp_path)

    code, output = invoke(repo, "context", *mode, "--committed-only", "--format", "json")

    assert code == 0, output
    assert json.loads(output)["results"]


def test_an_rfc_naming_the_owner_in_required_updates_is_active(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    _add_active_rfc(repo)
    rfc = repo / "docs" / "rfcs" / "0001-retry.md"
    text = rfc.read_text(encoding="utf-8")
    rfc.write_text(
        text.replace(
            "affects:\n  - core\n",
            "required_updates:\n  - path: docs/components/core.md\n    kind: update\n",
        ),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        ["context", "src/mylib/core.py", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    assert "0001-retry [draft]" in result.output


def test_the_packet_surfaces_the_owning_doc_scope_and_limitations(tmp_path: Path) -> None:
    """The boundary the owning doc draws travels with the file, not just its summary."""
    repo = _make_context_repo(tmp_path)
    _link_core(repo)

    result = runner.invoke(
        app,
        ["context", "src/mylib/helper.py", "--path", str(repo)],
    )

    assert result.exit_code == 0, result.output
    assert "[boundary] Scope & Limitations (Helper)" in result.output
    assert "Does not own the core." in result.output


def test_boundary_is_absent_when_the_owning_doc_draws_none(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    _link_core(repo)
    helper = repo / "docs" / "components" / "helper.md"
    helper.write_text(
        helper.read_text(encoding="utf-8").replace(
            "\n## Scope & Limitations\n\nDoes not own the core.\n", ""
        ),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/helper.py",
            "--format",
            "json",
            "--path",
            str(repo),
        ],
    )

    assert result.exit_code == 0, result.output
    [context] = json.loads(result.output)["results"]
    assert [item["category"] for item in context["content"]["included"]] == ["owner"]


def test_an_unowned_file_still_reports_the_claims_that_govern_it(tmp_path: Path) -> None:
    """No `describes:` glob covers `deploy.yml`, but a claim cites it as evidence.

    Reporting the claim is not the same as inventing an owner: the file is still
    unmatched, and the packet still says so.
    """
    repo = _make_context_repo(tmp_path)
    _link_core(repo)
    (repo / "deploy.yml").write_text("steps: []\n", encoding="utf-8")
    doc = repo / "docs" / "components" / "core.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace(
            "describes:\n",
            "\n".join(
                [
                    "  - id: deploy-calls-the-cli",
                    "    state: implemented",
                    "    kind: invariant",
                    "    relation: governs-evidence",
                    "    claim: Deployment installs the CLI and calls it; logic belongs in the CLI.",
                    "    evidence:",
                    "      - deploy.yml",
                    "describes:",
                    "",
                ]
            ),
        ),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        ["context", "deploy.yml", "--format", "json", "--path", str(repo)],
    )

    data = json.loads(result.output)
    [unmatched] = data["unmatched"]
    assert unmatched["path"] == "deploy.yml"
    assert unmatched["reason"] == "no owning doc found"
    assert unmatched["governed_by"] == [
        {
            "doc": {
                "id": "core",
                "title": "Core",
                "path": "docs/components/core.md",
                "status": "stable",
            },
            "claim_id": "deploy-calls-the-cli",
            "relation": "governs-evidence",
            "claim": "Deployment installs the CLI and calls it; logic belongs in the CLI.",
        }
    ]

    # A governs-evidence claim is shown once, in the richer claims block; the terse
    # `governed by` line under Unmatched is for the relations that block leaves out.
    plain = runner.invoke(app, ["context", "deploy.yml", "--path", str(repo)])
    assert "governed by deploy-calls-the-cli" not in plain.output
    assert "deploy-calls-the-cli (governs-evidence) in docs/components/core.md" in plain.output


def test_a_follows_evidence_claim_shows_under_the_unmatched_path(tmp_path: Path) -> None:
    """The one relation the review block leaves out keeps the terse `governed by` line."""
    repo = _make_context_repo(tmp_path)
    _link_core(repo)
    (repo / "deploy.yml").write_text("steps: []\n", encoding="utf-8")
    doc = repo / "docs" / "components" / "core.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace(
            "describes:\n",
            "\n".join(
                [
                    "  - id: deploy-mirrors-the-cli",
                    "    state: implemented",
                    "    kind: invariant",
                    "    relation: follows-evidence",
                    "    claim: Deployment mirrors what the CLI does.",
                    "    evidence:",
                    "      - deploy.yml",
                    "describes:",
                    "",
                ]
            ),
        ),
        encoding="utf-8",
    )

    plain = runner.invoke(app, ["context", "deploy.yml", "--path", str(repo)])

    assert "governed by deploy-mirrors-the-cli (follows-evidence)" in plain.output
    assert "Governing claims over these paths" not in plain.output


def _make_governing_claim(repo: Path) -> None:
    """Turn the core claim into a contract, and record the decision behind it.

    The claim cites `src/mylib/core.py`, which `core.md` owns, and `src/mylib/helper.py`,
    which it does not: a contract is written against code wherever that code lives.
    """
    decisions = repo / "docs" / "decisions"
    decisions.mkdir(parents=True)
    (decisions / "0001-core-is-pure.md").write_text(
        "\n".join(
            [
                "---",
                "id: 0001-core-is-pure",
                'title: "Core stays pure"',
                "status: stable",
                "summary: A test doc.",
                "describes: []",
                "governs: [src/mylib/core.py]",
                "---",
                "",
                "# ADR-0001: Core stays pure",
                "",
                "## Status",
                "",
                "Accepted.",
                "",
                "## Context",
                "",
                "Core kept growing state.",
                "",
                "## Decision",
                "",
                "It holds none.",
                "",
                "## Alternatives Considered",
                "",
                "A cache keyed by call.",
                "",
                "## Consequences",
                "",
                "Every call re-derives.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    doc = repo / "docs" / "components" / "core.md"
    text = doc.read_text(encoding="utf-8")
    text = text.replace(
        "    kind: invariant\n",
        "    kind: invariant\n    relation: governs-evidence\n",
    ).replace(
        "    evidence:\n      - src/mylib/core.py\n",
        "    evidence:\n      - src/mylib/core.py\n      - src/mylib/helper.py\n",
    )
    doc.write_text(
        text
        + "\nCore holds no state, as [ADR-0001](../decisions/0001-core-is-pure.md)\n"
        + "decided. <!-- claim:core-contract-1 -->\n",
        encoding="utf-8",
    )


def test_changing_only_code_still_queues_the_governing_claim_for_review(tmp_path: Path) -> None:
    """The gap this closes: the contract's document was left untouched, and checks pass.

    Nothing here says the claim is broken. What the packet says is that the change
    reached the code the claim is written against, which is a question for a reader.
    """
    repo = _make_context_repo(tmp_path)
    _link_core(repo)
    _make_governing_claim(repo)
    seed_repo(repo, "initial")

    (repo / "src" / "mylib" / "core.py").write_text("CACHE = {}\n", encoding="utf-8")

    result = runner.invoke(
        app, ["context", "--after-edit", "--format", "json", "--path", str(repo)]
    )

    data = json.loads(result.output)
    [review] = data["claim_reviews"]
    assert review["claim_id"] == "core-contract-1"
    assert review["relation"] == "governs-evidence"
    assert review["doc"]["path"] == "docs/components/core.md"
    assert review["evidence"] == ["src/mylib/core.py"]
    assert [doc["path"] for doc in review["decisions"]] == ["docs/decisions/0001-core-is-pure.md"]
    assert review["tests"] == ["tests/test_core.py"]
    assert "Core invariant 1 remains true." in review["claim"]
    assert "src/mylib/core.py" in review["question"]

    # The owning doc was never edited, and the tree still passes.
    assert data["validation"]["repository"]["state"] == "passed"
    assert "docs/components/core.md" not in {
        path for item in data["results"] for path in item["input"]
    }

    plain = runner.invoke(app, ["context", "--after-edit", "--path", str(repo)])
    assert "Claims to review — this change touched their evidence:" in plain.output
    assert "This is a question for you, not a finding" in plain.output
    assert any(
        action["reason"].startswith("This change touched evidence for governing claim")
        for action in data["next_actions"]
    )


def test_a_governing_claim_surfaces_for_evidence_its_own_doc_does_not_own(
    tmp_path: Path,
) -> None:
    repo = _make_context_repo(tmp_path)
    _link_core(repo)
    _make_governing_claim(repo)

    result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/helper.py",
            "--format",
            "json",
            "--path",
            str(repo),
        ],
    )

    data = json.loads(result.output)
    assert [item["owner"]["id"] for item in data["results"]] == ["helper"]
    [review] = data["claim_reviews"]
    assert review["doc"]["path"] == "docs/components/core.md"
    assert review["evidence"] == ["src/mylib/helper.py"]


def test_a_review_on_divergence_claim_is_queued_and_asks_its_own_question(
    tmp_path: Path,
) -> None:
    """The default relation is queued too, but addressed differently.

    A contract asks whether the code still obeys it. A claim where neither side wins
    asks which of the two is now wrong — the question a reader actually has to settle.
    """
    repo = _make_context_repo(tmp_path)

    result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/core.py",
            "--format",
            "json",
            "--path",
            str(repo),
        ],
    )

    data = json.loads(result.output)
    assert data["results"][0]["owner"]["id"] == "core"
    [review] = data["claim_reviews"]
    assert review["claim_id"] == "core-contract-1"
    assert review["relation"] == "review-on-divergence"
    assert "Neither one wins by default" in review["question"]
    assert "the code is what is wrong" not in review["question"]


def test_a_follows_evidence_claim_is_not_queued(tmp_path: Path) -> None:
    """The code wins, so changing it settles the question instead of raising one."""
    repo = _make_context_repo(tmp_path)
    doc = repo / "docs" / "components" / "core.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace(
            "    kind: invariant\n",
            "    kind: invariant\n    relation: follows-evidence\n",
        ),
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/core.py",
            "--format",
            "json",
            "--path",
            str(repo),
        ],
    )

    data = json.loads(result.output)
    assert data["claim_reviews"] == []


def test_a_queued_claim_is_not_also_excerpted_as_content(tmp_path: Path) -> None:
    """One claim, one prompt. The review block says strictly more than the excerpt."""
    repo = _make_context_repo(tmp_path)
    _link_core(repo)
    _make_governing_claim(repo)

    result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/core.py",
            "--format",
            "json",
            "--path",
            str(repo),
        ],
    )

    data = json.loads(result.output)
    [review] = data["claim_reviews"]
    assert review["claim_id"] == "core-contract-1"
    categories = [item["category"] for item in data["results"][0]["content"]["included"]]
    assert "claims" not in categories

    plain = runner.invoke(app, ["context", "src/mylib/core.py", "--path", str(repo)])
    assert plain.output.count("Core invariant 1 remains true.") == 1


def _rfc(index: int) -> str:
    return (
        f"---\nid: {index:04d}-widget-change\ntitle: Widget change {index}\n"
        f"status: stable\nrfc_state: draft\naffects:\n  - core\n"
        f"summary: Change {index} to the widget.\n---\n\n"
        f"# Widget change {index}\n\nA proposal.\n"
    )


def test_active_rfcs_are_bounded_and_say_how_many_were_left_out(tmp_path: Path) -> None:
    """The RFC list is the one part of the packet that grows with the repository rather
    than with the change. At 1000 RFCs on one component it was 98.8% of the output, an
    unranked list plus a generated action each, with nothing saying so."""
    repo = _make_context_repo(tmp_path)
    (repo / "docs" / "rfcs").mkdir(parents=True, exist_ok=True)
    for index in range(1, 26):
        (repo / "docs" / "rfcs" / f"{index:04d}-widget-change.md").write_text(
            _rfc(index), encoding="utf-8"
        )

    result = runner.invoke(
        app,
        ["context", "src/mylib/core.py", "--format", "json", "--path", str(repo)],
    )
    data = json.loads(result.output)
    changes = data["results"][0]["active_changes"]

    assert len(changes["shown"]) == 8
    assert changes["omitted"] == 17
    assert changes["retrieve"] == "irminsul change status <rfc-id>"
    # One action per shown RFC, not one per RFC in the repository.
    assert sum(a["command"].startswith("irminsul change status") for a in data["next_actions"]) == 8


def test_a_short_rfc_list_is_reported_as_complete(tmp_path: Path) -> None:
    """A reader must be able to tell a complete list from a selection, which is why the
    count is always present rather than inferred from the list's length."""
    repo = _make_context_repo(tmp_path)
    _add_active_rfc(repo)

    result = runner.invoke(
        app,
        ["context", "src/mylib/core.py", "--format", "json", "--path", str(repo)],
    )
    changes = json.loads(result.output)["results"][0]["active_changes"]

    assert changes["omitted"] == 0
    assert changes["omitted_ids"] == []
    assert changes["retrieve"] is None


def test_the_plain_packet_names_the_omission_and_how_to_retrieve_it(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    (repo / "docs" / "rfcs").mkdir(parents=True, exist_ok=True)
    for index in range(1, 26):
        (repo / "docs" / "rfcs" / f"{index:04d}-widget-change.md").write_text(
            _rfc(index), encoding="utf-8"
        )

    result = runner.invoke(app, ["context", "src/mylib/core.py", "--path", str(repo)])

    assert "... and 17 more: " in result.output
    assert "see `irminsul change status <rfc-id>`" in result.output


def test_every_omitted_rfc_is_named_and_the_named_command_shows_it(tmp_path: Path) -> None:
    """The bound used to spend an id and hand back a count plus `irminsul list lifecycle`.
    That command lists lifecycle findings and the accepted backlog, and every RFC eligible
    here is `draft` or `accepted` — so an omitted draft appeared in neither, and the packet
    named a command that did not show the rest. Each id is now named, and the command the
    packet points at resolves each one."""
    repo = _make_context_repo(tmp_path)
    (repo / "docs" / "rfcs").mkdir(parents=True, exist_ok=True)
    for index in range(1, 26):
        (repo / "docs" / "rfcs" / f"{index:04d}-widget-change.md").write_text(
            _rfc(index), encoding="utf-8"
        )

    changes = json.loads(
        runner.invoke(
            app,
            [
                "context",
                "src/mylib/core.py",
                "--format",
                "json",
                "--path",
                str(repo),
            ],
        ).output
    )["results"][0]["active_changes"]
    shown = {change["id"] for change in changes["shown"]}
    omitted = changes["omitted_ids"]

    assert len(omitted) == changes["omitted"]
    assert not shown & set(omitted)
    assert shown | set(omitted) == {f"{index:04d}-widget-change" for index in range(1, 26)}

    # The pointer is a command, so it has to run. The old one did not name these at all.
    for rfc_id in omitted[:3]:
        status = runner.invoke(app, ["change", "status", rfc_id, "--path", str(repo)])
        assert status.exit_code == 0 and rfc_id in status.output

    lifecycle = runner.invoke(app, ["list", "lifecycle", "--path", str(repo)])
    assert not any(rfc_id in lifecycle.output for rfc_id in omitted)


def _unmatched_after_editing_tool_files(repo: Path, baseline: str, adoption: str) -> list[str]:
    seed_repo(repo, "initial")
    write(repo, baseline, '{"version": 1, "findings": []}\n')
    write(repo, adoption, '{"version": 1, "unowned": []}\n')
    write(repo, "docs/AGENTS.md", "# Agents\n")
    write(repo, "src/mylib/new.py", "def new(): pass\n")

    result = runner.invoke(
        app, ["context", "--after-edit", "--format", "json", "--path", str(repo)]
    )

    return [item["path"] for item in json.loads(result.output)["unmatched"]]


def test_context_after_edit_leaves_the_files_irminsul_writes_out_of_unmatched(
    tmp_path: Path,
) -> None:
    repo = _make_context_repo(tmp_path)

    unmatched = _unmatched_after_editing_tool_files(
        repo, ".irminsul-baseline.json", ".irminsul-adoption.json"
    )

    assert unmatched == ["src/mylib/new.py"]


def test_the_files_irminsul_writes_are_the_ones_the_config_names(tmp_path: Path) -> None:
    repo = _make_context_repo(tmp_path)
    toml = repo / "irminsul.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8").replace(
            'source_roots = ["src"]',
            'source_roots = ["src"]\nbaseline = "meta/base.json"\nadoption = "meta/adopt.json"',
        ),
        encoding="utf-8",
    )

    unmatched = _unmatched_after_editing_tool_files(repo, "meta/base.json", "meta/adopt.json")

    assert unmatched == ["src/mylib/new.py"]


def test_context_after_edit_leaves_guidance_and_history_files_out_of_unmatched(
    tmp_path: Path,
) -> None:
    repo = _make_context_repo(tmp_path)
    toml = repo / "irminsul.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8").replace(
            'source_roots = ["src"]',
            'source_roots = ["src"]\nextra_docs = ["README.md", "AGENTS.md", "NOTES.md"]',
        ),
        encoding="utf-8",
    )
    seed_repo(repo, "initial")
    for guidance in ("AGENTS.md", "README.md", "NOTES.md", "docs/CONTRIBUTING.md", "CHANGELOG.md"):
        write(repo, guidance, "# Guidance\n")
    write(repo, "src/mylib/new.py", "def new(): pass\n")

    result = runner.invoke(
        app, ["context", "--after-edit", "--format", "json", "--path", str(repo)]
    )

    assert [item["path"] for item in json.loads(result.output)["unmatched"]] == ["src/mylib/new.py"]


def test_context_after_edit_leaves_files_the_config_excludes_out_of_unmatched(
    tmp_path: Path,
) -> None:
    """A fixture repository under `paths.source_excludes` is no source any doc owns, so
    adding one is not a gap to answer by finding its files an owner."""
    repo = _make_context_repo(tmp_path)
    toml = repo / "irminsul.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8").replace(
            'source_roots = ["src"]',
            'source_roots = ["src"]\nsource_excludes = ["tests/fixtures/**"]',
        ),
        encoding="utf-8",
    )
    seed_repo(repo, "initial")
    write(repo, "tests/fixtures/repos/tiny/src/a.py", "A = 1\n")
    write(repo, "tests/fixtures/repos/tiny/irminsul.toml", 'project_name = "tiny"\n')
    write(repo, "src/mylib/new.py", "def new(): pass\n")

    result = runner.invoke(
        app, ["context", "--after-edit", "--format", "json", "--path", str(repo)]
    )

    assert [item["path"] for item in json.loads(result.output)["unmatched"]] == ["src/mylib/new.py"]


def _debt_repo(tmp_path: Path) -> Path:
    repo = _make_context_repo(tmp_path)
    write(repo, "src/mylib/legacy.py", "def old(): pass\n")
    write(repo, "src/mylib/fresh.py", "def new(): pass\n")
    write(repo, ".irminsul-adoption.json", '{"version": 1, "unowned": ["src/mylib/legacy.py"]}\n')
    seed_repo(repo, "initial")
    return repo


def test_a_recorded_debt_file_says_before_the_edit_what_editing_it_costs(tmp_path: Path) -> None:
    repo = _debt_repo(tmp_path)

    result = runner.invoke(
        app,
        [
            "context",
            "src/mylib/legacy.py",
            "src/mylib/fresh.py",
            "--format",
            "json",
            "--path",
            str(repo),
        ],
    )

    fresh, legacy = json.loads(result.output)["unmatched"]
    assert legacy["path"] == "src/mylib/legacy.py"
    assert "pre-existing ownership debt in .irminsul-adoption.json" in legacy["recorded_debt"]
    assert "diff-integrity/adoption-debt-touched" in legacy["recorded_debt"]
    assert "owning doc in the same change" in legacy["recorded_debt"]
    assert fresh["path"] == "src/mylib/fresh.py"
    assert fresh["recorded_debt"] is None

    plain = runner.invoke(app, ["context", "src/mylib/legacy.py", "--path", str(repo)])
    assert "diff-integrity/adoption-debt-touched" in plain.output


def test_after_an_edit_a_recorded_debt_file_still_carries_the_note(tmp_path: Path) -> None:
    repo = _debt_repo(tmp_path)
    write(repo, "src/mylib/legacy.py", "def old(): return 1\n")
    write(repo, "src/mylib/fresh.py", "def new(): return 1\n")

    result = runner.invoke(
        app, ["context", "--after-edit", "--format", "json", "--path", str(repo)]
    )

    notes = {item["path"]: item["recorded_debt"] for item in json.loads(result.output)["unmatched"]}
    assert "adoption-debt-touched" in (notes["src/mylib/legacy.py"] or "")
    assert notes["src/mylib/fresh.py"] is None


_OWNER_DETAIL_LABELS = (
    "title:",
    "entrypoint:",
    "tests:",
    "depends_on:",
    "depended-on-by:",
    "active changes",
    "content:",
    "requirements:",
    "hints:",
    "source claims:",
)


def test_after_edit_names_each_owner_and_its_changed_files_only(tmp_path: Path) -> None:
    repo, base = _dirty_claimed_file_on_a_fresh_branch(tmp_path)

    code, output = invoke(repo, "context", "--after-edit", "--base-ref", base)

    assert code == 0, output
    assert "owner: core (docs/components/core.md)" in output
    detail = [line for line in output.splitlines() if line.strip().startswith(_OWNER_DETAIL_LABELS)]
    assert detail == []
    data = _after_edit(repo, "--base-ref", base)
    assert set(_core(data)) == {"owner", "input"}
    assert set(_core(data)["owner"]) == {"id", "path"}
    assert "hints" not in data


def test_a_finding_the_change_caused_is_listed_once_at_the_top(tmp_path: Path) -> None:
    repo, base = _dirty_claimed_file_on_a_fresh_branch(tmp_path)

    data = _after_edit(repo, "--base-ref", base)

    assert [f["code"] for f in data["findings"]].count(_UNREFLECTED) == 1
    assert "findings" not in _core(data)


def test_a_hint_the_doc_already_had_is_not_listed_as_caused(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = fixture_repo("soft-glossary")
    base = seed_repo(repo, "initial")
    composer = repo / "docs" / "components" / "composer.md"
    composer.write_text(composer.read_text(encoding="utf-8") + "\nA plain sentence.\n")

    data = _after_edit(repo, "--base-ref", base)

    assert data["validation"]["change"]["state"] == "passed"
    assert "glossary-discipline/unlinked-term" not in [f["code"] for f in data["findings"]]


def test_a_new_error_on_a_touched_doc_is_listed_once(tmp_path: Path) -> None:
    repo, base = _dirty_claimed_file_on_a_fresh_branch(tmp_path)
    core = repo / "docs" / "components" / "core.md"
    core.write_text(
        core.read_text(encoding="utf-8") + "\nSee [the missing page](no-such-page.md).\n",
        encoding="utf-8",
    )

    _, output = invoke(repo, "context", "--after-edit", "--format", "json", "--base-ref", base)
    data = json.loads(output)

    errors = [f for f in data["findings"] if f["severity"] == "error"]
    assert len(errors) == 1
    assert errors[0]["path"] == "docs/components/core.md"
    assert data["validation"]["change"]["state"] == "failed"


def test_a_run_that_was_not_compared_shows_every_finding_and_says_why(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = fixture_repo("soft-glossary")
    _commit_then_edit(repo, "docs/components/composer.md")

    code, output = invoke(repo, "context", "--after-edit", "--committed-only")

    assert code == 0, output
    assert "Change validation: not run" in output
    assert "glossary-discipline/unlinked-term" in output
    data = json.loads(
        invoke(repo, "context", "--after-edit", "--committed-only", "--format", "json")[1]
    )
    assert data["validation"]["change"]["state"] == "not_run"
    assert "glossary-discipline/unlinked-term" in [f["code"] for f in data["findings"]]


def test_include_still_returns_owner_content_after_an_edit(tmp_path: Path) -> None:
    repo, base = _dirty_claimed_file_on_a_fresh_branch(tmp_path)

    data = _after_edit(repo, "--base-ref", base, "--include", "owner")

    assert "content" in _core(data)


_LEDGER_CLI = "src/ledger/cli.py"
_LEDGER_ADMIN = "src/ledger/admin.py"
_LEDGER_CORE = "src/ledger/core.py"
_LEDGER_USAGE = "docs/guides/usage.md"
_LEDGER_OPTIONS = "docs/guides/options.md"
_LEDGER_COMPONENT = "docs/components/ledger.md"
_LEDGER_DECISION = "docs/decisions/amounts-keep-their-order.md"


def _ledger(fixture_repo: Callable[[str], Path]) -> Path:
    """The `names-changed-code` fixture: docs that name a ledger's class, functions, commands,
    options, environment variable, one of its tools and two of its files in code spans,
    committed whole."""
    repo = fixture_repo("names-changed-code")
    seed_repo(repo, "the fixture as it stands", when="2024-01-01T12:00:00+00:00")
    return repo


def _named_by(repo: Path, *paths: str) -> list[dict[str, Any]]:
    data = json.loads(invoke(repo, "context", *paths, "--format", "json")[1])
    named: list[dict[str, Any]] = data["named_by"]
    return named


def test_a_packet_names_the_docs_that_name_code_in_the_file(
    fixture_repo: Callable[[str], Path],
) -> None:
    """The requirement's first scenario: the usage guide owns no code and names `ledger list`
    in two sentences, and the packet for the file that declares the command says so. The docs
    are ordered by how many sentences each has, then by path."""
    repo = _ledger(fixture_repo)

    named = _named_by(repo, _LEDGER_CLI)

    assert named == [
        {"path": _LEDGER_OPTIONS, "sentences": 3, "names": _LEDGER_CLI},
        {"path": "README.md", "sentences": 2, "names": _LEDGER_CLI},
        {"path": _LEDGER_USAGE, "sentences": 2, "names": _LEDGER_CLI},
    ]


def test_named_by_reads_a_decision_records_decision_and_counts_no_sentence_for_the_files_path(
    fixture_repo: Callable[[str], Path],
) -> None:
    """The record names `Ledger.add` in its Decision, and `Ledger.remove` and `Ledger.total`
    outside it, where the review queue does not read either. The usage guide names
    `src/ledger/core.py` by its path and no function or class in it, so it is not listed."""
    repo = _ledger(fixture_repo)

    named = _named_by(repo, _LEDGER_CORE)

    assert [(entry["path"], entry["sentences"]) for entry in named] == [
        (_LEDGER_COMPONENT, 4),
        ("README.md", 1),
        (_LEDGER_DECISION, 1),
    ]


def test_named_by_counts_a_function_an_environment_variable_and_an_mcp_tool(
    fixture_repo: Callable[[str], Path],
) -> None:
    """The usage guide names `late_fee()` and `due_day()`, the variable `dates.py` reads, and
    `ledger_total`, a tool `server.py` declares. A tool is a name Irminsul resolves to its
    file, so it counts as a function or a command does."""
    repo = _ledger(fixture_repo)

    assert _named_by(repo, "src/ledger/fees.py") == [
        {"path": _LEDGER_USAGE, "sentences": 2, "names": "src/ledger/fees.py"}
    ]
    assert _named_by(repo, "src/ledger/dates.py") == [
        {"path": _LEDGER_USAGE, "sentences": 1, "names": "src/ledger/dates.py"}
    ]
    assert _named_by(repo, "src/ledger/server.py") == [
        {"path": _LEDGER_USAGE, "sentences": 1, "names": "src/ledger/server.py"}
    ]


def test_named_by_counts_a_typescript_export(tmp_path: Path) -> None:
    """The requirement's TypeScript scenario: `src/fees.ts` exports `lateFee`, which no Python
    code defines, and a guide names it in two sentences. An export is a surface identity the
    configured extractors give the file, so the packet holds the guide with a count of 2."""
    repo = tmp_path / "shop"
    write_config(repo, source_roots=["src"])
    write(
        repo,
        "src/fees.ts",
        "export function lateFee(days: number): number {\n  return Math.min(days * 50, 500);\n}\n",
    )
    write_doc(
        repo,
        "docs/guides/fees.md",
        doc_id="fees",
        body=(
            "`lateFee` charges fifty cents for each day a payment is late.\n\n"
            "A shop calls `lateFee` once for each payment.\n"
        ),
    )
    seed_repo(repo, "a shop's fees", when="2024-01-01T12:00:00+00:00")

    assert _named_by(repo, "src/fees.ts") == [
        {"path": "docs/guides/fees.md", "sentences": 2, "names": "src/fees.ts"}
    ]


def test_named_by_says_which_path_each_doc_names(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = _ledger(fixture_repo)

    named = _named_by(repo, _LEDGER_CLI, _LEDGER_CORE)

    assert [entry["names"] for entry in named] == [_LEDGER_CLI] * 3 + [_LEDGER_CORE] * 3
    assert _named_by(repo, _LEDGER_USAGE) == []


def test_an_option_two_commands_declare_counts_only_beside_its_command(
    fixture_repo: Callable[[str], Path],
) -> None:
    """The requirement's third scenario. `close` in `cli.py` and `reset` in `admin.py` both
    declare `--confirm`. The options guide names it alone in one sentence, which counts for
    neither file, beside `ledger close` in a second, which counts for `cli.py` through the
    command, and inside `ledger reset --confirm` in a third, which counts for `admin.py`.
    `--limit` and `--plain` are each one command's, so their two sentences count for `cli.py`."""
    repo = _ledger(fixture_repo)

    assert _named_by(repo, _LEDGER_ADMIN) == [
        {"path": _LEDGER_OPTIONS, "sentences": 1, "names": _LEDGER_ADMIN}
    ]
    assert _named_by(repo, _LEDGER_CLI)[0] == {
        "path": _LEDGER_OPTIONS,
        "sentences": 3,
        "names": _LEDGER_CLI,
    }


def test_an_option_one_command_alone_declares_counts_without_its_command(
    fixture_repo: Callable[[str], Path],
) -> None:
    """Once `close` takes `--yes` instead, `reset` alone declares `--confirm`, so each of the
    three sentences that hold the option counts for `admin.py`, and the one that names it
    beside `ledger close` still counts for `cli.py`, through the command."""
    repo = _ledger(fixture_repo)
    replace_text(
        repo,
        _LEDGER_CLI,
        'confirm: Annotated[bool, typer.Option("--confirm")]',
        'confirm: Annotated[bool, typer.Option("--yes")]',
    )

    assert _named_by(repo, _LEDGER_ADMIN) == [
        {"path": _LEDGER_OPTIONS, "sentences": 3, "names": _LEDGER_ADMIN}
    ]
    assert _named_by(repo, _LEDGER_CLI)[0]["sentences"] == 3


def test_a_file_no_doc_owns_still_names_the_docs_that_name_its_code(
    fixture_repo: Callable[[str], Path],
) -> None:
    """The packet that says no doc owns a file is the one whose reader most needs to know
    which docs describe it."""
    repo = _ledger(fixture_repo)
    replace_text(repo, _LEDGER_COMPONENT, "  - src/ledger/*.py", "  - src/ledger/core.py")

    code, output = invoke(repo, "context", _LEDGER_CLI, "--format", "json")
    data = json.loads(output)

    assert code == 1
    assert data["results"] == []
    assert [item["path"] for item in data["unmatched"]] == [_LEDGER_CLI]
    assert {"path": _LEDGER_USAGE, "sentences": 2, "names": _LEDGER_CLI} in data["named_by"]


def test_the_plain_packet_lists_eight_docs_and_counts_the_rest(
    fixture_repo: Callable[[str], Path],
) -> None:
    """The requirement's second scenario: eleven docs name code in the path, the three of the
    fixture and eight guides written here, where guide N names the command in N sentences."""
    repo = _ledger(fixture_repo)
    for guide in range(1, 9):
        write_doc(
            repo,
            f"docs/guides/day-{guide}.md",
            doc_id=f"day-{guide}",
            body="".join(f"Run `ledger list` at hour {hour}.\n\n" for hour in range(guide)),
        )

    code, output = invoke(repo, "context", _LEDGER_CLI)

    assert code == 0, output
    lines = output.splitlines()
    start = lines.index(f"Docs that name code in {_LEDGER_CLI}:")
    assert lines[start + 1 : start + 11] == [
        "  docs/guides/day-8.md: 8 sentences",
        "  docs/guides/day-7.md: 7 sentences",
        "  docs/guides/day-6.md: 6 sentences",
        "  docs/guides/day-5.md: 5 sentences",
        "  docs/guides/day-4.md: 4 sentences",
        "  docs/guides/day-3.md: 3 sentences",
        f"  {_LEDGER_OPTIONS}: 3 sentences",
        "  README.md: 2 sentences",
        "  … 3 more docs (--format json lists every doc)",
        "  irminsul list review --doc <doc> --all lists the sentences of one doc",
    ]
    assert not lines[start + 11].startswith("  ")
    named = _named_by(repo, _LEDGER_CLI)
    assert len(named) == 11
    assert named[-1] == {"path": "docs/guides/day-1.md", "sentences": 1, "names": _LEDGER_CLI}


def test_the_plain_packet_names_the_command_that_lists_a_docs_sentences_once(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = _ledger(fixture_repo)

    code, output = invoke(repo, "context", _LEDGER_CLI, _LEDGER_CORE)

    assert code == 0, output
    lines = output.splitlines()
    core = lines.index(f"Docs that name code in {_LEDGER_CORE}:")
    assert lines[lines.index(f"Docs that name code in {_LEDGER_CLI}:") + 1 : core] == [
        f"  {_LEDGER_OPTIONS}: 3 sentences",
        "  README.md: 2 sentences",
        f"  {_LEDGER_USAGE}: 2 sentences",
        "",
    ]
    assert lines[core + 1 : core + 5] == [
        f"  {_LEDGER_COMPONENT}: 4 sentences",
        "  README.md: 1 sentence",
        f"  {_LEDGER_DECISION}: 1 sentence",
        "  irminsul list review --doc <doc> --all lists the sentences of one doc",
    ]
    assert output.count("lists the sentences of one doc") == 1


def test_a_plain_packet_with_no_such_doc_prints_no_heading(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = _ledger(fixture_repo)

    code, output = invoke(repo, "context", _LEDGER_USAGE)

    assert code == 0, output
    assert "Docs that name code" not in output


def test_only_a_path_packet_carries_named_by(fixture_repo: Callable[[str], Path]) -> None:
    repo = _ledger(fixture_repo)

    topic = json.loads(invoke(repo, "context", "--topic", "ledger", "--format", "json")[1])
    after = json.loads(invoke(repo, "context", "--after-edit", "--format", "json")[1])

    assert "named_by" not in topic
    assert "named_by" not in after
