"""Tests for the places `list review --changed` lists because they still hold words of a
sentence the change rewrote or deleted, marked `rewritten-copy`.

Each test builds a small repository, commits it at a fixed instant, rewrites or deletes one
sentence of a doc in a second commit, and reads the queue of that commit under
`--committed-only`, so what it lists was selected by the change alone.
"""

from __future__ import annotations

import datetime as _dt
import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from irminsul.listing import review
from irminsul.listing.review import MARKER_MEANINGS, REWRITTEN_COPY_WORDS

from .conftest import (
    commit_all,
    git,
    invoke,
    invoke_json,
    line_of,
    seed_repo,
    write,
    write_config,
    write_doc,
)

SEEDED = _dt.datetime(2024, 1, 1, 12, tzinfo=_dt.UTC)
LATER = _dt.datetime(2024, 2, 1, 12, tzinfo=_dt.UTC)

MARKER = "rewritten-copy"
GUIDE = "docs/guides/private-docs.md"
OTHER_DOC = "docs/guides/other-guide.md"
PY_FILE = "src/app/messages.py"
J2_FILE = "src/app/templates/code-pr.yml.j2"

OLD = (
    "The two repositories have separate histories, so without a second workflow a code "
    "change is judged by nothing until somebody opens a docs pull request."
)
NEW = (
    "The two repositories have separate histories, so without a second workflow no gate "
    "runs on a code change until somebody opens a docs pull request."
)
KEPT = "Nothing else in this guide is about the second workflow."

PY_COPY = (
    "MESSAGE = (\n"
    '    "the second workflow is missing, so a code change is "\n'
    '    "judged by nothing until somebody opens a docs pull request, and that is late."\n'
    ")\n"
)
J2_COPY = (
    "name: code-pr\n"
    "# Without this file a code change is judged\n"
    "# by nothing until somebody opens a docs\n"
    "# pull request in the other repository.\n"
    "on: pull_request\n"
)
PROSE_COPY = "A code change is judged by nothing until somebody opens a docs pull request."

POOL = [f"w{index}x" for index in range(40)]


def _run(count: int, start: int = 0) -> str:
    return " ".join(POOL[start : start + count])


def _guide(*sentences: str) -> str:
    return "\n\n".join(sentences) + "\n"


def _write_repo(
    root: Path,
    guide: str | None = None,
    files: dict[str, str] | None = None,
    *,
    paths_extra: str = "",
    extra_docs: tuple[str, ...] = ("README.md",),
    source_roots: tuple[str, ...] = ("src",),
) -> None:
    write_config(
        root,
        source_roots=list(source_roots),
        extra=f"extra_docs = {json.dumps(list(extra_docs))}\n{paths_extra}",
    )
    write_doc(root, GUIDE, doc_id="private-docs", body=guide or _guide(OLD, KEPT))
    write_doc(root, OTHER_DOC, doc_id="other-guide", body="Nothing here.\n")
    write(root, "README.md", "# App\n\nNothing here.\n")
    write(root, "src/app/__init__.py", "")
    for rel, text in (files or {}).items():
        write(root, rel, text)


def _repo(
    root: Path,
    guide: str | None = None,
    files: dict[str, str] | None = None,
    *,
    paths_extra: str = "",
    extra_docs: tuple[str, ...] = ("README.md",),
    source_roots: tuple[str, ...] = ("src",),
) -> str:
    """A repository with the guide, one other live doc and the files named, committed whole."""
    _write_repo(
        root,
        guide,
        files,
        paths_extra=paths_extra,
        extra_docs=extra_docs,
        source_roots=source_roots,
    )
    return seed_repo(root, "seed", when=SEEDED)


def _rewrite(root: Path, guide: str, files: dict[str, str] | None = None) -> None:
    write_doc(root, GUIDE, doc_id="private-docs", body=guide)
    for rel, text in (files or {}).items():
        write(root, rel, text)
    commit_all(root, "rewrite", when=LATER)


