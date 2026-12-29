"""`change transition`: apply a human-authorized decision.

Acceptance and rejection are human decisions; this module only validates that
the transition is mechanically legal and plans every coupled edit for one
confirmed run — `rfc_state`, `status: stable`, `resolved_by`, an empty
`required_updates`, the terminal scaffolding section and, on acceptance, a dated item in the
decision record's `## Changes` — reusing the dry-run/confirm contract of `irminsul fix`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from irminsul.change.finalize import append_to_section, relative_link
from irminsul.change.gate import Issue, step_gate
from irminsul.change.report import ChangeError, find_rfc_node
from irminsul.checks.acknowledgement import trailer_text
from irminsul.checks.base import Fix
from irminsul.checks.diff_integrity import CODE_DECISION_REWRITTEN
from irminsul.checks.rfc_follow_through import section_fixes, stable_status_fixes
from irminsul.clock import today
from irminsul.config import IrminsulConfig
from irminsul.docgraph import DocGraph, DocNode
from irminsul.frontmatter import (
    RFC_DECIDED_STATES,
    RFC_STATE_TRANSITIONS,
    RequiredUpdateEntry,
    RfcStateEnum,
    entry_shape,
)
from irminsul.frontmatter_edit import setter
from irminsul.governs import governing, overlaps, resolve_governs


@dataclass(frozen=True)
class TransitionPlan:
    change: str
    path: Path
    current_state: str
    target_state: str
    blockers: tuple[Issue, ...]
    fixes: tuple[Fix, ...]
    notes: tuple[str, ...] = ()
    next_steps: tuple[str, ...] = ()


def plan_transition(
    graph: DocGraph,
    config: IrminsulConfig,
    change: str,
    target: str,
    *,
    resolved_by: str | None = None,
) -> TransitionPlan:
    try:
        target_state = RfcStateEnum(target)
    except ValueError:
        raise ChangeError(
            f"unknown target state '{target}'; expected accepted or rejected"
        ) from None
    if target_state not in RFC_DECIDED_STATES:
        raise ChangeError(
            "change transition applies human decisions only (accepted or rejected); "
            "`implemented` is written exclusively by `change finalize`"
        )

    node = find_rfc_node(graph, config, change)
    fm = node.frontmatter
    assert fm.rfc_state is not None

    blockers: list[Issue] = []
    notes: list[str] = []
    rfc_path = node.path.as_posix()

    if target_state not in RFC_STATE_TRANSITIONS.get(fm.rfc_state, frozenset()):
        blockers.append(
            Issue(
                code="invalid-transition",
                message=(
                    f"cannot transition {fm.rfc_state.value} -> {target_state.value}; "
                    f"valid next states: "
                    f"{', '.join(sorted(s.value for s in RFC_STATE_TRANSITIONS[fm.rfc_state])) or '(none)'}"
                ),
                path=rfc_path,
            )
        )

    effective_resolved_by = resolved_by or fm.resolved_by
    if target_state == RfcStateEnum.rejected and resolved_by:
        blockers.append(
            Issue(
                code="unsupported-resolved-by",
                message=(
                    "--resolved-by applies to acceptance only; a rejection records its "
                    "rationale in the RFC body"
                ),
                path=rfc_path,
                suggestion="drop --resolved-by, or transition to accepted instead",
            )
        )
    blockers.extend(
        step_gate(graph, node, target_state, None, resolved_by=effective_resolved_by).issues
    )

    fixes: list[Fix] = []
    next_steps: list[str] = []
    if not blockers:
        fixes.append(_set_fix(node, "rfc_state", target_state.value))
        fixes.extend(stable_status_fixes(node))
        if target_state == RfcStateEnum.accepted:
            if resolved_by and resolved_by != fm.resolved_by:
                fixes.append(_set_fix(node, "resolved_by", resolved_by))
            if fm.required_updates is None:
                fixes.append(_set_fix(node, "required_updates", [], "add required_updates: []"))
                notes.append(
                    "required_updates starts empty; list each downstream doc as a mapping with "
                    f"the keys {entry_shape(RequiredUpdateEntry)}"
                )
        fixes.extend(section_fixes(graph, node, target_state))
        record = graph.doc_at(effective_resolved_by) if effective_resolved_by else None
        if target_state == RfcStateEnum.accepted and record is not None:
            fixes.extend(_changes_fixes(graph, record, node))
            notes.extend(_outside_what_it_governs(graph, record, node))
            next_steps.append(_decision_step(record))

    return TransitionPlan(
        change=node.id,
        path=node.path,
        current_state=fm.rfc_state.value,
        target_state=target_state.value,
        blockers=tuple(blockers),
        fixes=tuple(fixes),
        notes=tuple(notes),
        next_steps=tuple(next_steps),
    )


def _changes_fixes(graph: DocGraph, record: DocNode, rfc: DocNode) -> list[Fix]:
    """The dated item `record` gains for `rfc`, or nothing when it already holds it."""
    title = re.sub(r"([\\\[\]])", r"\\\1", " ".join(rfc.frontmatter.title.split()))
    link = relative_link(record.path, rfc.path)
    accepted = f": Accepted [{title}]({link})."
    if accepted in record.body:
        return []
    item = f"- {today(graph.now).isoformat()}{accepted}"
    return [
        Fix(
            path=record.path,
            description=f"add a `## Changes` item in {record.path.as_posix()}",
            apply=lambda text: append_to_section(text, "Changes", item),
            requires_confirm=True,
        )
    ]


def _decision_step(record: DocNode) -> str:
    """What is left to the author of an acceptance, with the trailer for the edit."""
    where = record.path.as_posix()
    return (
        f"write what is now decided into the `## Decision` of {where}, in the same change, and "
        "close that commit's message with:\n"
        f"  {trailer_text(CODE_DECISION_REWRITTEN, where)}"
    )


def _outside_what_it_governs(graph: DocGraph, record: DocNode, rfc: DocNode) -> list[str]:
    """A note when the components the RFC affects describe files and `record` governs none
    of them."""
    affects = rfc.frontmatter.affects or []
    described = resolve_governs(graph, [f"component:{component}" for component in affects])
    own = next(governs for node, governs in graph.governs if node.path == record.path)
    if not described.items or overlaps(own, described):
        return []
    others = ", ".join(node.path.as_posix() for node, _ in governing(graph, described))
    return [
        f"{record.path.as_posix()} governs no file of the components the RFC affects "
        f"({', '.join(affects)}); "
        + (f"these records do: {others}" if others else "no record does")
    ]


def _set_fix(node: DocNode, key: str, value: object, description: str | None = None) -> Fix:
    return Fix(
        path=node.path,
        description=f"{description or f'set {key}: {value}'} in {node.path.as_posix()}",
        apply=setter(key, value),
        requires_confirm=True,
    )
