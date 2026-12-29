"""Tests for InventoryDriftCheck."""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul.checks.base import Severity
from irminsul.checks.inventory_drift import InventoryDriftCheck

from .conftest import check_findings, line_of, run_check, write, write_config, write_doc

CLI_SRC = """\
import typer

app = typer.Typer()


@app.command()
def alpha():
    pass


@app.command()
def beta():
    pass
"""


def _repo(
    tmp_path: Path,
    *,
    items: list[str],
    source: str | None = "src/cli.py",
    complete: bool = False,
    omit: list[str] | None = None,
    cli_src: str = CLI_SRC,
) -> Path:
    repo = tmp_path / "r"
    (repo / "src").mkdir(parents=True)
    write_config(repo, source_roots=["src"])
    (repo / "src" / "cli.py").write_text(cli_src, encoding="utf-8")
    fm = ["inventory:", "  - kind: cli"]
    if source is not None:
        fm.append(f"    source: {source}")
    if complete:
        fm.append("    complete: true")
    fm.append("    items: [" + ", ".join(items) + "]")
    if omit is not None:
        fm.append("    omit: [" + ", ".join(omit) + "]")
    doc = repo / "docs" / "components" / "cli.md"
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text(
        "\n".join(
            [
                "---",
                "id: cli",
                "title: CLI",
                "status: stable",
                "describes: [src/cli.py]",
                *fm,
                "---",
                "",
                "# CLI",
                "",
                "Body.",
            ]
        ),
        encoding="utf-8",
    )
    return repo


def _run(repo: Path) -> list:
    return run_check(InventoryDriftCheck, repo)


def test_declared_missing_item_flagged(tmp_path: Path) -> None:
    findings = _run(_repo(tmp_path, items=["alpha", "ghost"]))
    assert len(findings) == 1
    assert findings[0].severity == Severity.error
    assert "ghost" in findings[0].message


def test_subset_of_real_items_is_clean(tmp_path: Path) -> None:
    # Only one of two real commands is listed — a curated subset, never flagged.
    assert _run(_repo(tmp_path, items=["alpha"])) == []