def _queue(root: Path, base: str, *args: str, flag: str = "--changed") -> list[dict[str, Any]]:
    report = invoke_json(root, "list", "review", flag, "--base-ref", base, *args)
    items: list[dict[str, Any]] = report["items"]
    return items


def _copies(root: Path, base: str) -> list[dict[str, Any]]:
    items = _queue(root, base, "--committed-only")
    return [item for item in items if MARKER in item["markers"]]


def test_a_rewritten_sentence_lists_its_copies_in_a_string_and_in_a_wrapped_comment(
    tmp_path: Path,
) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY, J2_FILE: J2_COPY})
    _rewrite(tmp_path, "## A new heading\n\n" + _guide(NEW, KEPT))
    line = line_of(tmp_path, GUIDE, "The two repositories")

    found = {item["path"]: item for item in _copies(tmp_path, base)}

    assert set(found) == {PY_FILE, J2_FILE}
    assert found[PY_FILE]["line"] == 2
    assert found[PY_FILE]["sentence"] == (
        '"the second workflow is missing, so a code change is " '
        '"judged by nothing until somebody opens a docs pull request, and that is late."'
    )
    assert found[J2_FILE]["line"] == 2
    assert found[J2_FILE]["sentence"].startswith(
        "# Without this file a code change is judged # by nothing until somebody"
    )
    for item in found.values():
        assert item["markers"] == [MARKER]
        assert item["rewritten_from"] == {"path": GUIDE, "line": line, "was": OLD, "now": NEW}


SHARED = "alpha bravo charlie delta echo foxtrot golf hotel india juliet"
WORDS_BEHIND_A_CHANGE_OF_SPELLING = {
    "a link target": "alpha bravo charlie [delta echo](../x/target.md) foxtrot golf hotel india juliet",
    "an html comment": "alpha bravo charlie delta echo <!-- pin: 1234 --> foxtrot golf hotel india juliet",
    "capitals": SHARED.title(),
}


@pytest.mark.parametrize("spelling", WORDS_BEHIND_A_CHANGE_OF_SPELLING)
def test_a_run_of_words_is_read_past_what_is_not_a_word(tmp_path: Path, spelling: str) -> None:
    assert REWRITTEN_COPY_WORDS <= len(SHARED.split()) - 1
    old = f"The lead sentence says {WORDS_BEHIND_A_CHANGE_OF_SPELLING[spelling]}."
    copy = f'X = "{SHARED}"\n'
    base = _repo(tmp_path, guide=_guide(old), files={PY_FILE: copy})
    _rewrite(tmp_path, _guide("A different sentence says something else altogether."))

    assert [item["path"] for item in _copies(tmp_path, base)] == [PY_FILE]


def test_a_deleted_sentence_lists_its_copy_with_no_new_sentence(tmp_path: Path) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY})
    line = line_of(tmp_path, GUIDE, "The two repositories")
    _rewrite(tmp_path, _guide(KEPT))

    (item,) = _copies(tmp_path, base)

    assert item["path"] == PY_FILE
    assert item["rewritten_from"] == {"path": GUIDE, "line": line, "was": OLD, "now": None}


def test_a_copy_the_change_also_edited_is_not_listed(tmp_path: Path) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY, J2_FILE: J2_COPY})
    _rewrite(tmp_path, _guide(NEW, KEPT), {PY_FILE: PY_COPY.replace("is late", "is too late")})

    assert [item["path"] for item in _copies(tmp_path, base)] == [J2_FILE]


def test_a_sentence_that_was_only_re_wrapped_lists_nothing(tmp_path: Path) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY})
    words = OLD.split()
    wrapped = "\n".join(" ".join(words[start : start + 9]) for start in range(0, len(words), 9))
    _rewrite(tmp_path, _guide(wrapped, KEPT))

    assert _copies(tmp_path, base) == []


STEPS = (
    "1. Open the repository settings and choose the branch protection page for main.\n"
    "2. Require the status check named docs before a pull request may be merged here.\n"
    "3. Save the rule and confirm that a pull request with a failing check is blocked.\n"
)
STEP_COPY = (
    'X = "3. Save the rule and confirm that a pull request with a failing check is blocked"\n'
)


