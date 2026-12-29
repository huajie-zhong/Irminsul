"""What `context` claims to have validated, and what it refuses to claim.

Two failures these pin. A mode that ran no checks used to report that the checks passed,
with zero errors — a green that measured nothing; now it reports no verdict at all. And after an edit, every pre-existing
violation in the tree was reported as this change's problem, so an agent could not tell
what it had broken from what it had inherited.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from irminsul.cli import app
from irminsul.git.changes import option_refusal

from .conftest import commit_all, config_toml, git, git_init, write

runner = CliRunner()

_CONFIG = config_toml(
    project_name="v", source_roots=["src"], enabled=["frontmatter", "uniqueness", "parent-child"]
)
_DOC = """---
id: core
title: Core
status: stable
summary: A test doc.
describes:
  - src/core.py
---

# Core

The core component.
"""


_WITHOUT_FRONTMATTER = _CONFIG.replace('"frontmatter", "uniqueness"', '"uniqueness"')
_WITHOUT_UNIQUENESS = _CONFIG.replace('"frontmatter", "uniqueness"', '"frontmatter"')
_CHECK_DISABLED = "diff-integrity/check-disabled"


def _repo(root: Path) -> Path:
    write(root, "irminsul.toml", _CONFIG)
    write(root, "src/core.py", "X = 1\n")
    write(root, "docs/components/core.md", _DOC)
    git_init(root)
    commit_all(root, "seed")
    return root


def _broken(root: Path, name: str) -> None:
    """A doc with no frontmatter: one certain finding, owned by nothing this run edits."""
    write(root, f"docs/components/{name}.md", f"# {name} without frontmatter\n")


def _ctx(root: Path, *args: str) -> tuple[int, dict]:
    result = runner.invoke(app, ["context", *args, "--format", "json", "--path", str(root)])
    return result.exit_code, json.loads(result.output)


def _plain(root: Path, *args: str) -> tuple[int, str]:
    result = runner.invoke(app, ["context", *args, "--path", str(root)])
    return result.exit_code, result.output


# --- the path packet: a retrieval step that validates nothing ------------------------


def test_the_packet_says_it_ran_nothing(tmp_path: Path) -> None:
    root = _repo(tmp_path)

    code, data = _ctx(root, "src/core.py")

    assert code == 0
    assert "validation" not in data


def test_the_packet_does_not_fabricate_a_clean_tree(tmp_path: Path) -> None:
    """The tree is broken and the packet still exits 0 — because producing it succeeded,
    not because the repository is well. It must not say the latter."""
    root = _repo(tmp_path)
    _broken(root, "legacy")
    commit_all(root, "a doc with no frontmatter")

    code, data = _ctx(root, "src/core.py")

    assert code == 0
    assert "validation" not in data


def test_the_packet_findings_are_absent_not_empty(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _broken(root, "legacy")

    _, data = _ctx(root, "src/core.py")

    assert data["results"]
    assert all("findings" not in result for result in data["results"])


def test_the_plain_packet_states_no_verdict(tmp_path: Path) -> None:
    root = _repo(tmp_path)

    code, out = _plain(root, "src/core.py")

    assert code == 0
    assert "Repository validation" not in out
    assert "findings:" not in out


# --- after-edit: two verdicts, separately answerable -----------------------------


def test_after_edit_still_runs_the_checks(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "src/core.py", "X = 2\n")

    code, data = _ctx(root, "--after-edit")

    assert code == 0
    assert data["validation"]["repository"]["state"] == "passed"
    assert data["validation"]["repository"]["errors"] == 0
    assert data["validation"]["change"]["state"] == "passed"
    assert data["validation"]["change"]["new_errors"] == 0


def test_an_inherited_error_is_not_charged_to_this_change(tmp_path: Path) -> None:
    """The repository verdict still reports it, and the exit code no longer does: an
    agent cannot fix what it did not break, and a gate that always fails teaches nothing."""
    root = _repo(tmp_path)
    _broken(root, "legacy")
    commit_all(root, "inherit a broken doc")
    write(root, "src/core.py", "X = 2\n")

    code, data = _ctx(root, "--after-edit")

    assert data["validation"]["repository"]["state"] == "failed"
    assert data["validation"]["repository"]["errors"] > 0
    assert data["validation"]["change"] == {
        "state": "passed",
        "new_errors": 0,
        "awaiting_trailer": 0,
        "baseline": "HEAD",
        "reason": None,
    }
    assert code == 0


def test_an_error_this_change_introduced_fails(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _broken(root, "fresh")

    code, data = _ctx(root, "--after-edit")

    assert data["validation"]["change"]["state"] == "failed"
    assert data["validation"]["change"]["new_errors"] > 0
    assert code == 1


def test_removing_a_pre_existing_error_is_not_a_new_one(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _broken(root, "legacy")
    commit_all(root, "inherit a broken doc")
    (root / "docs" / "components" / "legacy.md").unlink()

    code, data = _ctx(root, "--after-edit")

    assert data["validation"]["repository"]["state"] == "passed"
    assert data["validation"]["change"]["state"] == "passed"
    assert code == 0


def test_a_committed_edit_has_no_baseline_in_head(tmp_path: Path) -> None:
    """HEAD already holds the change, so comparing with it would find nothing and report
    a zero it never measured. The repository verdict carries the run instead."""
    root = _repo(tmp_path)
    _broken(root, "fresh")
    commit_all(root, "commit the broken doc")

    code, data = _ctx(root, "--after-edit")

    assert data["validation"]["change"]["state"] == "not_run"
    assert data["validation"]["change"]["new_errors"] is None
    assert "nothing to compare" in data["validation"]["change"]["reason"]
    assert data["validation"]["repository"]["state"] == "failed"
    assert code == 1


def test_base_ref_reaches_a_committed_edit(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    base = git(root, "rev-parse", "HEAD")
    _broken(root, "fresh")
    commit_all(root, "commit the broken doc")

    code, data = _ctx(root, "--after-edit", "--base-ref", base)

    assert data["validation"]["change"]["state"] == "failed"
    assert data["validation"]["change"]["new_errors"] > 0
    assert data["validation"]["change"]["baseline"] == base
    assert code == 1


def test_an_unresolvable_base_ref_is_reported_not_guessed(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "src/core.py", "X = 2\n")

    code, data = _ctx(root, "--after-edit", "--base-ref", "no-such-rev")

    assert data["validation"]["change"]["state"] == "not_run"
    assert data["validation"]["change"]["new_errors"] is None
    assert data["validation"]["repository"]["state"] == "passed"
    assert code == 0


def test_an_unresolvable_base_ref_is_named_in_the_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _repo(tmp_path)
    write(root, "src/core.py", "X = 2\n")
    monkeypatch.delenv("IRMINSUL_BASE_REF", raising=False)
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)

    _, data = _ctx(root, "--after-edit", "--base-ref", "no-such-rev")
    plain = _plain(root, "--after-edit", "--base-ref", "no-such-rev")[1]

    reason = data["validation"]["change"]["reason"]
    assert "`no-such-rev` is not a ref or a commit this repository holds" in reason
    assert "no diff baseline" not in reason
    assert f"reason: {reason}" in plain

    monkeypatch.setenv("IRMINSUL_BASE_REF", "no-such-ci-ref")
    _, from_env = _ctx(root, "--after-edit")
    assert (
        "`no-such-ci-ref` is not a ref or a commit this repository holds"
        in from_env["validation"]["change"]["reason"]
    )


@pytest.mark.parametrize("given", ["--base-ref", "IRMINSUL_BASE_REF", "GITHUB_BASE_REF"])
@pytest.mark.parametrize("base", ["--independent", "--octopus", "-R"])
def test_a_base_that_begins_with_a_dash_is_unresolved_and_no_base_is_checked_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, given: str, base: str
) -> None:
    """`git merge-base --independent HEAD` prints `HEAD`'s id, so the base read as `HEAD`:
    nothing had changed, and the run checked out `HEAD` as the base and reported a zero."""
    root = _repo(tmp_path)
    write(root, "src/core.py", "X = 2\n")
    monkeypatch.delenv("IRMINSUL_BASE_REF", raising=False)
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the base was checked out")

    monkeypatch.setattr("irminsul.delta.pristine_checkout", refuse)

    def validated(value: str) -> dict:
        if given == "--base-ref":
            return _ctx(root, "--after-edit", f"--base-ref={value}")[1]["validation"]["change"]
        monkeypatch.setenv(given, value)
        return _ctx(root, "--after-edit")[1]["validation"]["change"]

    unknown = validated("no-such-rev")
    dashed = validated(base)

    assert dashed["state"] == "not_run"
    assert dashed["baseline"] == base
    assert dashed["reason"] == option_refusal(base)
    assert unknown["reason"] != dashed["reason"]


def test_after_edit_without_git_refuses_rather_than_reporting(tmp_path: Path) -> None:
    """After-edit reads the changed set from git before it validates anything, so with no
    repository it cannot start. It says so instead of reporting an empty change set."""
    root = tmp_path / "nogit"
    write(root, "irminsul.toml", _CONFIG)
    write(root, "src/core.py", "X = 1\n")
    write(root, "docs/components/core.md", _DOC)
    _broken(root, "fresh")

    result = runner.invoke(app, ["context", "--after-edit", "--path", str(root)])

    assert result.exit_code != 0
    assert "git" in result.output.lower()


def test_a_config_change_that_disables_a_check_is_measured_whole_tree(tmp_path: Path) -> None:
    """Turning a check off is not a per-file edit, so only a whole-tree comparison sees
    it: the findings it used to produce disappear, and none is new. What is new is the
    weakened gate itself, which `diff-integrity` reports because the uncommitted edit is
    the change it judges. A trailer answers it, on a commit that does not exist yet, so it
    waits for that commit and is no new error."""
    root = _repo(tmp_path)
    _broken(root, "legacy")
    commit_all(root, "inherit a broken doc")
    write(root, "irminsul.toml", _WITHOUT_FRONTMATTER)

    code, data = _ctx(root, "--after-edit")

    assert [f["code"] for f in data["findings"]] == [_CHECK_DISABLED]
    assert data["validation"]["repository"]["errors"] == 1
    assert data["validation"]["change"]["new_errors"] == 0
    assert data["validation"]["change"]["awaiting_trailer"] == 1
    assert code == 0


def test_plain_and_json_agree_after_an_edit(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _broken(root, "legacy")
    commit_all(root, "inherit a broken doc")
    write(root, "src/core.py", "X = 2\n")

    json_code, data = _ctx(root, "--after-edit")
    plain_code, out = _plain(root, "--after-edit")

    assert json_code == plain_code
    repository, change = data["validation"]["repository"], data["validation"]["change"]
    assert f"Repository validation: {repository['state']}" in out
    assert f"({repository['errors']} errors, {repository['warnings']} warnings)" in out
    assert f"Change validation: {change['state']}" in out
    assert f"({change['new_errors']} new errors vs {change['baseline']})" in out


# --- after an edit, the repository verdict is plain `check`'s ---------------------------


_UNUSED_IGNORE = '\n<!-- irminsul:ignore parent-child reason="nothing to hide" -->\n'


def test_after_edit_audits_ignore_comments_as_check_does(tmp_path: Path) -> None:
    """An ignore comment that suppresses nothing fails `check`. The run `--after-edit`
    assembled for itself never audited a comment, so it called that repository clean."""
    root = _repo(tmp_path)
    write(root, "docs/components/core.md", _DOC + _UNUSED_IGNORE)

    code, data = _ctx(root, "--after-edit")

    codes = {finding["code"] for finding in data["findings"]}
    assert "ignore-comment/unused" in codes
    assert data["validation"]["repository"]["state"] == "failed"
    assert code == 1
    assert runner.invoke(app, ["check", "--path", str(root)]).exit_code == 1


def test_after_edit_findings_carry_the_shared_record_shape(tmp_path: Path) -> None:
    """The same record `check --format json` emits, so an agent reads one shape: the class
    the code declares beside the one this occurrence enforces as, the structured data, and
    whether `fix` remediates it."""
    root = _repo(tmp_path)
    write(
        root,
        "docs/components/core.md",
        _DOC.replace("status: stable\nsummary: A test doc.\n", "status: draft\n"),
    )

    _, data = _ctx(root, "--after-edit")

    record = next(
        finding for finding in data["findings"] if finding["code"] == "frontmatter/missing-summary"
    )
    assert record["class"] == "certain"
    assert record["effective_class"] is None
    assert record["severity"] == "warning"
    assert "data" in record
    assert "fixable" in record


def test_after_edit_applies_the_baseline_as_check_does(tmp_path: Path) -> None:
    """A baselined finding does not fail `check`, so it does not fail the repository verdict
    here either — and the report says how many the baseline hid."""
    root = _repo(tmp_path)
    _broken(root, "legacy")
    assert runner.invoke(app, ["baseline", "init", "--path", str(root)]).exit_code == 0
    commit_all(root, "adopt with a baseline")
    write(root, "src/core.py", "X = 2\n")

    code, data = _ctx(root, "--after-edit")

    repository = data["validation"]["repository"]
    assert repository["state"] == "passed"
    assert repository["errors"] == 0
    assert repository["baseline"]["applied"] is True
    assert repository["baseline"]["suppressed"] == 1
    assert code == 0
    _, out = _plain(root, "--after-edit")
    assert "baseline: 1 certain finding(s) hidden by .irminsul-baseline.json" in out


def test_after_edit_refuses_an_unreadable_baseline(tmp_path: Path) -> None:
    """`check` exits 2 on a baseline it cannot read rather than treating it as absent;
    reporting a verdict over it here would be a verdict `check` refuses to give."""
    root = _repo(tmp_path)
    write(root, ".irminsul-baseline.json", "{not json")
    write(root, "src/core.py", "X = 2\n")

    code, out = _plain(root, "--after-edit")

    assert code == 2
    assert "could not read baseline" in out


# --- with no base, the uncommitted work is the change and HEAD its base ---------------


def _debt_repo(root: Path) -> Path:
    _repo(root)
    write(root, "src/legacy.py", "X = 1\n")
    write(root, ".irminsul-adoption.json", '{"version": 1, "unowned": ["src/legacy.py"]}\n')
    commit_all(root, "adopt")
    write(root, "src/legacy.py", "X = 2\n")
    return root


def test_an_uncommitted_edit_to_recorded_debt_fails_with_no_base(tmp_path: Path) -> None:
    """`diff-integrity` is the pass that fails an edit to recorded debt, and it reads a change
    range. With no base the uncommitted work is that range, against `HEAD`, so the edit fails
    here, before the first commit, and the verdict names the base it was measured against."""
    root = _debt_repo(tmp_path)

    code, data = _ctx(root, "--after-edit")

    assert data["validation"]["change"] == {
        "state": "failed",
        "new_errors": 1,
        "awaiting_trailer": 0,
        "baseline": "HEAD",
        "reason": None,
    }
    assert [f["code"] for f in data["findings"]] == ["diff-integrity/adoption-debt-touched"]
    assert data["validation"]["repository"]["errors"] == 1
    assert code == 1

    _, out = _plain(root, "--after-edit")
    assert "Change validation: failed (1 new errors vs HEAD)" in out
    assert "Findings this change caused (compared with HEAD): 1" in out
    assert "note:" not in out


def _check(root: Path, *args: str) -> tuple[int, list[str]]:
    result = runner.invoke(app, ["check", *args, "--format", "json", "--path", str(root)])
    return result.exit_code, [f["code"] for f in json.loads(result.output)["findings"]]


def test_the_next_action_names_the_run_that_lists_what_the_change_introduced(
    tmp_path: Path,
) -> None:
    """Plain `irminsul check` makes none of the passes that judge a change, so for an edit to
    recorded debt it lists nothing and exits 0. The next action names the run this one made,
    `check --diff` with the base it used, which lists the finding."""
    root = _debt_repo(tmp_path)
    introduced = {
        "command": "irminsul check --diff HEAD",
        "reason": "This change introduced errors.",
    }

    _, data = _ctx(root, "--after-edit")
    assert data["next_actions"][-1] == introduced
    _, out = _plain(root, "--after-edit")
    assert "  irminsul check --diff HEAD\n    reason: This change introduced errors.\n" in out

    assert _check(root) == (0, [])
    assert _check(root, "--diff", "HEAD") == (1, ["diff-integrity/adoption-debt-touched"])


def test_the_next_action_names_the_base_and_the_end_the_run_was_given(tmp_path: Path) -> None:
    root = _debt_repo(tmp_path)
    base = git(root, "rev-parse", "HEAD")
    commit_all(root, "edit recorded debt")

    _, data = _ctx(root, "--after-edit", "--base-ref", base)
    assert data["next_actions"][-1]["command"] == f"irminsul check --diff {base}"

    _, data = _ctx(root, "--after-edit", "--base-ref", base, "--committed-only")
    assert data["validation"]["change"]["state"] == "failed"
    assert data["next_actions"][-1]["command"] == f"irminsul check --diff {base} --committed-only"


def test_no_base_gives_the_report_that_naming_head_gives(tmp_path: Path) -> None:
    root = _debt_repo(tmp_path)

    assert _ctx(root, "--after-edit") == _ctx(root, "--after-edit", "--base-ref", "HEAD")
    assert _plain(root, "--after-edit") == _plain(root, "--after-edit", "--base-ref", "HEAD")


def test_a_clean_tree_with_no_base_judges_no_change(tmp_path: Path) -> None:
    """Once the edit is committed nothing uncommitted is left to be the change, and `HEAD`
    holds it, so no range is judged: the verdict is `not_run`, never a zero nothing measured."""
    root = _debt_repo(tmp_path)
    commit_all(root, "edit recorded debt")

    code, data = _ctx(root, "--after-edit")
    change = data["validation"]["change"]

    assert (change["state"], change["new_errors"], change["baseline"]) == ("not_run", None, "HEAD")
    assert "nothing to compare" in change["reason"]
    assert data["findings"] == []
    assert code == 0


def test_committed_only_with_no_base_judges_no_change_and_says_so(tmp_path: Path) -> None:
    """`--committed-only` reads nothing uncommitted, so the edit to recorded debt is not a
    change, and with no base no commit is one either."""
    root = _debt_repo(tmp_path)

    code, data = _ctx(root, "--after-edit", "--committed-only")
    change = data["validation"]["change"]

    assert (change["state"], change["new_errors"], change["baseline"]) == ("not_run", None, None)
    assert "no change is judged" in change["reason"]
    assert data["findings"] == []
    assert code == 0

    _, out = _plain(root, "--after-edit", "--committed-only")
    assert "Change validation: not run\n  reason: --committed-only without a base" in out


# --- a finding only the next commit's trailer can answer --------------------------------


def _disabled_trailer(check: str) -> str:
    return f'Irminsul-Reviewed: {_CHECK_DISABLED} irminsul.toml {check} reason="..."'


_WAITING = "Of these, findings that wait for the commit's trailer and do not fail this run: "


def test_a_finding_the_commits_trailer_answers_does_not_fail_before_the_commit(
    tmp_path: Path,
) -> None:
    """Taking a check out of `checks.enabled` is answered by a trailer in the message of the
    commit that carries the edit. Until that commit exists nothing can carry the trailer, so
    the run reports the finding apart from the new errors, with the trailer to write, counts
    it as waiting and exits 0. `check --diff HEAD` is the gate and still fails on it."""
    root = _repo(tmp_path)
    write(root, "irminsul.toml", _WITHOUT_FRONTMATTER)

    code, data = _ctx(root, "--after-edit")

    assert code == 0
    assert data["validation"]["change"] == {
        "state": "passed",
        "new_errors": 0,
        "awaiting_trailer": 1,
        "baseline": "HEAD",
        "reason": None,
    }
    [finding] = data["findings"]
    assert (finding["code"], finding["severity"]) == (_CHECK_DISABLED, "error")
    assert finding["awaiting_trailer"] is True
    assert finding["trailer"] == _disabled_trailer("frontmatter")
    assert "in the message of the commit that carries irminsul.toml" in finding["suggestion"]
    # The repository verdict is the one `check --diff HEAD` reaches, so it still counts it.
    assert data["validation"]["repository"]["errors"] == 1
    assert data["next_actions"] == []

    plain_code, out = _plain(root, "--after-edit")
    lines = out.splitlines()

    assert plain_code == 0
    verdict = "Change validation: passed (0 new errors vs HEAD; 1 finding waits for the commit's "
    assert verdict + "trailer)" in lines
    caused = lines.index("Findings this change caused (compared with HEAD): 1")
    waiting = lines.index(_WAITING + "1")
    assert caused < waiting
    assert lines[waiting + 1].startswith(f"  error  [{_CHECK_DISABLED}] irminsul.toml: ")
    assert f"  {_disabled_trailer('frontmatter')}" in lines[waiting:]

    assert _check(root, "--diff", "HEAD") == (1, [_CHECK_DISABLED])


def test_a_waiting_finding_does_not_excuse_an_ordinary_new_error(tmp_path: Path) -> None:
    """The run still fails on what the work introduced and a trailer does not answer, and
    counts the two apart."""
    root = _repo(tmp_path)
    write(root, "irminsul.toml", _WITHOUT_UNIQUENESS)
    _broken(root, "fresh")

    code, data = _ctx(root, "--after-edit")

    assert code == 1
    change = data["validation"]["change"]
    assert (change["state"], change["new_errors"], change["awaiting_trailer"]) == ("failed", 1, 1)
    waiting = [f["code"] for f in data["findings"] if f.get("awaiting_trailer")]
    assert waiting == [_CHECK_DISABLED]
    failing = [f for f in data["findings"] if f["severity"] == "error" and f["code"] not in waiting]
    assert [f["check"] for f in failing] == ["frontmatter"]
    assert all("awaiting_trailer" not in f for f in failing)
    assert data["next_actions"][-1]["reason"] == "This change introduced errors."

    plain_code, out = _plain(root, "--after-edit")
    lines = out.splitlines()

    assert plain_code == 1
    verdict = "Change validation: failed (1 new errors vs HEAD; 1 finding waits for the commit's "
    assert verdict + "trailer)" in lines
    caused = lines.index("Findings this change caused (compared with HEAD): 2")
    waiting_at = lines.index(_WAITING + "1")
    assert any("[frontmatter/" in line for line in lines[caused:waiting_at])
    assert not any(_CHECK_DISABLED in line for line in lines[caused:waiting_at])


def test_a_committed_finding_with_no_trailer_fails(tmp_path: Path) -> None:
    """Once the work is committed and nothing is uncommitted, an existing commit could have
    carried the trailer, so the finding is a new error as it is under `check --diff`."""
    root = _repo(tmp_path)
    base = git(root, "rev-parse", "HEAD")
    write(root, "irminsul.toml", _WITHOUT_FRONTMATTER)
    commit_all(root, "take frontmatter out, with no trailer")

    code, data = _ctx(root, "--after-edit", "--base-ref", base)

    assert code == 1
    change = data["validation"]["change"]
    assert (change["state"], change["new_errors"], change["awaiting_trailer"]) == ("failed", 1, 0)
    [finding] = data["findings"]
    assert finding["code"] == _CHECK_DISABLED
    assert "awaiting_trailer" not in finding

    _, out = _plain(root, "--after-edit", "--base-ref", base)
    assert f"Change validation: failed (1 new errors vs {base})" in out
    assert _WAITING not in out


def test_a_finding_waits_only_while_a_file_it_is_about_is_uncommitted(tmp_path: Path) -> None:
    """Uncommitted work elsewhere does not make a committed finding wait: the rule is the one
    that lapses a trailer, a later change to a file the finding is about. A further
    uncommitted edit to that file is such a change, so the finding waits for its commit."""
    root = _repo(tmp_path)
    base = git(root, "rev-parse", "HEAD")
    write(root, "irminsul.toml", _WITHOUT_FRONTMATTER)
    commit_all(root, "take frontmatter out, with no trailer")
    write(root, "src/core.py", "X = 2\n")

    code, data = _ctx(root, "--after-edit", "--base-ref", base)

    assert code == 1
    assert data["validation"]["change"]["awaiting_trailer"] == 0

    write(root, "irminsul.toml", _WITHOUT_FRONTMATTER + "\n")

    code, data = _ctx(root, "--after-edit", "--base-ref", base)

    assert code == 0
    change = data["validation"]["change"]
    assert (change["state"], change["new_errors"], change["awaiting_trailer"]) == ("passed", 0, 1)


def test_a_finding_the_commits_trailer_accepted_neither_waits_nor_fails(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    base = git(root, "rev-parse", "HEAD")
    write(root, "irminsul.toml", _WITHOUT_FRONTMATTER)
    answered = _disabled_trailer("frontmatter").replace("...", "one check is enough here")
    commit_all(root, f"take frontmatter out\n\n{answered}")

    code, data = _ctx(root, "--after-edit", "--base-ref", base)

    assert code == 0
    change = data["validation"]["change"]
    assert (change["state"], change["new_errors"], change["awaiting_trailer"]) == ("passed", 0, 0)
    [finding] = data["findings"]
    assert (finding["code"], finding["severity"]) == (_CHECK_DISABLED, "info")
    assert "awaiting_trailer" not in finding


def test_a_waiting_warning_is_listed_with_what_the_change_caused(tmp_path: Path) -> None:
    """Only a finding that would fail the run is set apart. A hint a trailer answers, such as
    `co-change` on an uncommitted source edit, never failed it, so it stays where it was."""
    root = _repo(tmp_path)
    write(root, "irminsul.toml", _CONFIG)
    write(root, "src/core.py", "X = 2\n")

    code, data = _ctx(root, "--after-edit")

    assert code == 0
    [finding] = data["findings"]
    assert (finding["code"], finding["severity"]) == ("co-change/unreflected-change", "warning")
    assert finding["trailer"] is not None
    assert "awaiting_trailer" not in finding
    assert data["validation"]["change"]["awaiting_trailer"] == 0
    _, out = _plain(root, "--after-edit")
    assert "Change validation: passed (0 new errors vs HEAD)" in out
    assert _WAITING not in out


def _sibling_docs_repo(tmp_path: Path) -> Path:
    """A docs repository whose source root is a sibling code repository, which no base
    checkout holds, so its change is never compared and the repository verdict decides."""
    code = tmp_path / "code"
    write(code, "src/core.py", "X = 1\n")
    git_init(code)
    commit_all(code, "seed")
    root = tmp_path / "docs-repo"
    write(root, "irminsul.toml", _CONFIG.replace('["src"]', '["../code/src"]'))
    write(root, "docs/components/core.md", _DOC.replace("src/core.py", "core.py"))
    git_init(root)
    commit_all(root, "seed")
    return root


def test_a_waiting_finding_does_not_fail_a_change_that_was_not_compared(tmp_path: Path) -> None:
    """Where no comparison can be made the repository verdict decides the exit code, and the
    finding that waits for the commit's trailer is left out of that too: it is no less
    unanswerable there. An error a trailer does not answer still fails."""
    root = _sibling_docs_repo(tmp_path)
    write(
        root, "irminsul.toml", (root / "irminsul.toml").read_text().replace('"frontmatter", ', "")
    )

    code, data = _ctx(root, "--after-edit")

    change = data["validation"]["change"]
    assert (change["state"], change["new_errors"], change["awaiting_trailer"]) == (
        "not_run",
        None,
        1,
    )
    assert data["validation"]["repository"]["errors"] == 1
    assert [f.get("awaiting_trailer") for f in data["findings"]] == [True]
    assert data["next_actions"] == []
    assert code == 0

    plain_code, out = _plain(root, "--after-edit")
    lines = out.splitlines()
    assert plain_code == 0
    assert "Change validation: not run (1 finding waits for the commit's trailer)" in lines
    assert "Findings, every one of the run, since the change was not compared: 1" in lines
    assert _WAITING + "1" in lines

    write(root, "docs/components/core.md", _DOC.replace("src/core.py", "core.py") + _UNUSED_IGNORE)

    code, data = _ctx(root, "--after-edit")

    assert data["validation"]["repository"]["errors"] == 2
    assert data["validation"]["change"]["awaiting_trailer"] == 1
    assert data["next_actions"][-1]["command"] == "irminsul check"
    assert code == 1


# --- a base that has moved since the branch was cut -----------------------------------


def _cut_branch(root: Path) -> None:
    """`main` holds the seed, and `feature` is cut from it and checked out."""
    git(root, "branch", "-M", "main")
    git(root, "checkout", "-q", "-b", "feature")


def test_a_finding_the_base_has_since_fixed_is_not_charged_to_the_change(tmp_path: Path) -> None:
    """`legacy` is on `main` when `feature` is cut, so the branch inherited its finding. `main`
    then deletes it. The change runs from the merge base, which still holds it, so the edit is
    not charged for it, as it is not when the merge base is named by its commit."""
    root = _repo(tmp_path)
    _broken(root, "legacy")
    commit_all(root, "inherit a broken doc")
    _cut_branch(root)
    git(root, "checkout", "-q", "main")
    (root / "docs" / "components" / "legacy.md").unlink()
    commit_all(root, "main deletes the broken doc")
    git(root, "checkout", "-q", "feature")
    write(root, "src/core.py", "X = 2\n")

    code, data = _ctx(root, "--after-edit", "--base-ref", "main")

    assert data["validation"]["repository"]["state"] == "failed"
    assert data["validation"]["change"] == {
        "state": "passed",
        "new_errors": 0,
        "awaiting_trailer": 0,
        "baseline": "main",
        "reason": None,
    }
    assert code == 0
    merge_base = git(root, "merge-base", "main", "HEAD")
    assert _ctx(root, "--after-edit", "--base-ref", merge_base)[0] == 0


def test_a_finding_the_base_has_since_gained_does_not_hide_the_changes_own(tmp_path: Path) -> None:
    """`feature` commits `fresh` with no frontmatter, and `main` later commits the same doc.
    The branch did not inherit that finding, so it is the change's, though the tip of `main`
    holds it too."""
    root = _repo(tmp_path)
    _cut_branch(root)
    _broken(root, "fresh")
    commit_all(root, "feature adds a broken doc")
    git(root, "checkout", "-q", "main")
    _broken(root, "fresh")
    commit_all(root, "main adds the same broken doc")
    git(root, "checkout", "-q", "feature")
    write(root, "src/core.py", "X = 2\n")

    code, data = _ctx(root, "--after-edit", "--base-ref", "main")

    change = data["validation"]["change"]
    assert (change["state"], change["new_errors"], change["baseline"]) == ("failed", 1, "main")
    assert code == 1


def test_a_clean_branch_names_its_merge_base_and_the_ref_it_was_found_from(tmp_path: Path) -> None:
    """`feature` has no commit of its own and `main` has moved on, so the tree the change
    starts from is the tree it holds. The refusal names that commit as the merge base of the
    ref the user wrote, not as a bare id, and the verdict still says `main`."""
    root = _repo(tmp_path)
    _cut_branch(root)
    merge_base = git(root, "rev-parse", "HEAD")
    git(root, "checkout", "-q", "main")
    write(root, "docs/components/other.md", "# other\n")
    commit_all(root, "main moves on")
    git(root, "checkout", "-q", "feature")

    code, data = _ctx(root, "--after-edit", "--base-ref", "main")

    change = data["validation"]["change"]
    assert (change["state"], change["baseline"]) == ("not_run", "main")
    assert change["reason"].startswith(
        f"the tree the checks read is identical to the merge base of `main` and HEAD "
        f"(`{merge_base[:7]}`), so there is nothing to compare"
    )
    assert merge_base not in change["reason"]
    assert code == 0


def test_a_clean_branch_whose_base_is_its_tip_names_the_ref_alone(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _cut_branch(root)

    _, data = _ctx(root, "--after-edit", "--base-ref", "main")

    assert data["validation"]["change"]["reason"].startswith(
        "the tree the checks read is identical to main, so there is nothing to compare"
    )


def test_on_a_clean_tree_no_base_gives_the_report_that_naming_head_gives(tmp_path: Path) -> None:
    root = _debt_repo(tmp_path)
    commit_all(root, "edit recorded debt")

    assert _ctx(root, "--after-edit") == _ctx(root, "--after-edit", "--base-ref", "HEAD")
    assert _plain(root, "--after-edit") == _plain(root, "--after-edit", "--base-ref", "HEAD")
    assert "identical to HEAD" in _ctx(root, "--after-edit")[1]["validation"]["change"]["reason"]