def test_no_inventory_is_silent(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    (repo / "src").mkdir(parents=True)
    write_config(repo, source_roots=["src"])
    (repo / "src" / "cli.py").write_text(CLI_SRC, encoding="utf-8")
    doc = repo / "docs" / "components" / "cli.md"
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text(
        "---\nid: cli\ntitle: CLI\nstatus: stable\ndescribes: [src/cli.py]\n---\n\n# CLI\n",
        encoding="utf-8",
    )
    assert _run(repo) == []


def test_source_defaults_to_describes(tmp_path: Path) -> None:
    # No explicit source; falls back to the doc's describes glob (src/cli.py).
    findings = _run(_repo(tmp_path, items=["alpha", "ghost"], source=None))
    assert any("ghost" in f.message for f in findings)


# --- Watched surfaces ---------------------------------------------


def test_a_describes_of_exclusions_alone_is_no_source(tmp_path: Path) -> None:
    repo = _repo(tmp_path, items=["alpha"], source=None)
    doc = repo / "docs" / "components" / "cli.md"
    text = doc.read_text(encoding="utf-8")
    write(repo, "docs/components/cli.md", text.replace("[src/cli.py]", '["!src/cli.py"]'))

    assert [f.code for f in _run(repo)] == ["inventory-drift/no-source-glob"]


def test_a_pattern_that_does_not_compile_adds_no_file_to_the_surface(tmp_path: Path) -> None:
    repo = _repo(tmp_path, items=["alpha"], source=None)
    doc = repo / "docs" / "components" / "cli.md"
    text = doc.read_text(encoding="utf-8")
    write(
        repo, "docs/components/cli.md", text.replace("[src/cli.py]", '[src/cli.py, "src/[z-a].py"]')
    )
    assert _run(repo) == []

    write(repo, "docs/components/cli.md", text.replace("[src/cli.py]", '["src/[z-a].py"]'))
    assert [f.code for f in _run(repo)] == ["inventory-drift/item-not-found"]


def test_complete_flags_new_uncovered(tmp_path: Path) -> None:
    findings = _run(_repo(tmp_path, items=["alpha"], complete=True))
    assert all(f.severity == Severity.error for f in findings)
    assert any("beta" in f.message and "neither lists nor omits" in f.message for f in findings)
    assert not any("alpha" in f.message for f in findings)


def test_complete_with_omit_is_clean(tmp_path: Path) -> None:
    assert _run(_repo(tmp_path, items=["alpha"], complete=True, omit=["beta"])) == []


def test_completeness_off_by_default(tmp_path: Path) -> None:
    assert _run(_repo(tmp_path, items=["alpha"])) == []


def test_rotted_omit_flagged(tmp_path: Path) -> None:
    findings = _run(_repo(tmp_path, items=["alpha"], complete=True, omit=["beta", "ghost"]))
    assert any("ghost" in f.message and "not in the live surface" in f.message for f in findings)


OPTIONS_SRC = """\
from typing import Annotated

import typer

app = typer.Typer()


@app.command()
def check(
    profile: Annotated[str, typer.Option("--profile")] = "hard",
    strict: Annotated[bool, typer.Option("--strict")] = False,
) -> None:
    pass
"""


def _options_repo(
    tmp_path: Path, *, explained_in: str, body: str, entry_extra: list[str] | None = None
) -> Path:
    repo = tmp_path / "r"
    (repo / "src").mkdir(parents=True)
    write_config(repo, source_roots=["src"], extra='[frameworks]\ncommand_names = ["tool"]\n')
    (repo / "src" / "cli.py").write_text(OPTIONS_SRC, encoding="utf-8")
    entry = [
        "inventory:",
        "  - kind: cli-options",
        "    source: src/cli.py",
        f"    explained_in: {explained_in}",
        *(entry_extra or ["    omit: [--help]"]),
    ]
    write_doc(repo, "docs/components/cli.md", doc_id="cli", body=body, frontmatter_extra=entry)
    return repo


def _codes(findings: list) -> list[tuple[str, str]]:
    return sorted((f.code, (f.data or {}).get("identity", "")) for f in findings)


def test_explained_doc_reports_options_its_body_does_not_name(tmp_path: Path) -> None:
    repo = _options_repo(
        tmp_path, explained_in="self", body="Pass `--profile hard` to narrow the run."
    )
    assert _codes(_run(repo)) == [("inventory-drift/unexplained-live-item", "--strict")]


def test_plain_prose_mention_does_not_explain(tmp_path: Path) -> None:
    repo = _options_repo(
        tmp_path,
        explained_in="self",
        body="Use `--profile`; strict mode is --strict without backticks.",
    )
    assert _codes(_run(repo)) == [("inventory-drift/unexplained-live-item", "--strict")]


def test_explained_docs_scope_counts_other_live_docs_but_not_drafts(tmp_path: Path) -> None:
    repo = _options_repo(tmp_path, explained_in="any", body="Use `--profile`.")
    write_doc(
        repo,
        "docs/components/draft.md",
        doc_id="draft",
        body="Run with `--strict`.",
        status="draft",
    )
    assert _codes(_run(repo)) == [("inventory-drift/unexplained-live-item", "--strict")]

    write_doc(repo, "docs/components/check.md", doc_id="check", body="Run with `--strict`.")
    assert _run(repo) == []


def test_omitted_identity_needs_no_explanation(tmp_path: Path) -> None:
    repo = _options_repo(
        tmp_path,
        explained_in="self",
        body="Use `--profile`.",
        entry_extra=["    omit: [--strict, --help]"],
    )
    assert _run(repo) == []


def test_a_retired_foreign_list_does_not_hide_an_unknown_flag_mention(tmp_path: Path) -> None:
    body = "Use `--profile` and `--strict`; `--scope` was renamed, and `tool check --gone` is too."
    repo = _options_repo(tmp_path, explained_in="self", body=body)
    findings = _run(repo)
    assert _codes(findings) == [
        ("inventory-drift/unattributed-mention", "--scope"),
        ("inventory-drift/unknown-mention", "--gone"),
    ]

    repo2 = _options_repo(
        tmp_path / "second",
        explained_in="self",
        body=body,
        entry_extra=["    omit: [--help]", "    foreign: [--gone]"],
    )
    assert _codes(_run(repo2)) == _codes(findings)


def test_another_programs_options_are_not_measured_against_ours(tmp_path: Path) -> None:
    """`--upgrade` is pip's. Reading it as an undeclared option of ours turned a true
    sentence into a blocking error, and an ignore comment only added a second one."""
    repo = _options_repo(
        tmp_path,
        explained_in="self",
        body=(
            "Use `--profile` and `--strict`.\n\n"
            "Install with `pip install --upgrade thing`, or `python -m pip install --user thing`."
        ),
    )
    assert _run(repo) == []


def test_a_wrapped_command_keeps_its_first_lines_owner(tmp_path: Path) -> None:
    """Every line of a fenced block is its own span, so a continuation line opening with
    a flag would otherwise read as ours."""
    repo = _options_repo(
        tmp_path,
        explained_in="self",
        body="Use `--profile` and `--strict`.\n\n```bash\npip install \\\n  --upgrade thing\n```",
    )
    assert _run(repo) == []


def test_a_bare_flag_may_be_any_tools_so_it_is_a_hint_on_its_line(tmp_path: Path) -> None:
    """No program precedes it, so only a reader can tell whose flag it is. It is still
    reported: writing an unknown flag alone must not be a way to have it ignored."""
    repo = _options_repo(
        tmp_path, explained_in="self", body="Use `--profile`, `--strict`.\n\nSkip with `--nope`."
    )

    (found,) = _run(repo)

    assert (found.code, found.severity, found.line) == (
        "inventory-drift/unattributed-mention",
        Severity.warning,
        17,
    )


_NO_VERIFY = "Hooks are skipped by `--no-verify`."
_WAIVER = '<!-- irminsul:ignore inventory-drift/unattributed-mention reason="a flag of git" -->'


def test_an_ignore_comment_above_a_bare_flag_of_another_tool_answers_it(tmp_path: Path) -> None:
    repo = _options_repo(
        tmp_path, explained_in="self", body=f"Use `--profile`, `--strict`.\n\n{_NO_VERIFY}"
    )
    reported = {f["code"] for f in check_findings(repo, "--only", "inventory-drift")}
    assert reported == {"inventory-drift/unattributed-mention"}

    repo = _options_repo(
        tmp_path / "answered",
        explained_in="self",
        body=f"Use `--profile`, `--strict`.\n\n{_WAIVER}\n{_NO_VERIFY}",
    )
    assert check_findings(repo, "--only", "inventory-drift") == []


def test_a_wrong_flag_of_ours_is_not_hidden_behind_the_same_flag_written_alone(
    tmp_path: Path,
) -> None:
    """Each code is reported once for a doc and a flag, so a comment that answers the bare
    mention leaves the invocation of our own program an error."""
    repo = _options_repo(
        tmp_path,
        explained_in="self",
        body="Use `--profile`, `--strict`.\n\nSee `--gone`, as in `tool check --gone`, and `--gone`.",
    )

    assert [(f.code, f.severity) for f in _run(repo)] == [
        ("inventory-drift/unattributed-mention", Severity.warning),
        ("inventory-drift/unknown-mention", Severity.error),
    ]


def test_a_span_that_opens_with_a_flag_is_no_programs_whatever_follows(
    tmp_path: Path,
) -> None:
    repo = _options_repo(
        tmp_path,
        explained_in="self",
        body="Use `--profile`, `--strict`.\n\nRun `--profile fast --gone`.",
    )

    found = [f for f in run_check(InventoryDriftCheck, repo) if "mention" in f.code]

    assert [f.code for f in found] == ["inventory-drift/unattributed-mention"]
    assert "'--gone'" in found[0].message


def test_a_flag_after_launchers_alone_is_attributed_to_no_program(tmp_path: Path) -> None:
    repo = _options_repo(
        tmp_path, explained_in="self", body="Use `--profile`, `--strict`.\n\nRun `sudo --gone`."
    )

    assert _codes(_run(repo)) == [("inventory-drift/unattributed-mention", "--gone")]


def _spans_repo(tmp_path: Path, *spans: str) -> Path:
    shown = ", ".join(f"`{span}`" for span in spans)
    return _options_repo(
        tmp_path, explained_in="self", body=f"Use `--profile`, `--strict`.\n\nRun {shown}."
    )


@pytest.mark.parametrize(
    "span",
    [
        "FOO=1 tool check --gone",
        "FOO='x' tool --gone",
        'FOO="a b" tool --gone',
        "Usage: tool check [OPTIONS] --gone",
        "Usage: .venv/Scripts/tool check --gone",
        "Usage: python -m tool --gone",
        "run: FOO=1 tool --gone",
        "Step: Run: tool --gone",
        "Example: $ tool --gone",
        'cmd = "tool check --gone"',
        "CMD=tool --gone",
        "tool: --gone",
    ],
)
def test_a_span_that_opens_with_no_command_and_names_our_program_is_ours(
    tmp_path: Path, span: str
) -> None:
    """A label, a variable or a key opens the span and our program's name is one of its
    words, so a wrong flag of ours stays certain."""
    found = _run(_spans_repo(tmp_path, span))

    assert _codes(found) == [("inventory-drift/unknown-mention", "--gone")]


@pytest.mark.parametrize(
    "span",
    [
        "FOO=1 --gone",
        "args: --gone",
        "opts=--gone",
        "Error: No such option: --gone",
        "Note: pass --gone to skip",
        "args: check --gone",
        "Note: pip install --gone thing",
        "FOO=1 git log --gone",
    ],
)
def test_a_span_that_opens_with_no_command_and_names_no_program_of_ours_has_none(
    tmp_path: Path, span: str
) -> None:
    """The word after a label is not taken for a program: the flag would go unjudged as an
    argument of a program called `No`, `pass` or `check`."""
    found = _run(_spans_repo(tmp_path, span))

    assert _codes(found) == [("inventory-drift/unattributed-mention", "--gone")]


def test_the_hint_says_the_span_is_no_programs_where_another_tool_stands_in_it(
    tmp_path: Path,
) -> None:
    """`pip` stands before the flag, so the message does not say that no program does: it
    says which program the span was attributed to, which is none."""
    [found] = _run(_spans_repo(tmp_path, "Note: pip install --gone thing"))

    assert "in a span attributed to no program" in found.message
    assert "before it" not in found.message


@pytest.mark.parametrize(
    "span", ["env FOO=1 tool --gone", "env FOO='x' tool --gone", "sudo FOO=1 tool --gone"]
)
def test_our_program_is_recognised_past_a_variable_a_launcher_sets(
    tmp_path: Path, span: str
) -> None:
    found = _run(_spans_repo(tmp_path, span))

    assert _codes(found) == [("inventory-drift/unknown-mention", "--gone")]


@pytest.mark.parametrize(
    "span",
    ['enabled=["--gone", "--other"]', 'args: ["--gone", "--other"]', "args: [--gone, --other]"],
)
def test_every_flag_of_a_list_in_a_config_example_is_judged(tmp_path: Path, span: str) -> None:
    """The list's first flag is not read as a program whose arguments the others are."""
    found = _run(_spans_repo(tmp_path, span))

    assert _codes(found) == [
        ("inventory-drift/unattributed-mention", "--gone"),
        ("inventory-drift/unattributed-mention", "--other"),
    ]


def test_an_invocation_is_unattributable_without_a_program_name(tmp_path: Path) -> None:
    """With no manifest and no `command_names`, nothing says which program a span
    invokes, and a certain finding needs better ground than a guess."""
    repo = _options_repo(tmp_path, explained_in="self", body="Use `--profile` and `--strict`.")
    config = repo / "irminsul.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace('[frameworks]\ncommand_names = ["tool"]\n', ""),
        encoding="utf-8",
    )
    write_doc(repo, "docs/components/other.md", doc_id="other", body="Run `tool check --gone`.")

    assert _run(repo) == []