def test_a_renumbered_list_item_lists_nothing(tmp_path: Path) -> None:
    base = _repo(tmp_path, guide=STEPS, files={PY_FILE: STEP_COPY})
    after_removal = (
        "2. Require the status check named docs before a pull request may be merged here.\n"
    )
    after_removal = after_removal.replace("2.", "1.") + STEPS.splitlines()[2].replace("3.", "2.")
    _rewrite(tmp_path, after_removal + "\n")

    queued = _queue(tmp_path, base, "--committed-only", flag="--written")
    assert [item["sentence"][:2] for item in queued] == ["1."]
    assert _copies(tmp_path, base) == []


def test_a_run_of_the_size_is_listed_and_a_shorter_one_is_not(tmp_path: Path) -> None:
    size = REWRITTEN_COPY_WORDS
    old = f"This sentence changes entirely and ends with the run {_run(size)}."
    base = _repo(
        tmp_path,
        guide=_guide(old),
        files={
            "src/app/exact.py": f'X = "before {_run(size)} after"\n',
            "src/app/short.py": f'X = "before {_run(size - 1)} after"\n',
            "src/app/tail.py": f'X = "before {_run(size)}"\n',
        },
    )
    _rewrite(tmp_path, _guide("A different sentence says something else altogether."))

    assert sorted(item["path"] for item in _copies(tmp_path, base)) == [
        "src/app/exact.py",
        "src/app/tail.py",
    ]


def test_a_sentence_of_fewer_words_than_the_size_lists_nothing(tmp_path: Path) -> None:
    old = f"{_run(REWRITTEN_COPY_WORDS - 1)}."
    base = _repo(
        tmp_path, guide=_guide(old), files={PY_FILE: f'X = "{_run(REWRITTEN_COPY_WORDS)}"\n'}
    )
    _rewrite(tmp_path, _guide("Something else entirely."))

    assert _copies(tmp_path, base) == []


def test_records_and_tests_are_not_searched_but_other_docs_and_guidance_are(
    tmp_path: Path,
) -> None:
    _write_repo(tmp_path)
    write_doc(
        tmp_path, "docs/rfcs/old-plan.md", doc_id="old-plan", body=PROSE_COPY + "\n", status="draft"
    )
    write(tmp_path, "CHANGELOG.md", f"# Changes\n\n- {PROSE_COPY}\n")
    write(tmp_path, "BACKLOG.md", f"# Backlog\n\n- {PROSE_COPY}\n")
    write(tmp_path, "tests/test_old.py", f'WORDS = "{PROSE_COPY}"\n')
    write_doc(tmp_path, OTHER_DOC, doc_id="other-guide", body=PROSE_COPY + "\n")
    write(tmp_path, "README.md", f"# App\n\n{PROSE_COPY}\n")
    base = seed_repo(tmp_path, "seed", when=SEEDED)
    _rewrite(tmp_path, _guide(NEW, KEPT))

    assert sorted(item["path"] for item in _copies(tmp_path, base)) == ["README.md", OTHER_DOC]


@pytest.mark.parametrize("inside", [True, False], ids=["this-repository", "a-sibling-one"])
def test_a_history_file_is_not_searched_where_a_source_root_holds_it(
    tmp_path: Path, inside: bool
) -> None:
    root = tmp_path / "docs-repo"
    code = root if inside else tmp_path / "code"
    where = "" if inside else "../code/"
    _write_repo(
        root,
        paths_extra=f'history_docs = ["{where}CHANGELOG.md"]\n',
        source_roots=("." if inside else "../code",),
    )
    write(code, "CHANGELOG.md", f"# Changes\n\n- {PROSE_COPY}\n")
    write(code, "NOTES.md", f"# Notes\n\n{PROSE_COPY}\n")
    base = seed_repo(root, "seed", when=SEEDED)
    _rewrite(root, _guide(NEW, KEPT))

    assert [item["path"] for item in _copies(root, base)] == ["NOTES.md"]
    (code / "CHANGELOG.md").unlink()
    assert [item["path"] for item in _copies(root, base)] == ["NOTES.md"]


