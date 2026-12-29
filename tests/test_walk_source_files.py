"""Unit tests for the source walk — the same-repo and siblings layouts."""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul.checks.globs import (
    _is_within_source_root,
    is_configured_source_path,
    is_external_source_location,
    on_disk,
    resolve_display_path,
    walk_configured_source_files,
)
from irminsul.config import IrminsulConfig, Paths
from irminsul.docgraph import DocGraph, build_graph

from .conftest import git_init


def _graph(repo_root: Path, roots: list[str]) -> DocGraph:
    return build_graph(repo_root, IrminsulConfig(paths=Paths(source_roots=roots)))


def _make_tree(base: Path, files: list[str]) -> None:
    for rel in files:
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# placeholder")


def _is_external(repo_root: Path, roots: list[str], display: str) -> bool:
    return is_external_source_location(
        repo_root, roots, resolve_display_path(_graph(repo_root, roots), display)
    )


def _walk(
    repo: Path,
    *,
    roots: list[str] | None = None,
    includes: list[str] | None = None,
    excludes: list[str] | None = None,
    honor_gitignore: bool = True,
):
    config = IrminsulConfig(
        paths=Paths(
            source_roots=roots or ["src"],
            source_includes=includes or [],
            source_excludes=excludes or [],
            honor_gitignore=honor_gitignore,
        )
    )
    return walk_configured_source_files(repo, config)


def walk_source_files(repo: Path, roots: list[str]) -> tuple[list[tuple[Path, str]], list[str]]:
    result = _walk(repo, roots=roots)
    return result.files, result.missing_roots


def _symlink(link: Path, target: Path | str, *, directory: bool = False) -> None:
    try:
        link.symlink_to(target, target_is_directory=directory)
    except OSError as exc:
        pytest.skip(f"symlink creation unavailable: {exc}")


def _layout(tmp_path: Path, kind: str) -> tuple[Path, Path, list[str]]:
    """`(where the walk starts, where the tree lives, source roots)` for one layout."""
    if kind == "same-repo":
        repo = tmp_path / "repo"
        return repo, repo, ["src"]
    docs = tmp_path / "docs"
    docs.mkdir()
    return docs, tmp_path / "code", ["../code/src"]


@pytest.mark.parametrize(
    ("kind", "shown"),
    [
        ("same-repo", {"src/a.py", "src/sub/b.py"}),
        ("cross-repo", {"a.py", "sub/b.py"}),
    ],
)
def test_display_is_repo_relative_in_one_repo_and_source_root_relative_across_two(
    tmp_path: Path, kind: str, shown: set[str]
) -> None:
    walk_root, tree, roots = _layout(tmp_path, kind)
    _make_tree(tree, ["src/a.py", "src/sub/b.py"])

    entries, missing = walk_source_files(walk_root, roots)

    assert not missing
    assert shown <= {display for _, display in entries}


@pytest.mark.parametrize("kind", ["same-repo", "cross-repo"])
def test_abs_paths_are_absolute_and_point_at_the_file(tmp_path: Path, kind: str) -> None:
    walk_root, tree, roots = _layout(tmp_path, kind)
    _make_tree(tree, ["src/app.py"])

    entries, _ = walk_source_files(walk_root, roots)

    abs_paths = {abs_path for abs_path, _ in entries}
    assert any(p.name == "app.py" for p in abs_paths)
    for p in abs_paths:
        assert p.is_absolute()


@pytest.mark.parametrize(
    ("kind", "files", "kept", "hidden"),
    [
        ("same-repo", ["src/a.py", "src/.venv/hidden.py", ".git/config"], "src/a.py", ".venv"),
        ("cross-repo", ["src/app.py", "src/.cache/data.py"], "app.py", ".cache"),
    ],
)
def test_dot_directories_are_skipped(
    tmp_path: Path, kind: str, files: list[str], kept: str, hidden: str
) -> None:
    walk_root, tree, roots = _layout(tmp_path, kind)
    _make_tree(tree, files)

    entries, _ = walk_source_files(walk_root, roots)

    displays = {display for _, display in entries}
    assert kept in displays
    assert not any(hidden in d for d in displays)


