"""ADR body-structure invariants.

A shape check, not a lifecycle engine: lifecycle state lives in structured frontmatter,
and the body's `## Status` is a human summary, so it is never interpreted here.
"""

from __future__ import annotations

from typing import ClassVar

from irminsul.checks.base import Finding, FindingClass, Severity, carries_certain_findings
from irminsul.checks.sections import RequiredSection, section_gaps
from irminsul.docgraph import DocGraph, is_decision
from irminsul.frontmatter import entry_line

_REQUIRED_SECTIONS: tuple[RequiredSection, ...] = (
    RequiredSection("status", "Status"),
    RequiredSection("context", "Context"),
    RequiredSection("decision", "Decision", substantive=True),
    RequiredSection("alternatives-considered", "Alternatives Considered"),
    RequiredSection("consequences", "Consequences"),
)


CODE_MISSING_SECTION = "adr-structure/missing-section"
CODE_DUPLICATE_SECTION = "adr-structure/duplicate-section"
CODE_EMPTY_DECISION = "adr-structure/empty-decision"
CODE_MISSING_GOVERNS = "adr-structure/missing-governs"
CODE_UNRESOLVED_GOVERNS = "adr-structure/unresolved-governs"


class AdrStructureCheck:
    name: ClassVar[str] = "adr-structure"
    explanations: ClassVar[dict[str, str]] = {
        CODE_MISSING_SECTION: (
            "An ADR is missing one of its required sections (Status, Context, Decision, "
            "Alternatives Considered, Consequences). Add it."
        ),
        CODE_DUPLICATE_SECTION: (
            "An ADR has more than one heading for the same required section. Combine "
            "the content into a single section."
        ),
        CODE_EMPTY_DECISION: (
            "An ADR's '## Decision' section is empty, or holds only HTML comments or text "
            "marked `<!-- irminsul:placeholder -->`. Record the concrete decision in active "
            "voice."
        ),
        CODE_MISSING_GOVERNS: (
            "A decision record names nothing it decides about: its `governs:` is absent, empty, "
            "or emptied by its own `!` entries. `irminsul context <path>` reads that list to "
            "name the record that governs a file, so nobody is sent to a record without one. "
            "List the files, parts of files, components, checks and settings its Decision "
            "decides about; a principle with no code of its own belongs in the foundation layer."
        ),
        CODE_UNRESOLVED_GOVERNS: (
            "An entry of a decision record's `governs:` names nothing in this repository: a path "
            "or glob that matches no file, a part its file does not define, a doc id or a check "
            "that does not exist, or a dotted name the config schema does not declare. The code "
            "may have moved, so look for it before removing the entry."
        ),
    }
    classes: ClassVar[dict[str, FindingClass]] = {
        CODE_MISSING_SECTION: FindingClass.certain,
        CODE_DUPLICATE_SECTION: FindingClass.certain,
        CODE_EMPTY_DECISION: FindingClass.certain,
        CODE_MISSING_GOVERNS: FindingClass.certain,
        CODE_UNRESOLVED_GOVERNS: FindingClass.certain,
    }
    drafts_exempt: ClassVar[frozenset[str]] = frozenset(
        {CODE_MISSING_SECTION, CODE_EMPTY_DECISION, CODE_MISSING_GOVERNS}
    )

    def run(self, graph: DocGraph) -> list[Finding]:
        out: list[Finding] = []
        for node in graph.nodes.values():
            if not is_decision(node, graph.config):
                continue
            for gap in section_gaps(node, _REQUIRED_SECTIONS):
                heading = f"## {gap.section.title}"
                line = None if gap.line is None else node.file_line(gap.line)
                if gap.kind == "missing":
                    code = CODE_MISSING_SECTION
                    message = f"ADR is missing a '{heading}' section"
                    suggestion = f"add a single '{heading}' section"
                elif gap.kind == "duplicate":
                    code = CODE_DUPLICATE_SECTION
                    message = f"ADR has more than one '{heading}' section"
                    suggestion = f"combine the content into one '{heading}' section"
                else:
                    code = CODE_EMPTY_DECISION
                    message = f"ADR has an empty or placeholder-only '{heading}' section"
                    suggestion = "record the concrete decision in active voice"
                out.append(
                    Finding(
                        check=self.name,
                        code=code,
                        severity=Severity.error,
                        message=message,
                        path=node.path,
                        doc_id=node.id,
                        line=line,
                        suggestion=suggestion,
                    )
                )
        out.extend(self._governs_findings(graph))
        return out

    def _governs_findings(self, graph: DocGraph) -> list[Finding]:
        if graph.config is None or graph.repo_root is None:
            return []
        out: list[Finding] = []
        for node, governs in graph.governs:
            if not carries_certain_findings(node):
                continue
            if not governs.items and not governs.unresolved:
                out.append(
                    Finding(
                        check=self.name,
                        code=CODE_MISSING_GOVERNS,
                        severity=Severity.error,
                        message="the record's `governs:` names nothing it decides about",
                        path=node.path,
                        doc_id=node.id,
                        suggestion=(
                            "list under `governs:` the files, parts of files, components, checks "
                            "and settings the record decides about"
                        ),
                    )
                )
            for failed in governs.unresolved:
                out.append(
                    Finding(
                        check=self.name,
                        code=CODE_UNRESOLVED_GOVERNS,
                        severity=Severity.error,
                        message=f"governs entry '{failed.entry}' {failed.why}",
                        path=node.path,
                        doc_id=node.id,
                        line=entry_line(graph.repo_root / node.path, "governs", failed.entry),
                        suggestion=failed.suggestion,
                    )
                )
        return out
