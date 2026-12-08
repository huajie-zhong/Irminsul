"""The seal of `diff-integrity` on the adoption record: what a change may do to the record
and to the files it excepts.

`DiffIntegrityPass` runs it among the pass's other seals and joins its codes into the
pass's tables. It reads the change through `judged_change` and imports nothing from
`diff_integrity`, so none of the pass's other seals is among the code this one runs.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Final

from irminsul.adoption import AdoptionRecord, parse_record
from irminsul.checks.base import Answer, Finding, FindingClass, Severity
from irminsul.checks.judged_change import JudgedChange, finding, frontmatter_of, repo_path
from irminsul.config import CONFIG_FILENAME, IrminsulConfig, docs_root_prefix
from irminsul.docgraph import DocGraph
from irminsul.git.changes import exists_at_ref, tracked_paths_at_ref
from irminsul.source_map import (
    ABSENT,
    AMBIGUOUS,
    EXTERNAL,
    Binding,
    SourceMap,
    build_source_map,
)
from irminsul.source_tree import SourceTree

if TYPE_CHECKING:
    from irminsul.git.reader import GitReader

CODE_ADOPTION_RECORD_GREW: Final = "diff-integrity/adoption-record-grew"
CODE_ADOPTION_DEBT_TOUCHED: Final = "diff-integrity/adoption-debt-touched"
CODE_ADOPTION_EXCEPTION_REVIVED: Final = "diff-integrity/adoption-exception-revived"
CODE_ADOPTION_DEBT_NOT_HISTORICAL: Final = "diff-integrity/adoption-debt-not-historical"
CODE_ADOPTION_RECORD_REMOVED: Final = "diff-integrity/adoption-record-removed"
CODE_ADOPTION_SOURCE_REBOUND: Final = "diff-integrity/adoption-source-rebound"
CODE_ADOPTION_BASE_UNREADABLE: Final = "diff-integrity/adoption-base-unreadable"
CODE_ADOPTION_DEBT_ALREADY_OWNED: Final = "diff-integrity/adoption-debt-already-owned"
CODE_ADOPTION_DEBT_NOT_MANAGED: Final = "diff-integrity/adoption-debt-not-managed"
CODE_ADOPTION_PIN_NOT_ON_REF: Final = "diff-integrity/adoption-pin-not-on-ref"

EXPLANATIONS: Final[Mapping[str, str]] = {
    CODE_ADOPTION_RECORD_GREW: (
        "The adoption record excepts a file it did not except at the base of the diff. "
        "That record is the finite list of files already unowned on the day this "
        "repository adopted Irminsul; a pull request that adds to it is excusing debt "
        "it just created. Give the file an owning doc instead. Only the change that "
        "creates the record may write entries into it."
    ),
    CODE_ADOPTION_SOURCE_REBOUND: (
        "The change moves the source revision an adoption record's entries are history "
        "at. That revision is the boundary: everything the source repository gained "
        "since would become pre-existing debt, which is the record growing without a "
        "line being added to it. Restore the recorded revision."
    ),
    CODE_ADOPTION_DEBT_ALREADY_OWNED: (
        "A first adoption record names a file that already has an owning doc. The exception "
        "buys nothing today and becomes live the day somebody removes that owner, which is "
        "a dormant exception rather than recorded history. Take the path out of the record; "
        "a documented file is not debt. Later changes are not judged this way, because a "
        "record that still names a file somebody has since documented is the ordinary "
        "state — nothing obliges anyone to run `irminsul adoption update`."
    ),
    CODE_ADOPTION_PIN_NOT_ON_REF: (
        "A first adoption record pins a source at a commit that the history the source "
        "declares does not contain. Anything committed off that history is not something "
        "the source repository's mainline ever had, so recording its files as pre-existing "
        "debt would except files nobody reviewed into that history — pushing a branch "
        "needs no review, and pinning it would be the whole of the attack. Pin a commit on "
        "the declared ref; `irminsul adoption init` picks the merge base of the source "
        "checkout and that ref, which is such a commit by construction.\n\n"
        "Naming a ref is not a claim that it is protected. This checks that the pin is "
        "contained in that ref's history; whether the branch is protected, and who "
        "reviewed what reached it, are repository settings and reviews outside this tool."
    ),
    CODE_ADOPTION_DEBT_NOT_MANAGED: (
        "A first adoption record names a path that no configured root produces, so it "
        "excepts nothing and nothing checks it — until a root is widened and it starts "
        "excepting a file nobody adopted. Remove the entry, or fix the path. This is not "
        "reported when a configured root is missing from the checkout: then which files "
        "exist is unknown, and `adoption-record/source-unverifiable` says so instead."
    ),
    CODE_ADOPTION_BASE_UNREADABLE: (
        "The adoption record holds entries and the `irminsul.toml` at the merge base does "
        "not load, so what counted as an owner there cannot be read. Ownership is a "
        "declaration plus the rule that accepts it, and half that rule is configuration — "
        "so judging the base by this change's configuration would decide whether an "
        "exception retired using rules the base never had. Repair the configuration at the "
        "base, or rebase onto a commit whose configuration loads."
    ),
    CODE_ADOPTION_RECORD_REMOVED: (
        "The change deletes an adoption record that still holds entries. That hands back "
        "the coarse covered-directory guess the record replaced, and lets the next change "
        "adopt from scratch. Retire the entries with `irminsul adoption update` until the record "
        "is empty."
    ),
    CODE_ADOPTION_DEBT_NOT_HISTORICAL: (
        "The first adoption record names a file that was not in the tree at the base of "
        "the diff, so this change both wrote the file and excused it as pre-existing "
        "debt. Document it, or land it separately from the adoption."
    ),
    CODE_ADOPTION_EXCEPTION_REVIVED: (
        "A file the adoption record names had an owning doc at the base of the diff, so "
        "its exception had already retired; this change takes that owner away and the "
        "record would hand the exception back. Keep an owner, or document the file "
        "somewhere else in this change."
    ),
    CODE_ADOPTION_DEBT_TOUCHED: (
        "This change edits a file the adoption record excepts. The exception covers "
        "pre-existing code nobody has gone back to; editing it means somebody has, so "
        "the same change gives it an owning doc and the exception retires. Add it to a "
        "doc's `describes:` (or `owns_tests:` for a test), or write one with "
        "`irminsul new component`."
    ),
}
CLASSES: Final[Mapping[str, FindingClass]] = {
    CODE_ADOPTION_RECORD_GREW: FindingClass.certain,
    CODE_ADOPTION_SOURCE_REBOUND: FindingClass.certain,
    CODE_ADOPTION_BASE_UNREADABLE: FindingClass.certain,
    CODE_ADOPTION_DEBT_ALREADY_OWNED: FindingClass.certain,
    CODE_ADOPTION_DEBT_NOT_MANAGED: FindingClass.certain,
    CODE_ADOPTION_PIN_NOT_ON_REF: FindingClass.certain,
    CODE_ADOPTION_RECORD_REMOVED: FindingClass.certain,
    CODE_ADOPTION_DEBT_NOT_HISTORICAL: FindingClass.certain,
    CODE_ADOPTION_EXCEPTION_REVIVED: FindingClass.certain,
    CODE_ADOPTION_DEBT_TOUCHED: FindingClass.certain,
}
ANSWERS: Final[Mapping[str, Answer]] = {
    CODE_ADOPTION_RECORD_REMOVED: Answer.trailer(
        "if the record should go, add this trailer and say why"
    ),
}


def run_adoption_seal(graph: DocGraph, judged: JudgedChange) -> list[Finding]:
    """What the change did to the adoption record, and to the files it excepts.

    `change.source_changed` is what a sibling source repository changed, in display
    spellings, and it reaches exactly one rule: touch-to-own over recorded debt. Every other
    seal of the pass judges this repository's own diff, and widening those would answer a
    question nobody asked — `co-change` across a repository boundary is its own open design,
    not a side effect of this field.
    """
    config = judged.config
    change = judged.change
    sides = judged.sides
    git, repo_root = sides.git, sides.repo_root
    changed, source_changed = change.changed, change.source_changed
    base_ref, base = change.base, change.merge_base
    before, after = sides.before, sides.after
    base_text, base_config = judged.base_text, judged.base_config
    sealing, ratchet = judged.sealing, judged.ratchet
    renamed_from = judged.renamed_from
    listed_before = judged.listed_before
    out: list[Finding] = []
    base_adoption = repo_path(ratchet.paths.adoption)
    head_adoption = repo_path(config.paths.adoption)
    walked = graph.source.files
    walked_displays = [display for _, display in walked]
    # The record covers tests too, and `test_roots` are not source roots, so the ordinary
    # walk does not reach a declared test tree at all. The record is built from both walks
    # (`adoption.py`); the seal has to ask about the same set or a recorded test would keep
    # an exception the record no longer justifies.
    already = {display for _, display in walked}
    managed = [
        *walked,
        *(pair for pair in graph.source.test_walk.files if pair[1] not in already),
    ]
    # Which of those this repository's own history can answer for. In the siblings layout a
    # display is relative to a source root in another repository, and asking this tree
    # whether it held that path at some ref is a question with no answer.
    in_this_repo = frozenset(
        display for source, display in managed if _relative_to(Path(source), repo_root) == display
    )

    # Answering the seal's questions costs a `git show` per document at the base, and a
    # repository that never adopted has no record for any of them to be about. So the
    # texts are read first and the rest is skipped when neither side holds a record.
    base_record, head_record = before(base_adoption), after(head_adoption)
    if base_record is not None or head_record is not None:
        base_parsed, head_parsed = (
            parse_record(text, tolerant=True) if text is not None else AdoptionRecord()
            for text in (base_record, head_record)
        )
        # Both docs roots, because a change may move the tree and the base's docs sit
        # under whichever one the base's own config named.
        base_docs = sorted(
            {
                path
                for folder in {docs_root_prefix(sealing), docs_root_prefix(config)}
                for path in listed_before(folder)
                if path.endswith(".md")
            }
        )
        base_tree = graph.source if sealing is config else SourceTree(repo_root, sealing)
        out.extend(
            _adoption_seal(
                repo_root,
                changed | source_changed,
                base_parsed,
                head_parsed,
                head_adoption,
                base_ref,
                base_path=base_adoption,
                removed=base_record is not None and head_record is None,
                adopting=exists_at_ref(git, repo_root, base, base_adoption) is False,
                owned=_owned_now(graph),
                owned_at_base=_owned_at_ref(
                    graph, walked_displays, base_docs, before, sealing, base_tree.test_displays
                ),
                # A recorded path the tree no longer holds excepts nothing, and its owner
                # at the base went away with the file rather than with this change's docs.
                present=frozenset(display for _, display in managed),
                at_base=tracked_paths_at_ref(git, repo_root, base),
                in_this_repo=in_this_repo,
                configured_roots=frozenset((*config.paths.source_roots, *config.paths.test_roots)),
                renamed_from=renamed_from,
                # Two snapshots, two resolutions. The base's bindings come from the base's
                # config and the base's record, so a change cannot alter what the base *meant*
                # by editing either. The checkout is the one input they share, because there is
                # one working tree and a sibling repository is cloned into it once.
                base_map=build_source_map(base_tree, base_parsed),
                head_map=graph.source_map,
                # Whether `sealing` really is the base's configuration or the fallback to this
                # change's own. A base that never had one is the adopting story and is decided
                # by `adopting`; a base that had one that will not load is the case where the
                # seal would otherwise judge the base by rules the base never had.
                base_rules_known=base_text is None or base_config is not None,
                # Anchoring is an adopting-time obligation, so it is computed only for the
                # change that writes the record. Afterwards the pin cannot move and entries
                # cannot be added, so the fact established here is preserved by the seal
                # rather than re-proved — which also means no later run needs the ref fetched.
                unanchored=(
                    _unanchored_pins(git, graph.source_map, head_parsed)
                    if exists_at_ref(git, repo_root, base, base_adoption) is False
                    else ()
                ),
                # Which of the changed paths the other repository deleted. Separated from the
                # merged set because the remedy for touching recorded debt is a change to the
                # record, and only this repository's own pull requests can make one.
                source_deleted=_source_paths_gone(graph.source_map, source_changed),
            )
        )
    return out


def _binding_label(binding: Binding) -> str:
    if binding.state != EXTERNAL:
        return "this repository"
    if binding.revision is None:
        return f"`{binding.root}` with no pinned revision"
    return f"`{binding.root}` at {binding.revision[:12]}"


def _rebound_bindings(
    base_map: SourceMap,
    head_map: SourceMap,
    base_paths: set[str],
    head_paths: set[str],
    head_path: str,
    base_ref: str,
) -> list[Finding]:
    """Entries that survive this change but are verified somewhere else than they were.

    The invariant the pin rules in `_adoption_seal` and `_dropped_boundaries` each approach
    from one side: an entry that is in both records must resolve to the same
    `(repository, revision)` pair in both snapshots. Stating it directly catches what a pin
    comparison cannot see, because an entry is not bound to a root — it is bound to whichever
    root the walk resolves its display to. Replace `../code/src` with `../newcode/src` and
    every existing entry is verified against another repository with no pin having changed.

    Two states are passed over rather than reported. `absent` means the walk no longer
    produces the display at all, which is a stale entry and not a moved boundary; a record
    naming a file nobody has any more excepts nothing. `ambiguous` has its own certain finding
    from the `adoption-record` pass, and reporting the same collision twice under two names
    sends a reader looking for two problems.
    """
    skip = {ABSENT, AMBIGUOUS}
    moved: dict[tuple[str, str], list[str]] = {}
    for display in sorted(base_paths & head_paths):
        was, now = base_map.binding(display), head_map.binding(display)
        if was.state in skip or now.state in skip or was.identity == now.identity:
            continue
        moved.setdefault((_binding_label(was), _binding_label(now)), []).append(display)

    out: list[Finding] = []
    for (was_label, now_label), displays in sorted(moved.items()):
        listed = ", ".join(f"`{item}`" for item in displays[:3])
        more = f" and {len(displays) - 3} more" if len(displays) > 3 else ""
        out.append(
            finding(
                CODE_ADOPTION_SOURCE_REBOUND,
                Severity.error,
                head_path,
                f"at {base_ref}, {len(displays)} recorded "
                f"entr{'y' if len(displays) == 1 else 'ies'} ({listed}{more}) answered to "
                f"{was_label}; this change would have {'it' if len(displays) == 1 else 'them'} "
                f"verified against {now_label}",
                "restore the configuration and pins the entries were adopted under, or retire "
                "the entries first; an exception cannot follow its boundary somewhere else",
            )
        )
    return out


def _dropped_boundaries(
    base_map: SourceMap, base_paths: set[str], configured_roots: frozenset[str]
) -> list[str]:
    """Base roots this change stops configuring while the record still binds entries to them.

    Without this the quietest way to stop a boundary being checked is to delete the root from
    the config: the pin may stay, so the pin rules say nothing, and the entries drop out of
    the walk, so they read as `absent` rather than as moved.
    """
    out: list[str] = []
    for boundary in base_map.boundaries:
        if boundary.root in configured_roots:
            continue
        if any(base_map.binding(display).root == boundary.root for display in base_paths):
            out.append(boundary.root)
    return sorted(out)


def _source_paths_gone(smap: SourceMap, source_changed: frozenset[str]) -> frozenset[str]:
    """Which of the other repository's changed displays are no longer on disk.

    Asked of the filesystem rather than of the managed walk, because absence from the walk is
    not deletion. `honor_gitignore` is on by default, so a source pull request that adds a
    recorded file to `.gitignore` drops it out of the walk while leaving it in place — and
    reading that as a deletion would exempt the change from touch-to-own, let it edit recorded
    debt unchallenged, and hand the exception back the day the ignore rule came off. The
    file being gone is the property; the walk not returning it is a discriminator that is not
    the property.

    A root that is not checked out cannot be looked in, so its files read as gone. The run
    already fails on `adoption-record/source-unverifiable` for that root, so nothing passes on
    the strength of it.
    """
    return frozenset(
        display
        for display in source_changed
        if not any(
            boundary.exists and (boundary.tree / display).exists() for boundary in smap.boundaries
        )
    )


def _unanchored_pins(
    git: GitReader, smap: SourceMap, head: AdoptionRecord
) -> tuple[tuple[str, str, str], ...]:
    """Pinned sources whose revision is not contained in the ref they declare.

    Asked of the repository on disk, once, for the change that creates the record. A commit
    on a pushed side branch resolves and reads perfectly well — which is exactly why the
    revision alone is not evidence that the declared history ever had those files.

    Each unresolvable piece is reported as its own reason rather than skipped. A missing ref
    and a pin off the history are both "this pin is not anchored", and treating either as
    "nothing to check" would make the quietest state the safest one.
    """
    from irminsul.git.changes import is_ancestor, resolve_ref

    out: list[tuple[str, str, str]] = []
    for source, revision in sorted((pin.source, pin.revision) for pin in head.sources):
        ref = smap.refs.get(source)
        if ref is None:
            out.append((source, "any declared ref", "no `[[paths.sources]]` entry declares it"))
            continue
        boundary = smap.boundary_for_source(source)
        if boundary is None or boundary.git_root is None:
            out.append((source, ref, "its repository is not checked out here to ask"))
            continue
        tip = resolve_ref(git, boundary.git_root, ref)
        if tip is None:
            out.append((source, ref, "that ref is not in this checkout of the repository"))
            continue
        if not is_ancestor(git, boundary.git_root, revision, tip):
            out.append((source, ref, f"{revision[:12]} is not an ancestor of {tip[:12]}"))
    return tuple(out)


def _adoption_seal(
    repo_root: Path,
    changed: frozenset[str],
    base: AdoptionRecord,
    head: AdoptionRecord,
    head_path: str,
    base_ref: str,
    *,
    base_path: str,
    removed: bool,
    adopting: bool,
    owned: frozenset[str],
    owned_at_base: frozenset[str],
    present: frozenset[str],
    at_base: set[str] | None,
    in_this_repo: frozenset[str],
    configured_roots: frozenset[str],
    renamed_from: dict[str, str],
    base_map: SourceMap,
    head_map: SourceMap,
    base_rules_known: bool,
    unanchored: tuple[tuple[str, str, str], ...],
    source_deleted: frozenset[str],
) -> list[Finding]:
    """What this change did to the adoption record, and to the files it excepts.

    Two things have to hold for the record to mean anything. It may not grow — an entry
    added by a pull request is a file this change left unowned and then excused, which is
    the debt the record exists to bound rather than to absorb. And an excepted file this
    change *edits* stops being untouched history: somebody is in there, so the exception
    has done its job and the same change documents the file. That is touch-to-own, and it
    reads the diff's own changed set, which runs from the merge base to the working tree, so
    it sees work already committed on the branch as well as what is uncommitted.

    The change that creates the record is the adoption itself and is allowed, the way a
    first baseline is: the base holds no record, so there is no ratchet to widen. What it
    is not allowed to do is decide for itself what counts as history.

    **The obligations that change has to meet are enumerated in one place, and it is not
    here:** `docs/components/adoption-record.md`, under "What the adopting change must
    prove". The rules are listed rather than discovered, because no one of them implies
    another: each closes a different way for the adopting change to call new debt history.
    A rule added here belongs in that list in the same change; the claim
    `adopting-obligations-are-complete` is what says so.

    The revival rule covers what growth and touch-to-own cannot see. An entry is retired by the file
    gaining an owner, and `irminsul adoption update` is what takes the path back out — but
    nothing makes anyone run it, so a stale record goes on naming a file that is already
    documented. Take that owner away and current-record-contents alone would hand the
    exception back, which is an exception returning. So a recorded file that had an owner
    *at the base of the diff* is judged as retired whatever the record still says, and the
    comparison boundary supplies the state the record failed to record.
    """
    base_paths, head_paths = set(base.unowned), set(head.unowned)
    out: list[Finding] = []
    if base_paths and not base_rules_known:
        # Reported rather than worked around, and the rest of the seal still runs: the
        # findings it can reach are still worth having, and suppressing them because one
        # input is degraded would trade a loud limitation for a quiet one.
        out.append(
            finding(
                CODE_ADOPTION_BASE_UNREADABLE,
                Severity.error,
                head_path,
                f"the record holds {len(base_paths)} entr"
                f"{'y' if len(base_paths) == 1 else 'ies'} and the {CONFIG_FILENAME} at "
                f"{base_ref} does not load, so what counted as an owner there cannot be read "
                "and whether an exception retired cannot be decided",
                f"repair the {CONFIG_FILENAME} at {base_ref}, or rebase onto a commit whose "
                "configuration loads; the base's ownership rules are not this change's to "
                "supply",
            )
        )
    if removed and base_paths:
        out.append(
            finding(
                CODE_ADOPTION_RECORD_REMOVED,
                Severity.error,
                head_path,
                f"the adoption record still named {len(base_paths)} file(s) at {base_ref} and "
                "this change deletes it",
                "retire the entries with `irminsul adoption update` until the record is empty",
                subject=head_path,
                about=(base_path, head_path),
            )
        )
        return out

    # Computed before the record-growth rules, and reported before their early returns,
    # because it applies to the adopting change as much as to any other. The change that
    # creates the record would otherwise be trusted twice over: it could delete an owning
    # document and register the file it had owned as history in the same commit, and the file
    # did exist at the base, so the historical-presence rule below passes it honestly.
    revived = sorted((head_paths & owned_at_base & present) - set(owned))
    for path in revived:
        out.append(
            finding(
                CODE_ADOPTION_EXCEPTION_REVIVED,
                Severity.error,
                path,
                f"`{path}` had an owning doc at {base_ref}, so its adoption exception had "
                "retired; this change leaves it unowned and the record still names it",
                "keep an owner for it, or give it one elsewhere in this change; the record "
                "cannot hand back an exception the file already grew out of",
            )
        )

    if added := head_paths - base_paths:
        if adopting:
            # Only paths this repository's own history can answer for, and only ones the
            # walk still returns: an entry naming nothing managed excepts nothing, and a
            # sibling code repo's files are in no revision of this tree.
            for path in sorted(added):
                if at_base is None or path not in in_this_repo or path in at_base:
                    continue
                # A rename is diagnosed and not excused. Following it back would make a
                # moved file count as history under its new name, which is the exception
                # travelling: adoption tolerates debt nobody has gone back to, and moving a
                # file is going back to it. So the origin only words the message.
                origin = renamed_from.get(path)
                became = (
                    f", which is `{origin}` moved — a move is a touch, and the exception does "
                    "not follow the file to its new path"
                    if origin is not None and origin in at_base
                    else f", which was not in the tree at {base_ref}, so this change wrote the "
                    "file and excused it in one go"
                )
                out.append(
                    finding(
                        CODE_ADOPTION_DEBT_NOT_HISTORICAL,
                        Severity.error,
                        path,
                        f"the first adoption record names `{path}`{became}",
                        "document the file instead, or adopt in a change that does not also "
                        "move it; the record names what was already unowned, at the path it "
                        "was unowned at",
                    )
                )
            for path in sorted(added & set(owned)):
                out.append(
                    finding(
                        CODE_ADOPTION_DEBT_ALREADY_OWNED,
                        Severity.error,
                        path,
                        f"the first adoption record names `{path}`, which already has an owning "
                        "doc, so the exception buys nothing now and becomes live the day that "
                        "owner goes",
                        "take the path out of the record; a documented file is not debt",
                    )
                )
            # A path no configured root produces excepts nothing today and starts excepting a
            # file nobody adopted the day a root is widened. Only asked when the walk is
            # complete: a root missing from the checkout makes every path under it look absent,
            # and `adoption-record/source-unverifiable` is the honest finding for that.
            if not head_map.missing_roots:
                for path in sorted(added - present):
                    out.append(
                        finding(
                            CODE_ADOPTION_DEBT_NOT_MANAGED,
                            Severity.error,
                            head_path,
                            f"the first adoption record names `{path}`, which no configured "
                            "root produces, so it excepts nothing and nothing checks it",
                            "remove the entry, or correct the path; `irminsul adoption init` "
                            "writes only paths the walk returns",
                        )
                    )
            for source, ref, reason in unanchored:
                out.append(
                    finding(
                        CODE_ADOPTION_PIN_NOT_ON_REF,
                        Severity.error,
                        head_path,
                        f"the first adoption record pins source `{source}` at a commit "
                        f"{ref} does not contain ({reason})",
                        f"pin a commit on {ref}; `irminsul adoption init` uses the merge base "
                        "of the source checkout and that ref, which is one by construction",
                    )
                )
            # Touch-to-own applies to the adopting change too. Returning here would let the one
            # change that both creates the record and edits a file it records call that file
            # untouched history — while the identical edit one commit later is caught. The
            # record describes code nobody has gone back to; this change went back to it.
            out.extend(
                _touched_findings(sorted((added & changed) - set(owned) - set(revived)), present)
            )
            return out
        listed = ", ".join(f"`{item}`" for item in sorted(added)[:3])
        more = f" and {len(added) - 3} more" if len(added) > 3 else ""
        out.append(
            finding(
                CODE_ADOPTION_RECORD_GREW,
                Severity.error,
                head_path,
                f"the adoption record gained {len(added)} entr"
                f"{'y' if len(added) == 1 else 'ies'} since {base_ref}: {listed}{more}",
                "document the file instead of recording it as pre-existing debt; the "
                "record names what was already unowned on the day of adoption",
            )
        )
        return out

    base_pins = {pin.source: pin.revision for pin in base.sources}
    head_pins = {pin.source: pin.revision for pin in head.sources}
    # One loop over the pins the base recorded, because "moved" and "gone" are the same
    # question — is this root still pinned where it was — and only the answers word
    # differently. A root the base never pinned is not compared here: gaining a
    # pin is the adopting case above, or the orphan case below.
    for root in sorted(base_pins):
        now = head_pins.get(root)
        if now == base_pins[root]:
            continue
        if now is None and root not in set(base.bindings.values()):
            # A pin no entry was bound to grants nothing, so dropping it weakens nothing.
            # Reporting it anyway would make an unused pin permanent: `irminsul adoption
            # update` preserves every pin, so a source that never contributed an exception
            # would stay coupled to the record forever with no way to remove it.
            continue
        out.append(
            finding(
                CODE_ADOPTION_SOURCE_REBOUND,
                Severity.error,
                head_path,
                f"the adoption boundary for source root `{root}` moved from "
                f"{base_pins[root][:12]} to {now[:12]} since {base_ref}"
                if now is not None
                else f"the adoption boundary for source root `{root}`, pinned at "
                f"{base_pins[root][:12]} at {base_ref}, is gone from the record",
                f"restore {base_pins[root][:12]}; everything that root gained since "
                "would otherwise become pre-existing debt"
                if now is not None
                else "restore the pin; without it nothing establishes that that root's "
                "entries pre-date this repository's adoption",
            )
        )
    # A pin that is *added* while the record already holds entries, beside a pin whose root
    # this change stopped configuring, is the same boundary move wearing a different shape.
    # Moving `../code/src` to `../newcode/src` keeps the old pin — dropping one is reported,
    # so the repair command preserves it — adds a new one, and the existing entries then
    # resolve to the new root and are verified against a different repository's revision.
    # Comparing only the roots the two records share, and the ones that went away, would see
    # none of that.
    orphaned = sorted(set(base_pins) - configured_roots)
    for root in sorted(set(head_pins) - set(base_pins)):
        if not base_paths or not orphaned:
            continue
        out.append(
            finding(
                CODE_ADOPTION_SOURCE_REBOUND,
                Severity.error,
                head_path,
                f"the record gains a boundary for source root `{root}` while it still holds "
                f"{len(base_paths)} entr{'y' if len(base_paths) == 1 else 'ies'} and no longer "
                f"configures {', '.join(repr(item) for item in orphaned)} — those entries would "
                "be judged against a different repository",
                "retire the entries under the root being replaced before configuring the new "
                "one; an exception cannot follow the boundary to somewhere else",
            )
        )
    out.extend(_rebound_bindings(base_map, head_map, base_paths, head_paths, head_path, base_ref))
    for root in _dropped_boundaries(base_map, base_paths, configured_roots):
        out.append(
            finding(
                CODE_ADOPTION_SOURCE_REBOUND,
                Severity.error,
                head_path,
                f"source root `{root}` is no longer configured, and the record still holds "
                f"entries adopted from it at {base_ref}, so nothing checks them any more",
                f"retire those entries before dropping `{root}`, or keep the root configured; "
                "an exception whose boundary is gone from the config is unverifiable, not met",
            )
        )

    # A recorded file the *source* repository deleted is excluded, and only that case. The
    # remedy for touching recorded debt is to retire the entry in the same change, and a pull
    # request in the other repository cannot: the record lives here, at this repository's
    # default branch. Requiring it would make such a deletion unmergeable once that workflow
    # is required, which is a gate nobody can satisfy rather than a gate. The entry goes stale
    # instead, which is the state this design already tolerates everywhere — and re-creating
    # the path is a source-side change to a file that exists, so touch-to-own still catches
    # that. Deleting it here, where the record is, still asks for the record.
    touched = sorted(
        (base_paths & head_paths & changed) - set(owned) - set(revived) - source_deleted
    )
    out.extend(_touched_findings(touched, present))
    return out


def _touched_findings(touched: list[str], present: frozenset[str]) -> list[Finding]:
    """Touch-to-own over recorded debt, for one set of paths this change worked on."""
    return [
        finding(
            CODE_ADOPTION_DEBT_TOUCHED,
            Severity.error,
            path,
            f"`{path}` is recorded as pre-existing ownership debt and this change "
            + (
                # Deletion is one of the ways an entry retires, so telling the author to
                # document the file would ask for a doc about nothing. The remedy there is the
                # record, not a document.
                "removes it, so the entry excepts nothing any more"
                if path not in present
                else "edits it, so it is no longer untouched history"
            ),
            "retire the entry: run `irminsul adoption update` and commit the record in this change"
            if path not in present
            else "give it an owning doc in this change — add it to a doc's `describes:`, "
            "or write one with `irminsul new component` — and the exception retires",
        )
        for path in touched
    ]


def _owned_now(graph: DocGraph) -> frozenset[str]:
    """Every managed file this change gives an owner, under either ownership rule."""
    from irminsul.declared_tests import classify_test_reference

    if graph.repo_root is None or graph.config is None:
        return frozenset()
    from irminsul.declared_tests import governed_as_test

    owned = set(graph.claims)
    # A declaration is ownership only where the ownership rule would accept it. Counting
    # every exact entry would let `owns_tests: [src/b.py]` on an ordinary recorded source file
    # buy its way out of touch-to-own — and `test-ownership`, the only check that rejects
    # such a declaration as `not-a-test`, is one a repository may leave out of
    # `checks.enabled`, so with `uniqueness` alone the edit would pass and the record would
    # go on excepting the file.
    in_test_root = graph.source.test_displays
    managed = {display for _, display in graph.source_map.walk}
    for node in graph.nodes.values():
        for entry in node.frontmatter.owns_tests:
            reference = classify_test_reference(entry, graph.repo_root)
            if not reference.is_exact:
                continue
            if not governed_as_test(
                reference.raw, graph.config, in_test_root=reference.raw in in_test_root
            ):
                continue
            if reference.raw not in managed and not (graph.repo_root / reference.raw).is_file():
                continue
            owned.add(reference.raw)
    return frozenset(owned)


def _relative_to(source: Path, repo_root: Path) -> str | None:
    """`source` as a POSIX path under `repo_root`, or None when it sits outside it."""
    try:
        return source.relative_to(repo_root).as_posix()
    except ValueError:
        return None


def _owned_at_ref(
    graph: DocGraph,
    displays: list[str],
    docs: list[str],
    read: Callable[[str], str | None],
    config: IrminsulConfig,
    test_displays: frozenset[str],
) -> frozenset[str]:
    """Every managed file some doc claimed at one ref, under either ownership rule.

    The head-side twin is `_owned_now`, which reads the built graph. Here there is no
    graph for the other ref, so the frontmatter is read off the blobs and run through the
    same specificity resolution — `owners` keys claimants by whatever name it is handed,
    and this hands it doc paths, because only the claimed set is wanted back.

    `config` is the configuration **of that ref**, and the distinction is the point.
    Ownership is a declaration plus the rule that accepts it, and the rule lives in
    `irminsul.toml`: whether a file in a declared test root answers to the test policy
    depends on `paths.source_roots`, so widening that list changes what an `owns_tests:`
    entry *meant* at the base. Read through the head's config instead, one change could
    delete an owner and widen a root, and the exception that owner had retired would come
    back with nothing reporting it.

    The tree is the exception and cannot be one per snapshot: there is a single working
    tree, so a declared root's membership is walked in the checkout that exists, and
    `test_displays` is what that walk produced for the declared test roots.
    """
    from irminsul.declared_tests import classify_test_reference, governed_as_test
    from irminsul.ownership_moves import owners

    if graph.repo_root is None or graph.config is None:
        return frozenset()
    describes: dict[str, list[str]] = {}
    exact_tests: set[str] = set()
    for path in docs:
        text = read(path)
        if text is None:
            continue
        meta = frontmatter_of(text)
        claims = meta.get("describes")
        if isinstance(claims, list):
            describes[path] = [str(item) for item in claims]
        declared = meta.get("owns_tests")
        if isinstance(declared, list):
            for entry in declared:
                reference = classify_test_reference(str(entry), graph.repo_root)
                # Validated exactly as `_owned_now` validates it. Counting a declaration the
                # ownership rule rejects would make the two sides disagree about the
                # same file, and the disagreement would surface as a revived exception that
                # is not one.
                if reference.is_exact and governed_as_test(
                    reference.raw, config, in_test_root=reference.raw in test_displays
                ):
                    exact_tests.add(reference.raw)
    return frozenset(set(owners(describes, displays)) | exact_tests)
