"""PhantomLayerCheck — directories that have only INDEX.md and no content docs.

A hollow directory is navigation rot: an INDEX that promises a section but
points at nothing. A content doc anywhere beneath the directory, in a subfolder at any
depth, is content. The code is one a draft is excused: a `status: draft` INDEX marks a
layer still under construction, so the pipeline reports the finding there as a warning that
fails no run. A hollow layer whose
INDEX claims `stable` asserts a finished section that has no content, and is an error.
"""

from __future__ import annotations

from pathlib import Path
from typing import ClassVar

from irminsul.checks.base import Finding, FindingClass, Severity
from irminsul.config import docs_root_prefix
from irminsul.docgraph import DocGraph

CODE_HOLLOW_LAYER = "phantom-layer/hollow-layer"


class PhantomLayerCheck:
    name: ClassVar[str] = "phantom-layer"
    default_severity: ClassVar[Severity] = Severity.warning
    explanations: ClassVar[dict[str, str]] = {
        CODE_HOLLOW_LAYER: (
            "A directory has only INDEX.md and no content docs, beside it or in any folder "
            "beneath it. Add content docs, or delete the INDEX.md if the layer does not need "
            "one: a doc directly in a layer's folder needs none. While the "
            "INDEX is a draft the layer is still under construction, and this is a warning "
            "that fails no run."
        ),
    }
    classes: ClassVar[dict[str, FindingClass]] = {CODE_HOLLOW_LAYER: FindingClass.certain}
    drafts_exempt: ClassVar[frozenset[str]] = frozenset({CODE_HOLLOW_LAYER})

    def run(self, graph: DocGraph) -> list[Finding]:
        if graph.config is None:
            return []

        # The graph's own view of the docs, so a `docs_root` spelled "/docs" or "docs/" names
        # the same folder here as it did when the graph was walked. A doc that failed to parse
        # still counts as content: `frontmatter` reports it, and its folder is not hollow.
        doc_paths = [
            *graph.by_path,
            *graph.missing_frontmatter,
            *(failure.path for failure in graph.parse_failures),
        ]
        docs_root = Path(docs_root_prefix(graph.config))
        indexed: set[Path] = set()
        content_dirs: set[Path] = set()
        for path in doc_paths:
            if path.parent == docs_root:
                continue
            (indexed if path.name == "INDEX.md" else content_dirs).add(path.parent)

        out: list[Finding] = []
        for directory in sorted(indexed):
            if any(directory == folder or directory in folder.parents for folder in content_dirs):
                continue
            rel = directory.as_posix()
            out.append(
                Finding(
                    check=self.name,
                    code=CODE_HOLLOW_LAYER,
                    severity=Severity.error,
                    message=f"phantom layer: '{rel}' has only INDEX.md and no content docs",
                    path=Path(rel + "/INDEX.md"),
                    suggestion=(
                        "add content docs, or delete the INDEX.md if the layer does not need "
                        "one and unlink it from the docs that name it"
                    ),
                )
            )

        return out