def test_our_own_cli_is_recognised_behind_a_launcher_or_a_path(tmp_path: Path) -> None:
    """Comparing the first token to the program names literally lost our own CLI: this
    repository documents `python -m irminsul`, `uv run irminsul` and a venv path, and
    each read as somebody else's program, so the flags
    after them stopped being measured."""
    repo = _options_repo(
        tmp_path,
        explained_in="self",
        body=(
            "Use `--profile` and `--strict`.\n\n"
            "Run `python -m tool check --gone`, `uv run tool check --vanished`, "
            "or `.venv/Scripts/tool check --absent`."
        ),
    )

    assert _codes(_run(repo)) == [
        ("inventory-drift/unknown-mention", "--absent"),
        ("inventory-drift/unknown-mention", "--gone"),
        ("inventory-drift/unknown-mention", "--vanished"),
    ]


def test_another_program_behind_a_launcher_is_still_theirs(tmp_path: Path) -> None:
    repo = _options_repo(
        tmp_path,
        explained_in="self",
        body="Use `--profile` and `--strict`.\n\nRun `python -m pip install --upgrade thing`.",
    )

    assert _run(repo) == []


def test_a_config_assignment_is_not_an_invocation(tmp_path: Path) -> None:
    """A flag inside a TOML or YAML example is not an argument to another program, so it
    is judged, and no program precedes it, so it is a hint."""
    repo = _options_repo(
        tmp_path,
        explained_in="self",
        body='Use `--profile` and `--strict`.\n\n```toml\nenabled = ["--gone"]\n```',
    )

    assert _codes(_run(repo)) == [("inventory-drift/unattributed-mention", "--gone")]


