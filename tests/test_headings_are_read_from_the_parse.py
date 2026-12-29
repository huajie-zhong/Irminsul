"""A section begins at a heading CommonMark reads and is named by its rendered text.

Each test writes a heading the hand-written line readers did not see, or read otherwise, and
asks the check or the reader that cuts a section by it.
"""

from __future__ import annotations

from pathlib import Path

from irminsul.change.finalize import PROMOTED_SECTION, Promotion, _promotion_fix
from irminsul.checks.adr_structure import AdrStructureCheck
from irminsul.checks.agents_manifest import AgentsManifestCheck
from irminsul.checks.boundary import BoundaryCheck
from irminsul.checks.diff_integrity import _decision
from irminsul.checks.glossary import GlossaryDisciplineCheck
from irminsul.checks.requirement_grammar import RequirementGrammarCheck
from irminsul.checks.rfc_follow_through import RfcFollowThroughCheck
from irminsul.checks.rfc_structure import RfcStructureCheck
from irminsul.config import load
from irminsul.context import _boundary_excerpt, _first_substantive_block
from irminsul.markdown_layout import layout_of
from irminsul.regen.agents_md import regen_agents_md

from .conftest import load_graph, replace_text, run_check, write, write_config, write_doc


def _adr(decision: str) -> str:
    sections = "\n\n".join(
        part
        for part in (
            "## Status\n\nAccepted.",
            "## Context\n\nWhy.",
            decision,
            "## Alternatives Considered\n\nNone.",
            "## Consequences\n\nSome.",
        )
    )
    return f"---\nid: pick\ntitle: Pick\nstatus: stable\ngoverns: [irminsul.toml]\n---\n\n# Pick\n\n{sections}\n"


def _adr_codes(tmp_path: Path, decision: str) -> list[str]:
    write_config(tmp_path)
    write(tmp_path, "docs/decisions/pick.md", _adr(decision))
    return [f.code for f in run_check(AdrStructureCheck, tmp_path) if f.doc_id == "pick"]


def test_a_decision_under_an_underlined_heading_is_read(tmp_path: Path) -> None:
    assert _adr_codes(tmp_path, "Decision\n--------\n\nUse the parse.") == []


def test_a_decision_that_is_only_a_comment_is_still_empty(tmp_path: Path) -> None:
    assert _adr_codes(tmp_path, "Decision\n--------\n\n<!-- prompt -->") == [
        "adr-structure/empty-decision"
    ]


def _rfc(tasks_heading: str) -> str:
    return (
        "---\nid: plan\ntitle: Plan\nstatus: draft\nsummary: A plan.\nrfc_state: draft\n"
        "affects: []\n---\n\n# Plan\n\n## Requirements\n\n### Requirement: A thing\n"
        "ID: a-thing\nProvenance: code\n\nThe system SHALL do it.\n\n"
        "#### Scenario: Done\n- **WHEN** x\n- **THEN** y\n\n"
        f"{tasks_heading}\n\n- `T1` Do it. (req: ghost-req)\n"
    )


def test_items_under_a_tasks_heading_with_a_comment_are_read(tmp_path: Path) -> None:
    write_config(tmp_path)
    write(tmp_path, "docs/rfcs/plan.md", _rfc("## Tasks <!-- one item per task -->"))

    graph = load_graph(tmp_path)

    assert [task.task_id for task in graph.tasks["plan"].tasks] == ["T1"]
    codes = {f.code for f in RequirementGrammarCheck().run(graph)}
    assert "requirement-grammar/task-unresolved-req" in codes


def test_a_requirement_heading_is_the_parsed_heading(tmp_path: Path) -> None:
    write_config(tmp_path)
    write(
        tmp_path,
        "docs/rfcs/plan.md",
        _rfc("## Tasks")
        .replace("### Requirement: A thing\n", "  ### Requirement: A thing ###\n")
        .replace("#### Scenario: Done\n", "  #### Scenario: Done ####\n"),
    )

    section = load_graph(tmp_path).requirements["plan"]

    [requirement] = section.requirements
    assert requirement.title == "A thing"
    assert [scenario.name for scenario in requirement.scenarios] == ["Done"]


def _scope_findings(tmp_path: Path, heading: str, under: str) -> list[str]:
    write_config(tmp_path, enabled=["boundary"])
    write_doc(
        tmp_path,
        "docs/components/alpha.md",
        doc_id="alpha",
        body=f"It does arithmetic.\n\n{heading}\n\n{under}\n",
    )
    return [f.code for f in run_check(BoundaryCheck, tmp_path)]


