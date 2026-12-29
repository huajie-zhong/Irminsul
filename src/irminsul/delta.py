"""`check --delta`: report only findings introduced by the working tree.

Mechanism: check out the base rev into a scratch `git worktree`, make the same
run there, and keep only worktree findings whose fingerprint (check, path,
message — see `irminsul.baseline`) does not appear in the base run. The pieces
live here; `checks.pipeline.run_delta` puts them together. Reuses baseline's
fingerprint so "new" means the same thing under `--delta` as it does under the
baseline ratchet.

The scratch worktree lives under the system temp dir, never inside the
target repo, and is removed unconditionally. `git worktree add --detach`
never touches the caller's working tree or index.
"""

from __future__ import annotations

import re
import shutil
import tempfile
import time
from collections import Counter
from collections.abc import Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from git import GitCommandError, InvalidGitRepositoryError, NoSuchPathError, Repo

from irminsul.baseline import finding_fingerprint, may_be_debt
from irminsul.checks.base import Finding
from irminsul.errors import UserError
from irminsul.git.changes import (
    GitChangesError,
    option_refusal,
    reads_as_option,
    working_tree_changed_paths,
)
from irminsul.git.mtime import git_root_for
from irminsul.git.reader import GitReader

if TYPE_CHECKING:
    from irminsul.config import IrminsulConfig


class DeltaError(UserError):
    """Raised when `--delta` cannot produce a base-rev comparison."""


class UnchangedTreeError(DeltaError):
    """The base names the tree the checks read, so there is nothing to compare: every
    finding would be pre-existing, and a run reporting none would have measured nothing.
    Each caller states the remedy its own flags offer."""

    def __init__(self, rev: str, remedy: str) -> None:
        super().__init__(
            f"the tree the checks read is identical to {rev}, so there is nothing to compare; "
            f"{remedy}"
        )
        self.rev = rev


@dataclass(frozen=True)
class DeltaResult:
    new: list[Finding]
    pre_existing: int


#: The two ways a finding message names a position in a file: `at line 9`, and the
#: `path.ext:9` form. Only these are blanked. Blanking every digit instead would conceal the
#: figure that *is* the violation — `widened from 30 to 100` and `widened from 30 to 3650`
#: would both read `widened from # to #`, so a worse weakening of the gate would pass as the
#: one already there.
_LOCATION = re.compile(r"(\bline )\d+|(\.[A-Za-z0-9]{1,8}:)\d+")


def _blank_locations(message: str) -> str:
    return _LOCATION.sub(lambda m: (m.group(1) or m.group(2)) + "#", message)


def _kind(finding: Finding) -> tuple[str, str, str, str]:
    """This finding's identity with the positions in its message blanked.

    Positions only. A message differing in a *word* or in any other *figure* describes a
    different problem — `missing 'audience'` and `missing 'status'` are two facts about one
    file, and `30` against `3650` is the whole content of a threshold finding — so merging
    either would hide a real regression behind a fix. A message differing only in where it
    points is the same violation seen from a file that shifted under it.
    """
    return (
        finding.check,
        finding.code,
        finding.path.as_posix() if finding.path else "",
        _blank_locations(finding.message),
    )


def compute_delta(worktree_findings: list[Finding], base_findings: list[Finding]) -> DeltaResult:
    """Split worktree findings into new (not in the base run) and pre-existing.

    All severities are compared the same way — unlike the baseline ratchet, info findings
    are not special-cased, since delta's job is "did this diff cause it", not "is it debt
    worth tracking". What may count as pre-existing is the baseline's own rule,
    `may_be_debt`: a finding from outside the check registry, or one auditing a
    suppression, is new however many times the base run reported it. The base checkout of a
    shallow clone is just as shallow, so treating its `history-depth` finding as already there
    would turn a blind run into a passing one.

    Matched in two passes, because a fingerprint is `(check, path, message)` and some
    messages carry a line number: `duplicate-block` says "repeats the one at line 9", so
    inserting an unrelated paragraph above the pair rewrites the message, and the untouched
    violation would read as newly introduced. The second pass pairs what is left by the
    same message with its figures blanked, counting occurrences — so a violation that only
    moved is recognised, a second one of the same shape in the same file is still new, and
    a message differing in any word at all is left alone.
    """
    debt = [f for f in base_findings if may_be_debt(f)]
    unmatched_fingerprints = Counter(finding_fingerprint(f) for f in debt)
    unmatched_kinds = Counter(_kind(f) for f in debt)

    pre_existing = 0
    undecided: list[Finding] = []
    for finding in worktree_findings:
        fingerprint = finding_fingerprint(finding)
        if may_be_debt(finding) and unmatched_fingerprints[fingerprint] > 0:
            unmatched_fingerprints[fingerprint] -= 1
            unmatched_kinds[_kind(finding)] -= 1
            pre_existing += 1
        else:
            undecided.append(finding)

    new: list[Finding] = []
    for finding in undecided:
        kind = _kind(finding)
        if may_be_debt(finding) and unmatched_kinds[kind] > 0:
            unmatched_kinds[kind] -= 1
            pre_existing += 1
        else:
            new.append(finding)
    return DeltaResult(new=new, pre_existing=pre_existing)


