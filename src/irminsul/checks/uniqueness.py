"""UniquenessCheck — a source file is claimed by one doc and governed by one decision record.

A file that two docs' `describes:` match is an error (silent duplication): a reader of either
doc cannot tell that the other describes it too, so the broader claim is narrowed, or leaves
the file out with an entry that starts with `!`. A source file in a covered directory that no
doc claims is an error too (silent omission): documentation that covers a directory covers its
code. A file, a part of a file or a setting that the `governs:` of two stable decision records
cover is an error as well.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from functools import cache
from itertools import combinations
from pathlib import Path
from typing import ClassVar

from pathspec import GitIgnoreSpec

from irminsul.adoption import recorded_debt
from irminsul.checks.base import CheckFlag, Finding, FindingClass, Severity
from irminsul.checks.globs import inclusions
from irminsul.config import IrminsulConfig
from irminsul.declared_tests import governed_as_test, readable_pattern
from irminsul.docgraph import DocGraph, DocNode
from irminsul.frontmatter import entry_line
from irminsul.governs import give_up, overlaps, stable_records
from irminsul.languages import LANGUAGE_REGISTRY


@cache
def _unclaimed(patterns: tuple[str, ...]) -> GitIgnoreSpec:
    return GitIgnoreSpec.from_lines(patterns)


def omitted_from_source_ownership(display: str, config: IrminsulConfig | None) -> bool:
    """Whether `describes:` ownership is not this file's question.

    Either it is noise no doc should have to claim, which a language profile lists as its
    `unclaimed_files`, or the test policy owns it — and in that case `test-ownership` is what
    asks who maintains it, so the two checks partition the managed files rather than both
    skipping some. Keeping the omission warning quiet on the first kind trades a tiny risk of
    missing a legit doc gap against the much larger annoyance of warning on every
    `__init__.py`.

    Test conventions are not among those patterns. A second copy of what the profiles'
    `test_patterns` say would disagree with them, and a test correctly declared under
    `owns_tests:` would be reported as undocumented source, so an adopter doing exactly what
    `test-ownership` asks could not get a green run. The question "is this file answerable
    to the test policy instead" has one answer, in `declared_tests.governed_as_test`.
    """
    patterns = tuple(
        pattern for profile in LANGUAGE_REGISTRY.values() for pattern in profile.unclaimed_files
    )
    if _unclaimed(patterns).match_file(display):
        return True
    return config is not None and governed_as_test(display, config)


# One doc's `describes` claim on a source file: the doc, and its patterns that match the file.
Claim = tuple[DocNode, tuple[str, ...]]

CODE_DUPLICATE_CLAIM = "uniqueness/duplicate-claim"
CODE_UNDOCUMENTED_FILE = "uniqueness/undocumented-file"
CODE_DUPLICATE_GOVERNANCE = "uniqueness/duplicate-governance"


def claims_for[K](
    declared: Iterable[tuple[K, Sequence[str]]], displays: Iterable[str]
) -> dict[str, list[tuple[K, tuple[str, ...]]]]:
    """Each claimed display's claimants, in the order `declared` gives them, each once with
    its patterns that match the display.

    An owner's entries are matched as one `GitIgnoreSpec`, so an entry that starts with `!`
    takes files out of its own owner's claim. One that does not compile matches nothing. An
    owner is whatever the caller keys a list by: a node, or a doc path read at another ref.
    """
    walked = list(dict.fromkeys(displays))
    out: dict[str, list[tuple[K, tuple[str, ...]]]] = {}
    for owner, written in declared:
        entries = [entry for entry in written if readable_pattern(entry)]
        if not entries:
            continue
        including = [(entry, GitIgnoreSpec.from_lines([entry])) for entry in inclusions(entries)]
        for display in GitIgnoreSpec.from_lines(entries).match_files(walked):
            patterns = tuple(entry for entry, spec in including if spec.match_file(display))
            out.setdefault(display, []).append((owner, patterns))
    return out


def resolve_claims(graph: DocGraph, displays: Iterable[str]) -> dict[str, list[Claim]]:
    """Each claimed display path's claims, ordered by doc path, whether or not the source walk
    would return it."""
    nodes = sorted(graph.nodes.values(), key=lambda node: node.path.as_posix())
    return claims_for(((node, node.frontmatter.describes) for node in nodes), displays)


def only_pattern(path: str) -> str:
    """The gitignore pattern that matches `path` and no other file."""
    anchor = "" if "/" in path and path[0] not in "!#" else "/"
    return anchor + re.sub(r"[\\*?\[\]]", r"\\\g<0>", path)


def quoted(entry: str) -> str:
    """`entry` as the single-quoted YAML scalar a doc's frontmatter takes."""
    return "'" + entry.replace("'", "''") + "'"


