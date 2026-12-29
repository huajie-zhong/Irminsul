"""Tests for the files a config names outside the doc graph: guidance files
(`paths.extra_docs`) and history files (`paths.history_docs`)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from irminsul.checks.links import LinksCheck
from irminsul.config import ConfigError, load, parse_snapshot
from irminsul.docgraph import guidance_files
from irminsul.listing.review import review_json

from .conftest import (
    check_findings,
    invoke,
    load_graph,
    run_check,
    write,
    write_config,
    write_doc,
)


def _docs_repo(root: Path, extra: str = "") -> Path:
    write(
        root,
        "irminsul.toml",
        f'project_name = "r"\n[paths]\ndocs_root = "docs"\nsource_roots = []\n{extra}',
    )
    write(
        root,
        "docs/components/INDEX.md",
        "---\nid: components\ntitle: C\nstatus: stable\n---\n\n# C\n",
    )
    return root


def test_readme_links_are_checked(tmp_path: Path) -> None:
    repo = _docs_repo(tmp_path)
    write(
        repo,
        "README.md",
        "See [the guide](docs/guides/missing.md) and [C](docs/components/INDEX.md).\n",
    )

    findings = run_check(LinksCheck, repo)

    assert [(f.path, (f.data or {}).get("resolved")) for f in findings] == [
        (Path("README.md"), "docs/guides/missing.md")
    ]


def test_readme_sentences_are_reviewed(tmp_path: Path) -> None:
    repo = _docs_repo(tmp_path)
    write(repo, "README.md", "# Tool\n\nThe check reads `irminsul.toml` at the root.\n")

    items = json.loads(review_json(repo, load(repo / "irminsul.toml"), show_all=True))["items"]

    assert [(i["path"], i["line"]) for i in items] == [("README.md", 3)]


def test_siblings_can_name_the_code_repositorys_files(tmp_path: Path) -> None:
    docs = _docs_repo(tmp_path / "docs-repo", 'extra_docs = ["README.md", "../code/README.md"]\n')
    write(tmp_path, "code/README.md", "Code readme.\n")
    write(docs, "README.md", "Docs readme.\n")

    displays = [display for display, _ in guidance_files(docs, load(docs / "irminsul.toml"))]

    assert displays == ["../code/README.md", "README.md"]


def test_a_changelog_is_a_history_file_unless_a_setting_says_otherwise(tmp_path: Path) -> None:
    repo = _docs_repo(tmp_path)
    write(
        repo,
        "CHANGELOG.md",
        "# Changelog\n\n[C](docs/components/INDEX.md)\n[gone](docs/decisions/gone.md)\n",
    )

    [finding] = run_check(LinksCheck, repo)
    assert (finding.code, finding.path, finding.line) == (
        "links/broken-link",
        Path("CHANGELOG.md"),
        4,
    )

    _docs_repo(tmp_path, "history_docs = []\n")
    assert run_check(LinksCheck, repo) == []


def test_a_history_files_link_to_a_missing_heading_is_reported(tmp_path: Path) -> None:
    repo = _docs_repo(tmp_path, 'history_docs = ["docs-history/NEWS.md", "ABSENT.md"]\n')
    write(
        repo,
        "docs-history/NEWS.md",
        "# News\n\n[ok](#news) [here](#nope) [there](../docs/components/INDEX.md#nowhere)\n",
    )

    assert [(f.code, f.line, (f.data or {})["anchor"]) for f in run_check(LinksCheck, repo)] == [
        ("links/unknown-anchor", 3, "nope"),
        ("links/unknown-anchor", 3, "nowhere"),
    ]


_RETIRES_LIST_ORPHANS = [
    "retires:",
    "  - id: list-orphans",
    "    kind: concept",
    "    matches:",
    "      - list orphans",
    "    guidance: Run check.",
]
_CHANGELOG = (
    "# Changelog\n\n"
    "`list orphans` is gone, and so are `old()` and `src/old.py`.\n\n"
    '<!-- irminsul:ignore no-such-check reason="none" -->\n'
)


def _codes_on_the_changelog(root: Path) -> set[str]:
    return {f["code"] for f in check_findings(root) if f["path"] == "CHANGELOG.md"}


def test_a_history_file_is_judged_by_no_check_of_prose_and_as_guidance_by_each(
    tmp_path: Path,
) -> None:
    write(tmp_path, "src/app.py", "def live(): pass\n")
    write_doc(
        tmp_path,
        "docs/decisions/a.md",
        doc_id="a",
        body="## Status\n\nAccepted, 2024-01-01.\n",
        frontmatter_extra=_RETIRES_LIST_ORPHANS,
    )
    write(tmp_path, "CHANGELOG.md", _CHANGELOG)

    write_config(tmp_path, source_roots=["src"])
    assert _codes_on_the_changelog(tmp_path) == set()

    as_guidance = 'extra_docs = ["CHANGELOG.md"]\nhistory_docs = []\n'
    write_config(tmp_path, source_roots=["src"], extra=as_guidance)
    assert _codes_on_the_changelog(tmp_path) == {
        "code-references/unknown-path",
        "code-references/unknown-symbol",
        "ignore-comment/unknown-check",
        "retired-references/retired-reference",
    }


def test_a_history_files_sentences_are_not_reviewed(tmp_path: Path) -> None:
    repo = _docs_repo(tmp_path)
    write(repo, "CHANGELOG.md", "# Changelog\n\nThe check reads `irminsul.toml` at the root.\n")

    items = json.loads(review_json(repo, load(repo / "irminsul.toml"), show_all=True))["items"]

    assert items == []


@pytest.mark.parametrize(
    ("lists", "named"),
    [
        ('extra_docs = ["CHANGELOG.md"]\n', "CHANGELOG.md"),
        ('extra_docs = ["./CHANGELOG.md"]\nhistory_docs = ["CHANGELOG.md"]\n', "CHANGELOG.md"),
        (
            'extra_docs = ["../code/NEWS.md"]\nhistory_docs = ["..\\\\code\\\\NEWS.md"]\n',
            "../code/NEWS.md",
        ),
    ],
    ids=["the-default-names-it", "respelled", "in-a-sibling-repository"],
)
def test_a_file_in_both_lists_is_refused_at_load(tmp_path: Path, lists: str, named: str) -> None:
    repo = _docs_repo(tmp_path, lists)

    with pytest.raises(ConfigError, match=f"both name {named},"):
        load(repo / "irminsul.toml")
    assert invoke(repo, "check")[0] == 2


def test_an_earlier_commits_config_that_names_a_file_in_both_lists_loads() -> None:
    config = parse_snapshot({"paths": {"extra_docs": ["CHANGELOG.md"]}})

    assert (config.paths.extra_docs, config.paths.history_docs) == (
        ["CHANGELOG.md"],
        ["CHANGELOG.md"],
    )


def test_a_doc_or_a_guidance_file_named_as_history_is_still_judged_as_one(tmp_path: Path) -> None:
    repo = _docs_repo(
        tmp_path, 'history_docs = ["docs/components/INDEX.md", "docs/CONTRIBUTING.md"]\n'
    )
    judged = "`list orphans` [x](gone.md)\n"
    write_doc(repo, "docs/components/INDEX.md", doc_id="components", body=judged)
    write(repo, "docs/CONTRIBUTING.md", judged)
    write_doc(
        repo,
        "docs/decisions/a.md",
        doc_id="a",
        body="## Status\n\nAccepted, 2024-01-01.\n",
        frontmatter_extra=_RETIRES_LIST_ORPHANS,
    )
    graph = load_graph(repo)

    assert [file.display for file in graph.guidance_files] == ["docs/CONTRIBUTING.md"]
    assert graph.guidance_and_history_files == graph.guidance_files
    assert [f.path for f in run_check(LinksCheck, repo)] == [
        Path("docs/components/INDEX.md"),
        Path("docs/CONTRIBUTING.md"),
    ]
    assert sorted(
        f["path"]
        for f in check_findings(repo)
        if f["code"] == "retired-references/retired-reference"
    ) == ["docs/CONTRIBUTING.md", "docs/components/INDEX.md"]