def test_a_scope_section_under_an_underlined_heading_is_judged(tmp_path: Path) -> None:
    codes = _scope_findings(tmp_path, "Scope & Limitations\n-------------------", "<!-- prompt -->")

    assert codes == ["boundary/unfilled-scope-section"]


def test_a_scope_example_in_a_fence_is_not_the_section(tmp_path: Path) -> None:
    write_config(tmp_path, enabled=["boundary"])
    write_doc(
        tmp_path,
        "docs/components/alpha.md",
        doc_id="alpha",
        body=(
            "## Scope & Limitations\n\nIt does not persist.\n\n```\n## Scope & Limitations\n```\n"
        ),
    )

    assert run_check(BoundaryCheck, tmp_path) == []


def test_the_boundary_excerpt_of_an_underlined_heading_leaves_out_its_underline(
    tmp_path: Path,
) -> None:
    write_config(tmp_path)
    write_doc(
        tmp_path,
        "docs/components/core.md",
        doc_id="core",
        body="Scope & Limitations\n-------------------\n\nDoes not own the shell.\n\n## Next\n\nNo.\n",
    )

    excerpt = _boundary_excerpt(load_graph(tmp_path).nodes["core"])

    assert excerpt is not None
    assert excerpt.text == "Does not own the shell."


def test_a_section_runs_from_the_line_after_an_underlined_heading() -> None:
    layout = layout_of("Title\n-----\n\nbody\n\n## Next\n\nother\n")

    assert layout.section_lines(lambda heading: heading.slug == "title") == ["", "body", ""]


def test_the_first_block_names_its_heading_as_rendered() -> None:
    assert _first_substantive_block(layout_of("## Title ##\n\nBody.\n")) == ("Title", "Body.")
    assert _first_substantive_block(layout_of("Title\n=====\n\nBody.\n")) == ("Title", "Body.")


def test_the_manifest_headings_are_read_as_headings(tmp_path: Path) -> None:
    write_config(tmp_path, enabled=["agents-manifest"], source_roots=["src"])
    write_doc(tmp_path, "docs/components/widget.md", doc_id="widget", body="A component.")
    regen_agents_md(tmp_path, load(tmp_path / "irminsul.toml"))
    manifest = "docs/AGENTS.md"
    replace_text(tmp_path, manifest, "## Foundations", "Foundations\n-----------")
    replace_text(tmp_path, manifest, "## Protocol", "   ## Protocol ##")
    assert AgentsManifestCheck().run(load_graph(tmp_path)) == []

    replace_text(tmp_path, manifest, "   ## Protocol ##", "```\n## Protocol\n```")

    codes = [f.code for f in AgentsManifestCheck().run(load_graph(tmp_path))]
    assert codes == ["agents-manifest/missing-required-heading"]


_GLOSSARY_ENTRY = 'DocGraph\n--------\n\nmatch: ["DocGraph"]\ncase_sensitive: true\n\nDefinition.\n'


def _glossary_findings(tmp_path: Path, glossary: str, body: str) -> list[str]:
    write_config(tmp_path, enabled=["glossary-discipline"])
    write(tmp_path, "docs/GLOSSARY.md", glossary)
    write_doc(tmp_path, "docs/components/widget.md", doc_id="widget", body=body)
    return [f.code for f in run_check(GlossaryDisciplineCheck, tmp_path)]


def test_a_glossary_entry_under_an_underlined_heading_is_read(tmp_path: Path) -> None:
    codes = _glossary_findings(
        tmp_path, f"# Glossary\n\n{_GLOSSARY_ENTRY}", "The DocGraph is built once."
    )

    assert codes == ["glossary-discipline/unlinked-term"]


def test_a_glossary_heading_in_a_fence_is_no_entry(tmp_path: Path) -> None:
    glossary = f'# Glossary\n\n{_GLOSSARY_ENTRY}\n```\n## Quoted\n\nmatch: ["Quoted"]\n```\n'
    codes = _glossary_findings(tmp_path, glossary, "Quoted words and the DocGraph.")

    assert codes == ["glossary-discipline/unlinked-term"]


