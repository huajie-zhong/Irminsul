"""ParentChildCheck — an INDEX.md stays navigation.

An INDEX.md auto-owns every sibling `.md` file in its folder. No explicit
`children:` declaration is required or supported, and an INDEX need not link
its siblings: the agent manifest lists every doc.

A body over `length_warning_lines` (default 300) gets a warning, since INDEX is
meant to be navigation, not exposition.
"""

from __future__ import annotations

from typing import ClassVar

from irminsul.checks.base import Answer, Finding, FindingClass, Severity
from irminsul.docgraph import DocGraph

CODE_INDEX_TOO_LONG = "parent-child/index-too-long"


class ParentChildCheck:
    name: ClassVar[str] = "parent-child"
    explanations: ClassVar[dict[str, str]] = {
        CODE_INDEX_TOO_LONG: (
            "An INDEX.md body exceeds the configured line threshold. INDEX is meant to "
            "be navigation, not exposition — move long-form content into a sibling doc. "
            "It is reported on the line of the INDEX's first heading, or on the first line "
            "of a body that has none."
        ),
    }
    classes: ClassVar[dict[str, FindingClass]] = {
        CODE_INDEX_TOO_LONG: FindingClass.hint,
    }
    answers: ClassVar[dict[str, Answer]] = {
        CODE_INDEX_TOO_LONG: Answer.line(
            "an index that needs its length keeps a reasoned ignore comment on the line of its "
            "first heading"
        ),
    }

    def run(self, graph: DocGraph) -> list[Finding]:
        if graph.config is None:
            return []

        length_threshold = graph.config.checks.parent_child.length_warning_lines

        out: list[Finding] = []

        for index_node in graph.nodes.values():
            if index_node.path.name != "INDEX.md":
                continue

            line_count = len(index_node.body.splitlines())
            if line_count > length_threshold:
                headings = graph.headings.get(index_node.id, [])
                out.append(
                    Finding(
                        check=self.name,
                        code=CODE_INDEX_TOO_LONG,
                        severity=Severity.warning,
                        message=(
                            f"INDEX body is {line_count} lines (threshold "
                            f"{length_threshold}); INDEX should be navigation, "
                            "not exposition"
                        ),
                        path=index_node.path,
                        doc_id=index_node.id,
                        line=index_node.file_line(headings[0].line if headings else 1),
                        suggestion="move long-form content into a sibling doc",
                    )
                )

        return out
