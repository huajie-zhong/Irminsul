"""Derived change footprint: changed paths resolved to owning components.

The footprint is recomputed from a diff and the graph on every call — it is
never stored on the RFC. A changed source file belongs to the doc `resolve_claims`
names, the primitive behind `uniqueness` and `context --after-edit`. A changed test in
the source walk that an `owns_tests:` entry names belongs to the doc that lists it, and one that only a `describes:` claim covers
belongs to that doc: which component a change touched is a routing question, and a claim
answers it.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from irminsul.checks.globs import is_configured_source_path
from irminsul.checks.uniqueness import Claim, most_specific_claims, resolve_claims
from irminsul.config import docs_root_prefix
from irminsul.declared_tests import matching_paths
from irminsul.docgraph import DocGraph, DocNode, rfc_nodes
from irminsul.docgraph_index import Task
from irminsul.frontmatter import RfcStateEnum


@dataclass(frozen=True)
class Footprint:
    """Where a set of changed paths landed, in component terms."""

    changed_paths: tuple[str, ...]
    touched: dict[str, tuple[str, ...]] = field(default_factory=dict)
    """Component doc id -> changed source files it owns: a test an `owns_tests:` entry names,
    else the most-specific claim. A file is one of the source walk, or a configured source
    path no longer on disk."""
    unowned_source: tuple[str, ...] = ()
    """Changed source files no `owns_tests:` entry names and no doc claims, of the same two
    kinds as `touched`; finalization blocks on each as `unowned-change`."""
    changed_docs: tuple[str, ...] = ()
    changed_tests: dict[str, tuple[str, ...]] = field(default_factory=dict)
    """Component doc id -> changed files its recommended tests name.

    That a recommended test file changed. Not that it ran, not that it passed, and not
    that it covers what the change did — nothing in Irminsul executes a test."""


def file_owners(graph: DocGraph, display: str, claims: Sequence[Claim]) -> list[str]:
    """The ids of the component docs that own `display`: those whose `owns_tests:` entry
    names it, else the most specific of its `claims`."""
    return [node.id for node in graph.test_owners.owners.get(display, [])] or [
        node.id for node, _, _ in most_specific_claims(claims)
    ]


def touched_components(graph: DocGraph, changed_paths: frozenset[str]) -> Footprint:
    """Resolve `changed_paths` (repo-relative POSIX) to owning components.

    A deleted file is not on disk, so it cannot come from the source walk — it
    is resolved from its path alone. Removing a file is a change to the
    component that owned it, and an undeclared removal must surface as loudly as
    an undeclared edit.
    """
    assert graph.repo_root is not None and graph.config is not None
    repo_root, config = graph.repo_root, graph.config
    source_files = graph.source.files
    on_disk = {display for _, display in source_files}

    changed_source: list[tuple[Path, str]] = [
        (abs_path, display) for abs_path, display in source_files if display in changed_paths
    ]
    changed_source.extend(
        (repo_root / path, path)
        for path in sorted(changed_paths)
        if path not in on_disk and is_configured_source_path(repo_root, config, path)
    )
    claims_by_file = resolve_claims(graph, [display for _, display in changed_source])

    touched: dict[str, list[str]] = {}
    unowned: list[str] = []
    for _, display in changed_source:
        owner_ids = file_owners(graph, display, claims_by_file.get(display, []))
        if not owner_ids:
            unowned.append(display)
            continue
        for owner_id in owner_ids:
            touched.setdefault(owner_id, []).append(display)

    docs_root = docs_root_prefix(config)
    changed_docs = sorted(
        path for path in changed_paths if PurePosixPath(path).is_relative_to(docs_root)
    )

    changed_tests: dict[str, tuple[str, ...]] = {}
    for node in graph.nodes.values():
        hits = matching_paths(node.frontmatter.effective_recommended_tests, list(changed_paths))
        if hits:
            changed_tests[node.id] = tuple(hits)

    return Footprint(
        changed_paths=tuple(sorted(changed_paths)),
        touched={doc_id: tuple(sorted(files)) for doc_id, files in sorted(touched.items())},
        unowned_source=tuple(sorted(unowned)),
        changed_docs=tuple(changed_docs),
        changed_tests=changed_tests,
    )


OPEN_TASKS_REMINDER = "if this is its work, tick the task"


@dataclass(frozen=True)
class OpenTasks:
    """An accepted RFC that declares a component a change touched, and its open tasks."""

    rfc: DocNode
    tasks: tuple[Task, ...]

    @property
    def line(self) -> int:
        """The file line of the first open task."""
        return self.rfc.file_line(self.tasks[0].line)

    @property
    def summary(self) -> str:
        return "open tasks " + ", ".join(task.task_id for task in self.tasks)


def open_rfc_tasks(graph: DocGraph, changed_paths: Collection[str]) -> list[OpenTasks]:
    """The accepted RFCs the change may be the work of, in path order: each declares in
    `affects` a component that owns a source file among `changed_paths`, and has an open task.

    A task with no box counts as open beside boxed ones. An RFC with no box on any task is
    not tracked, so it is not listed. The list is a reminder read from the change and never
    a finding: nothing can tell whether the change is the RFC's work.
    """
    touched = set(touched_components(graph, frozenset(changed_paths)).touched)
    out: list[OpenTasks] = []
    for node in sorted(rfc_nodes(graph).values(), key=lambda node: node.path.as_posix()):
        section = graph.tasks.get(node.id)
        if (
            node.frontmatter.rfc_state is not RfcStateEnum.accepted
            or section is None
            or not section.tracked
            or not touched.intersection(node.frontmatter.affects or ())
        ):
            continue
        still_open = tuple(task for task in section.tasks if task.is_open)
        if still_open:
            out.append(OpenTasks(node, still_open))
    return out