def test_a_term_in_an_underlined_heading_is_not_prose_to_link(tmp_path: Path) -> None:
    codes = _glossary_findings(
        tmp_path, f"# Glossary\n\n{_GLOSSARY_ENTRY}", "The DocGraph\n============\n\nBuilt once.\n"
    )

    assert codes == []


_RECORD = (
    "---\nid: pick\ntitle: Pick\nstatus: stable\n---\n\n# Pick\n\n## Decision\n\n{decision}\n"
    "## Consequences\n\nSome.\n"
)


def test_a_hash_line_in_a_fence_does_not_end_the_decision() -> None:
    quoted = "Use it.\n\n```\n## Not a heading\n```\n\nAnd then more.\n"

    decision = _decision(_RECORD.format(decision=quoted))

    assert decision == "Use it. ``` ## Not a heading ``` And then more."


def test_an_underlined_decision_heading_is_the_section() -> None:
    text = _RECORD.replace("## Decision\n", "Decision\n--------\n").format(decision="Use it.\n")

    assert _decision(text) == "Use it."


def _promotion(tmp_path: Path) -> tuple[object, Promotion]:
    write_config(tmp_path)
    write_doc(tmp_path, "docs/components/core.md", doc_id="core", body="Text.")
    write_doc(tmp_path, "docs/rfcs/plan.md", doc_id="plan", body="Text.")
    graph = load_graph(tmp_path)
    return graph.nodes["plan"], Promotion(
        global_id="plan#a-thing",
        owner="core",
        owner_path=Path("docs/components/core.md"),
        text="It does a thing.",
        provenance="code",
        anchors=(),
        already_promoted=False,
        implements_present=False,
    )


def test_a_promoted_claim_goes_under_the_parsed_section(tmp_path: Path) -> None:
    node, promotion = _promotion(tmp_path)
    fix = _promotion_fix(node, promotion)  # type: ignore[arg-type]
    text = (
        "---\nid: core\ntitle: Core\nstatus: stable\n---\n\n# Core\n\n"
        f"```\n## {PROMOTED_SECTION}\n```\n\n"
        f"{PROMOTED_SECTION}\n---------------------\n\n- **other#one** earlier\n\n"
        "## Notes\n\nKept.\n"
    )

    written = fix.apply(text)

    before, after = written.split("## Notes")
    assert "**plan#a-thing**" in before and before.index("earlier") < before.index("a-thing")
    assert after == "\n\nKept.\n"


def _excerpt(tmp_path: Path, body: str) -> str | None:
    write_config(tmp_path)
    write_doc(tmp_path, "docs/components/core.md", doc_id="core", body=body)
    excerpt = _boundary_excerpt(load_graph(tmp_path).nodes["core"])
    return None if excerpt is None else excerpt.text


def test_the_boundary_excerpt_takes_a_scope_heading_of_any_level(tmp_path: Path) -> None:
    text = _excerpt(
        tmp_path, "## Design\n\n### Scope & Limitations (v1)\n\nNo shell.\n\n## Next\n\nNo.\n"
    )

    assert text == "No shell."


def test_the_boundary_excerpt_is_the_last_of_two_scope_sections(tmp_path: Path) -> None:
    body = "## Scope & Limitations\n\nFirst.\n\n## Scope & Limitations\n\nSecond.\n"

    assert _excerpt(tmp_path, body) == "Second."


def test_a_heading_in_a_quote_or_a_list_item_begins_no_section_and_ends_none() -> None:
    layout = layout_of("## Scope\n\nOne.\n\n> ## Quoted\n> inside\n\n- ## Listed\n\nTwo.\n")

    assert [h.text for h in layout.headings] == ["Scope", "Quoted", "Listed"]
    assert [s.heading.text for s in layout.sections] == ["Scope"]
    assert layout.sections[0].last == 10


def test_a_requirement_heading_in_a_quote_is_no_requirement(tmp_path: Path) -> None:
    write_config(tmp_path)
    quoted = "> ### Requirement: Quoted\n> ID: quoted\n\n"
    write(
        tmp_path,
        "docs/rfcs/plan.md",
        _rfc("## Tasks").replace("## Requirements\n\n", f"## Requirements\n\n{quoted}"),
    )

    section = load_graph(tmp_path).requirements["plan"]

    assert [r.title for r in section.requirements] == ["A thing"]


def test_a_tasks_heading_in_a_quote_is_no_tasks_section(tmp_path: Path) -> None:
    write_config(tmp_path)
    write(tmp_path, "docs/rfcs/plan.md", _rfc("> ## Tasks"))

    assert "plan" not in load_graph(tmp_path).tasks


