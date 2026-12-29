"""Tests for the UniquenessCheck."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from irminsul.checks import Severity
from irminsul.checks.uniqueness import CODE_UNDOCUMENTED_FILE, UniquenessCheck, claims_for

from .conftest import (
    check_codes,
    component_doc,
    findings_of,
    invoke_json,
    load_graph,
    replace_text,
    run_check,
    severities_of,
    write,
    write_config,
)


def _run(repo: Path) -> list:
    return run_check(UniquenessCheck, repo)


def test_good_fixture_has_no_uniqueness_findings(
    fixture_repo: Callable[[str], Path],
) -> None:
    findings = _run(fixture_repo("good"))
    assert [f for f in findings if f.severity == Severity.error] == []


def test_a_component_folder_whose_docs_split_its_files_has_no_findings(
    fixture_repo: Callable[[str], Path],
) -> None:
    """The INDEX claims the whole folder and leaves the child's subfolder out of it."""
    assert _run(fixture_repo("component-folder")) == []


def test_bad_uniqueness_flags_two_docs_that_name_one_file(
    fixture_repo: Callable[[str], Path],
) -> None:
    findings = _run(fixture_repo("bad-uniqueness"))
    error_findings = [f for f in findings if f.severity == Severity.error]
    error_messages = [f.message for f in error_findings]
    # Both composer-a.md and composer-b.md claim app/composer.py.
    assert any("app/composer.py" in m and "is claimed by 2 docs" in m for m in error_messages)
    assert any(f.path == Path("app/composer.py") for f in error_findings)


def test_bad_uniqueness_flags_unclaimed_in_covered_dir(
    fixture_repo: Callable[[str], Path],
) -> None:
    findings = _run(fixture_repo("bad-uniqueness"))
    omissions = [f for f in findings if f.code == CODE_UNDOCUMENTED_FILE]
    # app/stranger.py lives in covered dir `app/` but no doc claims it.
    assert any("app/stranger.py" in f.message for f in omissions)
    assert any(f.path == Path("app/stranger.py") for f in omissions)
    # Unclaimed code is an error: documentation that covers a directory covers it.
    assert all(f.severity == Severity.error for f in omissions)


def test_bad_uniqueness_skips_init_py(
    fixture_repo: Callable[[str], Path],
) -> None:
    findings = _run(fixture_repo("bad-uniqueness"))
    warn_messages = [f.message for f in findings if f.severity == Severity.warning]
    # __init__.py is on the omission skip list.
    assert not any("__init__.py" in m for m in warn_messages)


_DUPLICATE = "uniqueness/duplicate-claim"
_INDEX = "docs/components/planner/INDEX.md"
_ROUTING = "docs/components/planner/routing.md"
_ENTRY = "app/planner/routing/entry.py"


def _planner(root: Path, *, index: list[str], routing: list[str]) -> Path:
    """A component folder: the planner's INDEX and its routing doc, over a file of each."""
    write_config(root, source_roots=["app"], enabled=["globs", "uniqueness"])
    for rel in ("app/planner/plan.py", _ENTRY, "app/planner/routing/table.py"):
        write(root, rel, "X = 1\n")
    write(root, _INDEX, component_doc("planner", *index))
    write(root, _ROUTING, component_doc("routing", *routing))
    return root


def _claimants(root: Path) -> dict[str, str]:
    """Each file reported as claimed by several docs, with the docs the message lists."""
    return {f["path"]: f["message"].partition(" docs: ")[2] for f in findings_of(root, _DUPLICATE)}


def test_a_parent_wildcard_over_a_childs_file_is_an_error_that_names_both_docs(
    tmp_path: Path,
) -> None:
    root = _planner(tmp_path, index=["app/planner/**"], routing=[_ENTRY])

    [found] = findings_of(root, _DUPLICATE)

    assert (found["path"], found["severity"], found["class"]) == (_ENTRY, "error", "certain")
    assert found["message"] == (
        f"source file '{_ENTRY}' is claimed by 2 docs: "
        f"{_INDEX} (`app/planner/**`), {_ROUTING} (`{_ENTRY}`)"
    )
    assert found["suggestion"] == (
        "keep the file with the doc that should own it and narrow every other claim on it, for "
        f"example with the `describes` entry '!{_ENTRY}' after a glob that matches it, in quotes, "
        "or by removing an entry that names the file itself"
    )


def test_a_wildcard_that_overlaps_nothing_is_not_reported(tmp_path: Path) -> None:
    root = _planner(tmp_path, index=["app/planner/*.py"], routing=["app/planner/routing/*.py"])

    assert check_codes(root) == []


def test_a_link_between_two_docs_does_not_answer_their_overlap(tmp_path: Path) -> None:
    root = _planner(tmp_path, index=["app/planner/**"], routing=[_ENTRY])
    replace_text(root, _ROUTING, "It does arithmetic.", "It serves the [planner](INDEX.md).")

    assert list(_claimants(root)) == [_ENTRY]


def test_the_overlap_of_a_draft_is_an_error(tmp_path: Path) -> None:
    root = _planner(tmp_path, index=["app/planner/**"], routing=[_ENTRY])
    replace_text(root, _ROUTING, "status: stable", "status: draft")

    assert severities_of(root, _DUPLICATE) == ["error"]


