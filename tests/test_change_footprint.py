"""Source-policy behavior in derived change footprints."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from git import Repo

from irminsul.change.footprint import open_rfc_tasks, touched_components
from irminsul.config import IrminsulConfig, Paths
from irminsul.docgraph import build_graph

from .conftest import (
    commit_all,
    invoke,
    load_graph,
    replace_text,
    seed_repo,
    set_rfc_tasks,
    write,
    write_config,
)


def _config(*, excludes: list[str] | None = None) -> IrminsulConfig:
    return IrminsulConfig(
        project_name="footprint-policy",
        paths=Paths(
            docs_root="docs",
            source_roots=["app"],
            source_excludes=excludes or [],
        ),
    )


def test_deleted_explicitly_excluded_path_is_not_source(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = fixture_repo("good")
    config = _config(excludes=["app/composer.py"])
    graph = build_graph(repo, config)
    (repo / "app" / "composer.py").unlink()

    footprint = touched_components(graph, frozenset({"app/composer.py"}))

    assert footprint.touched == {}
    assert footprint.unowned_source == ()


def test_deleted_gitignored_path_is_not_source(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = fixture_repo("good")
    (repo / "app" / ".gitignore").write_text("composer.py\n", encoding="utf-8")
    config = _config()
    graph = build_graph(repo, config)
    (repo / "app" / "composer.py").unlink()

    footprint = touched_components(graph, frozenset({"app/composer.py"}))

    assert footprint.touched == {}
    assert footprint.unowned_source == ()


def test_deleted_included_path_keeps_its_owner(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = fixture_repo("good")
    config = _config()
    graph = build_graph(repo, config)
    (repo / "app" / "composer.py").unlink()

    footprint = touched_components(graph, frozenset({"app/composer.py"}))

    assert footprint.touched == {"composer": ("app/composer.py",)}
    assert footprint.unowned_source == ()


_RFC = "0001-accepted-good"
_RFC_PATH = f"docs/rfcs/{_RFC}.md"
_T1_DONE = "- [x] `T1` Wire the identity-provider client. (req: sso-login)"
_T2_OPEN = "- [ ] `T2` Add expired-assertion coverage. (req: sso-login)"
_T3_OPEN = "- [ ] `T3` Refresh the auth component doc. (component: auth)"
_AUTH_FILE = "app/auth/login.py"
_WORDS = "if this is its work, tick the task"


def _tracked(fixture_repo: Callable[[str], Path], *items: str, state: str = "accepted") -> Path:
    """The fixture with the tasks and the state of its RFC that declares `auth` set, and
    committed."""
    repo = fixture_repo("soft-change-binding")
    set_rfc_tasks(repo, _RFC, *items)
    if state != "accepted":
        replace_text(repo, _RFC_PATH, "rfc_state: accepted", f"rfc_state: {state}")
    seed_repo(repo, "init")
    return repo


def _touch(repo: Path, path: str) -> None:
    write(repo, path, (repo / path).read_text(encoding="utf-8") + "\nTOUCHED = True\n")


def _line_of(repo: Path, item: str) -> int:
    return (repo / _RFC_PATH).read_text(encoding="utf-8").splitlines().index(item) + 1


def _queued(repo: Path, *flags: str) -> list[dict[str, object]]:
    code, output = invoke(repo, "list", "review", *(flags or ("--changed",)), "--format", "json")
    assert code == 0, output
    return [item for item in json.loads(output)["items"] if "open-task" in item["markers"]]


def _after_edit(repo: Path) -> list[dict[str, object]]:
    code, output = invoke(repo, "context", "--after-edit", "--format", "json")
    assert code == 0, output
    listed: list[dict[str, object]] = json.loads(output)["rfc_tasks"]
    return listed


def test_a_change_in_a_declared_component_lists_the_rfc_with_its_open_tasks(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = _tracked(fixture_repo, _T1_DONE, _T2_OPEN, _T3_OPEN)
    _touch(repo, _AUTH_FILE)
    line = _line_of(repo, _T2_OPEN)

    [queued] = _queued(repo)
    [listed] = _after_edit(repo)

    assert (queued["path"], queued["line"], queued["sentence"]) == (
        _RFC_PATH,
        line,
        "open tasks T2, T3",
    )
    assert listed == {"rfc": {"id": _RFC, "path": _RFC_PATH}, "line": line, "open": ["T2", "T3"]}


@pytest.mark.parametrize("how", ["deleted", "renamed"])
def test_a_file_the_change_deleted_or_renamed_is_a_change_to_its_component(
    fixture_repo: Callable[[str], Path], how: str
) -> None:
    repo = _tracked(fixture_repo, _T1_DONE, _T2_OPEN)
    if how == "deleted":
        (repo / "app/auth/session.py").unlink()
    else:
        Repo(repo).git.mv("app/auth/session.py", "app/auth/sessions.py")

    assert [item["sentence"] for item in _queued(repo)] == ["open tasks T2"]
    assert [item["open"] for item in _after_edit(repo)] == [["T2"]]


def test_a_test_file_among_a_components_source_files_is_a_change_to_it(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = fixture_repo("soft-change-binding")
    set_rfc_tasks(repo, _RFC, _T1_DONE, _T2_OPEN)
    write(repo, "app/auth/test_login.py", "def test_login() -> None:\n    assert True\n")
    seed_repo(repo, "init")
    _touch(repo, "app/auth/test_login.py")

    assert [item["sentence"] for item in _queued(repo)] == ["open tasks T2"]
    assert [item["open"] for item in _after_edit(repo)] == [["T2"]]


def test_a_test_an_owns_tests_entry_names_is_a_change_to_its_owner(tmp_path: Path) -> None:
    """A Go-style test beside source: the doc claims `parser.go` and lists the test, and an
    edit to the test is not source nobody claims."""
    write_config(tmp_path, source_roots=["pkg"], extra='[languages]\nenabled = ["go"]\n')
    write(tmp_path, "pkg/parser.go", "package pkg\n")
    write(tmp_path, "pkg/parser_test.go", "package pkg\n")
    write(
        tmp_path,
        "docs/components/parser.md",
        '---\nid: parser\ntitle: "Parser"\nstatus: stable\ndescribes:\n  - "pkg/parser.go"\n'
        'owns_tests:\n  - "pkg/parser_test.go"\n---\n\n# Parser\n\nIt parses.\n',
    )

    footprint = touched_components(load_graph(tmp_path), frozenset({"pkg/parser_test.go"}))

    assert footprint.touched == {"parser": ("pkg/parser_test.go",)}
    assert footprint.unowned_source == ()


def test_the_reminder_reads_the_range_the_queue_was_given(
    fixture_repo: Callable[[str], Path],
) -> None:
    """The deletion is uncommitted, then committed: a range that ends at `HEAD` holds it only
    once it is committed, and then it is read from the base and not from `HEAD`."""
    repo = fixture_repo("soft-change-binding")
    set_rfc_tasks(repo, _RFC, _T1_DONE, _T2_OPEN)
    base = seed_repo(repo, "init")
    committed = ("--changed", "--base-ref", base, "--committed-only")
    (repo / "app/auth/session.py").unlink()

    assert _queued(repo, *committed) == []
    commit_all(repo, "delete a file of auth")
    assert [item["sentence"] for item in _queued(repo, *committed)] == ["open tasks T2"]


def test_the_reminder_is_not_in_the_list_of_what_the_change_wrote(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = _tracked(fixture_repo, _T1_DONE, _T2_OPEN)
    _touch(repo, _AUTH_FILE)

    assert _queued(repo, "--written") == []
    assert _queued(repo)


def test_two_rfcs_of_one_component_are_listed_in_path_order(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = fixture_repo("soft-change-binding")
    set_rfc_tasks(repo, _RFC, _T1_DONE, _T2_OPEN)
    second = "docs/rfcs/0002-accepted-missing-affects.md"
    replace_text(repo, second, "rfc_state: accepted\n", "rfc_state: accepted\naffects:\n  - auth\n")
    replace_text(
        repo, second, "## Resolution", "## Tasks\n\n- [ ] `T1` Other work.\n\n## Resolution"
    )

    listed = open_rfc_tasks(load_graph(repo), [_AUTH_FILE])

    assert [work.rfc.path.as_posix() for work in listed] == [_RFC_PATH, second]


@pytest.mark.parametrize(
    "command",
    [("list", "review", "--changed"), ("context", "--after-edit")],
    ids=["list-review", "context"],
)
def test_the_reminder_says_to_tick_the_task_if_the_change_is_its_work(
    fixture_repo: Callable[[str], Path], command: tuple[str, ...]
) -> None:
    repo = _tracked(fixture_repo, _T1_DONE, _T2_OPEN, _T3_OPEN)
    _touch(repo, _AUTH_FILE)

    code, output = invoke(repo, *command)

    assert code == 0, output
    assert f"{_RFC_PATH}:{_line_of(repo, _T2_OPEN)}" in output
    assert "open tasks T2, T3" in output
    assert _WORDS in output


@pytest.mark.parametrize(
    ("items", "touched", "state"),
    [
        pytest.param(
            (_T1_DONE, _T2_OPEN), "app/billing/invoice.py", "accepted", id="another-component"
        ),
        pytest.param((_T1_DONE,), _AUTH_FILE, "accepted", id="nothing-open"),
        pytest.param(
            (_T1_DONE.replace("[x] ", ""), _T2_OPEN.replace("[ ] ", "")),
            _AUTH_FILE,
            "accepted",
            id="no-box-on-any-task",
        ),
        pytest.param((_T1_DONE, _T2_OPEN), _AUTH_FILE, "draft", id="a-draft-rfc"),
        pytest.param((_T1_DONE, _T2_OPEN), _AUTH_FILE, "implemented", id="an-implemented-rfc"),
        pytest.param((_T1_DONE, _T2_OPEN), _RFC_PATH, "accepted", id="only-the-rfc-itself"),
        pytest.param(
            (_T1_DONE, _T2_OPEN),
            "tests/test_auth.py",
            "accepted",
            id="only-a-test-outside-the-source-roots",
        ),
        pytest.param(
            (_T1_DONE, _T2_OPEN),
            "docs/components/auth.md",
            "accepted",
            id="only-the-components-doc",
        ),
    ],
)
def test_a_change_that_is_not_an_open_rfcs_work_lists_none(
    fixture_repo: Callable[[str], Path], items: tuple[str, ...], touched: str, state: str
) -> None:
    repo = _tracked(fixture_repo, *items, state=state)
    _touch(repo, touched)

    assert _queued(repo) == []
    assert _after_edit(repo) == []


def test_a_task_with_no_box_beside_boxed_ones_is_listed_as_open(
    fixture_repo: Callable[[str], Path],
) -> None:
    repo = _tracked(fixture_repo, _T1_DONE, _T2_OPEN.replace("[ ] ", ""), _T3_OPEN)

    [work] = open_rfc_tasks(load_graph(repo), [_AUTH_FILE])

    assert [task.task_id for task in work.tasks] == ["T2", "T3"]


def test_the_reminder_is_no_finding_and_leaves_the_exit_status_alone(
    fixture_repo: Callable[[str], Path], tmp_path: Path
) -> None:
    """The same change is checked in two copies of one repository: in one the RFC's tasks
    carry boxes and are listed, in the other they carry none and nothing is listed. The two
    runs report the same findings and exit alike, with the check that reads an RFC's tasks
    among those that run."""
    silent = fixture_repo("soft-change-binding")
    replace_text(
        silent,
        "irminsul.toml",
        '    "change-binding",\n',
        '    "change-binding",\n    "rfc-follow-through",\n',
    )
    set_rfc_tasks(silent, _RFC, _T1_DONE.replace("[x] ", ""), _T2_OPEN.replace("[ ] ", ""))
    reminded = Path(shutil.copytree(silent, tmp_path / "reminded"))
    set_rfc_tasks(reminded, _RFC, _T1_DONE, _T2_OPEN)

    def checked(repo: Path) -> tuple[int, list[tuple[object, object, object]]]:
        seed_repo(repo, "init")
        _touch(repo, _AUTH_FILE)
        code, output = invoke(
            repo, "check", "--diff", "HEAD", "--fail-on", "hint,time", "--format", "json"
        )
        found = json.loads(output)["findings"]
        return code, [(f["code"], f["path"], f["message"]) for f in found]

    assert checked(reminded) == checked(silent)
    assert _queued(reminded) and not _queued(silent)
