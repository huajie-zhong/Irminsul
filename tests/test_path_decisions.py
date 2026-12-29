"""`irminsul context <path>` lists the commit trailers about each path, newest first."""

from __future__ import annotations

import datetime as _dt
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
        f"Decisions about {doc}:\n"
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


def test_a_path_with_no_sign_off_gets_no_plain_block(tmp_path: Path) -> None:
    repo = _repo(tmp_path)

    code, out = invoke(repo, "context", "src/a.py")

    assert code == 0, out
    assert "Decisions about" not in out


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

    assert _signed(repo, "src/a.py") == [{"input": "src/a.py", "shown": [], "omitted": 0}]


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


def test_the_list_is_left_out_of_the_other_two_modes(tmp_path: Path) -> None:
    repo = _repo(tmp_path)

    for args in (("--topic", "a"), ("--after-edit",)):
        assert "sign_offs" not in invoke_json(repo, "context", *args, "--format", "json")