def test_a_heading_one_level_down_is_not_the_section(tmp_path: Path) -> None:
    write_config(tmp_path)
    write(tmp_path, "docs/rfcs/plan.md", _rfc("### Tasks"))

    assert "plan" not in load_graph(tmp_path).tasks


_RFC_FRONT = (
    "---\nid: plan\ntitle: Plan\nstatus: stable\nsummary: A plan.\nrfc_state: {state}\n"
    "weight: small\nresolved_by: docs/decisions/pick.md\n---\n\n# Plan\n\n"
)
_OWNER_SECTIONS = "## Summary\n\nSays it.\n\n## Decisions\n\nDone.\n"


def _rfc_codes(tmp_path: Path, state: str, body: str, check: type) -> list[str]:
    write_config(tmp_path)
    write(tmp_path, "docs/rfcs/plan.md", _RFC_FRONT.format(state=state) + body)
    write(
        tmp_path,
        "docs/decisions/pick.md",
        _adr("## Decision\n\nUse it.") + "\n[RFC](../rfcs/plan.md)\n",
    )
    return sorted({f.code for f in check().run(load_graph(tmp_path)) if f.doc_id == "plan"})


def test_a_quoted_unresolved_questions_heading_is_no_retained_section(tmp_path: Path) -> None:
    body = (
        _OWNER_SECTIONS
        + "\n## Resolution\n\nDone.\n\n> ## Unresolved questions\n> Is X right?\n\n## Next\n\nWords.\n"
    )

    codes = _rfc_codes(tmp_path, "implemented", body, RfcFollowThroughCheck)

    assert "rfc-follow-through/retained-questions" not in codes


def test_a_quoted_resolution_is_no_resolution_section(tmp_path: Path) -> None:
    body = _OWNER_SECTIONS + "\n> ## Resolution\n> Done.\n"

    codes = _rfc_codes(tmp_path, "implemented", body, RfcFollowThroughCheck)

    assert "rfc-follow-through/missing-section" in codes


def test_an_adr_whose_only_decision_heading_is_quoted_lacks_the_section(tmp_path: Path) -> None:
    assert _adr_codes(tmp_path, "> ## Decision\n>\n> Use it.") == ["adr-structure/missing-section"]


def test_a_quoted_owner_section_is_no_owner_section(tmp_path: Path) -> None:
    body = "> ## Summary\n>\n> Says it.\n\n## Decisions\n\nDone.\n"

    write_config(tmp_path)
    write(tmp_path, "docs/rfcs/plan.md", _RFC_FRONT.format(state="draft") + body)

    [finding] = RfcStructureCheck().run(load_graph(tmp_path))

    assert finding.code == "rfc-structure/missing-section"
    assert "is missing a '## Summary'" in finding.message


def test_a_quoted_design_detail_neither_orders_nor_starts_the_agents_part(tmp_path: Path) -> None:
    quoted = "## Summary\n\nSays it.\n\n> ## Design detail\n> x\n\n"
    dense = "`a` `b` `c` `d` in one paragraph.\n\n## Decisions\n\nDone.\n"

    assert (
        _rfc_codes(tmp_path / "a", "draft", quoted + "## Decisions\n\nDone.\n", RfcStructureCheck)
        == []
    )
    assert _rfc_codes(tmp_path / "b", "draft", quoted + dense, RfcStructureCheck) == [
        "rfc-structure/dense-paragraph"
    ]


def test_a_quoted_requirements_heading_needs_no_design_detail(tmp_path: Path) -> None:
    body = _OWNER_SECTIONS + "\n> ## Requirements\n> x\n"

    assert _rfc_codes(tmp_path, "draft", body, RfcStructureCheck) == []


def test_a_quoted_manifest_heading_is_no_required_section(tmp_path: Path) -> None:
    write_config(tmp_path, enabled=["agents-manifest"], source_roots=["src"])
    write_doc(tmp_path, "docs/components/widget.md", doc_id="widget", body="A component.")
    regen_agents_md(tmp_path, load(tmp_path / "irminsul.toml"))
    replace_text(tmp_path, "docs/AGENTS.md", "## Protocol", "> ## Protocol")

    codes = [f.code for f in AgentsManifestCheck().run(load_graph(tmp_path))]

    assert codes == ["agents-manifest/missing-required-heading"]
