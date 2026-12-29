"""ADR body-structure invariants, and what a record's `governs:` names.

A shape check, not a lifecycle engine: lifecycle state lives in structured frontmatter,
and the body's `## Status` is a human summary, so it is never interpreted here.

A record may close with `## Changes`, one dated item for each edit of its Decision. Its shape
is judged here from the tree alone; whether a change kept the items its base held is
`diff-integrity`'s.
"""

from __future__ import annotations

from collections.abc import Iterator
from itertools import pairwise
from typing import ClassVar

from irminsul.checks.base import (
    Finding,
    FindingClass,
    Severity,
    carries_certain_findings,
    excerpt,
)
from irminsul.checks.sections import CHANGES_SLUG, RequiredSection, changes_items, section_gaps
from irminsul.docgraph import DocGraph, DocNode, is_decision, is_implemented_rfc
from irminsul.frontmatter import entry_line
from irminsul.markdown_layout import Layout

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
CODE_MALFORMED_CHANGES = "adr-structure/malformed-changes"
CODE_MISSING_GOVERNS = "adr-structure/missing-governs"
CODE_UNRESOLVED_GOVERNS = "adr-structure/unresolved-governs"
CODE_MISPLACED_GOVERNS = "adr-structure/misplaced-governs"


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
        CODE_MALFORMED_CHANGES: (
            "A decision record's `## Changes` is not its last `##` section, holds something "
            "other than list items that each open with a `YYYY-MM-DD:` date and say something "
            "after it, or lists its dates out of order. The section is a log of the edits to the "
            "Decision: one item for each, oldest first, such as `- 2026-11-02: What changed.` "
            "Give the item its date or its words, move it to its place in the order, or move what "
            "is not an item to another section."
        ),
        CODE_MISSING_GOVERNS: (
            "A decision record names nothing it decides about: its `governs:` is absent, empty, "
            "or emptied by its own `!` entries. Without that list no check can tell that a second "
            "record decides about the same code. List the files, parts of files, components, checks and settings its Decision "
            "decides about; a principle with no code of its own belongs in the foundation layer."
        ),
        CODE_UNRESOLVED_GOVERNS: (
            "An entry of a decision record's `governs:` names nothing in this repository: a path "
            "or glob that matches no file, a part its file does not define, a doc id or a check "
            "that does not exist, or a dotted name the config schema does not declare. The code "
            "may have moved, so look for it before removing the entry."
        ),
        CODE_MISPLACED_GOVERNS: (
            "A doc that is not a decision record has a `governs:` list, which has no effect "
            "there: `irminsul context` lists the entries of decision records alone, and so does "
            "`uniqueness/duplicate-governance`. Move the entries to the decision record that "
            "decides about them, move the doc into the decisions folder when it is such a record, "
            "or remove the list. A doc names the files it covers under `describes:`. A deprecated "
            "or removed doc is not asked, and neither is an implemented RFC, since it is sealed."
        ),
    }
    classes: ClassVar[dict[str, FindingClass]] = {
        CODE_MISSING_SECTION: FindingClass.certain,
        CODE_DUPLICATE_SECTION: FindingClass.certain,
        CODE_EMPTY_DECISION: FindingClass.certain,
        CODE_MALFORMED_CHANGES: FindingClass.certain,
        CODE_MISSING_GOVERNS: FindingClass.certain,
        CODE_UNRESOLVED_GOVERNS: FindingClass.certain,
        CODE_MISPLACED_GOVERNS: FindingClass.certain,
    }
    drafts_exempt: ClassVar[frozenset[str]] = frozenset(
        {CODE_MISSING_SECTION, CODE_EMPTY_DECISION, CODE_MISSING_GOVERNS}
    )

    def run(self, graph: DocGraph) -> list[Finding]:
        out: list[Finding] = []
        for node in graph.nodes.values():
            if not is_decision(node, graph.config):
                out.extend(self._misplaced_governs(graph, node))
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
            for body_line, message, suggestion in _changes_faults(node.layout):
                out.append(
                    Finding(
                        check=self.name,
                        code=CODE_MALFORMED_CHANGES,
                        severity=Severity.error,
                        message=message,
                        path=node.path,
                        doc_id=node.id,
                        line=node.file_line(body_line),
                        suggestion=suggestion,
                    )
                )
        out.extend(self._governs_findings(graph))
        return out

    def _misplaced_governs(self, graph: DocGraph, node: DocNode) -> list[Finding]:
        entries = node.frontmatter.governs
        if (
            not entries
            or graph.repo_root is None
            or not carries_certain_findings(node)
            or is_implemented_rfc(node, graph.config)
        ):
            return []
        return [
            Finding(
                check=self.name,
                code=CODE_MISPLACED_GOVERNS,
                severity=Severity.error,
                message="this doc is not a decision record, so its `governs:` has no effect",
                path=node.path,
                doc_id=node.id,
                line=entry_line(graph.repo_root / node.path, "governs", entries[0]),
                suggestion=(
                    "move the entries to the decision record that decides about them, move the "
                    "doc into the decisions folder when it is such a record, or remove the list"
                ),
            )
        ]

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


def _changes_faults(layout: Layout) -> Iterator[tuple[int, str, str]]:
    """What is wrong with the shape of a record's `## Changes`: the body line of each fault,
    its message and its suggestion. A record without the section has none."""
    sections = layout.sections_named(CHANGES_SLUG)
    if not sections:
        return
    last = [heading for heading in layout.section_headings if heading.level == 2][-1]
    if sections[0].heading is not last:
        yield (
            sections[0].heading.line,
            f"ADR has a '## {last.text}' section after its '## Changes', which closes a record",
            "make one '## Changes' the last section of the record",
        )
    items = changes_items(layout)
    held = {line for item in items for line in range(item.first, item.last + 1)}
    loose = [
        line
        for section in sections
        for line in range(section.first, section.last + 1)
        if layout.lines[line - 1].strip() and line not in held
    ]
    for line in loose:
        if line - 1 not in loose:
            yield (
                line,
                "ADR's '## Changes' holds something that is no list item: "
                f'"{excerpt(layout.lines[line - 1].split())}"',
                "write it as an item, `- YYYY-MM-DD: what changed`, or move it to another section",
            )
    for item in items:
        if item.date is None:
            yield (
                item.first,
                "ADR's '## Changes' has an item that opens with no `YYYY-MM-DD:` date: "
                f'"{excerpt(item.text.split())}"',
                "open the item with the day of the change and a colon, `- YYYY-MM-DD: ...`",
            )
        elif item.blank:
            yield (
                item.first,
                "ADR's '## Changes' has an item that says nothing after its date: "
                f'"{excerpt(item.text.split())}"',
                "say after the date what changed in the Decision, `- YYYY-MM-DD: what changed`",
            )
    dated = [(item, item.date) for item in items if item.date is not None]
    for (_, before), (item, day) in pairwise(dated):
        if day < before:
            yield (
                item.first,
                f"ADR's '## Changes' lists an item of {day} after one of {before}: "
                f'"{excerpt(item.text.split())}"',
                "order the items by date, oldest first",
            )
