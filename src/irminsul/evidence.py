"""What a claim's evidence entry names.

An entry is a path, or `path#part` for one part of a file. The check that judges a
claim's evidence, the review queue that asks about a claim when its evidence changes, and
the seals that judge a change to a claim ask here what an entry leads to, so for them it
is split, resolved and compared by one rule, at the head of a change and at its base.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from irminsul.anchors import Resolution, pin_of, resolve_evidence, resolve_revision
from irminsul.frontmatter import FrontmatterError, read_frontmatter
from irminsul.git.changes import GitChangesError, exists_at_ref, file_at_ref, renamed_paths
from irminsul.parts import split_part

if TYPE_CHECKING:
    from irminsul.git.reader import GitReader
    from irminsul.inventory.base import SourceReader

UNRESOLVED = ("missing_symbol", "unsupported", "missing_file")
"""What a part that names nothing resolves as: a name its file's finder does not know, a
part of a file whose type has no finder, and a part of what is no file."""


@dataclass(frozen=True)
class Entry:
    """One evidence entry of a claim, as it is written and where it leads."""

    path: Path
    """The entry's path as the claim writes it, without the part it may name."""
    file: Path | None
    """The file or directory that path resolves to, None when nothing is there."""
    part: str | None
    found: Resolution | None
    """The part's resolution in the file; None for a bare path and where the path leads
    nowhere."""

    @property
    def unresolved(self) -> bool:
        """Whether the entry names a part that is not there, which is reported on its own
        and judged for no drift. One that ends at its `#` names none, whatever its file
        holds and whether or not that file could be read."""
        return self.found is not None and (self.part == "" or self.found.status in UNRESOLVED)

    @property
    def pin(self) -> str | None:
        """The part's current pin, None for a bare path or a part with no hash."""
        return None if self.found is None else pin_of(self.found)


def resolve_entry(
    repo_root: Path, source_roots: Sequence[str], spelling: str, reader: SourceReader
) -> Entry:
    """An entry split at its first `#`: the path is what exists, is of a state and has an
    owner, and the part is found in the file as an anchor's part is."""
    from irminsul.checks.globs import resolve_display_path

    path, part = split_part(spelling)
    file = resolve_display_path(repo_root, list(source_roots), path)
    found = None if part is None or file is None else resolve_evidence(file, part, reader)
    return Entry(Path(path), file, part, found)


def entries_on(evidence: Iterable[str], paths: Collection[str]) -> list[str]:
    """The entries of `evidence` whose path is one of `paths`, as the claim writes them: a
    file is named by a bare entry and by each entry that names a part of it."""
    return [entry for entry in evidence if split_part(entry)[0] in paths]


@dataclass(frozen=True)
class Sides:
    """The two ends of a change, each a place to read a file at."""

    git: GitReader
    repo_root: Path
    base: str
    """The commit the before side is read at."""
    head: str | None
    """The commit the after side is read at, or None for the working tree."""

    def before(self, path: str) -> str | None:
        """A project-relative file's text before the change, None where it held none."""
        try:
            return file_at_ref(self.git, self.repo_root, self.base, path)
        except GitChangesError:
            return None

    def after(self, path: str) -> str | None:
        """The file's text as the change leaves it, None where it is absent or unreadable."""
        from irminsul.checks.change_range import after_text

        return after_text(self.git, self.repo_root, self.head, path)

    def was(self, path: str) -> str:
        """The path a file had before the change: its own, unless the change renamed it."""
        return self._renamed_from.get(path, path)

    def holds(self, path: str) -> bool:
        """Whether the change leaves a file or a directory at `path`."""
        if self.head is None:
            return (self.repo_root / path).exists()
        try:
            return exists_at_ref(self.git, self.repo_root, self.head, path) is True
        except GitChangesError:
            return False

    @cached_property
    def _renamed_from(self) -> dict[str, str]:
        renames = renamed_paths(self.git, self.repo_root, self.base, self.head)
        return {new: old for old, new in renames.items()}