def test_python_bytecode_cache_skipped_same_repo(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/a.py", "src/__pycache__/a.cpython-312.pyc"])

    entries, _ = walk_source_files(repo, ["src"])

    displays = {display for _, display in entries}
    assert "src/a.py" in displays
    assert not any("__pycache__" in d for d in displays)
    assert not any(d.endswith(".pyc") for d in displays)


def test_missing_root_reported(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()

    entries, missing = walk_source_files(repo, ["nonexistent"])

    assert entries == []
    assert "nonexistent" in missing


def test_multiple_roots_combined(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/a.py", "lib/b.py"])

    entries, missing = walk_source_files(repo, ["src", "lib"])

    assert not missing
    displays = {display for _, display in entries}
    assert "src/a.py" in displays
    assert "lib/b.py" in displays


def test_root_gitignore_excludes_files_and_directories(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/a.py", "src/generated.py", "src/cache/data.py"])
    (repo / ".git").mkdir()
    (repo / ".gitignore").write_text("src/generated.py\nsrc/cache/\n", encoding="utf-8")

    result = _walk(repo)

    assert {display for _, display in result.files} == {"src/a.py"}


def test_nested_gitignore_negation_reincludes_file(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/sub/drop.py", "src/sub/keep.py", "src/sub/data.txt"])
    (repo / "src" / "sub" / ".gitignore").write_text("*.py\n!keep.py\n", encoding="utf-8")

    result = _walk(repo)

    assert {display for _, display in result.files} == {
        "src/sub/data.txt",
        "src/sub/keep.py",
    }


def test_honor_gitignore_can_be_disabled(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/a.py", "src/generated.py"])
    (repo / "src" / ".gitignore").write_text("generated.py\n", encoding="utf-8")

    result = _walk(repo, honor_gitignore=False)

    assert {display for _, display in result.files} == {"src/a.py", "src/generated.py"}


def test_explicit_include_is_an_allow_list(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/a.py", "src/a.ts", "src/sub/b.py"])

    result = _walk(repo, includes=["src/**/*.py"])

    assert {display for _, display in result.files} == {"src/a.py", "src/sub/b.py"}


def test_explicit_exclude_vetoes_include(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/a.py", "src/generated/a.py"])

    result = _walk(
        repo,
        includes=["src/**/*.py"],
        excludes=["src/generated/**"],
    )

    assert {display for _, display in result.files} == {"src/a.py"}


def test_enclosing_ignore_cannot_hide_explicit_source_root(tmp_path: Path) -> None:
    """Configuring a root is a deliberate act; a `.gitignore` above it must not
    silently undo it. The live same-repo case is generated code: the tree is
    gitignored because it is build output, and it is a source root because docs
    still have to own it.

    Only the pattern that would hide the root itself is dropped. Patterns that
    select files *within* the root are ordinary excludes and still apply — the
    root is un-hidden, not un-filtered."""
    repo = tmp_path / "repo"
    _make_tree(repo, ["generated/api.py", "generated/scratch.py"])
    (repo / ".git").mkdir()
    (repo / ".gitignore").write_text("/generated/\ngenerated/scratch.py\n", encoding="utf-8")

    result = _walk(repo, roots=["generated"])

    assert {display for _, display in result.files} == {"generated/api.py"}


def test_enclosing_ignore_cannot_hide_a_multi_segment_source_root(tmp_path: Path) -> None:
    """The same rule, for a root more than one segment below the git root. The
    pattern that hides the root is matched against the root's path *relative to
    the directory holding the .gitignore*, so a one-segment root would never
    exercise that translation."""
    repo = tmp_path / "repo"
    _make_tree(repo, ["build/generated/api.py", "build/generated/scratch.py"])
    (repo / ".git").mkdir()
    (repo / ".gitignore").write_text(
        "/build/generated/\nbuild/generated/scratch.py\n", encoding="utf-8"
    )

    result = _walk(repo, roots=["build/generated"])

    assert {display for _, display in result.files} == {"build/generated/api.py"}


def test_cross_repo_uses_nearest_repository_gitignore(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / ".git").mkdir()
    code = tmp_path / "code"
    _make_tree(code, ["src/a.py", "src/generated.py"])
    (code / ".git").mkdir()
    (code / ".gitignore").write_text("src/generated.py\n", encoding="utf-8")

    result = _walk(docs, roots=["../code/src"])

    assert {display for _, display in result.files} == {"a.py"}


def test_safe_file_symlink_keeps_lexical_path(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/target.py"])
    _symlink(repo / "src" / "alias.py", "target.py")

    result = _walk(repo)

    assert {display for _, display in result.files} == {"src/alias.py", "src/target.py"}
    assert result.issues == []


def test_source_root_containment_is_checked_on_resolved_paths(tmp_path: Path) -> None:
    source_root = tmp_path / "repo" / "src"
    _make_tree(tmp_path, ["repo/src/a.py", "repo/outside.py"])

    assert _is_within_source_root(source_root / "a.py", source_root) is True
    assert _is_within_source_root(tmp_path / "repo" / "outside.py", source_root) is False


def test_escaping_file_symlink_is_omitted_and_reported(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/a.py", "outside.py"])
    _symlink(repo / "src" / "escape.py", repo / "outside.py")

    result = _walk(repo)

    assert {display for _, display in result.files} == {"src/a.py"}
    assert [(issue.kind, issue.path) for issue in result.issues] == [
        ("source-root-escape", "src/escape.py")
    ]


def test_broken_file_symlink_is_omitted_and_reported(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/a.py"])
    _symlink(repo / "src" / "broken.py", "missing.py")

    result = _walk(repo)

    assert {display for _, display in result.files} == {"src/a.py"}
    assert [(issue.kind, issue.path) for issue in result.issues] == [
        ("broken-symlink", "src/broken.py")
    ]


def test_directory_symlink_is_not_traversed(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/a.py", "elsewhere/hidden.py"])
    _symlink(repo / "src" / "linked", repo / "elsewhere", directory=True)

    result = _walk(repo)

    assert {display for _, display in result.files} == {"src/a.py"}


def test_deleted_path_policy_normalizes_windows_separators(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/a.py"])
    config = IrminsulConfig(paths=Paths(source_roots=["src"]))

    assert is_configured_source_path(repo, config, "src\\a.py") is True


def test_deleted_path_policy_honors_excludes_and_gitignore(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/a.py"])
    (repo / "src" / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    config = IrminsulConfig(paths=Paths(source_roots=["src"], source_excludes=["src/excluded.py"]))

    assert is_configured_source_path(repo, config, "src/a.py") is True
    assert is_configured_source_path(repo, config, "src/excluded.py") is False
    assert is_configured_source_path(repo, config, "src/ignored.py") is False


def test_resolve_display_path_round_trips_the_walks_own_spelling(tmp_path: Path) -> None:
    """The resolver is the inverse of `_display_path`, so every display the walk
    emits must resolve back to the file it came from — in both layouts. This is
    the property `claims[].evidence` relies on to speak one spelling."""
    docs = tmp_path / "docs"
    docs.mkdir()
    _make_tree(docs, ["src/in_repo.py"])
    code = tmp_path / "code"
    _make_tree(code, ["src/pkg/core.py"])

    roots = ["src", "../code/src"]
    result = _walk(docs, roots=roots)
    displays = {display for _, display in result.files}

    assert displays == {"src/in_repo.py", "pkg/core.py"}
    for abs_path, display in result.files:
        assert resolve_display_path(_graph(docs, roots), display) == abs_path


def test_resolve_display_path_prefers_the_walked_sibling_file(tmp_path: Path) -> None:
    """The resolver answers the way the walk does. A docs-repo file that no
    source root covers is never walked, so the spelling it shares with a
    sibling source file names the sibling one — the file `describes:`
    and `coverage` already read. Reading the docs-repo file
    instead sent `claims[].evidence` to a different file than every other
    subsystem, with nothing reported."""
    docs = tmp_path / "docs"
    docs.mkdir()
    _make_tree(docs, ["pkg/core.py"])
    code = tmp_path / "code"
    _make_tree(code, ["src/pkg/core.py"])

    resolved = resolve_display_path(_graph(docs, ["../code/src"]), "pkg/core.py")

    assert resolved == code / "src" / "pkg" / "core.py"


def test_resolve_display_path_keeps_pruned_spellings_repo_relative(tmp_path: Path) -> None:
    """The walk prunes dot directories even inside a sibling root, so
    `.github/workflows/ci.yml` is never a source display and still names the
    docs repo's own workflow — the `enabled` evidence a claim means by it —
    when the code repo has one at the same path. With no docs-repo file the
    sibling one resolves last, so the spelling is not simply refused."""
    docs = tmp_path / "docs"
    docs.mkdir()
    _make_tree(docs, [".github/workflows/ci.yml"])
    code = tmp_path / "code"
    _make_tree(code, [".github/workflows/ci.yml", "src/core.py"])
    bare = tmp_path / "bare"
    bare.mkdir()

    assert (
        resolve_display_path(_graph(docs, ["../code"]), ".github/workflows/ci.yml")
        == docs / ".github" / "workflows" / "ci.yml"
    )
    assert (
        resolve_display_path(_graph(bare, ["../code"]), ".github/workflows/ci.yml")
        == code / ".github" / "workflows" / "ci.yml"
    )


def test_globs_warns_when_two_files_share_one_display_path(tmp_path: Path) -> None:
    """`_display_path` is not injective, so the resolver is only a left inverse.
    Two sibling roots each holding `a.py` encode to the same spelling, and then
    no `describes` pattern or `claims[].evidence` entry can mean one of them.
    Nothing can disambiguate it, so it is reported instead of guessed at."""
    from irminsul.checks.globs import GlobsCheck
    from irminsul.config import IrminsulConfig, Paths
    from irminsul.docgraph import build_graph

    docs = tmp_path / "docs"
    (docs / "docs").mkdir(parents=True)
    _make_tree(tmp_path / "code", ["a.py"])
    _make_tree(tmp_path / "code2", ["a.py"])
    config = IrminsulConfig(paths=Paths(docs_root="docs", source_roots=["../code", "../code2"]))

    findings = GlobsCheck().run(build_graph(docs, config))

    ambiguous = [f for f in findings if f.code == "globs/ambiguous-source-display"]
    assert len(ambiguous) == 1
    assert ambiguous[0].severity.value == "warning"
    assert "'a.py' names 2 files" in ambiguous[0].message


def test_globs_overlapping_roots_are_not_a_display_collision(tmp_path: Path) -> None:
    """Overlapping in-repo roots walk a file once per root, and every walk emits
    the same repo-relative display for the same file. That is one file with one
    spelling, not two files sharing one — the resolver has nothing to guess at,
    so no warning may fire."""
    from irminsul.checks.globs import GlobsCheck
    from irminsul.config import IrminsulConfig, Paths
    from irminsul.docgraph import build_graph

    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    _make_tree(repo, ["src/a.py", "src/sub/b.py"])
    config = IrminsulConfig(paths=Paths(docs_root="docs", source_roots=["src", "src/sub"]))

    findings = GlobsCheck().run(build_graph(repo, config))

    assert [f for f in findings if f.code == "globs/ambiguous-source-display"] == []


def test_globs_warns_when_a_sibling_file_shadows_a_docs_repo_file(tmp_path: Path) -> None:
    """A widened sibling root makes the code repo's `README.md` display as
    `README.md`, the spelling of the docs repo's own readme. The walk never
    visits the docs-repo file, so a collision map built from walked files
    alone could not see the case its own docstring named. The resolver reads
    the sibling file, which leaves the docs-repo one unnameable; that is
    reported rather than left for a claim to discover."""
    from irminsul.checks.globs import GlobsCheck
    from irminsul.config import IrminsulConfig, Paths
    from irminsul.docgraph import build_graph

    docs = tmp_path / "docs"
    (docs / "docs").mkdir(parents=True)
    _make_tree(docs, ["README.md"])
    _make_tree(tmp_path / "code", ["README.md", "src/core.py"])
    config = IrminsulConfig(paths=Paths(docs_root="docs", source_roots=["../code"]))

    findings = GlobsCheck().run(build_graph(docs, config))

    ambiguous = [f for f in findings if f.code == "globs/ambiguous-source-display"]
    assert len(ambiguous) == 1
    assert "'README.md' names 2 files" in ambiguous[0].message
    assert (docs / "README.md").resolve().as_posix() in ambiguous[0].message
    assert (tmp_path / "code" / "README.md").resolve().as_posix() in ambiguous[0].message


def test_globs_stays_quiet_when_every_display_is_unique(tmp_path: Path) -> None:
    from irminsul.checks.globs import GlobsCheck
    from irminsul.config import IrminsulConfig, Paths
    from irminsul.docgraph import build_graph

    docs = tmp_path / "docs"
    (docs / "docs").mkdir(parents=True)
    _make_tree(tmp_path / "code", ["a.py"])
    _make_tree(tmp_path / "code2", ["b.py"])
    config = IrminsulConfig(paths=Paths(docs_root="docs", source_roots=["../code", "../code2"]))

    findings = GlobsCheck().run(build_graph(docs, config))

    assert [f for f in findings if f.code == "globs/ambiguous-source-display"] == []


def test_globs_does_not_count_a_docs_repo_file_git_ignores_as_shadowed(tmp_path: Path) -> None:
    """The ignored copy exists on one machine and names nothing, so the display names one file."""
    from irminsul.checks.globs import GlobsCheck

    docs = tmp_path / "docs"
    (docs / "docs").mkdir(parents=True)
    _make_tree(docs, ["NOTES.md", "irminsul.toml"])
    (docs / ".gitignore").write_text("NOTES.md\n", encoding="utf-8")
    git_init(docs)
    _make_tree(tmp_path / "code", ["NOTES.md"])

    findings = GlobsCheck().run(_graph(docs, ["../code"]))

    assert [f for f in findings if f.code == "globs/ambiguous-source-display"] == []


def test_resolve_display_path_does_not_search_roots_inside_the_repo(tmp_path: Path) -> None:
    """Files under an in-repo source root already display repo-relative, so
    searching that root would make a second spelling resolve: `evidence:
    core.py` would silently mean `src/core.py` instead of being the error it
    is. The skip is live behavior, not a shortcut."""
    repo = tmp_path / "repo"
    _make_tree(repo, ["src/core.py"])

    assert resolve_display_path(_graph(repo, ["src"]), "src/core.py") == repo / "src" / "core.py"
    assert resolve_display_path(_graph(repo, ["src"]), "core.py") is None


def test_resolve_display_path_rejects_escapes_and_misses(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    code = tmp_path / "code"
    _make_tree(code, ["src/pkg/core.py"])

    assert resolve_display_path(_graph(docs, ["../code/src"]), "../code/src/pkg/core.py") is None
    assert resolve_display_path(_graph(docs, ["../code/src"]), "pkg/gone.py") is None
    assert resolve_display_path(_graph(docs, ["../code/src"]), "/etc/passwd") is None


def test_is_external_source_location_applies_the_walks_exclusions(tmp_path: Path) -> None:
    """The walk never returns files under a dot directory, `__pycache__`, or
    bytecode suffixes, and the in-repo classifier refuses the identical
    spelling. Containment alone made `.hidden/x.py` resolving into the sibling
    repo read as source — the opposite classification of the same path
    in-repo."""
    docs = tmp_path / "docs"
    docs.mkdir()
    code = tmp_path / "code"
    _make_tree(
        code,
        [
            "src/ok.py",
            "src/.hidden/x.py",
            "src/.github/workflows/ci.yml",
            "src/__pycache__/m.pyc",
        ],
    )

    roots = ["../code/src"]

    assert _is_external(docs, roots, "ok.py")
    assert not _is_external(docs, roots, ".hidden/x.py")
    assert not _is_external(docs, roots, ".github/workflows/ci.yml")
    assert not _is_external(docs, roots, "__pycache__/m.pyc")


def test_external_display_for_path_encodes_the_walks_spelling(tmp_path: Path) -> None:
    """The encode direction of `resolve_display_path`: the real location of a
    sibling source file maps to the display the whole tool speaks."""
    from irminsul.checks.globs import external_display_for_path

    docs = tmp_path / "docs"
    docs.mkdir()
    code = tmp_path / "code"
    _make_tree(code, ["src/pkg/core.py"])

    roots = ["../code/src"]
    assert (
        external_display_for_path(_graph(docs, roots), code / "src" / "pkg" / "core.py")
        == "pkg/core.py"
    )
    assert external_display_for_path(_graph(docs, roots), tmp_path / "stray.py") is None


def test_external_display_for_path_spells_a_sibling_file_git_ignores(tmp_path: Path) -> None:
    """A user holds its real path, and no doc names it, so it has a spelling and names nothing."""
    from irminsul.checks.globs import external_display_for_path

    docs = tmp_path / "docs"
    docs.mkdir()
    code = tmp_path / "code"
    _make_tree(code, ["src/core.py", "src/gen/client.py"])
    (code / ".gitignore").write_text("gen/\n", encoding="utf-8")
    git_init(code)
    graph = _graph(docs, ["../code/src"])

    assert resolve_display_path(graph, "gen/client.py") is None
    assert external_display_for_path(graph, code / "src" / "gen" / "client.py") == "gen/client.py"


def test_external_display_for_path_refuses_a_colliding_spelling(tmp_path: Path) -> None:
    """When the display would decode to a different file — two external roots
    both holding `pkg/core.py`, where the first root's file is what
    `resolve_display_path` answers — mapping the second root's file to it
    would silently answer about the wrong file, so the encode refuses."""
    from irminsul.checks.globs import external_display_for_path

    docs = tmp_path / "docs"
    docs.mkdir()
    code = tmp_path / "code"
    _make_tree(code, ["src/pkg/core.py"])
    code2 = tmp_path / "code2"
    _make_tree(code2, ["src/pkg/core.py"])
    roots = ["../code/src", "../code2/src"]

    assert (
        external_display_for_path(_graph(docs, roots), code / "src" / "pkg" / "core.py")
        == "pkg/core.py"
    )
    assert external_display_for_path(_graph(docs, roots), code2 / "src" / "pkg" / "core.py") is None


def test_external_display_for_path_maps_a_file_not_created_yet_only_when_nothing_collides(
    tmp_path: Path,
) -> None:
    """A file that is not there has nothing to decode to, so its spelling is accepted unless
    the spelling already names a file; without the flag it is still refused."""
    from irminsul.checks.globs import external_display_for_path

    docs = tmp_path / "docs"
    docs.mkdir()
    code = tmp_path / "code"
    _make_tree(code, ["src/pkg/core.py"])
    roots = ["../code/src"]
    fresh = code / "src" / "pkg" / "fresh.py"

    assert external_display_for_path(_graph(docs, roots), fresh) is None
    assert (
        external_display_for_path(_graph(docs, roots), fresh, not_yet_created=True)
        == "pkg/fresh.py"
    )
    other = tmp_path / "code2" / "src" / "pkg" / "core.py"
    assert (
        external_display_for_path(
            _graph(docs, ["../code/src", "../code2/src"]), other, not_yet_created=True
        )
        is None
    )
    assert (
        external_display_for_path(_graph(docs, roots), tmp_path / "stray.py", not_yet_created=True)
        is None
    )


def test_is_external_source_location_only_covers_roots_outside_the_repo(tmp_path: Path) -> None:
    """In-repo source is classified by its repo-relative prefix, so the disk
    test exists only for the siblings case where no prefix survives."""
    docs = tmp_path / "docs"
    docs.mkdir()
    _make_tree(docs, ["src/in_repo.py", "notes/thing.md"])
    code = tmp_path / "code"
    _make_tree(code, ["src/pkg/core.py"])

    roots = ["src", "../code/src"]

    assert _is_external(docs, roots, "pkg/core.py")
    assert not _is_external(docs, roots, "src/in_repo.py")
    assert not _is_external(docs, roots, "notes/thing.md")


def test_a_path_that_climbs_or_is_absolute_is_no_display(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    _make_tree(tmp_path / "code", ["src/a.py", "README.md"])
    _make_tree(docs, ["notes.md"])
    graph = _graph(docs, ["../code/src"])

    assert on_disk(graph, "a.py")
    assert on_disk(graph, "notes.md")
    assert not on_disk(graph, "../README.md")
    assert not on_disk(graph, "../code/README.md")
    assert not on_disk(graph, (docs / "notes.md").as_posix())
