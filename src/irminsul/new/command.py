"""`irminsul new` — scaffold a new doc atom from a template."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Literal

from irminsul.checks.agents_manifest import AgentsManifestCheck
from irminsul.checks.pipeline import select_checks
from irminsul.checks.uniqueness import claims_for
from irminsul.config import IrminsulConfig, layer_dir
from irminsul.docgraph import build_graph, is_decision
from irminsul.errors import UserError
from irminsul.fix import FixResult, apply_fixes, fixes_of
from irminsul.governs import give_up, overlaps, resolve_governs, stable_records
from irminsul.templating import environment

if TYPE_CHECKING:
    from irminsul.docgraph import DocGraph

Kind = Literal["adr", "component", "rfc"]

_TEMPLATES_DIR = Path(__file__).parent / "templates"


@dataclass(frozen=True)
class NewSpec:
    kind: Kind
    title: str
    extra: dict[str, Any]


_MAX_SLUG = 64


def _slugify(title: str) -> str:
    """An ASCII file-name slug, so links to it need no percent-encoding."""
    slug = title.lower()
    slug = re.sub(r"[^a-z0-9\s_-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug.strip())
    slug = re.sub(r"-{2,}", "-", slug).strip("-")
    if len(slug) > _MAX_SLUG:
        slug = slug[:_MAX_SLUG].rsplit("-", 1)[0]
    return slug


def resolve_destination(repo_root: Path, spec: NewSpec, config: IrminsulConfig) -> Path:
    """Where `spec` is written: its layer's folder, named by the slug of its title with no
    number. A title with no ASCII letters or digits is a usage error."""
    slug = _slugify(spec.title)
    if not slug:
        # Guarding the derived stem instead would let this through: a file named `.md` has
        # `.md` as its stem, which is truthy, so a title of only punctuation or of
        # characters outside ASCII would write a dot-file no directory listing shows.
        raise UserError(f"title {spec.title!r} has no ASCII letters or digits to name the file")
    if f"{slug}.md".lower() == "index.md":
        # A layer's INDEX.md is structural, and on a case-insensitive filesystem
        # `index.md` *is* it — so `new component "Index" --force` would overwrite the
        # layer index, take its links with it, and report creating a path that then does
        # not exist.
        raise UserError(
            f"title {spec.title!r} would take the layer's INDEX.md; "
            "edit that file directly, or choose another title"
        )
    if spec.kind == "adr":
        decisions = layer_dir(repo_root, config, "decisions")
        return decisions / f"{slug}.md"
    if spec.kind == "component":
        return layer_dir(repo_root, config, "components") / f"{slug}.md"
    if spec.kind == "rfc":
        rfcs = layer_dir(repo_root, config, "rfcs")
        return rfcs / f"{slug}.md"
    raise ValueError(f"unknown kind: {spec.kind}")


def resolve_id(destination: Path) -> str:
    return destination.stem


def normalize_claim_path(repo_root: Path, raw: str) -> str:
    """Normalize a user-supplied claim path to repo-relative POSIX form.

    Accepts forward- or back-slashed relative paths and absolute paths inside
    the repo. The path is not required to exist — callers decide whether to
    warn about that.
    """
    candidate = Path(raw)
    if candidate.is_absolute():
        try:
            rel = candidate.resolve().relative_to(repo_root.resolve())
        except ValueError:
            rel = candidate
        return PurePosixPath(*rel.parts).as_posix()
    return PurePosixPath(raw.replace("\\", "/")).as_posix()


def current_owners(graph: DocGraph, patterns: list[str]) -> dict[str, list[str]]:
    """Docs that own a file these patterns match today, by doc id, with the files."""
    if not patterns:
        return {}
    out: dict[str, list[str]] = {}
    for display in claims_for([(None, patterns)], (display for _, display in graph.source.files)):
        for node, _ in graph.claims.get(display, []):
            out.setdefault(node.id, []).append(display)
    return {doc: sorted(found) for doc, found in sorted(out.items())}


@dataclass(frozen=True)
class Covering:
    """A stable record that covers an entry the new record asks for."""

    record: str
    path: str
    shown: tuple[str, ...]
    """What it covers of what was asked for."""
    edits: tuple[str, ...]
    """What to write in its `governs:` to leave that to the new record."""


def records_covering(
    graph: DocGraph, destination: Path, entries: list[str], split_from: list[str]
) -> list[Covering]:
    """The stable records that cover any of `entries`, by path, other than the one at
    `destination`. An entry that names nothing is refused, so a new record starts resolved,
    and so is an id in `split_from` that is no decision record's."""
    assert graph.repo_root is not None
    for record in split_from:
        node = graph.nodes.get(record)
        if node is None or not is_decision(node, graph.config):
            raise UserError(f"--split-from: no decision record with id {record}")
    wanted = resolve_governs(graph, entries)
    if wanted.unresolved:
        failed = wanted.unresolved[0]
        raise UserError(f"--governs: '{failed.entry}' {failed.why}; {failed.suggestion}")
    return [
        Covering(
            node.id,
            node.path.as_posix(),
            tuple(overlap.item.shown for overlap in met),
            tuple(dict.fromkeys(give_up(o.first, o.second, o.item, own, wanted) for o in met)),
        )
        for node, own in stable_records(graph)
        if (met := overlaps(own, wanted))
        and (graph.repo_root / node.path).resolve() != destination.resolve()
    ]