def excluding(path: str) -> str:
    """The entry that leaves `path` out of a claim, and no other file, written as a doc takes
    it."""
    return quoted("!" + only_pattern(path))


def source_ownership(graph: DocGraph) -> tuple[list[str], list[str]]:
    """Every managed source file ownership applies to, and the ones no doc claims.

    `describes:` ownership does not apply to noise or to test files, so neither list
    holds them. `list undocumented --all` lists the second and `orient` counts both, so
    the two cannot disagree about how much of the code is documented.
    """
    if graph.repo_root is None or graph.config is None:
        return [], []
    source_files = graph.source.files
    claims = graph.claims
    managed = sorted(
        display
        for _, display in source_files
        if not omitted_from_source_ownership(display, graph.config)
    )
    return managed, [display for display in managed if display not in claims]


class UniquenessCheck:
    name: ClassVar[str] = "uniqueness"
    flags: ClassVar[frozenset[CheckFlag]] = frozenset({CheckFlag.consults_adoption_record})
    explanations: ClassVar[dict[str, str]] = {
        CODE_DUPLICATE_CLAIM: (
            "The `describes` of two or more docs match the same source file, so a reader of "
            "one doc cannot tell that another describes the file too. Decide which doc owns "
            "it, then narrow every other claim on it: name the files that doc keeps, or add "
            "an entry that starts with `!`, which takes the files it matches out of its own "
            "doc's claim. The entries of one doc are read in gitignore order, so the "
            "exclusion comes after the glob it narrows, a folder is left out as "
            "`'!src/app/routing/**'`, and the quotes stay, since YAML reads a bare `!` as a "
            "tag."
        ),
        CODE_UNDOCUMENTED_FILE: (
            "A source file sits in a doc-covered directory but no doc's `describes` claims "
            "it, so nothing in the tree is responsible for describing it. Add it to the "
            "`describes` of the doc that should own it, or write one for it. A directory "
            "counts as covered when it holds claimed code, or when it was added inside a "
            "directory that does. A repository with an adoption record does not need that "
            "guess: there, every managed file the record does not except needs an owner, "
            "wherever it sits."
        ),
        CODE_DUPLICATE_GOVERNANCE: (
            "Two stable decision records govern one file, part of a file or setting, so a reader "
            "of either misses what the other decided. Keep it in the record that decides about "
            "it, and take it out of the other's `governs:` as the suggestion says: remove the "
            "entry, or add a quoted `!path` or `!path#part` after the entry that covers it. A "
            "setting takes no `!` entry, so list the settings that stay in place of each entry "
            "that covers it. A part the record that keeps it takes out with a `!` entry is then "
            "governed only where some record lists it."
        ),
    }
    classes: ClassVar[dict[str, FindingClass]] = {
        CODE_DUPLICATE_CLAIM: FindingClass.certain,
        CODE_UNDOCUMENTED_FILE: FindingClass.certain,
        CODE_DUPLICATE_GOVERNANCE: FindingClass.certain,
    }

    def run(self, graph: DocGraph) -> list[Finding]:
        if graph.config is None or graph.repo_root is None:
            return []

        source_files = graph.source.files

        claims_by_file = graph.claims

        out: list[Finding] = []

        for source_file, claims in claims_by_file.items():
            if len(claims) < 2:
                continue
            claimants = ", ".join(
                f"{node.path.as_posix()} ({', '.join(f'`{pattern}`' for pattern in patterns)})"
                for node, patterns in claims
            )
            out.append(
                Finding(
                    check=self.name,
                    code=CODE_DUPLICATE_CLAIM,
                    severity=Severity.error,
                    path=Path(source_file),
                    message=(
                        f"source file '{source_file}' is claimed by {len(claims)} docs: {claimants}"
                    ),
                    suggestion=(
                        "keep the file with the doc that should own it and narrow every "
                        "other claim on it, for example with the `describes` entry "
                        f"{excluding(source_file)} after a glob that matches it, in quotes, "
                        "or by removing an entry that names the file itself"
                    ),
                )
            )

        out.extend(self._duplicate_governance(graph))

        # Covered directories: parents of every claimed file.
        covered_dirs = _covered_dirs(claims_by_file.keys())
        documented_dirs = _documented_dirs(claims_by_file.keys())

        # An adoption record answers "was this file already here?" from a list somebody
        # wrote, so the covered-directory guess is not needed and not used. Everything
        # the record does not name needs an owner, wherever it sits.
        debt = recorded_debt(graph)
        # Omission: a file no doc claims, under a covered directory or — once the tree
        # has an adoption record — anywhere the record does not except.
        for _, display in source_files:
            source_file = display
            if source_file in claims_by_file:
                continue
            if debt is not None:
                if source_file in debt:
                    continue
            elif not _is_in_covered_dir(source_file, covered_dirs, documented_dirs):
                continue
            if omitted_from_source_ownership(source_file, graph.config):
                continue
            out.append(
                Finding(
                    check=self.name,
                    code=CODE_UNDOCUMENTED_FILE,
                    severity=Severity.error,
                    path=Path(source_file),
                    message=(
                        f"source file '{source_file}' lives in a doc-covered "
                        "directory but no doc claims it"
                    ),
                    suggestion=(
                        f"run `irminsul context {source_file}` to find the nearest owning "
                        "doc and add the file to its `describes`, or write a doc for it "
                        "with `irminsul new component`"
                    ),
                    data={"file": source_file},
                )
            )

        return out

    def _duplicate_governance(self, graph: DocGraph) -> list[Finding]:
        assert graph.repo_root is not None
        out: list[Finding] = []
        for (first, mine), (later, theirs) in combinations(stable_records(graph), 2):
            one, two = first.path.as_posix(), later.path.as_posix()
            for item, held, also in overlaps(mine, theirs):
                out.append(
                    Finding(
                        check=self.name,
                        code=CODE_DUPLICATE_GOVERNANCE,
                        severity=Severity.error,
                        path=later.path,
                        doc_id=later.id,
                        line=entry_line(graph.repo_root / later.path, "governs", also.entry),
                        message=(
                            f"'{item.shown}' is governed by two decision records: {one} "
                            f"(`{held.entry}`) and {two} (`{also.entry}`)"
                        ),
                        suggestion=(
                            "keep it in the record that decides about it, and take it out of the "
                            f"other: in {one}, {give_up(held, also, item)}; or in {two}, "
                            f"{give_up(also, held, item)}"
                        ),
                    )
                )
        return out


