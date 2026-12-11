"""Only an `owns_tests:` entry owns a test file, and every reader says so.

The check, the adoption record, the adoption seal and the test ranker each ask who owns a
test file. They used to answer differently for a test-shaped file inside the source walk
that a doc claims with `describes:`: Go's `parser_test.go` beside `parser.go`, or
`src/test_widget.py` under `describes: src/*.py`. The seal read the claim as ownership and
the other three did not.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from irminsul.adoption import load_record, owned_displays, unowned_managed_files
from irminsul.checks.owned_tests import TestOwnershipCheck
from irminsul.ranked_tests import Ranker

from .conftest import (
    DECISIONS_INDEX,
    check_findings,
    commit_all,
    config_toml,
    git,
    git_init,
    invoke,
    invoke_json,
    load_graph,
    write,
)

_TEST = "src/test_widget.py"
_CONFIG = config_toml(
    project_name="abc", source_roots=["src"], enabled=["uniqueness", "test-ownership"]
)
_UNOWNED_CODES = {"test-ownership/unowned-test", "test-ownership/ungoverned-test-file"}


def _widget_doc(*owns: str) -> str:
    owned = "owns_tests:\n" + "".join(f"  - '{entry}'\n" for entry in owns) if owns else ""
    return (
        '---\nid: widget\ntitle: "Widget"\nstatus: stable\ndescribes:\n  - "src/*.py"\n'
        f"{owned}---\n\n# Widget\n\nIt does arithmetic.\n"
    )


def _widget_repo(tmp_path: Path, *owns: str, test: str = _TEST, config: str = _CONFIG) -> Path:
    """`src/*.py` is claimed by one doc, so `src/test_widget.py` is claimed with `describes:`
    and named by an `owns_tests:` entry only when `owns` says so."""
    root = tmp_path / "abc"
    git_init(root, branch="main")
    write(root, "irminsul.toml", config)
    write(root, "docs/decisions/INDEX.md", DECISIONS_INDEX)
    write(root, "src/widget.py", "def widget() -> int:\n    return 1\n")
    write(root, test, "def test_widget() -> None:\n    assert True\n")
    write(root, "docs/components/widget.md", _widget_doc(*owns))
    commit_all(root, "the repository as it stands")
    return root


def _owners(root: Path, path: str = _TEST) -> dict[str, bool]:
    """Whether each reader that asks who owns a test file counts `path` as owned."""
    graph = load_graph(root)
    reported = {f.data["path"] for f in TestOwnershipCheck().run(graph) if f.code in _UNOWNED_CODES}
    return {
        "check": path not in reported,
        "record": path not in unowned_managed_files(graph),
        "ranker": Ranker(graph)._maintainer(path) is not None,
        "seal": path in owned_displays(graph),
    }


def _adopt(root: Path) -> str:
    code, _ = invoke(root, "adoption", "init")
    assert code == 0
    return commit_all(root, "adopt")


def _gate(root: Path, base: str) -> list[dict[str, str]]:
    return [f for f in check_findings(root, "--diff", base) if f["severity"] == "error"]


def _touched(findings: list[dict[str, str]]) -> list[dict[str, str]]:
    return [f for f in findings if f["code"] == "diff-integrity/adoption-debt-touched"]


def test_a_describes_claim_owns_a_test_for_no_reader(tmp_path: Path) -> None:
    root = _widget_repo(tmp_path)

    assert _owners(root) == {"check": False, "record": False, "ranker": False, "seal": False}


def test_an_owns_tests_entry_owns_it_for_every_reader(tmp_path: Path) -> None:
    root = _widget_repo(tmp_path, _TEST)

    assert _owners(root) == {"check": True, "record": True, "ranker": True, "seal": True}


@pytest.mark.parametrize("spelling", ["./tests/test_widget.py", "tests\\test_widget.py"])
def test_an_entry_not_spelled_as_the_walk_spells_it_owns_nothing_for_every_reader(
    tmp_path: Path, spelling: str
) -> None:
    """The test sits in a declared test root, so no `describes:` claim covers it and the
    spelling is the only thing in question."""
    root = _widget_repo(
        tmp_path,
        spelling,
        test="tests/test_widget.py",
        config=config_toml(source_roots=["src"], extra='test_roots = ["tests"]\n'),
    )

    assert _owners(root, "tests/test_widget.py") == {
        "check": False,
        "record": False,
        "ranker": False,
        "seal": False,
    }


def test_a_test_only_describes_claims_is_debt_when_a_change_edits_it(tmp_path: Path) -> None:
    root = _widget_repo(tmp_path)
    base = _adopt(root)
    write(root, _TEST, "def test_widget() -> None:\n    assert 1 == 1\n")
    commit_all(root, "edit the test, which no owns_tests entry names")

    assert [f["path"] for f in _touched(_gate(root, base))] == [_TEST]


def test_a_test_with_an_owns_tests_entry_added_in_the_change_that_edits_it_passes(
    tmp_path: Path,
) -> None:
    root = _widget_repo(tmp_path)
    base = _adopt(root)
    write(root, _TEST, "def test_widget() -> None:\n    assert 1 == 1\n")
    write(root, "docs/components/widget.md", _widget_doc(_TEST))
    invoke(root, "adoption", "update")
    commit_all(root, "edit the test and give it an owner")

    assert _gate(root, base) == []


def test_a_describes_claim_that_goes_revives_nothing_for_a_test(tmp_path: Path) -> None:
    """The doc that claimed `src/*.py` is deleted. The test was never owned through it, so
    its exception is not handed back."""
    root = _widget_repo(tmp_path)
    base = _adopt(root)
    (root / "docs/components/widget.md").unlink()
    commit_all(root, "delete the doc that claimed src/*.py")

    codes = {(f["code"], f.get("path")) for f in _gate(root, base)}

    assert ("diff-integrity/adoption-exception-revived", _TEST) not in codes


def test_the_adopting_change_is_not_told_a_describes_only_test_is_already_owned(
    tmp_path: Path,
) -> None:
    root = _widget_repo(tmp_path)
    base = git(root, "rev-parse", "HEAD")
    invoke(root, "adoption", "init")
    commit_all(root, "adopt")

    assert _TEST in load_record(root / ".irminsul-adoption.json").unowned
    assert _gate(root, base) == []


def _debt_notes(root: Path, path: str) -> tuple[list[str], dict[str, str | None]]:
    report = invoke_json(root, "context", path)
    owners = [result["owner"]["id"] for result in report["results"]]
    return owners, {item["path"]: item["recorded_debt"] for item in report["unmatched"]}


def test_context_warns_before_an_edit_to_a_recorded_test_only_describes_claims(
    tmp_path: Path,
) -> None:
    """`context` still names the doc to read, since a `describes:` claim answers which doc
    that is, and says the test has no owner and what editing it costs."""
    root = _widget_repo(tmp_path)
    _adopt(root)

    owners, notes = _debt_notes(root, _TEST)

    assert owners == ["widget"]
    assert set(notes) == {_TEST}
    note = notes[_TEST] or ""
    assert "owns_tests" in note and "describes" not in note
    assert "adoption-debt-touched" in note


def test_context_names_describes_in_the_warning_for_a_recorded_source_file(
    tmp_path: Path,
) -> None:
    root = _widget_repo(tmp_path)
    (root / "docs/components/widget.md").unlink()
    commit_all(root, "no doc claims anything")
    _adopt(root)

    owners, notes = _debt_notes(root, "src/widget.py")

    assert owners == []
    note = notes["src/widget.py"] or ""
    assert "describes" in note and "owns_tests" not in note


def test_context_does_not_warn_about_a_recorded_test_an_entry_names(tmp_path: Path) -> None:
    root = _widget_repo(tmp_path)
    _adopt(root)
    write(root, "docs/components/widget.md", _widget_doc(_TEST))
    commit_all(root, "own the test, record left stale")

    assert _debt_notes(root, _TEST) == (["widget"], {})


def test_the_seal_names_the_field_that_owns_a_test_and_the_one_that_owns_source(
    tmp_path: Path,
) -> None:
    root = _widget_repo(tmp_path)
    write(root, "src/extra.py", "def extra() -> int:\n    return 1\n")
    (root / "docs/components/widget.md").unlink()
    commit_all(root, "no doc claims anything")
    base = _adopt(root)
    write(root, _TEST, "def test_widget() -> None:\n    assert 1 == 1\n")
    write(root, "src/extra.py", "def extra() -> int:\n    return 2\n")
    commit_all(root, "edit one test and one source file")

    suggestions = {f["path"]: f["suggestion"] for f in _touched(_gate(root, base))}

    assert set(suggestions) == {_TEST, "src/extra.py"}
    assert "owns_tests" in suggestions[_TEST] and "describes" not in suggestions[_TEST]
    assert "describes" in suggestions["src/extra.py"]
    assert "owns_tests" not in suggestions["src/extra.py"]


def test_an_ungoverned_test_is_not_told_to_claim_the_file_with_describes(tmp_path: Path) -> None:
    root = _widget_repo(tmp_path)

    [finding] = [
        f
        for f in check_findings(root)
        if f["code"] == "test-ownership/ungoverned-test-file" and f["path"] == _TEST
    ]

    assert "owns_tests" in finding["suggestion"]
    assert "describes" not in finding["suggestion"]


def _ranked_repo(tmp_path: Path) -> Path:
    root = tmp_path / "rank"
    git_init(root, branch="main")
    write(
        root,
        "irminsul.toml",
        config_toml(source_roots=["src"], extra='test_roots = ["tests"]\n'),
    )
    write(root, "src/core.py", "def run() -> int:\n    return 1\n")
    write(root, "src/helper.py", "def help() -> int:\n    return 1\n")
    write(root, "tests/test_core.py", "def test_core() -> None:\n    pass\n")
    return root


def _ranking_doc(doc_id: str, describes: str, *, owns: list[str], recommends: list[str]) -> str:
    lines = ["---", f"id: {doc_id}", f"title: {doc_id}", "status: stable", f"summary: {doc_id}."]
    lines += ["describes:", f"  - {describes}"]
    lines += ["owns_tests:", *(f"  - {entry}" for entry in owns)] if owns else []
    lines += ["recommended_tests:", *(f"  - {entry}" for entry in recommends)] if recommends else []
    return "\n".join([*lines, "---", "", f"# {doc_id}", "", "Text.", ""])


def _reasons(root: Path, path: str) -> dict[str, list[str]]:
    code, output = invoke(root, "context", path, "--format", "json")
    assert code in (0, 1), output
    [result] = json.loads(output)["results"]
    reasons: dict[str, list[str]] = result["test_reasons"]
    return reasons


def test_the_ranker_names_no_owner_for_an_entry_that_owns_nothing(tmp_path: Path) -> None:
    """`a.md` lists `src/helper.py`, which is not a test, and `tests/test_gone.py`, which is
    not there, in `owns_tests:`; `core.md` recommends both. Each was named as owned by
    `a.md`."""
    root = _ranked_repo(tmp_path)
    write(root, "src/a.py", "def a() -> int:\n    return 1\n")
    write(
        root,
        "docs/components/a.md",
        _ranking_doc("a", "src/a.py", owns=["src/helper.py", "tests/test_gone.py"], recommends=[]),
    )
    write(
        root,
        "docs/components/core.md",
        _ranking_doc(
            "core",
            "src/core.py",
            owns=["tests/test_core.py"],
            recommends=["src/helper.py", "tests/test_gone.py"],
        ),
    )

    reasons = _reasons(root, "src/core.py")

    assert not [why for whys in reasons.values() for why in whys if "owned by" in why]


def test_the_ranker_names_the_first_doc_by_path_among_the_owners(tmp_path: Path) -> None:
    root = _ranked_repo(tmp_path)
    write(
        root,
        "docs/components/zeta.md",
        _ranking_doc("zeta", "src/helper.py", owns=["tests/test_core.py"], recommends=[]),
    )
    write(
        root,
        "docs/components/alpha.md",
        _ranking_doc("alpha", "src/core.py", owns=["tests/test_core.py"], recommends=[]),
    )
    write(
        root,
        "docs/components/mid.md",
        _ranking_doc("mid", "src/other.py", owns=[], recommends=["tests/test_core.py"]),
    )
    write(root, "src/other.py", "def other() -> int:\n    return 1\n")

    assert (
        "owned by docs/components/alpha.md" in _reasons(root, "src/other.py")["tests/test_core.py"]
    )
