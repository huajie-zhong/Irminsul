"""What the modules of `diff-integrity` share: the change as its seals read it, the helpers
more than one of them uses, and the function that joins their tables.

A seal compares a file with its content at the merge base, which a pull request cannot
rewrite, and reads its protection there too: which folders hold sealed records, and where
the baseline and the adoption record live, come from the configuration the merge base
holds, so a change cannot move them out of its own way.
"""

from __future__ import annotations

import posixpath
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Final

from ruamel.yaml import YAML

from irminsul.checks.base import Finding, Severity
from irminsul.config import CONFIG_FILENAME, IrminsulConfig, parse_snapshot
from irminsul.docgraph import ChangeRange, DocGraph
from irminsul.evidence import Sides
from irminsul.frontmatter_edit import split_frontmatter
from irminsul.git.changes import (
    GitChangesError,
    commits_that_changed,
    file_at_ref,
    files_at_ref,
    renamed_paths,
)

CHECK_NAME: Final = "diff-integrity"


@dataclass(frozen=True)
class JudgedChange:
    """A change as every seal reads it: its two ends, and the configuration its merge base
    holds."""

    config: IrminsulConfig
    """The configuration of the change itself."""
    change: ChangeRange
    sides: Sides
    base_text: str | None
    """The configuration file at the merge base, None where the base holds none."""
    base_config: IrminsulConfig | None
    """That file loaded or, where it does not load, the newest earlier version of it that
    does. None where the base holds none, or no version loads."""
    renames: dict[str, str]
    """The paths git reports the change renamed, old to new."""

    @property
    def sealing(self) -> IrminsulConfig:
        """The configuration protection is read from: the one the merge base is read with,
        or the change's own where there is none."""
        return self.base_config or self.config

    @cached_property
    def ratchet(self) -> IrminsulConfig:
        """The configuration that says where the baseline and the adoption record were.

        A run with no config reads the baseline at the default path, so with no config at
        the base that is the file the ratchet is measured against. The path this change's
        own config names could be one that never existed.
        """
        return self.sealing if self.base_text is not None else IrminsulConfig()

    @cached_property
    def renamed_from(self) -> dict[str, str]:
        """The same renames, new path to old."""
        return {new_path: old_path for old_path, new_path in self.renames.items()}

    @property
    def base_baseline(self) -> str:
        """Where the baseline was at the merge base."""
        return repo_path(self.ratchet.paths.baseline)

    def listed_before(self, directory: str) -> list[str]:
        """The files the merge base holds under `directory`, none where it cannot be listed."""
        try:
            return files_at_ref(
                self.sides.git, self.sides.repo_root, self.change.merge_base, directory
            )
        except GitChangesError:
            return []


def read_change(graph: DocGraph, change: ChangeRange) -> JudgedChange | None:
    """`change` as the seals read it, or None for a graph with no configuration or no root."""
    if graph.config is None or graph.repo_root is None:
        return None
    config = graph.config
    repo_root = graph.repo_root
    git = graph.git
    base = change.merge_base
    sides = Sides(git, repo_root, base, change.head)
    base_text = sides.before(CONFIG_FILENAME)
    return JudgedChange(
        config=config,
        change=change,
        sides=sides,
        base_text=base_text,
        base_config=_base_config(sides, base_text),
        renames=renamed_paths(git, repo_root, base, change.head),
    )


def _base_config(sides: Sides, text: str | None) -> IrminsulConfig | None:
    """The configuration the merge base is read with: its own, or the newest earlier
    version that loads where its own does not.

    No change can repair its own base, so the change that repairs the file is compared
    with the configuration from before it broke, and a setting it loosens beside the
    repair is still seen. One read per version walked, and none while the base loads
    or holds no such file."""
    loaded = parsed_config(text)
    if text is None or loaded is not None:
        return loaded
    git, repo_root = sides.git, sides.repo_root
    try:
        for commit in commits_that_changed(git, repo_root, sides.base, CONFIG_FILENAME):
            earlier = parsed_config(file_at_ref(git, repo_root, commit, CONFIG_FILENAME))
            if earlier is not None:
                return earlier
    except GitChangesError:
        pass
    return None


def joined[Row](own: Mapping[str, Row], other: Mapping[str, Row]) -> dict[str, Row]:
    """One table of the pass from the rows of two seals.

    A code both declare is refused. Merged in silence, the later row would replace the
    earlier one, and one seal could change the class or the answer of another's code.
    """
    both = sorted(own.keys() & other.keys())
    if both:
        raise ValueError(f"two seals of {CHECK_NAME} declare {', '.join(both)}")
    return {**own, **other}


def repo_path(raw: str) -> str:
    return posixpath.normpath(raw.replace("\\", "/"))


def parsed_config(text: str | None) -> IrminsulConfig | None:
    if text is None:
        return None
    try:
        return parse_snapshot(tomllib.loads(text))
    except (tomllib.TOMLDecodeError, ValueError):
        return None


def frontmatter_of(text: str) -> dict[str, object]:
    try:
        raw, _ = split_frontmatter(text)
        data = YAML(typ="safe").load(raw)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def finding(
    code: str,
    severity: Severity,
    path: str,
    message: str,
    suggestion: str | None,
    *,
    subject: str | None = None,
    about: tuple[str, ...] = (),
    line: int | None = None,
) -> Finding:
    return Finding(
        check=CHECK_NAME,
        code=code,
        severity=severity,
        message=message,
        path=Path(path),
        line=line,
        suggestion=suggestion,
        subject=subject,
        about=tuple(dict.fromkeys(about)),
    )