def split_links(
    graph: DocGraph, repo_root: Path, config: IrminsulConfig, spec: NewSpec, doc_ids: list[str]
) -> list[dict[str, str]]:
    """Title and relative link, from the new doc, of each doc it is split from."""
    import os

    dest_dir = resolve_destination(repo_root, spec, config).parent
    out: list[dict[str, str]] = []
    for doc_id in doc_ids:
        node = graph.nodes.get(doc_id)
        if node is None:
            raise UserError(f"--split-from: no doc with id {doc_id}")
        link = os.path.relpath(repo_root / node.path, dest_dir).replace("\\", "/")
        out.append({"title": node.frontmatter.title, "link": link})
    return out


def write_new(
    repo_root: Path,
    spec: NewSpec,
    config: IrminsulConfig,
    *,
    force: bool = False,
) -> Path:
    """Write the doc for `spec` and return its path.

    Two branches that pick one name collide on one path, so an existing file is refused
    unless `force`, and a slug another doc already uses as its id is refused outright.
    """
    dest = resolve_destination(repo_root, spec, config)
    if dest.exists() and not force:
        raise FileExistsError(dest)

    doc_id = resolve_id(dest)

    existing = build_graph(repo_root, config).nodes.get(doc_id)
    if existing is not None and (repo_root / existing.path).resolve() != dest.resolve():
        raise FileExistsError(f"doc id '{doc_id}' is already used by {existing.path.as_posix()}")
    tmpl = environment(_TEMPLATES_DIR).get_template(f"{spec.kind}.md.j2")
    content = tmpl.render(
        id=doc_id,
        title=spec.title,
        **spec.extra,
    )

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8", newline="\n")
    return dest


def refresh_manifest(repo_root: Path, config: IrminsulConfig) -> FixResult:
    """Rewrite the manifest's generated section as `irminsul fix` does, so a doc just
    written is in the map the `agents-manifest` check compares.

    The fix is the one `agents-manifest` gives for a drifted section. Where `fix` would
    scaffold a missing manifest, or give no fix for one whose markers do not parse or
    that cannot be read, this writes nothing. And like `fix`, it does nothing unless the
    check is enabled.
    """
    if AgentsManifestCheck.name not in select_checks(config):
        return FixResult()
    graph = build_graph(repo_root, config)
    fixes = [fix for fix in fixes_of(graph, [AgentsManifestCheck.name]) if not fix.creates]
    return apply_fixes(repo_root, fixes, dry_run=False)
