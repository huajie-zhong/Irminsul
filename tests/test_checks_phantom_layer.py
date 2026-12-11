"""Tests for PhantomLayerCheck."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from irminsul.checks import pipeline
from irminsul.checks.base import Severity
from irminsul.checks.phantom_layer import PhantomLayerCheck

from .conftest import invoke, load_graph, run_check, write_config, write_doc


def _findings(repo: Path) -> list:
    return run_check(PhantomLayerCheck, repo)


def test_good_fixture_has_no_phantom_findings(fixture_repo: Callable[[str], Path]) -> None:
    repo = fixture_repo("good")
    findings = _findings(repo)
    assert findings == []


def _reported(repo: Path) -> dict[str, tuple[str, Severity]]:
    """Each hollow layer's code and severity as a run reports them, by the layer's folder."""
    found = pipeline.run_check(PhantomLayerCheck, load_graph(repo))
    return {f.path.parent.name: (f.code, f.severity) for f in found if f.path is not None}


def test_a_hollow_layer_is_an_error_under_a_stable_index_and_a_warning_under_a_draft_one(
    fixture_repo: Callable[[str], Path],
) -> None:
    """The fixture has two hollow layers: `guides` under a stable INDEX and `operations`
    under a draft one. One code reports both, and the draft exemption alone tells them apart."""
    assert _reported(fixture_repo("bad-phantom")) == {
        "guides": ("phantom-layer/hollow-layer", Severity.error),
        "operations": ("phantom-layer/hollow-layer", Severity.warning),
    }


def test_a_layer_under_construction_fails_no_run_until_its_index_is_stable(
    tmp_path: Path,
) -> None:
    repo = _layer_repo(tmp_path, ("docs/guides/INDEX.md", "guides"))
    index = repo / "docs" / "guides" / "INDEX.md"
    stable = index.read_text(encoding="utf-8")
    assert "status: stable" in stable

    index.write_text(stable.replace("status: stable", "status: draft"), encoding="utf-8")
    draft_exit, draft_output = invoke(repo, "check", "--fail-on", "hint")
    index.write_text(stable, encoding="utf-8")
    stable_exit, _ = invoke(repo, "check")

    assert "phantom-layer/hollow-layer" in draft_output
    assert (draft_exit, stable_exit) == (0, 1)


def test_the_suggestion_names_deleting_an_index_the_layer_does_not_need(
    fixture_repo: Callable[[str], Path],
) -> None:
    [finding, *_] = _findings(fixture_repo("bad-phantom"))

    assert finding.suggestion is not None
    assert "delete the INDEX.md" in finding.suggestion
    assert "delete the INDEX.md" in PhantomLayerCheck.explanations[finding.code]


def test_finding_has_path(fixture_repo: Callable[[str], Path]) -> None:
    repo = fixture_repo("bad-phantom")
    findings = _findings(repo)
    assert findings
    for f in findings:
        assert f.path is not None
        assert str(f.path).endswith("INDEX.md")


def test_a_hollow_layer_is_found_whatever_way_docs_root_is_spelled(
    fixture_repo: Callable[[str], Path],
) -> None:
    """`docs_root = "/docs"` is a valid spelling of the folder `docs`; the check reads the
    tree the graph walked, not the raw field, which `/` would turn into the filesystem root."""
    repo = fixture_repo("bad-phantom")
    expected = sorted(f.message for f in _findings(repo))
    toml = repo / "irminsul.toml"
    toml.write_text(
        toml.read_text(encoding="utf-8").replace('docs_root = "docs"', 'docs_root = "/docs"'),
        encoding="utf-8",
    )

    assert expected
    assert sorted(f.message for f in _findings(repo)) == expected


def test_a_layer_whose_only_content_doc_has_no_frontmatter_is_not_hollow(
    fixture_repo: Callable[[str], Path],
) -> None:
    """The broken doc is `frontmatter`'s to report; calling its folder hollow as well would
    name one mistake twice."""
    repo = fixture_repo("bad-phantom")
    (repo / "docs" / "guides" / "intro.md").write_text("# no frontmatter\n", encoding="utf-8")

    assert all("guides" not in f.message for f in _findings(repo))


def _layer_repo(tmp_path: Path, *docs: tuple[str, str]) -> Path:
    write_config(tmp_path, enabled=["phantom-layer"])
    for rel, doc_id in docs:
        write_doc(tmp_path, rel, doc_id=doc_id, body="Text.")
    return tmp_path


def test_a_layer_whose_docs_live_in_subfolders_is_not_hollow(tmp_path: Path) -> None:
    repo = _layer_repo(
        tmp_path,
        ("docs/components/INDEX.md", "components"),
        ("docs/components/checks/INDEX.md", "checks"),
        ("docs/components/checks/links.md", "links"),
        ("docs/components/checks/deep/more/anchors.md", "anchors"),
    )

    assert _findings(repo) == []


def test_a_layer_holding_only_index_files_below_it_is_still_hollow(tmp_path: Path) -> None:
    repo = _layer_repo(
        tmp_path,
        ("docs/components/INDEX.md", "components"),
        ("docs/components/checks/INDEX.md", "checks"),
        ("docs/guides/INDEX.md", "guides"),
        ("docs/guides/intro.md", "intro"),
    )

    assert sorted(f.message for f in _findings(repo)) == [
        "phantom layer: 'docs/components' has only INDEX.md and no content docs",
        "phantom layer: 'docs/components/checks' has only INDEX.md and no content docs",
    ]