def _ruby_env_repo(tmp_path: Path, config_extra: str = "") -> Path:
    repo = tmp_path / "r"
    write_config(repo, source_roots=["src"], extra=config_extra)
    write(repo, "src/app.rb", "token = ENV['RUBY_TOKEN']\n")
    write_doc(
        repo,
        "docs/components/env.md",
        doc_id="env",
        body="Body.",
        frontmatter_extra=[
            "inventory:",
            "  - kind: env-vars",
            "    source: src/app.rb",
            "    items: [RUBY_TOKEN]",
        ],
    )
    return repo


def test_an_env_var_only_ruby_reads_is_not_on_the_surface(tmp_path: Path) -> None:
    """Ruby has no language profile, so its files are not read for environment variables."""
    [finding] = _run(_ruby_env_repo(tmp_path))
    assert finding.code == "inventory-drift/item-not-found"
    assert "RUBY_TOKEN" in finding.message


def test_a_surface_rule_puts_ruby_env_vars_back_on_the_surface(tmp_path: Path) -> None:
    rule = (
        '\n[[surface.rules]]\nkind = "env-vars"\nglobs = ["*.rb"]\n'
        r"pattern = 'ENV\[.(\w+).\]'" + "\n"
    )
    assert _run(_ruby_env_repo(tmp_path, rule)) == []


def test_a_command_across_two_lines_is_one_span_judged_on_the_line_it_opens_on(
    tmp_path: Path,
) -> None:
    body = (
        "Use `--profile`, `--strict`.\n\nRun `tool\ncheck --gone` and then `tool check --profile`."
    )
    repo = _options_repo(tmp_path, explained_in="self", body=body)

    found = [f for f in _run(repo) if "mention" in f.code]

    assert [(f.code, f.line) for f in found] == [
        ("inventory-drift/unknown-mention", line_of(repo, "docs/components/cli.md", "Run `tool"))
    ]
    assert "'--gone'" in found[0].message


def test_a_span_inside_a_comment_is_judged_like_one_outside_it(tmp_path: Path) -> None:
    body = "Use `--profile`, `--strict`.\n\n<!--\n    Run `tool check --gone` here.\n-->\n"
    repo = _options_repo(tmp_path, explained_in="self", body=body)

    found = [f for f in _run(repo) if "mention" in f.code]

    assert [(f.code, f.line) for f in found] == [
        ("inventory-drift/unknown-mention", line_of(repo, "docs/components/cli.md", "Run `tool"))
    ]