def _covered_dirs(claimed_files: Iterable[str]) -> set[str]:
    """Every directory that has at least one claimed file under it (at any
    depth)."""
    dirs: set[str] = set()
    for f in claimed_files:
        parent = str(Path(f).parent.as_posix())
        while parent and parent != ".":
            dirs.add(parent)
            parent = str(Path(parent).parent.as_posix())
            if parent == ".":
                break
    return dirs


def _documented_dirs(claimed_files: Iterable[str]) -> set[str]:
    """The directories that hold a claimed file directly, not merely somewhere below.

    The repository root is excluded for the same reason `_covered_dirs` excludes it:
    every path's `parents` ends at `.`, so admitting it would make one claim on a
    root-level file — `main.go`, `setup.py` — cover the entire tree.
    """
    return {parent for f in claimed_files if (parent := Path(f).parent.as_posix()) != "."}


def _is_in_covered_dir(source_file: str, covered: set[str], documented: set[str]) -> bool:
    """Whether the omission of `source_file` is worth reporting.

    Its own directory holding claimed code makes the omission reportable. A new directory
    added *inside* one that holds claimed code counts too: `src/pkg/newthing/mod.py` sits
    under no covered directory of its own, so without this nothing would ask which doc
    describes it, however well documented `src/pkg` is. A sibling tree nobody has started
    documenting still does not count, so adopting a brownfield repo one directory at a
    time stays possible.
    """
    parent = Path(source_file).parent
    if parent.as_posix() in covered:
        return True
    return any(directory.as_posix() in documented for directory in parent.parents)