@pytest.mark.parametrize("name", ["docs/rfcs/plan.md", "docs/CONTRIBUTING.md"])
def test_a_doc_or_a_guidance_file_named_as_history_is_still_searched(
    tmp_path: Path, name: str
) -> None:
    _write_repo(tmp_path, paths_extra=f'history_docs = ["{name}"]\n', source_roots=(".",))
    if name.startswith("docs/rfcs/"):
        write_doc(tmp_path, name, doc_id="plan", body=f"{PROSE_COPY}\n")
    else:
        write(tmp_path, name, f"# Contributing\n\n{PROSE_COPY}\n")
    base = seed_repo(tmp_path, "seed", when=SEEDED)
    _rewrite(tmp_path, _guide(NEW, KEPT))

    assert [item["path"] for item in _copies(tmp_path, base)] == [name]


def test_words_the_queue_does_not_read_in_a_doc_are_not_searched(tmp_path: Path) -> None:
    summary = f"summary: {PROSE_COPY}"
    _repo(tmp_path, files={PY_FILE: PY_COPY})
    write_doc(
        tmp_path,
        OTHER_DOC,
        doc_id="other-guide",
        body="Nothing here.\n",
        frontmatter_extra=[summary],
    )
    commit_all(tmp_path, "a summary", when=SEEDED)
    base = git(tmp_path, "rev-parse", "HEAD")
    _rewrite(tmp_path, _guide(NEW, KEPT))

    assert [item["path"] for item in _copies(tmp_path, base)] == [PY_FILE]


def test_a_sentence_deleted_from_a_file_that_is_not_markdown_lists_nothing(tmp_path: Path) -> None:
    rules = ".cursorrules"
    base = _repo(
        tmp_path,
        guide=_guide(KEPT),
        files={rules: f"{OLD}\n\n{KEPT}\n", PY_FILE: PY_COPY},
        extra_docs=("README.md", rules),
    )
    _rewrite(tmp_path, _guide(KEPT), {rules: f"{KEPT}\n"})

    assert _copies(tmp_path, base) == []


def test_a_doc_renamed_in_the_change_that_rewrites_it_lists_nothing(tmp_path: Path) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY})
    git(tmp_path, "mv", GUIDE, "docs/guides/renamed-guide.md")
    write_doc(
        tmp_path, "docs/guides/renamed-guide.md", doc_id="private-docs", body=_guide(NEW, KEPT)
    )
    commit_all(tmp_path, "rename and rewrite", when=LATER)

    assert _copies(tmp_path, base) == []


def test_a_doc_deleted_outright_lists_nothing(tmp_path: Path) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY})
    git(tmp_path, "rm", "-q", GUIDE)
    commit_all(tmp_path, "delete", when=LATER)

    assert _copies(tmp_path, base) == []


def test_a_single_line_html_comment_in_a_source_file_is_not_searched(tmp_path: Path) -> None:
    comment = "the second workflow is missing, so a code change is judged by nothing until somebody"
    base = _repo(
        tmp_path,
        files={PY_FILE: PY_COPY, "src/app/note.md.j2": f"<!-- {comment} -->\n"},
    )
    _rewrite(tmp_path, _guide(NEW, KEPT))

    assert [item["path"] for item in _copies(tmp_path, base)] == [PY_FILE]


def _spaced(gap: int) -> str:
    filler = ["pass"] * (gap - 1)
    return "\n".join([f'X = "{PROSE_COPY}"', *filler, f'Y = "{PROSE_COPY}"']) + "\n"


def test_copies_three_lines_apart_are_one_place_and_four_lines_apart_are_two(
    tmp_path: Path,
) -> None:
    base = _repo(tmp_path, files={"src/app/near.py": _spaced(3), "src/app/far.py": _spaced(4)})
    _rewrite(tmp_path, _guide(NEW, KEPT))

    found = sorted((item["path"], item["line"]) for item in _copies(tmp_path, base))

    assert found == [("src/app/far.py", 1), ("src/app/far.py", 5), ("src/app/near.py", 1)]