def test_a_carve_out_from_a_glob_leaves_the_file_to_the_doc_that_names_it(tmp_path: Path) -> None:
    root = _planner(
        tmp_path,
        index=["app/planner/plan.py", _ENTRY],
        routing=["app/planner/routing/*.py", f"!{_ENTRY}"],
    )

    assert check_codes(root) == []


def test_an_exclusion_no_other_doc_picks_up_leaves_the_file_undocumented(tmp_path: Path) -> None:
    root = _planner(
        tmp_path,
        index=["app/planner/plan.py"],
        routing=["app/planner/routing/*.py", f"!{_ENTRY}"],
    )

    assert check_codes(root) == ["uniqueness/undocumented-file"]
    assert [f["path"] for f in findings_of(root, "uniqueness/undocumented-file")] == [_ENTRY]


def test_an_excluded_folder_outside_documented_territory_is_listed_and_not_reported(
    tmp_path: Path,
) -> None:
    write_config(tmp_path, source_roots=["src"], enabled=["uniqueness"])
    write(tmp_path, "src/bar/a.py", "A = 1\n")
    write(tmp_path, "src/foo/c.py", "C = 1\n")
    write(tmp_path, "docs/components/all.md", component_doc("all", "src/**", "!src/foo/**"))

    assert check_codes(tmp_path) == []
    listed = invoke_json(tmp_path, "list", "undocumented", "--all")
    assert [row["path"] for row in listed] == ["src/foo/c.py"]


@pytest.mark.parametrize(
    "routing",
    [
        ["!app/planner/routing/**", "app/planner/**"],
        ["app/planner/**", "!app/planner/routing/"],
    ],
)
def test_an_exclusion_that_comes_first_or_names_a_bare_folder_leaves_out_nothing(
    tmp_path: Path, routing: list[str]
) -> None:
    """A doc's entries are one gitignore list. The overlap stays reported, so the author sees
    that the entry did nothing."""
    root = _planner(tmp_path, index=[_ENTRY], routing=routing)

    assert list(_claimants(root)) == [_ENTRY]


def test_one_doc_that_matches_a_file_twice_is_one_claimant(tmp_path: Path) -> None:
    root = _planner(
        tmp_path, index=["app/planner/**", "app/planner/plan.py", _ENTRY], routing=[_ENTRY]
    )

    assert _claimants(root) == {
        _ENTRY: f"{_INDEX} (`app/planner/**`, `{_ENTRY}`), {_ROUTING} (`{_ENTRY}`)"
    }


def test_a_file_two_source_roots_walk_has_one_claimant(tmp_path: Path) -> None:
    root = _planner(tmp_path, index=["app/planner/**"], routing=["app/planner/routing/*.py"])
    write(root, _INDEX, component_doc("planner", "app/planner/plan.py"))
    write_config(root, source_roots=["app", "app/planner"], enabled=["globs", "uniqueness"])

    assert _claimants(root) == {}


def test_the_docs_of_an_overlap_are_named_in_path_order(tmp_path: Path) -> None:
    """A baseline fingerprints the message, so its order may not follow the file system's."""
    write_config(tmp_path, source_roots=["app"], enabled=["uniqueness"])
    write(tmp_path, "app/a.py", "A = 1\n")
    write(tmp_path, "docs/components/caching.md", component_doc("caching", "app/a.py"))
    write(tmp_path, "docs/components/INDEX.md", component_doc("components", "app/a.py"))

    assert _claimants(tmp_path) == {
        "app/a.py": (
            "docs/components/INDEX.md (`app/a.py`), docs/components/caching.md (`app/a.py`)"
        )
    }


@pytest.mark.parametrize("path", ["main.go", "app/[id]/page.go", "app/a.go", "app/it's.go"])
def test_the_entry_the_suggestion_names_clears_the_finding(tmp_path: Path, path: str) -> None:
    """A bracket is a pattern to gitignore, and a name with no slash matches at any depth. The
    file of the same name deeper down stays with the glob."""
    write_config(tmp_path, source_roots=["."], enabled=["uniqueness"])
    write(tmp_path, path, "x\n")
    write(tmp_path, f"deeper/{path}", "x\n")
    write(tmp_path, "docs/components/all.md", component_doc("all", "*.go"))
    write(
        tmp_path, "docs/components/one.md", component_doc("one", "/" + re.sub(r"[\[\]]", "?", path))
    )
    [found] = findings_of(tmp_path, _DUPLICATE)
    entry = found["suggestion"].split("entry ")[1].split(" after")[0]

    text = component_doc("all", "*.go").replace('  - "*.go"\n', f'  - "*.go"\n  - {entry}\n')
    write(tmp_path, "docs/components/all.md", text)

    assert found["path"] == path
    assert check_codes(tmp_path) == []
    assert set(load_graph(tmp_path).claims) == {path, f"deeper/{path}"}


def test_an_owner_is_whatever_the_caller_keys_its_patterns_by() -> None:
    found: dict[str, Any] = claims_for(
        [("one", ["src/*.py", "!src/b.py"]), ("two", ["src/b.py"]), ("none", [])],
        ["src/a.py", "src/b.py", "lib/c.py"],
    )

    assert found == {
        "src/a.py": [("one", ("src/*.py",))],
        "src/b.py": [("two", ("src/b.py",))],
    }
