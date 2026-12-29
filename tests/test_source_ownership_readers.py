"""Every reader that asks which doc owns a source file is given every doc that claims it.

While two docs claim one file, `uniqueness` reports it, and no reader may pick one of them:
the claimant it dropped would hear nothing about the file. An entry that starts with `!`
takes a file out of its own doc's claim for each of the same readers.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul.change.footprint import touched_components
from irminsul.checks.dependency_check import resolve_ownership
from irminsul.new.command import current_owners
from irminsul.ownership_moves import owners

from .conftest import (
    check_codes,
    commit_all,
    component_doc,
    config_toml,
    findings_of,
    git_init,
    invoke_json,
    load_graph,
    write,
    write_config,
)

_READERS = {
    "check --diff",
    "context <path>",
    "context --after-edit",
    "change footprint",
    "import checks",
    "new component",
    "moved files",
}


def _repo(tmp_path: Path, *broad: str) -> Path:
    """`broad` claims what it is given, and `narrow` claims `src/a.py`."""
    root = tmp_path / "abc"
    git_init(root)
    write(root, "irminsul.toml", config_toml(source_roots=["src"], enabled=["uniqueness"]))
    write(root, "src/a.py", "A = 1\n")
    write(root, "src/b.py", "B = 1\n")
    write(root, "docs/components/broad.md", component_doc("broad", *broad))
    write(root, "docs/components/narrow.md", component_doc("narrow", "src/a.py"))
    commit_all(root, "the repository as it stands")
    return root


def _owners(root: Path) -> dict[str, list[str]]:
    """The docs each reader says own `src/a.py`, which an uncommitted change has edited."""
    write(root, "src/a.py", "A = 2\n")
    graph = load_graph(root)
    describes = {node.id: node.frontmatter.describes for node in graph.nodes.values()}
    unreflected = findings_of(root, "co-change/unreflected-change", "--diff", "HEAD")
    return {
        "check --diff": sorted(Path(f["path"]).stem for f in unreflected),
        "context <path>": _in_context(root, "src/a.py"),
        "context --after-edit": _in_context(root, "--after-edit"),
        "change footprint": sorted(touched_components(graph, frozenset({"src/a.py"})).touched),
        "import checks": sorted(resolve_ownership(graph).owners_of(root / "src" / "a.py")),
        "new component": sorted(current_owners(graph, ["src/a.py"])),
        "moved files": sorted(owners(describes, ["src/a.py"])["src/a.py"]),
    }


def _in_context(root: Path, *args: str) -> list[str]:
    return sorted(item["owner"]["id"] for item in invoke_json(root, "context", *args)["results"])


@pytest.mark.parametrize("broad", ["src/**", "src/*.py", "src/a.py"])
def test_every_reader_names_both_docs_that_claim_a_file(tmp_path: Path, broad: str) -> None:
    root = _repo(tmp_path, broad)

    assert _owners(root) == {reader: ["broad", "narrow"] for reader in _READERS}


def test_a_file_its_glob_leaves_out_is_not_a_docs_for_any_reader(tmp_path: Path) -> None:
    root = _repo(tmp_path, "src/*.py", "!src/a.py")

    assert _owners(root) == {reader: ["narrow"] for reader in _READERS}
    assert check_codes(root) == []


def test_context_prints_a_docs_claims_in_the_docs_own_order(tmp_path: Path) -> None:
    """An exclusion that came before its glob would exclude nothing."""
    root = _repo(tmp_path, "src/*.py", "!src/a.py")

    [result] = invoke_json(root, "context", "docs/components/broad.md")["results"]

    assert result["source_claims"] == ["src/*.py", "!src/a.py"]


def test_an_exclusion_is_no_entry_point(tmp_path: Path) -> None:
    root = _repo(tmp_path, "!src/a.py", "src/b.py")

    [result] = invoke_json(root, "context", "src/b.py")["results"]

    assert result["entrypoint"] == "src/b.py"


def test_a_topic_finds_a_doc_by_any_entry_of_its_describes(tmp_path: Path) -> None:
    root = _repo(tmp_path, "src/*.py", "!src/teleporter.py")
    write(root, "src/teleporter.py", "T = 1\n")

    [result] = invoke_json(root, "context", "--topic", "teleporter")["results"]
    assert result["owner"]["id"] == "narrow"


def test_an_import_of_a_file_two_docs_claim_is_a_new_dependency_on_both(tmp_path: Path) -> None:
    root = _repo(tmp_path, "src/*.py")
    write(root, "src/c.py", "C = 1\n")
    write(root, "docs/components/caller.md", component_doc("caller", "src/c.py"))
    write(root, "docs/components/broad.md", component_doc("broad", "src/a.py"))
    commit_all(root, "a doc that imports nothing")
    write(root, "src/c.py", "from a import A\n")

    found = findings_of(root, "new-dependency/undeclared-new-dependency", "--diff", "HEAD")

    [finding] = found
    assert "import of broad, narrow" in finding["message"]


def test_a_recorded_test_two_docs_claim_is_listed_as_unowned_with_both(tmp_path: Path) -> None:
    root = tmp_path / "abc"
    write_config(root, source_roots=["src"], extra='test_roots = ["tests"]\n')
    write(root, "src/test_x.py", "def test_x():\n    pass\n")
    write(root, "docs/components/broad.md", component_doc("broad", "src/*.py"))
    write(root, "docs/components/narrow.md", component_doc("narrow", "src/*.py"))
    write(root, ".irminsul-adoption.json", '{"version": 1, "unowned": ["src/test_x.py"]}\n')

    data = invoke_json(root, "context", "src/test_x.py")

    [unmatched] = data["unmatched"]
    assert sorted(doc["id"] for doc in unmatched["candidates"]) == ["broad", "narrow"]
    assert "adoption-debt-touched" in unmatched["recorded_debt"]
