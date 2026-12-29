"""`irminsul context <path>` names the decision records that govern each path, and lists the
commit trailers about it, newest first."""

from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path
from typing import Any

import pytest

from irminsul.git.reader import GitReader

from .conftest import (
    commit_all,
    component_doc,
    git,
    git_init,
    invoke,
    invoke_json,
    reviewed,
    write,
    write_config,
    write_record,
)

_CODE = "co-change/unreflected-change"
_START = _dt.datetime(2025, 3, 1, 12, tzinfo=_dt.UTC)


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "signed"
    write_config(repo, project_name="signed", source_roots=["src"])
    write(repo, "docs/components/a.md", component_doc("a", "src/a.py"))
    write(repo, "docs/components/b.md", component_doc("b", "src/b.py"))
    write(repo, "src/a.py", "A = 0\n")
    write(repo, "src/b.py", "B = 0\n")
    git_init(repo)
    commit_all(repo, "seed", when=_START)
    return repo


def _sign(repo: Path, day: int, *trailers: str, touch: tuple[str, ...] = ("src/a.py",)) -> str:
    """Change each file of `touch` in one commit, dated `day` days on, carrying `trailers`."""
    for rel in touch:
        path = repo / rel
        before = path.read_text(encoding="utf-8") if path.exists() else ""
        write(repo, rel, f"{before}\n")
    message = f"day {day}\n\n" + "\n".join(trailers)
    commit_all(repo, message, when=_START + _dt.timedelta(days=day))
    return git(repo, "rev-parse", "--short", "HEAD")


def _signed(repo: Path, *paths: str) -> list[dict[str, Any]]:
    return invoke_json(repo, "context", *paths, "--format", "json")["sign_offs"]


def _reasons(repo: Path, path: str) -> list[str | None]:
    [on] = _signed(repo, path)
    return [signed["reason"] for signed in on["shown"]]


