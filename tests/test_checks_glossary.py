"""Tests for GlossaryDisciplineCheck."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from irminsul.checks.base import Severity
from irminsul.checks.glossary import (
    GlossaryDisciplineCheck,
    _blank_preserve_newlines,
    _parse_glossary_entries,
)
from irminsul.fix import apply_fixes

from .conftest import check_fixes, run_check, write_config


def test_missing_glossary_returns_empty(tmp_path: Path) -> None:
    """No GLOSSARY.md -> silent skip (project hasn't bootstrapped one)."""
    repo = tmp_path / "r"
    repo.mkdir()
    write_config(repo, enabled=["glossary-discipline"])
    (repo / "docs").mkdir()

    assert run_check(GlossaryDisciplineCheck, repo) == []


def test_parse_glossary_metadata_and_anti_terms() -> None:
    text = (
        "# Glossary\n\n"
        "## Composer\n\n"
        'match: ["Composer", "composer"]\n'
        'forbidden_synonyms: ["request composer"]\n'
        "case_sensitive: false\n\n"
        "The composer.\n\n"
        "## Planner\n\nThe planner.\n\n"
        "## Anti-Glossary\n\n"
        "- thing\n"
        "- stuff\n"
    )
    entries, anti, issues = _parse_glossary_entries(text)
    composer = entries[0]
    planner = entries[1]
    assert issues == []
    assert composer.term == "Composer"
    assert composer.match_terms == ("Composer", "composer")
    assert composer.forbidden_synonyms == ("request composer",)
    assert composer.case_sensitive is False
    assert composer.has_metadata is True
    assert planner.has_metadata is False
    assert "thing" in anti
    assert "stuff" in anti


def test_invalid_metadata_reports_warning(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary=(
            "# Glossary\n\n## DocGraph\n\nmatch: DocGraph\ncase_sensitive: maybe\n\nDefinition.\n"
        ),
        docs={"docs/components/docgraph.md": "Mentions DocGraph."},
    )
    findings = _run_glossary(repo)
    messages = [finding.message for finding in findings]
    assert any("`match` must be an inline string list" in message for message in messages)
    assert "`case_sensitive` must be true or false" in messages


def test_forbidden_synonym_is_an_error(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary=(
            "# Glossary\n\n"
            "## DocGraph\n\n"
            'match: ["DocGraph"]\n'
            'forbidden_synonyms: ["doc system"]\n'
            "case_sensitive: true\n\n"
            "Definition.\n"
        ),
        docs={"docs/components/widget.md": "The doc system builds a graph."},
    )
    findings = _run_glossary(repo)
    assert any(
        finding.severity == Severity.error and "forbidden synonym 'doc system'" in finding.message
        for finding in findings
    )


def test_unlinked_term_use_is_info(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary=(
            "# Glossary\n\n"
            "## DocGraph\n\n"
            'match: ["DocGraph"]\n'
            "case_sensitive: true\n\n"
            "Definition.\n"
        ),
        docs={"docs/components/widget.md": "The DocGraph is built once."},
    )
    findings = _run_glossary(repo)
    assert any(
        finding.severity == Severity.info
        and "used without linking" in finding.message
        and finding.doc_id == "widget"
        for finding in findings
    )


def test_existing_glossary_link_suppresses_info(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary=(
            "# Glossary\n\n"
            "## DocGraph\n\n"
            'match: ["DocGraph"]\n'
            "case_sensitive: true\n\n"
            "Definition.\n"
        ),
        docs={
            "docs/components/widget.md": ("The [DocGraph](../GLOSSARY.md#docgraph) is built once.")
        },
    )
    findings = _run_glossary(repo)
    assert not any(finding.severity == Severity.info for finding in findings)


def test_local_glossary_anchor_suppresses_info_for_glossary_doc(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary=(
            "# Glossary\n\n"
            "## DocGraph\n\n"
            'match: ["DocGraph"]\n'
            "case_sensitive: true\n\n"
            "The [DocGraph](#docgraph) is canonical.\n"
        ),
        docs={},
        glossary_path="docs/components/GLOSSARY.md",
        glossary_frontmatter=True,
    )

    findings = _run_glossary(repo)
    assert not any(
        finding.severity == Severity.info and finding.doc_id == "glossary" for finding in findings
    )


_RFC_GLOSSARY = '# Glossary\n\n## RFC\n\nmatch: ["RFC", "RFCs"]\ncase_sensitive: true\n\nA request for comments.\n'
_WIDGET = "docs/components/widget.md"


def _unlinked(repo: Path) -> list[tuple[str | None, int | None]]:
    return [
        (finding.doc_id, finding.line)
        for finding in _run_glossary(repo)
        if finding.code == "glossary-discipline/unlinked-term"
    ]


@pytest.mark.parametrize(
    ("body", "reported"),
    [
        pytest.param("An RFC is a proposal.", True, id="prose"),
        pytest.param("| a | An RFC |\n|---|---|", True, id="table-cell"),
        pytest.param("> An RFC is a proposal.", True, id="blockquote"),
        pytest.param(
            "See [the RFC](../rfcs/a.md). An RFC is one.", True, id="link-text-then-prose"
        ),
        pytest.param("See [the RFC](../rfcs/a.md).", False, id="link-text"),
        pytest.param("## RFCs\n\nNothing here.", False, id="heading"),
        pytest.param("See [a](../rfcs/RFC.md).", False, id="link-target"),
        pytest.param("![RFC](rfc.png)", False, id="image-alt"),
        pytest.param("See https://example.com/RFC/x for it.", False, id="bare-url"),
        pytest.param("See <https://example.com/RFC> for it.", False, id="autolink"),
        pytest.param(
            "See [the RFC][r] for it.\n\n[r]: https://example.com/x", False, id="reference-link"
        ),
        pytest.param(
            "See [it][RFC].\n\n[RFC]: https://example.com/x", False, id="reference-definition"
        ),
        pytest.param("Run `RFC` now.", False, id="code-span"),
        pytest.param("<!-- RFC -->", False, id="comment"),
    ],
)
def test_a_term_is_reported_only_where_the_fixer_can_link_it(
    tmp_path: Path, body: str, reported: bool
) -> None:
    """The detector reads the body its fixer links, so every finding is one the fixer
    answers: a use in a heading, in a link or in an address is no use."""
    repo = _write_repo(tmp_path, glossary=_RFC_GLOSSARY, docs={_WIDGET: body})

    assert bool(_unlinked(repo)) is reported
    assert bool(check_fixes(GlossaryDisciplineCheck, repo)) is reported


def test_the_fix_links_the_use_the_finding_points_at_and_answers_it(tmp_path: Path) -> None:
    body = "See [the RFC](../rfcs/a.md).\n\nAn RFC is a proposal."
    repo = _write_repo(tmp_path, glossary=_RFC_GLOSSARY, docs={_WIDGET: body})
    [(_, line)] = _unlinked(repo)
    assert line is not None

    apply_fixes(repo, check_fixes(GlossaryDisciplineCheck, repo), dry_run=False, confirm=True)

    lines = (repo / _WIDGET).read_text(encoding="utf-8").splitlines()
    assert lines[line - 1] == "An [RFC](../GLOSSARY.md#rfc) is a proposal."
    assert "See [the RFC](../rfcs/a.md)." in lines
    assert _unlinked(repo) == []


def test_the_fix_leaves_an_address_that_holds_the_term_as_it_is(tmp_path: Path) -> None:
    """Before, the first use the fixer found could sit inside a URL, which it rewrote into a
    link nested in the address."""
    addresses = [
        "See https://example.com/RFC/x and <https://example.com/RFC>.",
        "And [the RFC][r] too.",
        "[r]: https://example.com/RFC",
    ]
    body = "\n\n".join([*addresses, "An RFC is a proposal."])
    repo = _write_repo(tmp_path, glossary=_RFC_GLOSSARY, docs={_WIDGET: body})

    apply_fixes(repo, check_fixes(GlossaryDisciplineCheck, repo), dry_run=False, confirm=True)

    lines = (repo / _WIDGET).read_text(encoding="utf-8").splitlines()
    assert [line for line in lines if line in addresses] == addresses
    assert "An [RFC](../GLOSSARY.md#rfc) is a proposal." in lines


def test_the_glossary_itself_is_not_asked_to_link_its_terms(tmp_path: Path) -> None:
    """The fixer never edits the glossary, so a term used in its prose is no finding there."""
    repo = _write_repo(
        tmp_path,
        glossary=_RFC_GLOSSARY + "\nAn RFC is also named here.\n",
        docs={},
        glossary_path="docs/components/GLOSSARY.md",
        glossary_frontmatter=True,
    )

    assert _unlinked(repo) == []
    assert check_fixes(GlossaryDisciplineCheck, repo) == []


def test_unused_declared_term_warns(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary=(
            "# Glossary\n\n"
            "## DocGraph\n\n"
            'match: ["DocGraph"]\n'
            "case_sensitive: true\n\n"
            "Definition.\n"
        ),
        docs={"docs/components/widget.md": "No matching term here."},
    )
    findings = _run_glossary(repo)
    assert any(
        finding.severity == Severity.warning and "declared but unused" in finding.message
        for finding in findings
    )


def test_plural_forms_must_be_explicit(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary=(
            "# Glossary\n\n"
            "## Doc atom\n\n"
            'match: ["Doc atom"]\n'
            "case_sensitive: true\n\n"
            "Definition.\n"
        ),
        docs={"docs/components/widget.md": "Doc atoms are separate files."},
    )
    findings = _run_glossary(repo)
    assert any("declared but unused" in finding.message for finding in findings)
    assert not any(finding.severity == Severity.info for finding in findings)


def test_blank_preserve_newlines_keeps_shape() -> None:
    assert _blank_preserve_newlines("abc\n`x`") == "   \n   "


def _run_glossary(repo: Path) -> list:
    return run_check(GlossaryDisciplineCheck, repo)


def _write_repo(
    tmp_path: Path,
    *,
    glossary: str,
    docs: dict[str, str],
    glossary_path: str = "docs/GLOSSARY.md",
    glossary_frontmatter: bool = False,
) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "irminsul.toml").write_text(
        'project_name = "repo"\n'
        '[paths]\ndocs_root = "docs"\nsource_roots = []\n'
        '[checks]\nenabled = ["glossary-discipline"]\n'
        f'[checks.glossary_discipline]\nglossary_path = "{glossary_path}"\n',
        encoding="utf-8",
    )
    (repo / "docs").mkdir()
    glossary_body = glossary
    if glossary_frontmatter:
        glossary_body = f"---\nid: glossary\ntitle: Glossary\nstatus: stable\n---\n\n{glossary}"
    glossary_file = repo / glossary_path
    glossary_file.parent.mkdir(parents=True, exist_ok=True)
    glossary_file.write_text(glossary_body, encoding="utf-8")
    for rel_path, body in docs.items():
        path = repo / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        doc_id = path.stem
        path.write_text(
            f"---\nid: {doc_id}\ntitle: {doc_id}\nstatus: stable\n---\n\n# {doc_id}\n\n{body}\n",
            encoding="utf-8",
        )
    return repo


def _soft_glossary_findings(fixture_repo: Callable[[str], Path]) -> list:
    repo = fixture_repo("soft-glossary")
    return run_check(GlossaryDisciplineCheck, repo)


def test_term_used_only_in_code_spans_is_not_unused(
    fixture_repo: Callable[[str], Path],
) -> None:
    findings = _soft_glossary_findings(fixture_repo)
    unused = [f for f in findings if "declared but unused" in f.message]
    assert not [f for f in unused if "PlanNode" in f.message]