def test_a_place_two_sentences_reach_is_listed_once_for_the_first_doc(tmp_path: Path) -> None:
    size = REWRITTEN_COPY_WORDS
    first = f"First sentence of the private guide ends with the run {_run(size)}."
    second = f"Second sentence of the other guide ends with the run {_run(size, 20)}."
    _write_repo(tmp_path, _guide(first), {PY_FILE: f'X = "{_run(size)} and {_run(size, 20)}"\n'})
    write_doc(tmp_path, OTHER_DOC, doc_id="other-guide", body=_guide(second))
    base = seed_repo(tmp_path, "seed", when=SEEDED)
    write_doc(tmp_path, OTHER_DOC, doc_id="other-guide", body=_guide("Changed."))
    _rewrite(tmp_path, _guide("Also changed."))

    (item,) = _copies(tmp_path, base)

    assert item["rewritten_from"]["path"] == OTHER_DOC


def test_a_place_touched_on_its_first_line_is_not_listed(tmp_path: Path) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY})
    _rewrite(tmp_path, _guide(NEW, KEPT), {PY_FILE: PY_COPY.replace("is missing", "is absent")})

    assert _copies(tmp_path, base) == []


def test_the_origin_of_a_place_is_the_first_doc_by_path_and_not_by_line(tmp_path: Path) -> None:
    size = REWRITTEN_COPY_WORDS
    sentence = f"The shared sentence ends with the run {_run(size)}."
    _write_repo(tmp_path, _guide(sentence), {PY_FILE: f'X = "{_run(size)}"\n'})
    fillers = ("Filler one.", "Filler two.")
    write_doc(tmp_path, OTHER_DOC, doc_id="other-guide", body=_guide(*fillers, sentence))
    base = seed_repo(tmp_path, "seed", when=SEEDED)
    guide_line = line_of(tmp_path, GUIDE, "The shared sentence")
    other_line = line_of(tmp_path, OTHER_DOC, "The shared sentence")
    write_doc(tmp_path, OTHER_DOC, doc_id="other-guide", body=_guide(*fillers, "Changed."))
    _rewrite(tmp_path, _guide("Also changed."))

    (item,) = _copies(tmp_path, base)

    assert OTHER_DOC < GUIDE
    assert guide_line < other_line
    assert item["rewritten_from"]["path"] == OTHER_DOC
    assert item["rewritten_from"]["line"] == other_line


def test_the_origin_of_a_place_in_one_doc_is_the_sentence_with_the_lower_line(
    tmp_path: Path,
) -> None:
    size = REWRITTEN_COPY_WORDS
    first = f"The first sentence ends with the run {_run(size)}."
    second = f"The second sentence ends with the run {_run(size, 20)}."
    base = _repo(
        tmp_path,
        guide=_guide(first, second),
        files={PY_FILE: f'X = "{_run(size, 20)} and {_run(size)}"\n'},
    )
    first_line = line_of(tmp_path, GUIDE, "The first sentence")
    _rewrite(tmp_path, _guide("Changed one.", "Changed two."))

    (item,) = _copies(tmp_path, base)

    assert item["rewritten_from"]["line"] == first_line


def test_a_hit_within_the_gap_of_a_places_last_line_joins_it(tmp_path: Path) -> None:
    size = REWRITTEN_COPY_WORDS
    words = "\n".join(POOL[:size])
    base = _repo(
        tmp_path,
        guide=_guide(f"The lead sentence ends with the run {_run(size)}."),
        files={PY_FILE: f"{words}\npass\n{words}\n"},
    )
    _rewrite(tmp_path, _guide("Changed."))

    items = _copies(tmp_path, base)

    assert [(item["path"], item["line"]) for item in items] == [(PY_FILE, 1)]
    copy = " ".join(POOL[:size])
    assert items[0]["sentence"] == f"{copy} pass {copy}"