def cross_repo_trees(repo_root: Path, config: IrminsulConfig) -> list[str]:
    """Configured trees owned by a git repository other than `repo_root`'s.

    `git worktree add` checks out tracked files only, so a tree that belongs to
    another repository is simply absent from the base checkout. In the siblings
    layout that is the code repo `source_roots` and `test_roots` reach through
    `../`. Checked per configured root rather than by scanning the tree, so an
    unrelated vendored checkout never trips it.

    `docs_root` is inspected too, even though no supported layout puts it in
    another repository. This is not layout policing: `--delta` is answering
    "which findings are new", and a `docs_root` carrying its own `.git` — an
    ordinary git submodule is enough — is absent from the base worktree exactly
    the way a sibling code repo is, so every pre-existing finding in the docs
    tree comes back as new. A refusal is recoverable; a confidently inverted
    answer is not, and telling the two shapes apart costs one element in this
    loop.

    A configured root that is missing on disk is skipped — the source walk
    already reports it, and its absence says nothing about the layout.
    """
    own_root = git_root_for(repo_root)
    if own_root is None:
        return []
    own_resolved = own_root.resolve()
    outside: list[str] = []
    for rel in (config.paths.docs_root, *config.paths.source_roots, *config.paths.test_roots):
        tree = (repo_root / rel).resolve()
        if not tree.is_dir():
            continue
        owner = git_root_for(tree)
        if owner is None or owner.resolve() != own_resolved:
            outside.append(rel)
    return outside


def base_is_the_working_tree(repo_root: Path, config: IrminsulConfig, base_rev: str) -> bool:
    """Whether comparing against `base_rev` would compare the tree with itself.

    Asking the trees rather than the flags: `--delta-base HEAD`, and the sha `HEAD`
    resolves to, name exactly the state the default does, so keying the refusal to
    `--delta-base` being absent would leave the same vacuous run one spelling away.
    """
    if reads_as_option(base_rev):
        return False
    git = GitReader(project=repo_root)
    base_tree = git.text(repo_root, "rev-parse", f"{base_rev}^{{tree}}")
    head_tree = git.text(repo_root, "rev-parse", "HEAD^{tree}")
    if base_tree is None or base_tree.strip() != (head_tree or "").strip():
        return False
    return not _changes_the_checks_can_see(git, repo_root, config)


def _changes_the_checks_can_see(git: GitReader, repo_root: Path, config: IrminsulConfig) -> bool:
    """Whether the working tree differs from HEAD anywhere a check would look.

    Not "is the tree dirty": `working_tree_changed_paths` lists untracked files too, so
    one scratch file beside the repository would turn the same-tree refusal into a green run
    that suppresses every finding in the tree. A file no configured walk reads cannot
    change what `--delta` would compare.
    """
    from irminsul.config import CONFIG_FILENAME, docs_root_prefix, repo_path

    named = (
        docs_root_prefix(config),
        *config.paths.source_roots,
        *config.paths.extra_docs,
        *config.paths.history_docs,
    )
    watched = {
        CONFIG_FILENAME,
        ".github/workflows",
        *(repo_path(name) for name in named),
    }
    try:
        changed = working_tree_changed_paths(git, repo_root)
    except GitChangesError:
        return True  # let the delta machinery report the git problem itself
    return any(
        path == watched_path
        or path.startswith(f"{watched_path.rstrip('/')}/")
        or watched_path == "."
        for path in changed
        for watched_path in watched
    )