def test_the_newest_five_sign_offs_are_listed_and_the_rest_counted(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    doc = "docs/components/a.md"
    commits = [
        _sign(repo, day, reviewed(_CODE, doc, reason=f"reason {day}"), touch=(doc,))
        for day in range(1, 8)
    ]

    [on] = _signed(repo, doc)

    assert on["input"] == doc
    assert on["omitted"] == 2
    assert [signed["commit"] for signed in on["shown"]] == commits[:1:-1]
    assert on["shown"][0] == {
        "commit": commits[6],
        "date": "2025-03-08",
        "trailer": f'{_CODE} {doc} reason="reason 7"',
        "code": _CODE,
        "path": doc,
        "subject": doc,
        "reason": "reason 7",
    }

    code, out = invoke(repo, "context", doc)

    assert code == 0, out
    assert (
        f"\n\nDecisions about {doc}:\n"
        "  governing record: (none)\n"
        f'  signed off in {commits[6]} on 2025-03-08: {_CODE} {doc} reason="reason 7"\n'
    ) in out
    assert 'reason="reason 2"' not in out
    assert f"  … 2 older sign-offs; `git log -- {doc}` shows the commits\n" in out


def test_one_older_sign_off_is_counted_in_the_singular(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    for day in range(1, 7):
        _sign(repo, day, reviewed(_CODE, "src/a.py", reason=f"reason {day}"))

    code, out = invoke(repo, "context", "src/a.py")

    assert code == 0, out
    assert "… 1 older sign-off; " in out


def test_two_trailers_of_one_commit_are_two_sign_offs(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _sign(
        repo,
        1,
        reviewed(_CODE, "src/a.py", reason="first"),
        reviewed(_CODE, "docs/components/a.md", reason="second"),
    )

    assert _reasons(repo, "src/a.py") == ["first", "second"]


def test_a_trailer_about_another_file_of_the_same_commit_is_not_listed(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _sign(
        repo,
        1,
        reviewed(_CODE, "docs/components/b.md", reason="about b"),
        reviewed(_CODE, "src/a.py", reason="about a"),
        touch=("src/a.py", "src/b.py"),
    )

    assert _reasons(repo, "src/a.py") == ["about a"]


def test_a_trailer_that_names_the_path_is_left_out_of_commits_that_did_not_change_it(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    _sign(repo, 1, reviewed(_CODE, "src/a.py"), touch=("src/b.py",))

    assert _signed(repo, "src/a.py") == [{"input": "src/a.py", "shown": [], "omitted": 0}]


def test_a_trailer_that_names_the_owning_doc_is_listed_for_the_code(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _sign(repo, 1, reviewed(_CODE, "docs/components/a.md", reason="the owner"))

    assert _reasons(repo, "src/a.py") == ["the owner"]


def test_a_trailer_that_names_the_path_as_its_subject_is_listed(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _sign(repo, 1, reviewed(_CODE, "docs/components/b.md", "src/a.py#A", reason="a part"))

    [on] = _signed(repo, "src/a.py")

    assert [signed["subject"] for signed in on["shown"]] == ["src/a.py#A"]


def test_the_owner_of_a_test_is_the_doc_that_owns_it_and_no_doc_that_only_runs_it(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    for slug, source, field in (
        ("owner", "src/o.py", "owns_tests"),
        ("runner", "src/r.py", "recommended_tests"),
    ):
        declared = component_doc(slug, source).replace(
            "describes:", f"{field}:\n  - tests/test_a.py\ndescribes:"
        )
        write(repo, f"docs/components/{slug}.md", declared)
    write(repo, "src/o.py", "O = 0\n")
    write(repo, "src/r.py", "R = 0\n")
    write(repo, "tests/test_a.py", "def test_a(): pass\n")
    commit_all(repo, "docs", when=_START)
    _sign(
        repo,
        1,
        reviewed(_CODE, "docs/components/owner.md", reason="owner"),
        reviewed(_CODE, "docs/components/runner.md", reason="runner"),
        touch=("tests/test_a.py",),
    )

    assert _reasons(repo, "tests/test_a.py") == ["owner"]


def test_a_trailer_that_spells_its_path_with_backslashes_is_listed(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _sign(repo, 1, reviewed(_CODE, "docs\\components\\a.md", reason="backslashes"))

    [on] = _signed(repo, "src/a.py")

    assert [signed["path"] for signed in on["shown"]] == ["docs/components/a.md"]


def test_a_trailer_that_does_not_parse_is_shown_as_written(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    written = f"{_CODE} src/a.py because I said so"
    _sign(
        repo,
        1,
        f"Irminsul-Reviewed: {written}",
        f"Irminsul-Reviewed: {_CODE} src/b.py and no reason",
    )

    [on] = _signed(repo, "src/a.py")

    [signed] = on["shown"]
    assert signed["trailer"] == written
    assert [signed[key] for key in ("code", "path", "subject", "reason")] == [None] * 4


def test_a_setting_raised_is_listed_for_the_config_file(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _sign(
        repo,
        1,
        reviewed(
            "diff-integrity/setting-weakened",
            "irminsul.toml",
            "checks.external_links.ttl_hours",
            reason="slow hosts",
        ),
        touch=("irminsul.toml",),
    )

    assert _reasons(repo, "irminsul.toml") == ["slow hosts"]


def test_a_path_with_a_glob_character_reads_its_own_history(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write(repo, "src/[id].py", "X = 0\n")
    write(repo, "src/i.py", "I = 0\n")
    commit_all(repo, "files", when=_START)
    _sign(repo, 1, reviewed(_CODE, "src/[id].py", reason="bracket"), touch=("src/i.py",))

    assert _reasons(repo, "src/[id].py") == []


def test_a_path_with_a_space_is_quoted_in_the_command(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write(repo, "docs/components/s.md", component_doc("s", "src/my file.py"))
    write(repo, "src/my file.py", "X = 0\n")
    commit_all(repo, "files", when=_START)
    for day in range(1, 7):
        _sign(
            repo,
            day,
            reviewed(_CODE, "docs/components/s.md", reason=f"{day}"),
            touch=("src/my file.py",),
        )

    code, out = invoke(repo, "context", "src/my file.py")

    assert code == 0, out
    assert '`git log -- "src/my file.py"` shows the commits' in out


def test_a_deleted_file_still_lists_its_sign_offs(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "src/a.py").unlink()
    commit_all(repo, "gone\n\n" + reviewed(_CODE, "src/a.py", reason="dropped"), when=_START)

    assert _reasons(repo, "src/a.py") == ["dropped"]


def test_a_renamed_file_lists_its_earlier_sign_offs_under_its_old_path(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _sign(repo, 1, reviewed(_CODE, "src/a.py", reason="before"))
    git(repo, "mv", "src/a.py", "src/c.py")
    commit_all(repo, "move", when=_START + _dt.timedelta(days=2))

    assert _reasons(repo, "src/a.py") == ["before"]
    assert _reasons(repo, "src/c.py") == []


def test_a_folder_has_no_entry(tmp_path: Path) -> None:
    repo = _repo(tmp_path)

    code, out = invoke(repo, "context", "src", "src/a.py", "--format", "json")

    assert code == 0, out
    assert [on["input"] for on in _signed(repo, "src", "src/a.py")] == ["src/a.py"]


@pytest.mark.parametrize("history", ["not a repository", "no commits"])
def test_a_tree_with_no_history_lists_none(tmp_path: Path, history: str) -> None:
    repo = tmp_path / "bare"
    write_config(repo, project_name="bare", source_roots=["src"])
    write(repo, "docs/components/a.md", component_doc("a", "src/a.py"))
    write(repo, "src/a.py", "A = 0\n")
    if history == "no commits":
        git_init(repo)

    assert _signed(repo, "src/a.py") == [{"input": "src/a.py", "shown": [], "omitted": 0}]


def test_a_packet_is_printed_where_git_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _repo(tmp_path)
    _sign(repo, 1, reviewed(_CODE, "src/a.py"))

    def no_git(self: GitReader, repo_root: Path, *args: str) -> Any:
        raise FileNotFoundError("git")

    monkeypatch.setattr(GitReader, "run_live", no_git)

    write_record(repo, "area", "src/**")

    assert _signed(repo, "src/a.py") == [{"input": "src/a.py", "shown": [], "omitted": 0}]
    assert _governors(repo, "src/a.py") == ["area"]


def test_the_history_of_a_file_in_a_sibling_repository_is_read_there(tmp_path: Path) -> None:
    docs, code = tmp_path / "docs-repo", tmp_path / "code repo"
    write_config(docs, project_name="docs", source_roots=["../code repo/src"])
    write(docs, "docs/components/a.md", component_doc("a", "app.py"))
    write(code, "src/app.py", "A = 0\n")
    for root in (docs, code):
        git_init(root)
        commit_all(root, "seed", when=_START)
    for day in range(1, 7):
        _sign(code, day, reviewed(_CODE, "app.py", reason=f"{day}"), touch=("src/app.py",))

    assert _reasons(docs, "app.py") == ["6", "5", "4", "3", "2"]

    status, out = invoke(docs, "context", "app.py")

    assert status == 0, out
    assert f'`git -C "{code.resolve().as_posix()}" log -- src/app.py` shows the commits' in out


def _sibling_tests(tmp_path: Path) -> tuple[Path, Path]:
    """A docs repository whose code and test roots are both in a repository beside it."""
    docs, code = tmp_path / "docs-repo", tmp_path / "code-repo"
    write_config(
        docs,
        project_name="docs",
        source_roots=["../code-repo/src"],
        extra='test_roots = ["../code-repo/tests"]\n',
    )
    owner = component_doc("core", "core.py").replace(
        "describes:", "owns_tests:\n  - test_core.py\ndescribes:"
    )
    write(docs, "docs/components/core.md", owner)
    write(code, "src/core.py", "A = 0\n")
    write(code, "tests/test_core.py", "def test_core(): pass\n")
    write(code, "tests/unit/test_unit.py", "def test_unit(): pass\n")
    write(code, "tests/test_local.py", "def test_local(): pass\n")
    write(code, ".gitignore", "tests/test_local.py\n")
    for root in (docs, code):
        git_init(root)
        commit_all(root, "seed", when=_START)
    return docs, code


def test_the_history_of_a_test_in_a_sibling_repository_is_read_there(tmp_path: Path) -> None:
    docs, code = _sibling_tests(tmp_path)
    for day in range(1, 4):
        _sign(
            code,
            day,
            reviewed(_CODE, "test_core.py", reason=f"test {day}"),
            reviewed(_CODE, "docs/components/core.md", reason=f"owner {day}"),
            touch=("tests/test_core.py",),
        )

    [on] = _signed(docs, "test_core.py")
    assert [signed["reason"] for signed in on["shown"]] == [
        "test 3",
        "owner 3",
        "test 2",
        "owner 2",
        "test 1",
    ]

    status, out = invoke(docs, "context", "test_core.py")

    assert status == 0, out
    assert f"`git -C {code.resolve().as_posix()} log -- tests/test_core.py` shows" in out


def test_a_file_here_keeps_its_sign_offs_beside_one_of_its_name_in_a_sibling_test_root(
    tmp_path: Path,
) -> None:
    docs, code = _sibling_tests(tmp_path)
    _sign(docs, 1, reviewed(_CODE, "README.md", reason="the docs readme"), touch=("README.md",))
    _sign(
        code, 2, reviewed(_CODE, "README.md", reason="the tests readme"), touch=("tests/README.md",)
    )

    [on] = _signed(docs, "README.md")

    assert [signed["reason"] for signed in on["shown"]] == ["the docs readme"]


def test_a_file_here_keeps_its_sign_offs_beside_one_a_sibling_source_root_leaves_out(
    tmp_path: Path,
) -> None:
    docs, code = tmp_path / "docs-repo", tmp_path / "code-repo"
    write_config(docs, source_roots=["../code-repo"], extra='source_excludes = ["*.md"]\n')
    write(code, "src/core.py", "A = 0\n")
    for repo in (docs, code):
        git_init(repo)
        commit_all(repo, "seed", when=_START)
    _sign(docs, 1, reviewed(_CODE, "README.md", reason="the docs readme"), touch=("README.md",))
    _sign(code, 2, reviewed(_CODE, "README.md", reason="the code readme"), touch=("README.md",))

    assert _reasons(docs, "README.md") == ["the docs readme"]


def test_a_walked_file_of_a_sibling_source_root_wins_over_one_of_its_name_here(
    tmp_path: Path,
) -> None:
    docs, code = tmp_path / "docs-repo", tmp_path / "code-repo"
    write_config(docs, source_roots=["../code-repo/src"])
    write_record(docs, "kept", "app.py#keep")
    write(docs, "app.py", "X = 0\n")
    write(code, "src/app.py", "def keep():\n    pass\n")
    for repo in (docs, code):
        git_init(repo)
        commit_all(repo, "seed", when=_START)
    _sign(docs, 1, reviewed(_CODE, "app.py", reason="the file here"), touch=("app.py",))
    _sign(code, 2, reviewed(_CODE, "app.py", reason="the walked file"), touch=("src/app.py",))

    assert _reasons(docs, "app.py") == ["the walked file"]
    assert "unresolved-governs" not in invoke(docs, "check")[1]


def test_a_sign_off_on_a_path_or_a_doc_whose_name_holds_a_hash_is_listed(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write(repo, "src/c#/x.py", "X = 0\n")
    write(repo, "docs/components/c#.md", component_doc("c", "src/c#/x.py"))
    commit_all(repo, "a file whose folder holds a hash", when=_START)
    _sign(
        repo,
        1,
        reviewed(_CODE, "docs/components/c#.md", reason="by its doc"),
        reviewed(_CODE, "src/c#/x.py", reason="by its path"),
        touch=("src/c#/x.py",),
    )

    assert _reasons(repo, "src/c#/x.py") == ["by its doc", "by its path"]


def test_a_path_that_holds_a_hash_is_found_as_a_subject_and_in_a_trailer_that_does_not_parse(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    path = "src/c#/x.py"
    _sign(
        repo,
        1,
        reviewed(_CODE, "docs/components/b.md", path, reason="as a subject"),
        f"Irminsul-Reviewed: {_CODE} {path} and no reason",
        touch=(path,),
    )

    [on] = _signed(repo, path)

    assert [signed["subject"] for signed in on["shown"]] == [path, None]


def test_a_part_named_in_a_trailer_that_does_not_parse_brings_its_file(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    written = f"{_CODE} src/a.py#A and no reason"
    _sign(repo, 1, f"Irminsul-Reviewed: {written}")

    [on] = _signed(repo, "src/a.py")

    assert [signed["trailer"] for signed in on["shown"]] == [written]


def test_a_walked_file_git_ignores_names_its_record(tmp_path: Path) -> None:
    root = tmp_path / "r"
    write_config(root, source_roots=["src", "gen"])
    write(root, ".gitignore", "gen/\n")
    write(root, "gen/api.py", "x = 1\n")
    write(root, "src/a.py", "x = 1\n")
    write_record(root, "area", "gen/**")
    git_init(root)
    commit_all(root, "seed", when=_START)

    assert _governors(root, "gen/api.py") == ["area"]


def test_a_folder_of_a_sibling_test_root_is_in_neither_list(tmp_path: Path) -> None:
    docs, _ = _sibling_tests(tmp_path)

    _, out = invoke(docs, "context", "unit", "--format", "json")
    packet = json.loads(out)

    assert packet["governing_records"] == []
    assert packet["sign_offs"] == []


def test_an_ignored_test_of_a_sibling_repository_names_no_record(tmp_path: Path) -> None:
    docs, _ = _sibling_tests(tmp_path)
    write_record(docs, "tests", "test_*.py")

    assert _governors(docs, "test_core.py") == ["tests"]
    assert _governors(docs, "test_local.py") == []


def test_a_trailer_folded_over_two_lines_is_read_as_one(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _sign(repo, 1, f'Irminsul-Reviewed: {_CODE} src/a.py\n reason="folded"')

    assert _reasons(repo, "src/a.py") == ["folded"]


def test_a_sign_off_is_dated_by_when_it_was_committed(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write(repo, "src/a.py", "A = 1\n")
    git(repo, "add", "-A")
    message = f"later\n\n{reviewed(_CODE, 'src/a.py')}"
    git(repo, "commit", "-qm", message, "--date=2025-01-02T12:00:00Z", when=_START)

    [on] = _signed(repo, "src/a.py")

    assert [signed["date"] for signed in on["shown"]] == ["2025-03-01"]


def test_the_lists_are_left_out_of_the_other_two_modes(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "choice", "src/**")

    for args in (("--topic", "a"), ("--after-edit",)):
        packet = invoke_json(repo, "context", *args, "--format", "json")
        assert "sign_offs" not in packet
        assert "governing_records" not in packet


def _records(repo: Path, *paths: str) -> list[dict[str, Any]]:
    return invoke_json(repo, "context", *paths, "--format", "json")["governing_records"]


def _governors(repo: Path, path: str) -> list[str]:
    [on] = _records(repo, path)
    return [record["doc_id"] for record in on["records"]]


def test_each_record_is_listed_with_the_part_it_governs(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write(repo, "src/a.py", "def keep():\n    pass\n\n\ndef drop():\n    pass\n")
    write_record(repo, "kept", "src/a.py#keep")
    write_record(repo, "dropped", "src/a.py#drop", "src/b.py")

    [on] = _records(repo, "src/a.py")

    assert on == {
        "input": "src/a.py",
        "records": [
            {
                "doc_id": "dropped",
                "path": "docs/decisions/dropped.md",
                "entry": "src/a.py#drop",
                "part": "drop",
            },
            {
                "doc_id": "kept",
                "path": "docs/decisions/kept.md",
                "entry": "src/a.py#keep",
                "part": "keep",
            },
        ],
    }

    code, out = invoke(repo, "context", "src/a.py")

    assert code == 0, out
    assert (
        "Decisions about src/a.py:\n"
        "  governing record: dropped (docs/decisions/dropped.md) #drop\n"
        "  governing record: kept (docs/decisions/kept.md) #keep\n"
    ) in out


def test_the_parts_of_one_record_share_its_line(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write(repo, "src/a.py", "def keep():\n    pass\n\n\ndef drop():\n    pass\n")
    write_record(repo, "both", "src/a.py#keep", "src/a.py#drop")

    code, out = invoke(repo, "context", "src/a.py")

    assert code == 0, out
    assert "  governing record: both (docs/decisions/both.md) #keep, #drop\n" in out


def test_a_record_of_a_whole_file_is_listed_with_no_part(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "area", "src/**")

    [on] = _records(repo, "src/a.py")
    _, out = invoke(repo, "context", "src/a.py")

    assert [(r["entry"], r["part"]) for r in on["records"]] == [("src/**", None)]
    assert "  governing record: area (docs/decisions/area.md)\n" in out


def test_a_path_no_record_governs_says_so_and_exits_0(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "other", "src/b.py")

    code, out = invoke(repo, "context", "src/a.py")

    assert code == 0, out
    assert "Decisions about src/a.py:\n  governing record: (none)\n" in out
    assert _records(repo, "src/a.py") == [{"input": "src/a.py", "records": []}]


@pytest.mark.parametrize("status", ["draft", "deprecated"])
def test_a_record_that_is_not_stable_is_not_listed(tmp_path: Path, status: str) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "off", "src/a.py", status=status)

    assert _governors(repo, "src/a.py") == []


def test_a_new_file_under_a_governed_folder_names_its_record(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "area", "src/**")

    assert _governors(repo, "src/sub/new.py") == ["area"]


def test_a_deleted_file_a_glob_covers_still_names_its_record(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "area", "src/**")
    (repo / "src/a.py").unlink()

    assert _governors(repo, "src/a.py") == ["area"]


def test_a_folder_is_in_neither_list(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write(repo, "src/sub/c.py", "C = 0\n")
    write_record(repo, "area", "src/**")

    code, out = invoke(repo, "context", "src/sub")
    _, listed = invoke(repo, "context", "src/sub", "--format", "json")
    packet = json.loads(listed)

    assert code == 1, out
    assert "governing record" not in out
    assert packet["governing_records"] == []
    assert packet["sign_offs"] == []


def test_a_folder_of_a_sibling_repository_is_in_neither_list(tmp_path: Path) -> None:
    docs, code = tmp_path / "docs-repo", tmp_path / "code-repo"
    write_config(docs, project_name="docs", source_roots=["../code-repo/src"])
    write(code, "src/pkg/app.py", "A = 0\n")
    write_record(docs, "area", "**")

    _, out = invoke(docs, "context", "pkg", "--format", "json")
    packet = json.loads(out)

    assert packet["governing_records"] == []
    assert packet["sign_offs"] == []
    assert _governors(docs, "pkg/app.py") == ["area"]


def _raise_ttl(repo: Path, day: int, setting: str = "checks.external_links.ttl_hours") -> None:
    _sign(
        repo,
        day,
        reviewed("diff-integrity/setting-weakened", "irminsul.toml", setting),
        touch=("irminsul.toml",),
    )


def test_a_setting_a_sign_off_names_brings_its_record(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "cache", "checks.external_links")
    write_record(repo, "other", "checks.enabled")
    _raise_ttl(repo, 1)

    [on] = _records(repo, "irminsul.toml")

    assert on["records"] == [
        {
            "doc_id": "cache",
            "path": "docs/decisions/cache.md",
            "entry": "checks.external_links",
            "part": None,
        }
    ]

    _, out = invoke(repo, "context", "irminsul.toml")

    assert "  governing record: cache (docs/decisions/cache.md) checks.external_links\n" in out


def test_a_setting_no_listed_sign_off_names_brings_no_record(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "cache", "checks.external_links.ttl_hours")
    _raise_ttl(repo, 1)
    for day in range(2, 7):
        _raise_ttl(repo, day, "checks.enabled")

    [on] = _records(repo, "irminsul.toml")

    assert on["records"] == []


def test_a_setting_is_looked_up_for_the_config_file_alone(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "cache", "checks.external_links.ttl_hours")
    _sign(
        repo,
        1,
        reviewed(_CODE, "src/a.py", "checks.external_links.ttl_hours"),
    )

    assert len(_signed(repo, "src/a.py")[0]["shown"]) == 1
    assert _governors(repo, "src/a.py") == []


def test_a_record_of_the_config_file_and_a_setting_in_it_is_listed_for_both(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "gate", "irminsul.toml", "checks.external_links.ttl_hours")
    _raise_ttl(repo, 1)
    _raise_ttl(repo, 2)

    [on] = _records(repo, "irminsul.toml")

    assert [record["entry"] for record in on["records"]] == [
        "irminsul.toml",
        "checks.external_links.ttl_hours",
    ]


@pytest.mark.parametrize("path", ["src/moved.py", "src/planned.py"])
def test_a_file_listed_by_name_that_is_not_on_disk_names_its_record(
    tmp_path: Path, path: str
) -> None:
    repo = _repo(tmp_path)
    write(repo, "src/moved.py", "M = 0\n")
    write_record(repo, "named", "src/a.py", path)
    (repo / "src/moved.py").unlink()

    assert _governors(repo, path) == ["named"]


def test_a_file_an_exclusion_names_before_it_is_written_is_not_governed(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "area", "src/**", "!src/planned.py")

    assert _governors(repo, "src/planned.py") == []
    assert _governors(repo, "src/other.py") == ["area"]


@pytest.mark.parametrize(
    "text",
    [None, "def broken(:\n", "def other():\n    pass\n"],
    ids=["deleted", "does not parse", "part gone"],
)
def test_a_part_that_is_not_found_is_still_listed_for_its_file(
    tmp_path: Path, text: str | None
) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "kept", "src/a.py#keep")
    if text is None:
        (repo / "src/a.py").unlink()
    else:
        write(repo, "src/a.py", text)

    [on] = _records(repo, "src/a.py")

    assert [(r["doc_id"], r["part"]) for r in on["records"]] == [("kept", "keep")]


def test_a_part_of_the_config_file_is_listed_for_nothing(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "kept", "irminsul.toml#checks.enabled")

    assert _governors(repo, "irminsul.toml") == []


def test_an_ignored_file_the_walk_holds_is_listed_where_gitignore_is_not_honoured(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    write_config(
        repo, project_name="signed", source_roots=["src"], extra="honor_gitignore = false\n"
    )
    write(repo, ".gitignore", "src/gen.py\n")
    write(repo, "src/gen.py", "G = 0\n")
    write_record(repo, "area", "src/**")

    assert _governors(repo, "src/gen.py") == ["area"]


def test_a_file_git_ignores_is_listed_for_no_part(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write(repo, ".gitignore", "notes.py\n")
    write(repo, "notes.py", "def keep():\n    pass\n")
    write_record(repo, "kept", "notes.py#keep")

    assert _governors(repo, "notes.py") == []


@pytest.mark.parametrize(
    ("entries", "names"),
    [
        (("src/**", "src/a.py#keep"), "whole file, #keep"),
        (("irminsul.toml", "checks.external_links.ttl_hours"), "whole file, checks."),
    ],
)
def test_a_record_of_a_whole_file_and_of_something_in_it_says_both(
    tmp_path: Path, entries: tuple[str, ...], names: str
) -> None:
    repo = _repo(tmp_path)
    write(repo, "src/a.py", "def keep():\n    pass\n")
    write_record(repo, "gate", *entries)
    _raise_ttl(repo, 1)
    path = "src/a.py" if entries[0] == "src/**" else entries[0]

    code, out = invoke(repo, "context", path)

    assert code in (0, 1), out
    assert f"  governing record: gate (docs/decisions/gate.md) {names}" in out


def test_a_record_of_two_settings_that_were_named_is_listed_once(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write_record(repo, "links", "checks.external_links")
    _raise_ttl(repo, 1, "checks.external_links.ttl_hours")
    _raise_ttl(repo, 2, "checks.external_links.timeout_seconds")

    assert _governors(repo, "irminsul.toml") == ["links"]


def test_a_subject_that_is_no_setting_brings_no_record(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    write(repo, "globs/x.txt", "x\n")
    write_record(repo, "folder", "globs")
    _raise_ttl(repo, 1, "globs")

    assert len(_signed(repo, "irminsul.toml")[0]["shown"]) == 1
    assert _governors(repo, "irminsul.toml") == []


def test_a_test_that_only_a_describes_claim_owns_lists_that_docs_sign_offs(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path)
    write(repo, "docs/components/g.md", component_doc("g", "src/pkg/**"))
    write(repo, "src/pkg/test_parser.py", "def test_a(): pass\n")
    commit_all(repo, "docs", when=_START)
    _sign(
        repo,
        1,
        reviewed(_CODE, "docs/components/g.md", reason="colocated"),
        touch=("src/pkg/test_parser.py",),
    )

    assert _reasons(repo, "src/pkg/test_parser.py") == ["colocated"]


def test_sign_offs_do_not_follow_a_rename_where_git_is_set_to(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _sign(repo, 1, reviewed(_CODE, "docs/components/a.md", reason="before"))
    git(repo, "mv", "src/a.py", "src/c.py")
    commit_all(repo, "move", when=_START + _dt.timedelta(days=2))
    git(repo, "config", "log.follow", "true")
    write(repo, "docs/components/a.md", component_doc("a", "src/c.py"))

    assert _reasons(repo, "src/c.py") == []