def test_a_place_of_one_run_ends_on_the_last_line_of_the_run(tmp_path: Path) -> None:
    size = REWRITTEN_COPY_WORDS
    base = _repo(
        tmp_path,
        guide=_guide(f"The lead sentence ends with the run {_run(size)}."),
        files={PY_FILE: f"{_run(size)}\nthis line is no part of the copy\n"},
    )
    _rewrite(tmp_path, _guide("Changed."))

    (item,) = _copies(tmp_path, base)

    assert item["line"] == 1
    assert item["sentence"] == _run(size)


@pytest.mark.parametrize(
    ("before", "after"),
    [("before = 1\n", "after = 2\n"), ("before = 2\n", "after = 1\n")],
    ids=["line-after-the-place", "line-before-the-place"],
)
def test_a_change_beside_a_place_and_not_in_it_does_not_hide_it(
    tmp_path: Path, before: str, after: str
) -> None:
    size = REWRITTEN_COPY_WORDS
    copy = f"{_run(size)}\n"
    base = _repo(
        tmp_path,
        guide=_guide(f"The lead sentence ends with the run {_run(size)}."),
        files={PY_FILE: f"before = 1\n{copy}after = 1\n"},
    )
    _rewrite(tmp_path, _guide("Changed."), {PY_FILE: f"{before}{copy}{after}"})

    (item,) = _copies(tmp_path, base)

    assert (item["path"], item["line"]) == (PY_FILE, 2)


def test_the_runs_a_rewritten_sentences_file_holds_are_those_the_queue_reads(
    tmp_path: Path,
) -> None:
    summary = [f"summary: {PROSE_COPY}"]
    _write_repo(tmp_path, files={PY_FILE: PY_COPY})
    write_doc(
        tmp_path, GUIDE, doc_id="private-docs", body=_guide(OLD, KEPT), frontmatter_extra=summary
    )
    base = seed_repo(tmp_path, "seed", when=SEEDED)
    write_doc(tmp_path, GUIDE, doc_id="private-docs", body=_guide(KEPT), frontmatter_extra=summary)
    commit_all(tmp_path, "delete", when=LATER)

    assert [item["path"] for item in _copies(tmp_path, base)] == [PY_FILE]


DOT_FILE = ".github/workflows/ci.yml"


@pytest.mark.parametrize(
    ("roots", "listed"),
    [((".",), [PY_FILE]), ((".github/workflows",), [DOT_FILE])],
    ids=["root-is-the-repository", "root-names-the-dot-directory"],
)
def test_the_walk_skips_a_dot_directory_below_a_source_root_and_not_one_a_root_names(
    tmp_path: Path, roots: tuple[str, ...], listed: list[str]
) -> None:
    base = _repo(
        tmp_path,
        files={PY_FILE: PY_COPY, DOT_FILE: f"# {PROSE_COPY}\n"},
        source_roots=roots,
    )
    _rewrite(tmp_path, _guide(NEW, KEPT))

    assert sorted(item["path"] for item in _copies(tmp_path, base)) == listed


def test_neither_the_written_list_nor_the_whole_tree_list_carries_the_marker(
    tmp_path: Path,
) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY})
    _rewrite(tmp_path, _guide(NEW, KEPT))

    assert _copies(tmp_path, base)
    written = invoke_json(
        tmp_path, "list", "review", "--written", "--base-ref", base, "--committed-only"
    )
    assert all(MARKER not in item["markers"] for item in written["items"])
    assert MARKER not in written["markers"]
    everything = invoke_json(tmp_path, "list", "review", "--all")
    assert all(MARKER not in item["markers"] for item in everything["items"])


def test_under_committed_only_other_files_are_read_at_head(tmp_path: Path) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY, "src/app/clean.py": "X = 1\n"})
    _rewrite(tmp_path, _guide(NEW, KEPT))
    write(tmp_path, "src/app/fresh.py", PY_COPY)
    write(tmp_path, "src/app/clean.py", PY_COPY)
    write(tmp_path, PY_FILE, "MESSAGE = 'nothing of it is left'\n")

    committed = _queue(tmp_path, base, "--committed-only")
    working = _queue(tmp_path, base)

    assert [i["path"] for i in committed if MARKER in i["markers"]] == [PY_FILE]
    assert [i["path"] for i in working if MARKER in i["markers"]] == []