@dataclass(frozen=True)
class EvidenceReader:
    """Reads what an entry names at each end of a change, with the run's reader of sources."""

    sides: Sides
    source_roots: Sequence[str]
    reader: SourceReader

    def _outside(self, path: str) -> Path | None:
        """Where `path` leads when that is outside this repository: a file of a sibling
        source root, which no commit of this repository holds, so only the disk has it."""
        from irminsul.checks.globs import resolve_display_path

        located = resolve_display_path(self.sides.repo_root, list(self.source_roots), path)
        if located is None or located.is_relative_to(self.sides.repo_root):
            return None
        return located

    def after(self, entry: str) -> Resolution:
        """What `entry` resolves to as the change leaves it. A bare path resolves where a
        file or a directory is there; a part is found in the file's text at that end. A
        path is read as `resolve_display_path` reads one: with either slash, and naming
        nothing where it is absolute or climbs out of the repository."""
        spelled, part = split_part(entry)
        outside = self._outside(spelled)
        if outside is not None and part is None:
            return Resolution("ok" if outside.exists() else "missing_file")
        if outside is not None:
            return resolve_evidence(outside, part, self.reader)
        relative = PurePosixPath(spelled.replace("\\", "/"))
        path = relative.as_posix()
        if relative.is_absolute() or ".." in relative.parts or not self.sides.holds(path):
            return Resolution("missing_file")
        if part is None:
            return Resolution("ok")
        target = self.sides.repo_root / path
        text = self.sides.after(path)
        if text is None and not target.is_dir():
            return Resolution("unreadable")
        return resolve_revision(target, text, part, self.reader)

    def gone(self, entry: str) -> bool:
        """Whether it is known that nothing is left for `entry` to name after the change:
        its file is missing, its file's type has no finder and no marker names the part,
        or the file's finder read it and found no such name. Gone has to be shown. A name
        the file still holds and cannot resolve, as a heading two share or a marker left
        open, is not gone, since the remedy is in the file; neither is a part of a file
        that could not be read, which may be in what was not read. Both seals ask this
        one question, so an entry is either gone or still there, and one that fails to
        resolve in a way nothing here foresaw is still there."""
        found = self.after(entry)
        if found.status in ("missing_file", "unsupported"):
            return True
        return found.status == "missing_symbol" and found.absent

    def part_changed(self, entry: str) -> bool:
        """Whether the part `entry` names may differ between the two ends of the change:
        it hashes differently at them, resolves at one only, or could not be read at one,
        where nothing can say. A part that is at neither end did not change. A part of a
        file in a sibling source root has no text before, since no commit of this
        repository holds it, so it changed where it resolves now."""
        spelled, part = split_part(entry)
        path = PurePosixPath(spelled.replace("\\", "/")).as_posix()
        target = self.sides.repo_root / path
        before = resolve_revision(target, self.sides.before(path), part, self.reader)
        after = self.after(entry)
        if "unreadable" in (before.status, after.status):
            return True
        return before.current != after.current

    def rewritten(self, doc: str, text: str | None) -> dict[str, list[str]]:
        """For each claim of the doc at `doc` whose evidence the change rewrote, the
        entries it wrote in, or what the claim still cites where it only took some out.
        The doc's text before the change is read at the path it had then, and a claim the
        change added is not one it rewrote. `text` is the doc as the change leaves it."""
        before = _evidence_of(self.sides.before(self.sides.was(doc)))
        out: dict[str, list[str]] = {}
        for claim_id, now in _evidence_of(text).items():
            was = before.get(claim_id)
            if was is None or set(was) == set(now):
                continue
            out[claim_id] = [entry for entry in now if entry not in was] or list(now)
        return out


def _evidence_of(text: str | None) -> dict[str, list[str]]:
    """Each claim id of a doc's text with the evidence entries it lists, as written; empty
    where the text has no frontmatter that can be read."""
    if text is None:
        return {}
    try:
        read = read_frontmatter(text)
    except FrontmatterError:
        return {}
    claims = read[0].get("claims") if read is not None else None
    out: dict[str, list[str]] = {}
    for claim in claims if isinstance(claims, list) else []:
        if isinstance(claim, dict) and isinstance(claim.get("id"), str):
            evidence = claim.get("evidence")
            entries = evidence if isinstance(evidence, list) else []
            out[claim["id"]] = [str(entry) for entry in entries]
    return out
