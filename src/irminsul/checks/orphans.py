"""OrphansCheck — docs that nothing links to or claims as a sibling.

Strong (`depends_on`), weak (markdown body links), and structural (folder
co-location with an INDEX.md) inbound references all count, and so does a doc's own
`resolved_by` naming a doc: an RFC is placed by the decision record that resolved it even
when that record does not link back. A doc directly in a layer's configured folder is placed
by the folder, with an INDEX.md beside it or without one. INDEX.md docs are
exempt because they're navigation; ADRs are exempt because they're append-only
and routinely orphaned (linked from PRs and future ADRs, not always from
existing docs).
"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from irminsul.checks.base import Finding, FindingClass, Severity
from irminsul.config import IrminsulConfig, layer_of, layer_prefix
from irminsul.docgraph import DocGraph, is_decision

CODE_ORPHAN_DOC = "orphans/orphan-doc"


def _directly_in_a_layers_folder(config: IrminsulConfig, path: Path) -> bool:
    layer = layer_of(config, path)
    return layer is not None and path.parent.as_posix() == layer_prefix(config, layer)


class OrphansCheck:
    name: ClassVar[str] = "orphans"
    default_severity: ClassVar[Severity] = Severity.warning
    explanations: ClassVar[dict[str, str]] = {
        CODE_ORPHAN_DOC: (
            "No doc links to or names this doc, no INDEX.md sits beside it, its own "
            "`resolved_by` names no doc, and it is not directly in a layer's folder. Add a link "
            "from a parent doc, put the file directly in its layer's folder, or put it in a "
            "folder with an INDEX.md. Delete it only when what it "
            "documents is gone; an unreachable doc is usually a missing link, not a "
            "doc nobody needs."
        ),
    }
    classes: ClassVar[dict[str, FindingClass]] = {
        CODE_ORPHAN_DOC: FindingClass.certain,
    }

    def run(self, graph: DocGraph) -> list[Finding]:
        # Folders that have an INDEX.md auto-own their direct siblings.
        indexed_folders: set[Path] = set()
        for node in graph.nodes.values():
            if node.path.name == "INDEX.md":
                indexed_folders.add(node.path.parent)

        config = graph.config or IrminsulConfig()
        out: list[Finding] = []
        for node in graph.nodes.values():
            if node.path.name == "INDEX.md":
                continue
            if is_decision(node, graph.config):
                continue

            inbound: set[str] = set()
            inbound |= graph.inbound_strong.get(node.id, set())
            inbound |= graph.inbound_weak.get(node.id, set())
            if node.path.parent in indexed_folders:
                continue
            if _directly_in_a_layers_folder(config, node.path):
                continue
            if inbound:
                continue
            resolved_by = node.frontmatter.resolved_by
            if resolved_by is not None and graph.doc_at(resolved_by) is not None:
                continue

            out.append(
                Finding(
                    check=self.name,
                    code=CODE_ORPHAN_DOC,
                    severity=Severity.error,
                    message=f"orphan: no doc links to or claims '{node.id}'",
                    path=node.path,
                    doc_id=node.id,
                    suggestion=(
                        "add a link from a parent doc, put this file directly in its layer's "
                        "folder or in a folder that has an INDEX.md; delete it only if what it "
                        "documents is gone"
                    ),
                )
            )

        return out
