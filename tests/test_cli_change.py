"""Tests for the `irminsul change` command group."""

from __future__ import annotations

import json
from collections.abc import Callable, Collection
from pathlib import Path

import pytest
from typer.testing import CliRunner

from irminsul import fix as fix_module
from irminsul.change.transition import plan_transition
from irminsul.cli import app
from irminsul.docgraph import DocGraph
from irminsul.git.changes import option_refusal

from .conftest import (
    commit_all,
    findings_of,
    invoke,
    invoke_json,
    load_graph,
    replace_text,
    seed_repo,
    set_rfc_tasks,
)

runner = CliRunner()

_ADR = "docs/decisions/0001-adr.md"


@pytest.fixture
def repo(fixture_repo: Callable[[str], Path]) -> Path:
    return fixture_repo("soft-change-binding")


def test_change_status_json(repo: Path) -> None:
    result = runner.invoke(
        app,
        ["change", "status", "0001-accepted-good", "--format", "json", "--path", str(repo)],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["change"] == "0001-accepted-good"
    assert data["state"] == "accepted"
    assert "mechanically_ready_for" in data


_RFC = "0001-accepted-good"


@pytest.mark.parametrize("command", ["status", "verify"])
@pytest.mark.parametrize("base", ["--independent", "--octopus", "-R"])
def test_a_base_ref_that_begins_with_a_dash_leaves_the_baseline_unknown(
    repo: Path, command: str, base: str
) -> None:
    """`git merge-base --independent HEAD` prints `HEAD`'s id, so the baseline used to read as
    resolved, with nothing changed."""
    seed_repo(repo, "init")
    unknown = invoke_json(repo, "change", command, _RFC, "--base-ref=no-such-ref")

    dashed = invoke_json(repo, "change", command, _RFC, f"--base-ref={base}")

    assert unknown["baseline"] == {"source": "unknown", "ref": "no-such-ref", "changed_paths": None}
    assert dashed["baseline"] == {**unknown["baseline"], "ref": base}
    unknown_said = [b["message"] for b in unknown["blockers"] if b["code"] == "unknown-baseline"]
    dashed_said = [b["message"] for b in dashed["blockers"] if b["code"] == "unknown-baseline"]
    assert len(unknown_said) == len(dashed_said) == 1
    assert dashed_said[0].endswith(f": {option_refusal(base)}")
    assert "`no-such-ref` is not a ref or a commit this repository holds" in unknown_said[0]
    assert [b for b in dashed["blockers"] if b["code"] != "unknown-baseline"] == [
        b for b in unknown["blockers"] if b["code"] != "unknown-baseline"
    ]


def test_a_base_ref_from_the_environment_that_begins_with_a_dash_leaves_the_baseline_unknown(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seed_repo(repo, "init")
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    monkeypatch.setenv("IRMINSUL_BASE_REF", "--independent")

    dashed = invoke_json(repo, "change", "status", _RFC)

    assert dashed["baseline"] == {
        "source": "unknown",
        "ref": "--independent",
        "changed_paths": None,
    }


def test_change_finalize_refuses_a_base_ref_that_begins_with_a_dash_as_it_refuses_an_unknown_one(
    repo: Path,
) -> None:
    seed_repo(repo, "init")

    unknown = invoke(repo, "change", "finalize", _RFC, "--base-ref=no-such-ref")
    dashed = invoke(repo, "change", "finalize", _RFC, "--base-ref=--independent")

    assert dashed[0] == unknown[0]
    assert " ".join(option_refusal("--independent").split()) in " ".join(dashed[1].split())
    assert "is not a ref or a commit this repository holds" in unknown[1]
    assert "is not a ref or a commit this repository holds" not in dashed[1]


def test_change_status_unknown_id(repo: Path) -> None:
    result = runner.invoke(app, ["change", "status", "nope", "--path", str(repo)])
    assert result.exit_code == 2
    assert "no RFC found" in result.output


@pytest.mark.parametrize(
    "command",
    [("status",), ("verify",), ("transition", "rejected"), ("finalize",)],
    ids=lambda command: command[0],
)
def test_a_change_command_says_an_rfc_that_does_not_parse_is_not_loaded(
    repo: Path, command: tuple[str, ...]
) -> None:
    rfc = "docs/rfcs/0001-accepted-good.md"
    (repo / rfc).write_text("---\nid: [bad\n---\n\n# Bad\n", encoding="utf-8")
    name, *rest = command

    result = runner.invoke(app, ["change", name, rfc, *rest, "--path", str(repo)])

    assert result.exit_code == 2
    assert f"{rfc} is not loaded: its frontmatter does not parse" in result.output
    assert "no RFC found" not in result.output


def test_change_verify_json(repo: Path) -> None:
    result = runner.invoke(
        app,
        ["change", "verify", "0004-draft-ready", "--format", "json", "--path", str(repo)],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert isinstance(data["blockers"], list)
    assert isinstance(data["semantic_review"], list)


def test_change_transition_plan_only(repo: Path) -> None:
    rfc = repo / "docs" / "rfcs" / "0004-draft-ready.md"
    before = rfc.read_text(encoding="utf-8")
    result = runner.invoke(
        app,
        [
            "change",
            "transition",
            "0004-draft-ready",
            "accepted",
            "--resolved-by",
            _ADR,
            "--path",
            str(repo),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "--confirm" in result.output
    assert rfc.read_text(encoding="utf-8") == before


def test_change_transition_confirm_applies(repo: Path) -> None:
    rfc = repo / "docs" / "rfcs" / "0004-draft-ready.md"
    result = runner.invoke(
        app,
        [
            "change",
            "transition",
            "0004-draft-ready",
            "accepted",
            "--resolved-by",
            _ADR,
            "--confirm",
            "--path",
            str(repo),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "updated" in result.output
    text = rfc.read_text(encoding="utf-8")
    assert "rfc_state: accepted" in text
    assert "status: stable" in text


def test_change_transition_blocked_exits_one(repo: Path) -> None:
    result = runner.invoke(
        app,
        ["change", "transition", "0001-accepted-good", "accepted", "--path", str(repo)],
    )
    assert result.exit_code == 1
    assert "invalid-transition" in result.output


def test_change_verify_plain_shows_tasks(repo: Path) -> None:
    result = runner.invoke(
        app,
        ["change", "verify", "0001-accepted-good", "--path", str(repo)],
    )
    assert result.exit_code == 0, result.output
    assert "T1 Wire the identity-provider client. (req: sso-login)" in result.output
    assert "tasks: 3 declared, not tracked: no item carries a checkbox" in result.output
    assert "source evidence" not in result.output


def test_change_verify_plain_marks_the_boxes_of_a_tracked_task_list(repo: Path) -> None:
    set_rfc_tasks(
        repo,
        "0001-accepted-good",
        "- [x] `T1` Wire the client. (req: sso-login)",
        "- [ ] `T2` Cover the expired case. (req: sso-login)",
    )
    result = runner.invoke(
        app,
        ["change", "verify", "0001-accepted-good", "--path", str(repo)],
    )
    assert result.exit_code == 0, result.output
    assert "tasks: 1 of 2 tasks done" in result.output
    assert "[x] T1 Wire the client. (req: sso-login)" in result.output
    assert "[ ] T2 Cover the expired case. (req: sso-login)" in result.output


def test_change_status_plain_says_how_many_tasks_are_done(repo: Path) -> None:
    set_rfc_tasks(
        repo,
        "0001-accepted-good",
        *(f"- [{'x' if n <= 4 else ' '}] `T{n}` Task {n}. (req: sso-login)" for n in range(1, 8)),
    )
    result = runner.invoke(app, ["change", "status", "0001-accepted-good", "--path", str(repo)])
    assert result.exit_code == 0, result.output
    assert "tasks: 4 of 7 tasks done" in result.output


def test_change_status_plain_calls_a_list_with_no_box_not_tracked(repo: Path) -> None:
    result = runner.invoke(app, ["change", "status", "0001-accepted-good", "--path", str(repo)])
    assert result.exit_code == 0, result.output
    assert "tasks: 3 declared, not tracked: no item carries a checkbox" in result.output
    assert "tasks done" not in result.output


def test_change_status_json_carries_the_done_state_of_each_task(repo: Path) -> None:
    set_rfc_tasks(
        repo,
        "0001-accepted-good",
        "- [x] `T1` One. (req: sso-login)",
        "- [ ] `T2` Two. (req: sso-login)",
    )
    result = runner.invoke(
        app,
        ["change", "status", "0001-accepted-good", "--format", "json", "--path", str(repo)],
    )
    assert result.exit_code == 0, result.output
    tasks = json.loads(result.output)["tasks"]
    assert [item["done"] for item in tasks["items"]] == [True, False]
    assert tasks["summary"] == {"total": 2, "done": 1, "tracked": True}


def test_change_finalize_plan_only(repo: Path) -> None:
    seed_repo(repo, "init")
    rfc = repo / "docs" / "rfcs" / "0001-accepted-good.md"
    before = rfc.read_text(encoding="utf-8")
    result = runner.invoke(
        app,
        [
            "change",
            "finalize",
            "0001-accepted-good",
            "--anchor",
            "sso-login=app/auth/login.py#login",
            "--path",
            str(repo),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "--confirm" in result.output
    assert rfc.read_text(encoding="utf-8") == before


def test_change_finalize_confirm_applies(repo: Path) -> None:
    seed_repo(repo, "init")
    result = runner.invoke(
        app,
        [
            "change",
            "finalize",
            "0001-accepted-good",
            "--anchor",
            "sso-login=app/auth/login.py#login",
            "--anchor",
            "sso-login=tests/test_auth.py#test_login",
            "--confirm",
            "--path",
            str(repo),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "updated" in result.output
    rfc = repo / "docs" / "rfcs" / "0001-accepted-good.md"
    assert "rfc_state: implemented" in rfc.read_text(encoding="utf-8")
    owner = repo / "docs" / "components" / "auth.md"
    assert "**0001-accepted-good#sso-login**" in owner.read_text(encoding="utf-8")


def test_change_finalize_presents_semantic_review(repo: Path) -> None:
    seed_repo(repo, "init")
    result = runner.invoke(
        app,
        [
            "change",
            "finalize",
            "0001-accepted-good",
            "--anchor",
            "sso-login=app/auth/login.py#login",
            "--path",
            str(repo),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "semantic review" in result.output
    assert "no changed source is associated with this RFC's components" in result.output
    assert (
        "confirm the changed tests assert each task's scenario, and run them" not in result.output
    )


def test_change_finalize_blocked_exits_one(repo: Path) -> None:
    seed_repo(repo, "init")
    result = runner.invoke(
        app,
        ["change", "finalize", "0001-accepted-good", "--path", str(repo)],
    )
    assert result.exit_code == 1
    assert "missing-binding" in result.output


def _finalize(repo: Path, *flags: str) -> tuple[int, str]:
    result = runner.invoke(
        app,
        [
            "change",
            "finalize",
            "0001-accepted-good",
            "--anchor",
            "sso-login=app/auth/login.py#login",
            *flags,
            "--path",
            str(repo),
        ],
    )
    return result.exit_code, result.output


@pytest.mark.parametrize("flags", [[], ["--confirm"]])
def test_change_finalize_refuses_a_dirty_tree_and_names_the_paths(
    repo: Path, flags: list[str]
) -> None:
    (repo / ".gitignore").write_text("*.log\n", encoding="utf-8")
    seed_repo(repo, "init")
    rfc = repo / "docs" / "rfcs" / "0001-accepted-good.md"
    before = rfc.read_text(encoding="utf-8")
    for index in range(7):
        (repo / "app" / f"scratch{index}.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "build.log").write_text("ignored\n", encoding="utf-8")

    code, output = _finalize(repo, *flags)

    assert code == 1
    assert "7 path(s) are not committed" in output
    assert "app/scratch0.py" in output and "app/scratch4.py" in output
    assert "app/scratch5.py" not in output
    assert "and 2 more" in output
    assert "build.log" not in output
    assert "Commit or stash first" in output
    assert "-> implemented" not in output
    assert rfc.read_text(encoding="utf-8") == before


def test_change_finalize_refuses_an_edit_to_a_tracked_file(repo: Path) -> None:
    seed_repo(repo, "init")
    login = repo / "app" / "auth" / "login.py"
    login.write_text(login.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")

    code, output = _finalize(repo)

    assert code == 1
    assert "app/auth/login.py" in output


def test_change_finalize_on_a_clean_tree_plans_as_before(repo: Path) -> None:
    seed_repo(repo, "init")

    code, output = _finalize(repo)

    assert code == 0, output
    assert "--confirm" in output
    assert "not committed" not in output


def _report_json(repo: Path, command: str, *flags: str) -> tuple[int, dict | str]:
    result = runner.invoke(
        app,
        ["change", command, "0001-accepted-good", "--format", "json", *flags, "--path", str(repo)],
    )
    return result.exit_code, (json.loads(result.output) if result.exit_code == 0 else result.output)


@pytest.mark.parametrize("command", ["status", "verify"])
def test_change_reports_judge_uncommitted_work_unless_committed_only(
    repo: Path, command: str
) -> None:
    base = seed_repo(repo, "init")
    (repo / "app" / "billing" / "extra.py").write_text("x = 1\n", encoding="utf-8")

    code, default = _report_json(repo, command, "--base-ref", base)
    assert code == 0
    assert default["baseline"]["changed_paths"] == ["app/billing/extra.py"]
    assert "billing" in default["touched_undeclared"]

    code, committed = _report_json(repo, command, "--base-ref", base, "--committed-only")
    assert code == 0
    assert committed["baseline"]["changed_paths"] == []
    assert committed["touched_undeclared"] == []


@pytest.mark.parametrize("command", ["status", "verify"])
def test_change_reports_judge_no_change_for_committed_only_without_a_base(
    repo: Path, command: str
) -> None:
    seed_repo(repo, "init")
    (repo / "app" / "billing" / "extra.py").write_text("x = 1\n", encoding="utf-8")

    code, report = _report_json(repo, command, "--committed-only")

    assert code == 0
    assert report["baseline"] == {"source": "committed", "ref": None, "changed_paths": []}
    plain = runner.invoke(
        app,
        ["change", command, "0001-accepted-good", "--committed-only", "--path", str(repo)],
    )
    assert plain.exit_code == 0, plain.output
    assert "no change is judged and nothing uncommitted is read" in plain.output


def test_change_transition_rejects_implemented_target(repo: Path) -> None:
    result = runner.invoke(
        app,
        ["change", "transition", "0004-draft-ready", "implemented", "--path", str(repo)],
    )
    assert result.exit_code == 2


def test_change_transition_rejected_with_resolved_by_blocks(repo: Path) -> None:
    rfc = repo / "docs" / "rfcs" / "0004-draft-ready.md"
    before = rfc.read_text(encoding="utf-8")
    result = runner.invoke(
        app,
        [
            "change",
            "transition",
            "0004-draft-ready",
            "rejected",
            "--resolved-by",
            _ADR,
            "--confirm",
            "--path",
            str(repo),
        ],
    )
    assert result.exit_code == 1
    assert "unsupported-resolved-by" in result.output
    assert rfc.read_text(encoding="utf-8") == before


def test_change_finalize_runs_the_checks_once(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`change finalize` built verify's report and then its plan, and each ran every check."""
    from irminsul.checks.adoption_record import AdoptionRecordPass

    seed_repo(repo, "init")
    runs: list[str] = []
    original = AdoptionRecordPass.run

    def counted(self: AdoptionRecordPass, graph: DocGraph, selected: Collection[str]) -> list:
        runs.append("run")
        return original(self, graph, selected)

    monkeypatch.setattr(AdoptionRecordPass, "run", counted, raising=True)
    result = runner.invoke(
        app,
        [
            "change",
            "finalize",
            "0001-accepted-good",
            "--anchor",
            "sso-login=app/auth/login.py#login",
            "--path",
            str(repo),
        ],
    )

    assert result.exit_code == 0, result.output
    assert runs == ["run"]


def _report(repo: Path, command: str, rfc_id: str) -> dict:
    result = runner.invoke(
        app, ["change", command, rfc_id, "--format", "json", "--path", str(repo)]
    )
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


def test_status_of_a_draft_blocks_on_what_its_transition_blocks_on(repo: Path) -> None:
    """Status blocked a draft on errors elsewhere in the tree and on a missing diff baseline,
    neither of which `change transition ... accepted` judges."""
    (repo / ".irminsul-baseline.json").unlink()
    rfc = repo / "docs" / "rfcs" / "0004-draft-ready.md"
    rfc.write_text(
        rfc.read_text(encoding="utf-8").replace(
            "rfc_state: draft\n", f"rfc_state: draft\nresolved_by: {_ADR}\n", 1
        ),
        encoding="utf-8",
    )
    graph = load_graph(repo)

    status = _report(repo, "status", "0004-draft-ready")
    plan = plan_transition(graph, graph.config, "0004-draft-ready", "accepted")

    assert [b["code"] for b in status["blockers"]] == [b.code for b in plan.blockers] == []
    assert status["mechanically_ready_for"] == "accepted"
    verify = _report(repo, "verify", "0004-draft-ready")
    assert "unknown-baseline" in {b["code"] for b in verify["blockers"]}


def test_status_of_an_accepted_rfc_blocks_on_what_finalize_blocks_on(repo: Path) -> None:
    seed_repo(repo, "init")
    (repo / "app" / "billing" / "extra.py").write_text("x = 1\n", encoding="utf-8")

    status = _report(repo, "status", "0001-accepted-good")

    assert status["blockers"] == _report(repo, "verify", "0001-accepted-good")["blockers"]
    assert "unreconciled-scope" in {b["code"] for b in status["blockers"]}


def test_status_of_a_terminal_rfc_reports_no_readiness_blockers(repo: Path) -> None:
    """An implemented RFC has no next step, yet status listed blockers for it."""
    rfc = repo / "docs" / "rfcs" / "0002-accepted-missing-affects.md"
    rfc.write_text(
        rfc.read_text(encoding="utf-8").replace("rfc_state: accepted", "rfc_state: implemented"),
        encoding="utf-8",
    )
    seed_repo(repo, "init")

    status = _report(repo, "status", "0002-accepted-missing-affects")

    assert status["state"] == "implemented"
    assert status["blockers"] == []
    assert status["mechanically_ready_for"] == "none"


@pytest.mark.parametrize("confirm", [(), ("--confirm",)], ids=["plan", "confirm"])
@pytest.mark.parametrize("named_in", ["option", "frontmatter"])
def test_an_acceptance_prints_the_trailer_that_answers_the_decision_edit(
    repo: Path, confirm: tuple[str, ...], named_in: str
) -> None:
    record = repo / _ADR
    option: tuple[str, ...] = ("--resolved-by", _ADR)
    if named_in == "frontmatter":
        replace_text(
            repo,
            "docs/rfcs/0004-draft-ready.md",
            "rfc_state: draft\n",
            f"rfc_state: draft\nresolved_by: {_ADR}\n",
        )
        option = ()
    replace_text(repo, _ADR, "Decision\nrecorded here.", "\n\n## Decision\n\nIt is so.")
    seed_repo(repo, "init")

    code, output = invoke(
        repo,
        "change",
        "transition",
        "0004-draft-ready",
        "accepted",
        *option,
        *confirm,
    )

    assert code == 0, output
    trailer = f'Irminsul-Reviewed: diff-integrity/decision-rewritten {_ADR} reason="..."'
    assert f"  {trailer}\n" in output
    assert f"the `## Decision` of {_ADR}" in output
    if not confirm:
        return
    assert "Accepted [Draft RFC ready for a decision]" in record.read_text(encoding="utf-8")
    record.write_text(
        record.read_text(encoding="utf-8").replace("It is so.", "It is otherwise."),
        encoding="utf-8",
    )
    commit_all(repo, f"accept\n\n{trailer.replace('...', 'the accepted RFC says so')}")
    [rewritten] = findings_of(repo, "diff-integrity/decision-rewritten", "--diff", "HEAD~1")
    assert rewritten["severity"] == "info"


def test_an_acceptance_lists_and_counts_the_edits_of_both_files(repo: Path) -> None:
    args = ("change", "transition", "0004-draft-ready", "accepted", "--resolved-by", _ADR)

    code, output = invoke(repo, *args)

    assert code == 0, output
    listed = [line for line in output.splitlines() if line.startswith("  docs/")]
    assert f"  {_ADR}: add a `## Changes` item in {_ADR}" in listed
    assert any(line.startswith("  docs/rfcs/0004-draft-ready.md: ") for line in listed)
    assert f"planned {len(listed)} edit(s)" in output

    code, output = invoke(repo, *args, "--confirm")

    assert code == 0, output
    assert f"  {_ADR}\n  docs/rfcs/0004-draft-ready.md\nupdated 2 file(s)\n" in output


def test_a_rejection_prints_no_trailer(repo: Path) -> None:
    replace_text(
        repo,
        "docs/rfcs/0004-draft-ready.md",
        "rfc_state: draft\n",
        f"rfc_state: draft\nresolved_by: {_ADR}\n",
    )

    code, output = invoke(repo, "change", "transition", "0004-draft-ready", "rejected")

    assert code == 0, output
    assert "Irminsul-Reviewed" not in output


@pytest.mark.parametrize("unwritable", [_ADR, "docs/rfcs/0004-draft-ready.md"])
def test_an_acceptance_a_write_failed_in_is_completed_by_running_it_again(
    repo: Path, monkeypatch: pytest.MonkeyPatch, unwritable: str
) -> None:
    record = repo / _ADR
    rfc = repo / "docs" / "rfcs" / "0004-draft-ready.md"
    before_record, before_rfc = record.read_bytes(), rfc.read_bytes()
    args = ("change", "transition", "0004-draft-ready", "accepted", "--resolved-by", _ADR)
    write_atomic = fix_module.write_atomic

    def refuse(target: Path, text: str) -> None:
        if target.samefile(repo / unwritable):
            raise PermissionError("read-only")
        write_atomic(target, text)

    with monkeypatch.context() as patched:
        patched.setattr(fix_module, "write_atomic", refuse)
        code, output = invoke(repo, *args, "--confirm")

    assert code == 1, output
    assert rfc.read_bytes() == before_rfc
    if unwritable == _ADR:
        assert record.read_bytes() == before_record
        assert "rfc_state unchanged" in output

    code, output = invoke(repo, *args)

    assert code == 0, output
    assert ("add a `## Changes` item" in output) == (unwritable == _ADR)

    code, output = invoke(repo, *args, "--confirm")

    assert code == 0, output
    assert "rfc_state: accepted" in rfc.read_text(encoding="utf-8")
    assert record.read_text(encoding="utf-8").count("Accepted [Draft RFC ready") == 1