IGNORED = "src/app/ignored.py"


@pytest.mark.parametrize("dirty", [False, True], ids=["clean-tree", "dirty-tree"])
def test_a_file_head_does_not_track_is_not_searched_under_committed_only(
    tmp_path: Path, dirty: bool
) -> None:
    base = _repo(
        tmp_path,
        files={PY_FILE: PY_COPY, ".gitignore": "src/app/ignored.py\n"},
        paths_extra="honor_gitignore = false\n",
    )
    _rewrite(tmp_path, _guide(NEW, KEPT))
    write(tmp_path, IGNORED, PY_COPY)
    if dirty:
        write(tmp_path, "src/app/__init__.py", "X = 1\n")

    assert [item["path"] for item in _copies(tmp_path, base)] == [PY_FILE]


def test_a_tracked_source_file_deleted_from_disk_is_searched_as_head_holds_it(
    tmp_path: Path,
) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY})
    _rewrite(tmp_path, _guide(NEW, KEPT))
    (tmp_path / PY_FILE).unlink()

    assert [item["path"] for item in _copies(tmp_path, base)] == [PY_FILE]


LATIN_1 = "# caf\u00e9\n".encode("latin-1") + PY_COPY.encode()
BINARY = b"\xff\xfe\x00\x01" + PY_COPY.encode()


ODD_FILES = pytest.mark.parametrize("content", [LATIN_1, BINARY], ids=["latin-1", "binary"])


def _tree_with_an_odd_file(root: Path, content: bytes) -> tuple[str, Path]:
    _write_repo(root, files={PY_FILE: PY_COPY})
    odd = root / "src/app/odd.py"
    odd.write_bytes(content)
    base = seed_repo(root, "seed", when=SEEDED)
    _rewrite(root, _guide(NEW, KEPT))
    return base, odd


@ODD_FILES
def test_a_source_file_that_is_not_utf_8_is_not_searched(tmp_path: Path, content: bytes) -> None:
    base, _ = _tree_with_an_odd_file(tmp_path, content)

    assert [item["path"] for item in _copies(tmp_path, base)] == [PY_FILE]


@ODD_FILES
@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="BACKLOG.md the-rewritten-copy-item-lists-copies-of-docs-sentences-in-some-files-only",
)
def test_a_source_file_that_is_not_utf_8_is_not_searched_with_an_uncommitted_change(
    tmp_path: Path, content: bytes
) -> None:
    base, odd = _tree_with_an_odd_file(tmp_path, content)
    odd.write_bytes(content + b"\n")

    assert [item["path"] for item in _copies(tmp_path, base)] == [PY_FILE]


@pytest.fixture
def searches(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """The calls made to the function that reads the files a copy is looked for in."""
    calls: list[str] = []
    real: Callable[..., Iterator[tuple[str, str]]] = review._searched_texts

    def spy(*args: Any) -> Iterator[tuple[str, str]]:
        calls.append("read")
        return real(*args)

    monkeypatch.setattr(review, "_searched_texts", spy)
    yield calls


def test_a_change_that_rewrote_no_long_sentence_reads_no_other_file(
    tmp_path: Path, searches: list[str]
) -> None:
    base = _repo(tmp_path, guide=_guide("This one is short.", OLD), files={PY_FILE: PY_COPY})
    _rewrite(tmp_path, _guide("Another short one.", OLD, "A sentence added here."))

    assert _copies(tmp_path, base) == []
    assert searches == []

    _rewrite(tmp_path, _guide("Another short one.", NEW, "A sentence added here."))

    assert [item["path"] for item in _copies(tmp_path, base)] == [PY_FILE]
    assert searches == ["read"]


def test_plain_output_names_where_the_words_came_from(tmp_path: Path) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY})
    line = line_of(tmp_path, GUIDE, "The two repositories")
    _rewrite(tmp_path, _guide(NEW, KEPT))

    code, output = invoke(
        tmp_path, "list", "review", "--changed", "--base-ref", base, "--committed-only"
    )

    assert code == 0, output
    place = (
        '"the second workflow is missing, so a code change is " '
        '"judged by nothing until somebody opens a docs pull request, and that is late."'
    )
    assert f"{PY_FILE}:2 ({MARKER})\n  {place}\n" in output
    assert f"    rewritten at {GUIDE}:{line}\n      was: {OLD}\n      now: {NEW}\n" in output
    assert f"  {MARKER}  {MARKER_MEANINGS[MARKER]}" in output


