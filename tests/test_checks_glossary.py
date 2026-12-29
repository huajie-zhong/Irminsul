"""Tests for GlossaryDisciplineCheck."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from irminsul.checks.base import Finding, Severity
from irminsul.checks.glossary import (
    GlossaryDisciplineCheck,
    _blank_preserve_newlines,
    _parse_glossary_entries,
)
from irminsul.fix import apply_fixes
from irminsul.markdown_layout import layout_of

from .conftest import (
    check_codes,
    check_fixes,
    line_of,
    load_graph,
    replace_text,
    run_check,
    write,
    write_config,
)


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
    entries, anti, issues = _parse_glossary_entries(layout_of(text))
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
            "docs/components/widget.md": (
                "The [DocGraph](../GLOSSARY.md#docgraph) is built once. The DocGraph is then read."
            )
        },
    )
    findings = _run_glossary(repo)
    assert not any(finding.severity == Severity.info for finding in findings)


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
        pytest.param("  ## RFCs\n\nNothing here.", False, id="heading-indented"),
        pytest.param("See issue\n#12 for the RFC.", True, id="a-line-that-opens-with-a-hash"),
        pytest.param("A note.[^1]\n\n[^1]: An RFC is one.", True, id="footnote"),
        pytest.param("A note.[^1]\n\n[^1]: RFC", True, id="footnote-of-one-word"),
        pytest.param("[Note]: An RFC is one.", True, id="a-bracketed-word-and-a-colon"),
        pytest.param(
            'See [it][r].\n\n[r]: https://example.com/x "The RFC"',
            False,
            id="reference-definition-title",
        ),
        pytest.param("See www.example.com/RFC for it.", False, id="www-address"),
        pytest.param("Write to RFC@example.com for it.", False, id="email-address"),
        pytest.param("See <urn:ietf:RFC> for it.", False, id="angle-address"),
        pytest.param("See https://example.com/x and the RFC.", True, id="prose-beside-an-address"),
        pytest.param(
            "[r]: https://example.com/x\nAn RFC is one.", True, id="prose-under-a-definition"
        ),
        pytest.param("See [it][RFC].\n\n[RFC]: <my file.md>", False, id="definition-in-angles"),
        pytest.param("```\nAn RFC in a fence.\n```", False, id="fenced-code"),
        pytest.param("Text.\n\n    An RFC in code.", False, id="indented-code"),
        pytest.param(
            "> ```\n> An RFC in a quoted fence.\n> ```", False, id="fenced-code-in-a-quote"
        ),
        pytest.param("Text.\n    ```\n\nAn RFC is one.", True, id="an-indented-fence-opens-none"),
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
    """A link written into an address would break it, so the first use the fix takes is the
    first one in prose."""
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


_TWO_TERMS = (
    "# Glossary\n\n"
    '## RFC\n\nmatch: ["RFC", "RFCs"]\ncase_sensitive: true\n\nA request for comments.\n\n'
    '## DocGraph\n\nmatch: ["DocGraph"]\ncase_sensitive: true\n\nThe graph.\n'
)


def test_each_term_of_a_doc_is_reported_and_fixed_at_its_own_first_use_in_prose(
    tmp_path: Path,
) -> None:
    """One doc, two terms, each used first where no link can go: the findings and the fixes
    name the same terms, and each fix lands on the line its finding stands on."""
    body = (
        "## RFCs and the DocGraph\n\n"
        "See [the RFC](../rfcs/a.md) and `DocGraph`.\n\n"
        "The DocGraph is built once.\n\n"
        "An RFC is a proposal."
    )
    repo = _write_repo(tmp_path, glossary=_TWO_TERMS, docs={_WIDGET: body})
    found = {
        finding.message.split("'")[1]: finding.line
        for finding in _run_glossary(repo)
        if finding.code == "glossary-discipline/unlinked-term"
    }
    fixes = check_fixes(GlossaryDisciplineCheck, repo)

    apply_fixes(repo, fixes, dry_run=False, confirm=True)

    lines = (repo / _WIDGET).read_text(encoding="utf-8").splitlines()
    assert sorted(found) == ["DocGraph", "RFC"]
    assert sorted(fix.description.split("'")[1] for fix in fixes) == sorted(found)
    assert lines[found["DocGraph"] - 1] == "The [DocGraph](../GLOSSARY.md#docgraph) is built once."
    assert lines[found["RFC"] - 1] == "An [RFC](../GLOSSARY.md#rfc) is a proposal."
    assert _unlinked(repo) == []


def test_the_fix_reads_the_body_as_the_finding_does_from_its_first_line(tmp_path: Path) -> None:
    """The graph holds a body without the whitespace before its first line. Four spaces
    there would make that line code to a reader of the file as written, and a heading to
    a reader of the body, so both read the body."""
    repo = _write_repo(tmp_path, glossary=_RFC_GLOSSARY, docs={_WIDGET: ""})
    doc = repo / _WIDGET
    doc.write_text(
        "---\nid: widget\ntitle: widget\nstatus: stable\n---\n\n    ## RFCs\n\nAn RFC is one.\n",
        encoding="utf-8",
    )
    [(_, line)] = _unlinked(repo)
    assert line is not None

    apply_fixes(repo, check_fixes(GlossaryDisciplineCheck, repo), dry_run=False, confirm=True)

    lines = doc.read_text(encoding="utf-8").splitlines()
    assert lines[line - 1] == "An [RFC](../GLOSSARY.md#rfc) is one."
    assert "    ## RFCs" in lines


def test_a_term_used_first_where_no_link_goes_beside_one_in_prose_gets_no_fix(
    tmp_path: Path,
) -> None:
    """One term stands in a heading and nowhere else, the other in prose: the second is
    reported and fixed, and nothing is offered for the first."""
    body = "## The DocGraph\n\nAn RFC is a proposal."
    repo = _write_repo(tmp_path, glossary=_TWO_TERMS, docs={_WIDGET: body})

    reported = [
        finding.message.split("'")[1]
        for finding in _run_glossary(repo)
        if finding.code == "glossary-discipline/unlinked-term"
    ]
    fixes = check_fixes(GlossaryDisciplineCheck, repo)

    assert reported == ["RFC"]
    assert [fix.description.split("'")[1] for fix in fixes] == ["RFC"]


def test_the_fix_links_whichever_of_the_terms_match_strings_the_doc_uses(tmp_path: Path) -> None:
    repo = _write_repo(tmp_path, glossary=_RFC_GLOSSARY, docs={_WIDGET: "The RFCs are many."})

    apply_fixes(repo, check_fixes(GlossaryDisciplineCheck, repo), dry_run=False, confirm=True)

    assert "The [RFCs](../GLOSSARY.md#rfc) are many." in (repo / _WIDGET).read_text(
        encoding="utf-8"
    )
    assert _unlinked(repo) == []


def test_the_glossary_itself_is_not_asked_to_link_its_terms(tmp_path: Path) -> None:
    """The fixer never edits the glossary, so a term used in its prose is no finding there,
    and a fix asked for by another doc leaves the glossary as it is."""
    repo = _write_repo(
        tmp_path,
        glossary=_RFC_GLOSSARY + "\nAn RFC is also named here.\n",
        docs={_WIDGET: "An RFC is a proposal."},
        glossary_path="docs/components/GLOSSARY.md",
        glossary_frontmatter=True,
    )
    glossary = repo / "docs/components/GLOSSARY.md"
    before = glossary.read_text(encoding="utf-8")

    fixes = check_fixes(GlossaryDisciplineCheck, repo)
    apply_fixes(repo, fixes, dry_run=False, confirm=True)

    assert [fix.path.as_posix() for fix in fixes] == [_WIDGET]
    assert glossary.read_text(encoding="utf-8") == before
    assert _unlinked(repo) == []


_LEGACY_RFC = "docs/rfcs/legacy.md"


def _repo_with_an_rfc(tmp_path: Path, rfc_state: str) -> Path:
    repo = _write_repo(tmp_path, glossary=_RFC_GLOSSARY, docs={_WIDGET: "Nothing to link."})
    write(
        repo,
        _LEGACY_RFC,
        f"---\nid: legacy\ntitle: legacy\nstatus: stable\nrfc_state: {rfc_state}\n"
        "resolved_by: docs/decisions/legacy.md\n---\n\n# legacy\n\nAn RFC is a proposal.\n",
    )
    assert Path(_LEGACY_RFC) in load_graph(repo).by_path, "the RFC did not load"
    return repo


@pytest.mark.parametrize(
    ("rfc_state", "asked"),
    [
        pytest.param("implemented", False, id="implemented"),
        pytest.param("accepted", True, id="accepted"),
        pytest.param("draft", True, id="draft"),
    ],
)
def test_an_implemented_rfc_is_neither_asked_to_link_a_term_nor_linked_by_the_fix(
    tmp_path: Path, rfc_state: str, asked: bool
) -> None:
    """A link written into an implemented RFC is a change to a sealed record, which no
    trailer answers, so the detector does not ask for it and the fixer does not plan it."""
    repo = _repo_with_an_rfc(tmp_path, rfc_state)
    before = (repo / _LEGACY_RFC).read_text(encoding="utf-8")

    assert ("legacy" in [doc_id for doc_id, _ in _unlinked(repo)]) is asked
    fixes = check_fixes(GlossaryDisciplineCheck, repo)
    assert ([fix.path.as_posix() for fix in fixes] == [_LEGACY_RFC]) is asked
    apply_fixes(repo, fixes, dry_run=False, confirm=True)

    assert ((repo / _LEGACY_RFC).read_text(encoding="utf-8") != before) is asked


def test_the_fixer_leaves_an_implemented_rfc_alone_whatever_finding_it_is_handed(
    tmp_path: Path,
) -> None:
    """The fixer is gated on the findings it is given, which are the detector's; it passes
    over an implemented RFC itself too, so a finding from elsewhere cannot make it write."""
    repo = _repo_with_an_rfc(tmp_path, "implemented")
    graph = load_graph(repo)
    handed = Finding(
        check="glossary-discipline",
        code="glossary-discipline/unlinked-term",
        severity=Severity.info,
        message="glossary term 'RFC' used without linking to docs/GLOSSARY.md#rfc",
        path=Path(_LEGACY_RFC),
    )

    assert GlossaryDisciplineCheck().fixes([handed], graph) == []


@pytest.mark.parametrize(
    ("rfc_state", "reported"),
    [
        pytest.param("implemented", False, id="implemented"),
        pytest.param("accepted", True, id="accepted"),
        pytest.param("draft", True, id="draft"),
    ],
)
def test_an_implemented_rfc_is_not_reported_for_a_synonym_the_glossary_forbids_later(
    tmp_path: Path, rfc_state: str, reported: bool
) -> None:
    """The record is sealed, so the edit that answers the finding is one `diff-integrity`
    refuses; a draft and an accepted RFC are still edited, and still asked."""
    repo = _write_repo(
        tmp_path,
        glossary=(
            "# Glossary\n\n## DocGraph\n\n"
            'match: ["DocGraph"]\nforbidden_synonyms: ["doc system"]\n'
            "case_sensitive: true\n\nDefinition.\n"
        ),
        docs={_WIDGET: "The DocGraph builds a graph."},
    )
    write(
        repo,
        _LEGACY_RFC,
        f"---\nid: legacy\ntitle: legacy\nstatus: stable\nrfc_state: {rfc_state}\n"
        "resolved_by: docs/decisions/legacy.md\n---\n\n# legacy\n\nThe doc system is old.\n",
    )
    assert Path(_LEGACY_RFC) in load_graph(repo).by_path, "the RFC did not load"

    reported_paths = [
        finding.path.as_posix()
        for finding in _run_glossary(repo)
        if finding.code == "glossary-discipline/forbidden-synonym"
    ]

    assert (reported_paths == [_LEGACY_RFC]) is reported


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


def test_a_term_inside_a_wrapped_or_a_double_backtick_span_is_not_prose(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary=(
            '# Glossary\n\n## DocGraph\n\nmatch: ["DocGraph"]\ncase_sensitive: true\n\n'
            "Definition.\n"
        ),
        docs={
            "docs/components/widget.md": (
                "Run `the DocGraph\nbuilder` and ``a `DocGraph` b`` first.\n"
            )
        },
    )
    assert not any(finding.severity == Severity.info for finding in _run_glossary(repo))


def test_a_term_inside_each_of_two_equal_spans_of_a_table_row_is_not_prose(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary=(
            '# Glossary\n\n## DocGraph\n\nmatch: ["DocGraph"]\ncase_sensitive: true\n\n'
            "Definition.\n"
        ),
        docs={"docs/components/widget.md": ("| a | b |\n| - | - |\n| `DocGraph` | `DocGraph` |\n")},
    )
    assert not any(finding.severity == Severity.info for finding in _run_glossary(repo))


def test_a_term_in_a_table_cell_is_prose_and_is_linked_in_its_own_cell(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary=(
            '# Glossary\n\n## DocGraph\n\nmatch: ["DocGraph"]\ncase_sensitive: true\n\n'
            "Definition.\n"
        ),
        docs={
            "docs/components/widget.md": (
                "| a | b |\n| - | - |\n| `DocGraph` | the DocGraph here |\n"
            )
        },
    )
    [finding] = [f for f in _run_glossary(repo) if f.severity == Severity.info]

    assert finding.line == 11


def test_a_glossary_with_frontmatter_has_its_entries_on_their_own_lines(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary=(
            "---\nid: glossary\ntitle: Glossary\n---\n\n# Glossary\n\n## DocGraph\n\n"
            "match: DocGraph\ncase_sensitive: maybe\n\nDefinition.\n"
        ),
        docs={"docs/components/widget.md": "Mentions DocGraph."},
    )

    findings = [f for f in _run_glossary(repo) if "case_sensitive" in f.message]

    assert [f.line for f in findings] == [
        line_of(repo, "docs/GLOSSARY.md", "case_sensitive: maybe")
    ]


def test_a_term_after_a_byte_order_mark_is_an_entry(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary="\ufeff## DocGraph\n\ncase_sensitive: maybe\n\nDefinition.\n",
        docs={"docs/components/widget.md": "Mentions DocGraph."},
    )

    assert [f.line for f in _run_glossary(repo) if "case_sensitive" in f.message] == [3]


def test_a_glossary_that_is_not_utf_8_has_no_entries_and_is_reported(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary="",
        docs={"docs/components/widget.md": "Mentions DocGraph."},
    )
    (repo / "docs/GLOSSARY.md").write_text("## DocGraph\n\nDefinition.\n", encoding="utf-16")
    replace_text(
        repo,
        "irminsul.toml",
        '["glossary-discipline"]',
        '["glossary-discipline", "retired-references"]',
    )

    assert _run_glossary(repo) == []
    assert check_codes(repo) == ["retired-references/guidance-unreadable"]


def test_a_glossary_path_with_backslashes_is_the_file_a_link_names(tmp_path: Path) -> None:
    repo = _write_repo(
        tmp_path,
        glossary='## DocGraph\n\nmatch: ["DocGraph"]\ncase_sensitive: maybe\n\nDefinition.\n',
        docs={"docs/components/widget.md": "See [DocGraph](../GLOSSARY.md#docgraph): a DocGraph."},
    )
    replace_text(repo, "irminsul.toml", "docs/GLOSSARY.md", "docs\\\\GLOSSARY.md")

    assert [(f.code, f.path) for f in _run_glossary(repo)] == [
        ("glossary-discipline/malformed-metadata", Path("docs/GLOSSARY.md"))
    ]


def test_the_frontmatter_of_a_glossary_is_no_entry() -> None:
    from irminsul.checks.glossary import _glossary_layout

    layout, offset = _glossary_layout("---\nid: glossary\ntitle: Glossary\n---\n\n## Term\n")
    entries, _anti, _issues = _parse_glossary_entries(layout, offset)

    assert [(e.term, e.line) for e in entries] == [("Term", 6)]
