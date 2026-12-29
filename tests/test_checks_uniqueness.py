"""Tests for the UniquenessCheck."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from irminsul.checks import Severity
from irminsul.checks.adr_structure import AdrStructureCheck
from irminsul.checks.uniqueness import (
    CODE_DUPLICATE_GOVERNANCE,
    CODE_UNDOCUMENTED_FILE,
    UniquenessCheck,
    claims_for,
)
from irminsul.governs import governing, resolve_governs, stable_records

from .conftest import (
    check_codes,
    component_doc,
    findings_of,
    line_of,
    load_graph,
    replace_text,
    run_check,
    severities_of,
    write,
    write_config,
    write_record,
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
        f"example with the `describes` entry '!{_ENTRY}' after its glob, in quotes"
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


_PARTS = (
    "_SEALS = 1\n\n\ndef _baseline_ratchet():\n    pass\n\n\n"
    "class Check:\n    def run(self):\n        pass\n\n\nclass Checks:\n    enabled = 1\n"
)


def _records(tmp_path: Path, **records: tuple[str, ...]) -> Path:
    root = tmp_path / "r"
    write_config(root, source_roots=["src"])
    write(root, "src/diff.py", _PARTS)
    write(
        root,
        "docs/guide.md",
        "# Guide\n\n## One\n\n### Two\n\n## Three\n",
    )
    for name, entries in records.items():
        write_record(root, name, *entries)
    return root


def _overlapping(root: Path) -> list[str]:
    return [
        finding.message.split("'")[1]
        for finding in _run(root)
        if finding.code == CODE_DUPLICATE_GOVERNANCE
    ]


def test_a_part_inside_a_file_another_record_governs_is_reported(tmp_path: Path) -> None:
    root = _records(tmp_path, a=("src/diff.py",), b=("src/diff.py#_baseline_ratchet",))

    [finding] = [f for f in _run(root) if f.code == CODE_DUPLICATE_GOVERNANCE]

    assert finding.severity == Severity.error
    assert finding.message == (
        "'src/diff.py#_baseline_ratchet' is governed by two decision records: "
        "docs/decisions/a.md (`src/diff.py`) and "
        "docs/decisions/b.md (`src/diff.py#_baseline_ratchet`)"
    )
    assert finding.path == Path("docs/decisions/b.md")
    assert finding.line == line_of(root, "docs/decisions/b.md", "- 'src/diff.py#")


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (("src/diff.py#_SEALS",), ("src/diff.py#_baseline_ratchet",)),
        (("src/diff.py", "!src/diff.py#_baseline_ratchet"), ("src/diff.py#_baseline_ratchet",)),
        (("src/diff.py#Check",), ("src/diff.py#Checks.enabled",)),
        (("checks.external_links",), ("checks.enabled",)),
        (("docs/guide.md#two",), ("docs/guide.md#three",)),
    ],
    ids=["two-parts", "carved-out", "alike", "two-settings", "two-sections"],
)
def test_two_records_that_share_nothing_are_not_reported(
    tmp_path: Path, first: tuple[str, ...], second: tuple[str, ...]
) -> None:
    root = _records(tmp_path, a=first, b=second)

    assert _overlapping(root) == []
    assert [len(governs.items) for _, governs in stable_records(load_graph(root))] == [1, 1]


@pytest.mark.parametrize(
    ("first", "second", "shared"),
    [
        ("checks.external_links", "checks.external_links.ttl_hours", None),
        ("src/diff.py#Check", "src/diff.py#Check.run", None),
        ("docs/guide.md#one", "docs/guide.md#two", None),
        ("src/diff.py", "src/diff.py", "src/diff.py"),
    ],
    ids=["table-and-setting", "class-and-method", "nested-sections", "one-file"],
)
@pytest.mark.parametrize("swapped", [False, True], ids=["wider-first", "narrower-first"])
def test_what_both_records_cover_is_reported(
    tmp_path: Path, first: str, second: str, shared: str | None, swapped: bool
) -> None:
    a, b = (second, first) if swapped else (first, second)
    root = _records(tmp_path, a=(a,), b=(b,))

    assert _overlapping(root) == [shared or second]


def test_a_draft_and_a_superseded_record_join_no_overlap(tmp_path: Path) -> None:
    root = _records(tmp_path, a=("src/diff.py",))
    write_record(root, "draft", "src/diff.py", status="draft")
    write_record(root, "old", "src/diff.py", status="deprecated")

    assert _overlapping(root) == []


def test_each_pair_of_three_records_is_reported_once(tmp_path: Path) -> None:
    root = _records(tmp_path, a=("src/diff.py",), b=("src/diff.py",), c=("src/diff.py",))

    pairs = [
        (finding.path.stem, finding.message.split("decisions/")[1].split(".md")[0])
        for finding in _run(root)
        if finding.code == CODE_DUPLICATE_GOVERNANCE and finding.path is not None
    ]

    assert sorted(pairs) == [("b", "a"), ("c", "a"), ("c", "b")]


def _apply(record: Path, edit: str) -> None:
    edit, listing, part = edit.partition(", and list `")
    edit, moving, carved = edit.partition(", and remove `")
    text = record.read_text(encoding="utf-8")
    if listing:
        for name in part.removesuffix("` by name").split("` and `"):
            text = text.replace("governs:\n", f"governs:\n  - '{name}'\n")
    if moving:
        for keeper in record.parent.glob("*.md"):
            if keeper != record:
                for name in carved.removesuffix("` from the record that keeps it").split("` and `"):
                    other = keeper.read_text(encoding="utf-8").replace(f"  - '{name}'\n", "")
                    keeper.write_text(other, encoding="utf-8")
    added = re.fullmatch(r"add `(.+)` after `(.+)`", edit)
    if added:
        new, after = added[1], added[2]
        assert f"  - '{after}'\n" in text
        text = text.replace(f"  - '{after}'\n", f"  - '{after}'\n  - {new}\n")
    else:
        removed = re.fullmatch(r"remove `(.+)`", edit)
        assert removed, edit
        text = text.replace(f"  - '{removed[1]}'\n", "")
    record.write_text(text, encoding="utf-8")


def _held(root: Path) -> dict[str, set[str]]:
    return {
        node.id: {item.shown for item in governs.items}
        for node, governs in stable_records(load_graph(root))
    }


@pytest.mark.parametrize("edited", ["a", "b"])
@pytest.mark.parametrize(
    ("wide", "narrow"),
    [
        (("src/**",), ("src/x/*.py",)),
        (("*.md",), ("/AGENTS.md",)),
        (("AGENTS.md",), ("/AGENTS.md",)),
        (("src/*.py",), ("src/?id?.py",)),
        (("src/diff.py#Check",), ("src/diff.py#Check.run",)),
        (("src/x/*.py",), ("src/x/*.py",)),
        (("src/*.py",), ("src/*.py", "!src/diff.py")),
        (("src/**", "src/diff.py"), ("src/diff.py",)),
        (("src/diff.py", "src/diff.py#Check"), ("src/diff.py#Check",)),
    ],
    ids=[
        "narrower-glob",
        "root-file",
        "bare-name",
        "glob-characters",
        "method",
        "one-glob-in-both",
        "one-glob-less-a-file",
        "glob-and-name",
        "file-and-part",
    ],
)
def test_the_suggested_edit_leaves_only_the_shared_item(
    tmp_path: Path, wide: tuple[str, ...], narrow: tuple[str, ...], edited: str
) -> None:
    root = _records(tmp_path, a=wide, b=narrow)
    other = "b" if edited == "a" else "a"
    for extra in ("AGENTS.md", "docs/x/AGENTS.md", "src/[id].py", "src/x/one.py", "src/x/two.py"):
        write(root, extra, "")
    before = _held(root)
    shared = _overlapping(root)
    assert shared

    for _ in shared:
        found = [f for f in _run(root) if f.code == CODE_DUPLICATE_GOVERNANCE]
        if not found:
            break
        assert found[0].suggestion is not None
        edit = found[0].suggestion.split(f"in docs/decisions/{edited}.md, ")[1].split("; or in ")[0]
        _apply(root / f"docs/decisions/{edited}.md", edit)

    assert _overlapping(root) == []
    after = _held(root)
    assert after.get(other, set()) == before[other]
    assert after.get(edited, set()) == before[edited] - set(shared)
    assert [
        f.code
        for f in run_check(AdrStructureCheck, root)
        if f.code == "adr-structure/unresolved-governs"
    ] == []


@pytest.mark.parametrize("edited", ["a", "b"])
@pytest.mark.parametrize(
    ("first", "second"),
    [
        (("src/diff.py", "!src/diff.py#_SEALS"), ("src/diff.py",)),
        (("src/diff.py", "!src/diff.py#Check.run"), ("src/diff.py#Check",)),
        (("src/*.py", "!src/diff.py#_SEALS"), ("src/*.py",)),
        (("src/diff.py", "!src/diff.py#_SEALS", "!src/diff.py#Check"), ("src/diff.py",)),
        (("src/diff.py#Check", "!src/diff.py#Check.run"), ("src/diff.py",)),
        (("src/diff.py",), ("src/diff.py", "src/diff.py#Check", "!src/diff.py#Check.run")),
    ],
    ids=["file", "part", "glob", "two-carved", "part-keeps", "listed-part"],
)
def test_the_suggested_edit_leaves_nothing_ungoverned(
    tmp_path: Path, first: tuple[str, ...], second: tuple[str, ...], edited: str
) -> None:
    root = _records(tmp_path, a=first, b=second)
    parts = ["_SEALS", "_baseline_ratchet", "Check", "Check.run", "Checks"]
    governed = [part for part in parts if _records_of(root, f"src/diff.py#{part}")]
    assert _overlapping(root)

    for _ in range(4):
        found = [f for f in _run(root) if f.code == CODE_DUPLICATE_GOVERNANCE]
        if not found:
            break
        assert found[0].suggestion is not None
        edit = found[0].suggestion.split(f"in docs/decisions/{edited}.md, ")[1].split("; or in ")[0]
        _apply(root / f"docs/decisions/{edited}.md", edit)

    assert _overlapping(root) == []
    assert [part for part in parts if _records_of(root, f"src/diff.py#{part}")] == governed


def _records_of(root: Path, entry: str) -> list[str]:
    graph = load_graph(root)
    return [node.id for node, _ in governing(graph, resolve_governs(graph, [entry]))]


def test_a_setting_two_entries_of_a_record_hold_is_taken_out_of_each(tmp_path: Path) -> None:
    root = _records(tmp_path, a=("checks.enabled", "checks"), b=("checks.enabled",))

    [finding] = [f for f in _run(root) if f.code == CODE_DUPLICATE_GOVERNANCE]

    assert finding.suggestion is not None
    assert finding.suggestion.endswith(
        "in docs/decisions/a.md, list the settings that stay in place of each entry that "
        "covers `checks.enabled`, `checks.enabled` among them; or in docs/decisions/b.md, "
        "remove `checks.enabled`"
    )


def test_a_part_left_in_a_wider_record_is_reported_and_a_carved_out_one_is_not(
    fixture_repo: Callable[[str], Path],
) -> None:
    root = fixture_repo("records-govern-one-item")

    assert _overlapping(root) == ["src/rates.py#round_up"]