def verify_single_repo_topology(repo_root: Path, config: IrminsulConfig) -> None:
    """Raise `DeltaError` when `--delta` would silently compare against a tree
    the base checkout cannot contain.

    Of the two supported layouts this guards exactly one: `siblings`, where the
    code repo is a separate git repository that `git worktree add` cannot
    reproduce. It also catches a configured tree that answers to another
    repository for reasons no layout chose — a docs submodule, say. Without the
    guard the base run finds nothing under those roots, so every finding over
    them survives as "new" — the exact inversion of what `--delta` promises,
    delivered with a nonzero exit and no warning.

    This is the only place the refusal is decided.
    """
    outside = cross_repo_trees(repo_root, config)
    if not outside:
        return
    roots = ", ".join(repr(r) for r in outside)
    raise DeltaError(
        f"--delta cannot compare across a repository boundary: {roots} "
        f"belong(s) to a different git repository than {repo_root}. "
        "`git worktree add` checks out tracked files only, so the base "
        "checkout would omit them and every finding over them would be "
        "reported as new. Re-run `check` without --delta, and say what the "
        "other repository changed with `check --diff <base> --source-diff <ref>`."
    )


@contextmanager
def pristine_checkout(repo_root: Path, rev: str) -> Generator[Path, None, None]:
    """Check out `rev` into a scratch `git worktree` and yield its root.

    `repo_root` must itself be a git worktree root: there is no parent-directory search.
    The scratch worktree is removed in a `finally` block even if the caller raises. A `rev`
    that begins with a dash raises `DeltaError` before anything is created, because git
    would read it as an option of `worktree add`.
    """
    if reads_as_option(rev):
        raise DeltaError(f"could not check out --delta-base {rev!r}: {option_refusal(rev)}")
    try:
        repo = Repo(repo_root, search_parent_directories=False)
    except (InvalidGitRepositoryError, NoSuchPathError) as e:
        raise DeltaError(
            f"no git repository with commit history found at {repo_root}; "
            "--delta needs one to check out --delta-base"
        ) from e

    # Resolve the temp root: the system temp dir is a symlink on macOS
    # (/var -> /private/var) and can be an 8.3 short name on Windows, while the
    # doc walk yields fully resolved paths. An unresolved root here makes
    # `parse_doc`'s `relative_to(repo_root)` raise for every doc it finds.
    scratch_parent = Path(tempfile.mkdtemp(prefix="irminsul-delta-")).resolve()
    scratch_dir = scratch_parent / "base"
    try:
        try:
            status, _, stderr = repo.git.worktree(
                "add",
                "--detach",
                str(scratch_dir),
                rev,
                with_exceptions=False,
                with_extended_output=True,
            )
            if status:
                raise DeltaError(
                    f"could not check out --delta-base {rev!r} (git exited {status}): "
                    f"{stderr.strip()}"
                )
        finally:
            # Release the handle before the yield rather than after. The caller
            # runs a full check pass in there — seconds, not milliseconds — and
            # `repo` goes unused for all of it, while GitPython keeps a
            # persistent git process alive behind it. `_remove_worktree` retries
            # precisely because Windows can still be holding the checkout open.
            repo.close()
        try:
            yield scratch_dir
        finally:
            cleanup_repo = Repo(repo_root, search_parent_directories=False)
            try:
                _remove_worktree(cleanup_repo, scratch_dir)
            finally:
                cleanup_repo.close()
    finally:
        shutil.rmtree(scratch_parent, ignore_errors=True)


def _remove_worktree(repo: Repo, scratch_dir: Path) -> None:
    """Best-effort, retrying removal. Windows can hold file-lock handles open
    briefly after a checkout, so a plain `worktree remove` can transiently
    fail; retry with backoff, then fall back to `worktree prune` so the main
    repo's `.git/worktrees` metadata never leaks a stale entry."""
    attempts = 5
    for attempt in range(attempts):
        try:
            repo.git.worktree("remove", "--force", str(scratch_dir))
            return
        except GitCommandError:
            if attempt == attempts - 1:
                break
            time.sleep(0.2 * (attempt + 1))
    with suppress(GitCommandError):
        repo.git.worktree("prune")
