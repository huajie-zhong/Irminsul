"""DuplicateBlockCheck — a paragraph or list item repeated within one doc or copied into another."""

from __future__ import annotations

import re
from typing import ClassVar

from irminsul.checks.base import Answer, Finding, FindingClass, Severity
from irminsul.checks.code_spans import is_live_doc
from irminsul.docgraph import DocGraph, DocNode
from irminsul.markdown_layout import Layout

_LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_MIN_CHARS = 80

CODE_REPEATED_BLOCK = "duplicate-block/repeated-block"
CODE_COPIED_BLOCK = "duplicate-block/copied-block"


def _scenario_lines(graph: DocGraph, node: DocNode) -> frozenset[int]:
    section = graph.requirements.get(node.id)
    if section is None:
        return frozenset()
    return frozenset(s.line for r in section.requirements for s in r.scenarios)


def _blocks(layout: Layout, scenarios: frozenset[int] = frozenset()) -> list[tuple[int, str]]:
    """The paragraphs and list items of a body with their starting lines, numbered as the
    parse does, so a line ends at a line feed or a carriage return and nowhere else, leaving
    out the lines CommonMark reads as a fenced or an indented code block;
    everything under a scenario heading, whose line is in `scenarios`, up to the next heading
    is one block, because a scenario's WHEN and THEN items say one thing and scenarios of a
    requirement often share an outcome."""
    blocks: list[tuple[int, str]] = []
    start: int | None = None
    lines: list[str] = []
    in_scenario = False

    def flush() -> None:
        nonlocal start, lines
        if start is not None and lines:
            blocks.append((start, " ".join(" ".join(lines).split())))
        start, lines = None, []

    for lineno, line in enumerate(layout.lines, start=1):
        if layout.is_code(lineno):
            flush()
            continue
        if line.lstrip().startswith("#"):
            flush()
            in_scenario = lineno in scenarios
            continue
        if not line.strip():
            if not in_scenario:
                flush()
            continue
        if _LIST_ITEM_RE.match(line) and not in_scenario:
            flush()
            start, lines = lineno, [_LIST_ITEM_RE.sub("", line, count=1)]
            continue
        if start is None:
            start = lineno
        lines.append(line)
    flush()
    return blocks


class DuplicateBlockCheck:
    name: ClassVar[str] = "duplicate-block"
    explanations: ClassVar[dict[str, str]] = {
        CODE_REPEATED_BLOCK: (
            f"A paragraph or list item of at least {_MIN_CHARS} characters appears more "
            "than once in the same doc; a scenario's WHEN and THEN items together count as "
            "one block, so scenarios that share an outcome are not repeats. One copy is "
            "usually a merge or edit leftover, and the two will drift apart. Delete the repeat."
        ),
        CODE_COPIED_BLOCK: (
            f"A paragraph or list item of at least {_MIN_CHARS} characters in a live doc "
            "appears verbatim in another live doc. Each fact has one owner; keep it there "
            "and link to it from the other doc."
        ),
    }
    classes: ClassVar[dict[str, FindingClass]] = {
        CODE_REPEATED_BLOCK: FindingClass.certain,
        CODE_COPIED_BLOCK: FindingClass.hint,
    }
    answers: ClassVar[dict[str, Answer]] = {
        CODE_COPIED_BLOCK: Answer.line(
            "a block that must read the same in both docs keeps a reasoned ignore comment on its "
            "line"
        ),
    }

    def run(self, graph: DocGraph) -> list[Finding]:
        out: list[Finding] = []
        for node in graph.nodes.values():
            out.extend(self._repeats(graph, node))
        out.extend(self._copies(graph))
        return out

    def _copies(self, graph: DocGraph) -> list[Finding]:
        owners: dict[str, tuple[DocNode, int]] = {}
        out: list[Finding] = []
        live = [n for n in graph.nodes.values() if is_live_doc(n, graph.config)]
        for node in sorted(live, key=lambda n: n.path.as_posix()):
            seen_here: set[str] = set()
            for body_line, text in _blocks(node.layout, _scenario_lines(graph, node)):
                if len(text) < _MIN_CHARS or text in seen_here:
                    continue
                seen_here.add(text)
                owner = owners.get(text)
                if owner is None:
                    owners[text] = (node, body_line)
                    continue
                owner_node, owner_line = owner
                where = f"{owner_node.path.as_posix()}:{owner_node.file_line(owner_line)}"
                out.append(
                    Finding(
                        check=self.name,
                        code=CODE_COPIED_BLOCK,
                        severity=Severity.warning,
                        message=f"block copies the one at {where} verbatim",
                        path=node.path,
                        doc_id=node.id,
                        line=node.file_line(body_line),
                        suggestion=f"keep the block in one doc and link to {where}",
                        data={"first": where},
                    )
                )
        return out

    def _repeats(self, graph: DocGraph, node: DocNode) -> list[Finding]:
        first_seen: dict[str, int] = {}
        out: list[Finding] = []
        for body_line, text in _blocks(node.layout, _scenario_lines(graph, node)):
            if len(text) < _MIN_CHARS:
                continue
            if text not in first_seen:
                first_seen[text] = body_line
                continue
            first_line = node.file_line(first_seen[text])
            out.append(
                Finding(
                    check=self.name,
                    code=CODE_REPEATED_BLOCK,
                    severity=Severity.error,
                    message=f"block repeats the one at line {first_line} verbatim",
                    path=node.path,
                    doc_id=node.id,
                    line=node.file_line(body_line),
                    suggestion="Delete the repeated block",
                    data={"first_line": str(first_line)},
                )
            )
        return out