def test_plain_output_says_a_sentence_was_deleted(tmp_path: Path) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY})
    line = line_of(tmp_path, GUIDE, "The two repositories")
    _rewrite(tmp_path, _guide(KEPT))

    _, output = invoke(
        tmp_path, "list", "review", "--changed", "--base-ref", base, "--committed-only"
    )

    assert f"    deleted from {GUIDE} (line {line} at the base)\n      was: {OLD}\n" in output
    assert "now:" not in output


def test_an_uncommitted_change_in_the_working_tree_is_read_without_a_base_commit(
    tmp_path: Path,
) -> None:
    _repo(tmp_path, files={PY_FILE: PY_COPY})
    write_doc(tmp_path, GUIDE, doc_id="private-docs", body=_guide(NEW, KEPT))

    items = invoke_json(tmp_path, "list", "review", "--changed")["items"]

    assert [i["path"] for i in items if MARKER in i["markers"]] == [PY_FILE]


def test_a_run_the_rewritten_sentences_file_still_holds_is_not_counted(tmp_path: Path) -> None:
    size = REWRITTEN_COPY_WORDS
    old = f"The lead sentence ends with the run {_run(size)}."
    kept = f"Another sentence of the same guide holds the run {_run(size)} too."
    base = _repo(tmp_path, guide=_guide(old, kept), files={PY_FILE: f'X = "{_run(size)}"\n'})
    _rewrite(tmp_path, _guide("A different sentence says something else.", kept))

    assert _copies(tmp_path, base) == []


def test_a_sentence_moved_within_its_doc_lists_nothing(tmp_path: Path) -> None:
    base = _repo(tmp_path, guide=_guide(OLD, KEPT), files={PY_FILE: PY_COPY})
    _rewrite(tmp_path, _guide(KEPT, OLD))

    assert _copies(tmp_path, base) == []


def test_a_clause_appended_to_a_sentence_lists_nothing(tmp_path: Path) -> None:
    base = _repo(tmp_path, files={PY_FILE: PY_COPY})
    _rewrite(tmp_path, _guide(OLD[:-1] + ", and that is all there is to it.", KEPT))

    assert _copies(tmp_path, base) == []


def test_a_string_corrected_in_source_lists_no_doc_that_still_has_its_words(
    tmp_path: Path,
) -> None:
    base = _repo(tmp_path, guide=_guide(PROSE_COPY, KEPT), files={PY_FILE: PY_COPY})
    _rewrite(tmp_path, _guide(PROSE_COPY, KEPT), {PY_FILE: "MESSAGE = 'a different message'\n"})

    assert _copies(tmp_path, base) == []


def test_an_escape_inside_a_string_literal_breaks_a_run(tmp_path: Path) -> None:
    copy = 'X = "a code change\\nis judged by nothing\\nuntil somebody opens a docs pull request"\n'
    base = _repo(tmp_path, files={PY_FILE: copy})
    _rewrite(tmp_path, _guide(NEW, KEPT))

    assert _copies(tmp_path, base) == []


def test_a_hyphenated_word_written_apart_in_the_copy_breaks_a_run(tmp_path: Path) -> None:
    old = "The rule says a code change gate-keeper is judged until somebody opens."
    copy = 'X = "a code change gate keeper is judged until somebody opens"\n'
    base = _repo(tmp_path, guide=_guide(old), files={PY_FILE: copy})
    _rewrite(tmp_path, _guide("A different sentence says something else."))

    assert _copies(tmp_path, base) == []
