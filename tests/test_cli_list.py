"""Tests for `irminsul list undocumented`, `list lifecycle` and the flags of `list review`
that name a change."""

from __future__ import annotations

import datetime as _dt
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from irminsul.checks.base import Finding, Severity
from irminsul.cli import app
from irminsul.git.changes import option_refusal
from irminsul.listing.command import _to_queue_item

from .conftest import cli_output, commit_all, git, git_init, seed_repo, write, write_config

runner = CliRunner()

_LIFECYCLE_FIXTURE = Path(__file__).parent / "fixtures" / "repos" / "soft-lifecycle"
_BROWNFIELD_FIXTURE = Path(__file__).parent / "fixtures" / "repos" / "brownfield"


def test_list_undocumented_no_sources(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    write_config(repo)
    (repo / "docs").mkdir()
    result = runner.invoke(app, ["list", "undocumented", "--path", str(repo)])
    assert result.exit_code == 0
    assert "(none)" in result.output


def test_list_undocumented_default_only_covered_dirs() -> None:
    result = runner.invoke(app, ["list", "undocumented", "--path", str(_BROWNFIELD_FIXTURE)])
    assert result.exit_code == 0, result.output
    assert "app/core/helper.py" in result.output
    # Files outside covered directories are invisible without --all.
    assert "app/planner" not in result.output
    assert "app/util" not in result.output


def test_list_undocumented_all_shows_uncovered_files() -> None:
    result = runner.invoke(
        app, ["list", "undocumented", "--all", "--path", str(_BROWNFIELD_FIXTURE)]
    )
    assert result.exit_code == 0, result.output
    for expected in (
        "app/planner/route.py",
        "app/planner/solver.py",
        "app/planner/cost.py",
        "app/util/strings.py",
        "app/util/num.py",
        "app/core/helper.py",
    ):
        assert expected in result.output
    # Claimed and noise files never appear.
    assert "app/core/composer.py" not in result.output
    assert "__init__.py" not in result.output


def test_list_undocumented_all_groups_by_dir_descending() -> None:
    result = runner.invoke(
        app, ["list", "undocumented", "--all", "--path", str(_BROWNFIELD_FIXTURE)]
    )
    assert result.exit_code == 0, result.output
    lines = result.output.strip().splitlines()
    headers = [line for line in lines if not line.startswith("  ")]
    assert headers == [
        "app/planner (3 undocumented)",
        "app/util (2 undocumented)",
        "app/core (1 undocumented)",
    ]
    # Files are indented under their directory header.
    planner_start = lines.index("app/planner (3 undocumented)")
    assert lines[planner_start + 1 : planner_start + 4] == [
        "  app/planner/cost.py",
        "  app/planner/route.py",
        "  app/planner/solver.py",
    ]


def test_list_undocumented_all_json_shape() -> None:
    result = runner.invoke(
        app,
        ["list", "undocumented", "--all", "--format", "json", "--path", str(_BROWNFIELD_FIXTURE)],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert len(data) == 6
    assert all(
        set(entry) == {"check", "severity", "message", "path", "dir", "doc_id", "recorded_debt"}
        for entry in data
    )
    # This fixture never adopted, so nothing here is excepted. The key is present anyway:
    # a caller cannot tell recorded debt from new debt by a missing field.
    assert all(entry["recorded_debt"] is False for entry in data)
    first = data[0]
    assert first["check"] == "uniqueness"
    assert first["severity"] == "warning"
    assert first["dir"] == "app/planner"
    assert first["path"].startswith("app/planner/")
    assert {entry["path"] for entry in data} == {
        "app/planner/route.py",
        "app/planner/solver.py",
        "app/planner/cost.py",
        "app/util/strings.py",
        "app/util/num.py",
        "app/core/helper.py",
    }


def test_list_undocumented_all_cold_start(tmp_path: Path) -> None:
    """Zero claims anywhere: default shows nothing, --all shows everything."""
    repo = tmp_path / "r"
    (repo / "docs").mkdir(parents=True)
    (repo / "app").mkdir()
    write_config(repo, source_roots=["app"])
    (repo / "app" / "a.py").write_text("A = 1\n", encoding="utf-8")
    (repo / "app" / "b.py").write_text("B = 2\n", encoding="utf-8")

    default = runner.invoke(app, ["list", "undocumented", "--path", str(repo)])
    assert default.exit_code == 0, default.output
    assert "(none)" in default.output

    everything = runner.invoke(app, ["list", "undocumented", "--all", "--path", str(repo)])
    assert everything.exit_code == 0, everything.output
    assert "app (2 undocumented)" in everything.output
    assert "app/a.py" in everything.output
    assert "app/b.py" in everything.output


def test_list_undocumented_all_none(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    (repo / "docs").mkdir(parents=True)
    write_config(repo)
    result = runner.invoke(app, ["list", "undocumented", "--all", "--path", str(repo)])
    assert result.exit_code == 0, result.output
    assert "(none)" in result.output


def test_list_lifecycle_queue_uses_required_update_categories() -> None:
    result = runner.invoke(
        app,
        [
            "list",
            "lifecycle",
            "--queue",
            "--format",
            "json",
            "--path",
            str(_LIFECYCLE_FIXTURE),
        ],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert any("required update path" in item["reason"] for item in data)
    assert all("follow-up path" not in item["reason"] for item in data)


def test_lifecycle_queue_quotes_suggested_context_path() -> None:
    finding = Finding(
        check="rfc-follow-through",
        code="rfc-follow-through/update-missing-implements",
        severity=Severity.warning,
        message="required update doc is missing a backlink",
        path=Path("docs/components/doc with spaces.md"),
        doc_id="doc-with-spaces",
    )

    item = _to_queue_item(finding)
    assert item.suggested_command == 'irminsul context "docs/components/doc with spaces.md"'


def test_lifecycle_queue_prioritizes_missing_state() -> None:
    finding = Finding(
        check="rfc-lifecycle",
        code="rfc-lifecycle/missing-rfc-state",
        severity=Severity.error,
        message="RFC has no `rfc_state`",
        path=Path("docs/rfcs/0034-example.md"),
        doc_id="0034-example",
    )

    item = _to_queue_item(finding)
    assert item.priority == 1
    assert item.kind == "classify"


def _repo_with_one_edited_sentence(tmp_path: Path) -> tuple[Path, str]:
    """A committed note that gained one sentence after `base`, its summary left as it was."""
    root = tmp_path / "r"
    write_config(root)
    head = (
        "---\nid: note\ntitle: Note\nstatus: stable\ndescribes: []\n"
        "summary: A note.\n---\n\n# Note\n\n"
    )
    write(root, "docs/components/note.md", head + "Nothing here yet.\n")
    base = seed_repo(root, "seed", when=_dt.datetime(2024, 1, 1, tzinfo=_dt.UTC))
    write(root, "docs/components/note.md", head + "Nothing here yet.\n\nThe note was edited.\n")
    commit_all(root, "edit", when=_dt.datetime(2024, 1, 2, tzinfo=_dt.UTC))
    return root, base


def test_list_review_takes_the_base_ref_flag_the_other_commands_take(tmp_path: Path) -> None:
    root, base = _repo_with_one_edited_sentence(tmp_path)

    result = runner.invoke(
        app,
        [
            "list",
            "review",
            "--written",
            "--base-ref",
            base,
            "--format",
            "json",
            "--path",
            str(root),
        ],
    )

    assert result.exit_code == 0, result.output
    assert [item["sentence"] for item in json.loads(result.output)["items"]] == [
        "The note was edited."
    ]


REPAIR = "Pass a ref that exists here"


@pytest.mark.parametrize(
    ("list_flag", "base", "said_of_it", "repair"),
    [
        ("--changed", "no-such-ref", "is not a ref or a commit this repository holds", REPAIR),
        ("--written", "no-such-ref", "is not a ref or a commit this repository holds", REPAIR),
        ("--changed", "1" * 40, "is not a ref or a commit this repository holds", REPAIR),
        ("--changed", "HEAD^{blob}", "is not a ref or a commit this repository holds", REPAIR),
        ("--changed", "HEAD:docs/components/note.md", "names a tree or a blob", "name the commit"),
        ("--changed", "HEAD~1..HEAD", "is a range", "name the commit"),
    ],
    ids=["changed", "written", "an-id-the-repository-lacks", "a-bad-peel", "a-file", "a-range"],
)
def test_a_base_ref_that_names_no_commit_is_refused_with_the_sentence_check_diff_prints(
    tmp_path: Path, list_flag: str, base: str, said_of_it: str, repair: str
) -> None:
    """The base is refused before git is asked to diff against it, so git's `fatal:` line is not
    printed, and the sentence and its repair are `check --diff`'s."""
    root, _ = _repo_with_one_edited_sentence(tmp_path)

    result = runner.invoke(
        app, ["list", "review", list_flag, f"--base-ref={base}", "--path", str(root)]
    )
    checked = runner.invoke(app, ["check", f"--diff={base}", "--path", str(root)])

    assert result.exit_code == checked.exit_code == 2
    said = " ".join(result.output.split())
    assert said.startswith(f"`{base}` ")
    assert said_of_it in said
    assert repair in said
    assert said == " ".join(checked.output.split())
    assert "fatal" not in said


def test_a_base_ref_with_no_shared_history_is_refused_and_no_merge_base_is_named(
    tmp_path: Path,
) -> None:
    root, _ = _repo_with_one_edited_sentence(tmp_path)
    tree = git(root, "rev-parse", "HEAD^{tree}")
    git(root, "branch", "lone", git(root, "commit-tree", tree, "-m", "no parent"))

    result = runner.invoke(
        app, ["list", "review", "--changed", "--base-ref", "lone", "--path", str(root)]
    )

    assert result.exit_code == 2
    assert "compared with" not in result.output
    said = " ".join(result.output.split())
    assert said.startswith("`lone` and HEAD share no commit")
    assert "fetch the full history (`fetch-depth: 0` in CI)" in said
    assert REPAIR not in said


@pytest.mark.parametrize("flag", ["IRMINSUL_BASE_REF", "GITHUB_BASE_REF"])
def test_list_review_reads_the_base_the_environment_names_as_the_other_commands_do(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flag: str
) -> None:
    root = _branch_after_the_base_moved(tmp_path)
    monkeypatch.delenv("IRMINSUL_BASE_REF", raising=False)
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    named = _review(root, "--written", "--base-ref", "main")
    assert named
    monkeypatch.setenv(flag, "main")

    assert _review(root, "--written") == named
    assert _review(root, "--written", "--base-ref", "HEAD") == []


def test_list_review_names_head_and_no_merge_base_when_no_base_is_given(tmp_path: Path) -> None:
    root, _ = _repo_with_one_edited_sentence(tmp_path)

    result = runner.invoke(app, ["list", "review", "--changed", "--path", str(root)])

    assert result.exit_code == 0, result.output
    assert "(compared with HEAD)" in result.output
    assert "merge base" not in result.output


def test_list_review_names_the_merge_base_of_a_base_it_resolved(tmp_path: Path) -> None:
    root, base = _repo_with_one_edited_sentence(tmp_path)

    result = runner.invoke(
        app, ["list", "review", "--changed", "--base-ref", base, "--path", str(root)]
    )

    assert result.exit_code == 0, result.output
    assert f"(compared with the merge base of {base} and HEAD)" in result.output


@pytest.mark.parametrize("list_flag", ["--changed", "--written"])
@pytest.mark.parametrize(
    "base", ["--output=<out>", "-R", "--independent", "--no-such-option", "--"]
)
def test_a_base_ref_that_begins_with_a_dash_never_reaches_git(
    tmp_path: Path, list_flag: str, base: str
) -> None:
    """`--output=<path>` made `git diff` write a file and `list review` exit 0, and
    `--independent` made `git merge-base` answer with the id of `HEAD`."""
    root, _ = _repo_with_one_edited_sentence(tmp_path)
    written = tmp_path / "written-by-git.txt"
    base = base.replace("<out>", written.as_posix())

    result = runner.invoke(
        app, ["list", "review", list_flag, f"--base-ref={base}", "--path", str(root)]
    )

    assert result.exit_code == 2
    assert option_refusal(base) in result.output
    assert REPAIR not in result.output
    assert not written.exists()


def _one_doc(root: Path) -> None:
    write_config(root)
    write(root, "docs/components/note.md", "---\nid: note\ntitle: Note\n---\n\n# Note\n")


def test_a_base_ref_where_head_names_no_commit_is_refused_for_having_no_history(
    tmp_path: Path,
) -> None:
    root = tmp_path / "r"
    _one_doc(root)
    git_init(root)

    result = runner.invoke(
        app, ["list", "review", "--changed", "--base-ref", "no-such-ref", "--path", str(root)]
    )

    assert result.exit_code == 2
    assert "no git repository with commit history found" in result.output
    assert REPAIR not in result.output


def test_a_base_ref_unknown_to_a_repository_rooted_above_the_project_gets_the_repair(
    tmp_path: Path,
) -> None:
    root = tmp_path / "top" / "project"
    _one_doc(root)
    seed_repo(tmp_path / "top", "seed", when=_dt.datetime(2024, 1, 1, tzinfo=_dt.UTC))

    result = runner.invoke(
        app, ["list", "review", "--changed", "--base-ref", "no-such-ref", "--path", str(root)]
    )

    assert result.exit_code == 2
    assert REPAIR in result.output


def test_base_ref_alone_prints_the_list_changed_prints(tmp_path: Path) -> None:
    """`--base-ref` with neither list's flag keeps meaning `--changed`: the summary the edit
    left behind, and not the sentence it wrote."""
    root, base = _repo_with_one_edited_sentence(tmp_path)

    alone = runner.invoke(
        app, ["list", "review", "--base-ref", base, "--format", "json", "--path", str(root)]
    )
    changed = runner.invoke(
        app,
        [
            "list",
            "review",
            "--changed",
            "--base-ref",
            base,
            "--format",
            "json",
            "--path",
            str(root),
        ],
    )

    assert alone.exit_code == changed.exit_code == 0, alone.output
    assert alone.stdout == changed.stdout
    report = json.loads(alone.stdout)
    assert report["list"] == "changed"
    assert [(i["sentence"], i["markers"]) for i in report["items"]] == [
        ("A note.", ["stale-summary"])
    ]


def test_changed_and_written_together_exit_2_and_name_both_flags(tmp_path: Path) -> None:
    """Scenario `Both flags`: one list per run, so the pair is refused and no queue printed."""
    root, base = _repo_with_one_edited_sentence(tmp_path)

    result = runner.invoke(
        app, ["list", "review", "--changed", "--written", "--base-ref", base, "--path", str(root)]
    )

    assert result.exit_code == 2
    output = cli_output(result)
    assert "--changed" in output and "--written" in output
    assert "The note was edited." not in output and "A note." not in output


def test_list_review_no_longer_takes_the_shorter_base_flag(tmp_path: Path) -> None:
    root, base = _repo_with_one_edited_sentence(tmp_path)

    result = runner.invoke(app, ["list", "review", "--base", base, "--path", str(root)])

    assert result.exit_code == 2
    assert "No such option" in result.output


_NOTE = "docs/components/note.md"
_NOTE_HEAD = "---\nid: note\ntitle: Note\nstatus: stable\ndescribes: []\n---\n\n# Note\n\n"


def _branch_after_the_base_moved(tmp_path: Path) -> Path:
    """A feature branch that adds one sentence to a note while `main` added another to it."""
    root = tmp_path / "r"
    write_config(root)
    git_init(root, branch="main")
    write(root, _NOTE, _NOTE_HEAD + "Nothing here yet.\n")
    commit_all(root, "seed", when=_dt.datetime(2024, 1, 1, tzinfo=_dt.UTC))
    git(root, "checkout", "-q", "-b", "feature")
    write(root, _NOTE, _NOTE_HEAD + "Nothing here yet.\n\nThe feature sentence.\n")
    commit_all(root, "feature", when=_dt.datetime(2024, 1, 2, tzinfo=_dt.UTC))
    git(root, "checkout", "-q", "main")
    write(root, _NOTE, _NOTE_HEAD + "Nothing here yet.\n\nThe base branch sentence.\n")
    commit_all(root, "main moves on", when=_dt.datetime(2024, 1, 3, tzinfo=_dt.UTC))
    git(root, "checkout", "-q", "feature")
    return root


def _review(root: Path, *flags: str) -> list[dict[str, object]]:
    result = runner.invoke(app, ["list", "review", *flags, "--format", "json", "--path", str(root)])
    assert result.exit_code == 0, result.output
    return json.loads(result.output)["items"]


def test_list_review_reads_the_ref_at_the_merge_base_not_its_moved_tip(tmp_path: Path) -> None:
    root = _branch_after_the_base_moved(tmp_path)

    items = _review(root, "--written", "--base-ref", "main")

    assert [(i["sentence"], i["markers"]) for i in items] == [("The feature sentence.", ["edited"])]


@pytest.mark.parametrize("flag", ["--changed", "--written"])
def test_list_review_changed_committed_only_without_a_base_ref_runs_no_git(
    tmp_path: Path, flag: str
) -> None:
    root = tmp_path / "plain"
    write_config(root)
    write(root, _NOTE, _NOTE_HEAD + "Nothing here yet.\n")

    result = runner.invoke(
        app,
        ["list", "review", flag, "--committed-only", "--format", "json", "--path", str(root)],
    )

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["items"] == []


def test_list_review_judges_uncommitted_work_unless_committed_only(tmp_path: Path) -> None:
    root = _branch_after_the_base_moved(tmp_path)
    committed = (root / _NOTE).read_text(encoding="utf-8")
    write(root, _NOTE, committed + "\nAn unsaved thought.\n")

    assert [i["sentence"] for i in _review(root, "--written", "--base-ref", "main")] == [
        "The feature sentence.",
        "An unsaved thought.",
    ]
    assert [
        i["sentence"] for i in _review(root, "--written", "--base-ref", "main", "--committed-only")
    ] == ["The feature sentence."]


def test_list_review_committed_only_reads_the_documents_at_head(tmp_path: Path) -> None:
    root = _branch_after_the_base_moved(tmp_path)
    committed = (root / _NOTE).read_text(encoding="utf-8")
    write(root, _NOTE, committed.replace("# Note\n\n", "# Note\n\nAn unsaved opener.\n\n"))

    assert [
        i["sentence"] for i in _review(root, "--written", "--base-ref", "main", "--committed-only")
    ] == ["The feature sentence."]
    assert "An unsaved opener." in [
        i["sentence"] for i in _review(root, "--written", "--base-ref", "main")
    ]


@pytest.mark.parametrize("flag", ["--changed", "--written"])
def test_list_review_changed_committed_only_without_a_base_ref_judges_no_change(
    tmp_path: Path, flag: str
) -> None:
    root = _branch_after_the_base_moved(tmp_path)
    committed = (root / _NOTE).read_text(encoding="utf-8")
    write(root, _NOTE, committed + "\nAn unsaved thought.\n")

    result = runner.invoke(
        app,
        ["list", "review", flag, "--committed-only", "--format", "json", "--path", str(root)],
    )

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["items"] == []
    assert "nothing uncommitted is read" in result.stderr
    assert [i["sentence"] for i in _review(root, "--written")] == ["An unsaved thought."]
