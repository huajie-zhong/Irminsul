"""End-to-end tests for `irminsul init`."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest
from click import unstyle
from typer.testing import CliRunner, Result

from irminsul.cli import app
from irminsul.init.command import (
    _CLAUDE_POINTER_BODY,
    _MCP_CONFIG,
    _MCP_MANUAL_COMMAND,
)

from .conftest import cli_output, seed_repo, write

runner = CliRunner()


def test_init_no_interactive_creates_expected_tree(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal required by --no-interactive guard
    result = runner.invoke(
        app,
        ["init", "--language", "python", "--no-interactive", "--path", str(target)],
    )
    assert result.exit_code == 0, result.stdout

    expected = [
        "irminsul.toml",
        "AGENTS.md",
        "CLAUDE.md",
        "docs/AGENTS.md",
        "docs/README.md",
        "docs/GLOSSARY.md",
        "docs/CONTRIBUTING.md",
        "docs/foundation/principles.md",
        "docs/architecture/overview.md",
        "docs/decisions/INDEX.md",
        "docs/decisions/adopt-irminsul.md",
        "docs/guides/agent-protocol.md",
        ".github/workflows/docs-pr.yml",
        ".github/workflows/docs-nightly.yml",
        ".mcp.json",
        ".claude/skills/irminsul/SKILL.md",
    ]
    for rel in expected:
        assert (target / rel).is_file(), f"missing scaffold output: {rel}"


def test_same_repo_init_does_not_say_adoption_pins_a_code_repository(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()

    result = runner.invoke(
        app, ["init", "--language", "python", "--no-interactive", "--path", str(target)]
    )

    printed = " ".join(cli_output(result).split())
    assert result.exit_code == 0, printed
    assert "irminsul adoption init" in printed
    assert "never move that pin" not in printed


def test_same_repo_undetected_code_requires_language_before_writes(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()

    result = runner.invoke(app, ["init", "--no-interactive", "--path", str(target)])

    assert result.exit_code == 2
    assert "No supported language could be detected" in result.output
    assert "--language" in unstyle(result.output)
    assert not (target / "irminsul.toml").exists()
    assert not (target / "docs").exists()


@pytest.mark.parametrize(
    ("marker", "language"),
    [("go.mod", "go"), ("Cargo.toml", "rust")],
)
def test_same_repo_code_with_only_a_go_or_rust_manifest_is_detected(
    tmp_path: Path, marker: str, language: str
) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / marker).write_text("", encoding="utf-8")

    result = runner.invoke(app, ["init", "--no-interactive", "--path", str(target)])

    assert result.exit_code == 0, result.output
    assert f'enabled = ["{language}"]' in (target / "irminsul.toml").read_text(encoding="utf-8")


def test_init_scaffold_config_includes_only_useful_default_knobs(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()
    result = runner.invoke(
        app,
        ["init", "--language", "python", "--no-interactive", "--path", str(target)],
    )
    assert result.exit_code == 0, result.stdout

    toml = (target / "irminsul.toml").read_text(encoding="utf-8")
    assert "[checks.external_links]" in toml
    assert "enabled = false" in toml
    assert "[checks.parent_child]" in toml
    assert "[checks.stale_reaper]" in toml
    # No dogfood leakage: nothing about Irminsul's own internals, and no
    # config tables that nothing in the tool consumes. Parsed assertions so
    # comments and formatting can't fool the test either way.
    import tomllib

    parsed = tomllib.loads(toml)
    assert "CoverageCheck" not in toml

    assert parsed["paths"]["source_includes"] == []
    assert parsed["paths"]["source_excludes"] == []
    assert parsed["paths"]["honor_gitignore"] is True


def test_init_scaffold_config_enables_rfc_structure(tmp_path: Path) -> None:
    import tomllib

    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()
    result = runner.invoke(
        app,
        ["init", "--language", "python", "--no-interactive", "--path", str(target)],
    )
    assert result.exit_code == 0, result.stdout

    parsed = tomllib.loads((target / "irminsul.toml").read_text(encoding="utf-8"))

    assert "rfc-structure" in parsed["checks"]["enabled"]


def test_init_fresh_no_interactive_requires_language_before_writes(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    result = runner.invoke(app, ["init", "--fresh", "--no-interactive", "--path", str(target)])

    assert result.exit_code == 2
    assert "--language" in unstyle(result.output)
    assert not (target / "irminsul.toml").exists()
    assert not (target / "docs").exists()


def test_init_fresh_no_interactive_creates_source_root(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    result = runner.invoke(
        app,
        [
            "init",
            "--fresh",
            "--language",
            "python",
            "--no-interactive",
            "--path",
            str(target),
        ],
    )
    assert result.exit_code == 0, result.stdout

    assert (target / "src").is_dir()
    assert (target / "irminsul.toml").is_file()
    toml = (target / "irminsul.toml").read_text(encoding="utf-8")
    assert 'source_roots = ["src"]' in toml
    assert 'enabled = ["python"]' in toml


def test_init_fresh_generated_repo_passes_hard_check(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    result = runner.invoke(
        app,
        [
            "init",
            "--fresh",
            "--language",
            "python",
            "--no-interactive",
            "--path",
            str(target),
        ],
    )
    assert result.exit_code == 0, result.stdout

    check_result = runner.invoke(app, ["check", "--path", str(target)])
    assert check_result.exit_code == 0, check_result.stdout


def test_init_interactive_no_code_can_choose_fresh_start(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()

    # Choose fresh-start, reject empty and unsupported language answers, select
    # Python, keep the default project name, and decline the post-init seed prompt.
    result = runner.invoke(
        app,
        ["init", "--path", str(target)],
        input="1\n\nelixir\npython\n\nn\n",
    )

    assert result.exit_code == 0, result.stdout
    assert "Fresh-start, same repo" in result.stdout
    assert (target / "src").is_dir()
    assert 'enabled = ["python"]' in (target / "irminsul.toml").read_text(encoding="utf-8")


def test_init_fresh_normalises_explicit_language_order_and_duplicates(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    result = runner.invoke(
        app,
        [
            "init",
            "--fresh",
            "--language",
            "rust",
            "--language",
            "python",
            "--language",
            "rust",
            "--no-interactive",
            "--path",
            str(target),
        ],
    )

    assert result.exit_code == 0, result.stdout
    toml = (target / "irminsul.toml").read_text(encoding="utf-8")
    assert 'enabled = ["python", "rust"]' in toml


def test_init_fresh_rejects_an_unknown_language_before_writes(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    result = runner.invoke(
        app,
        [
            "init",
            "--fresh",
            "--language",
            "elixir",
            "--no-interactive",
            "--path",
            str(target),
        ],
    )

    assert result.exit_code == 2
    assert "unsupported language elixir" in result.output
    assert not (target / "irminsul.toml").exists()


def test_init_fresh_in_non_empty_no_code_directory(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "README.md").write_text("# Demo\n", encoding="utf-8")
    (target / ".gitignore").write_text(".env\n", encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "init",
            "--fresh",
            "--language",
            "python",
            "--no-interactive",
            "--path",
            str(target),
        ],
    )

    assert result.exit_code == 0, result.stdout
    assert (target / "README.md").read_text(encoding="utf-8") == "# Demo\n"
    assert (target / "src").is_dir()


def test_init_fresh_errors_when_code_signals_exist_without_override(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()

    result = runner.invoke(app, ["init", "--fresh", "--no-interactive", "--path", str(target)])

    assert result.exit_code == 2
    assert "--allow-existing-code" in cli_output(result)


def test_init_fresh_allows_existing_code_with_explicit_override(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()
    (target / "src" / "demo.py").write_text("def x(): pass\n", encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "init",
            "--fresh",
            "--allow-existing-code",
            "--language",
            "python",
            "--no-interactive",
            "--path",
            str(target),
        ],
    )

    assert result.exit_code == 0, result.stdout
    assert 'enabled = ["python"]' in (target / "irminsul.toml").read_text(encoding="utf-8")


def test_init_fresh_does_not_overwrite_without_force(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    docs_dir = target / "docs" / "foundation"
    docs_dir.mkdir(parents=True)
    custom = docs_dir / "principles.md"
    custom.write_text("# my custom principles\n", encoding="utf-8")

    result = runner.invoke(
        app,
        [
            "init",
            "--fresh",
            "--language",
            "python",
            "--no-interactive",
            "--path",
            str(target),
        ],
    )

    assert result.exit_code == 0, result.stdout
    assert custom.read_text(encoding="utf-8") == "# my custom principles\n"


def test_init_then_check_passes_on_freshly_scaffolded_repo(tmp_path: Path) -> None:
    """The scaffold should produce a repo that passes irminsul check on its own."""
    target = tmp_path / "demo"
    target.mkdir()
    # Give it a minimal source root so globs/uniqueness don't trip on missing dirs.
    (target / "src").mkdir()
    (target / "src" / "demo.py").write_text("def x(): pass\n")

    result = runner.invoke(
        app,
        ["init", "--language", "python", "--no-interactive", "--path", str(target)],
    )
    assert result.exit_code == 0

    check_result = runner.invoke(app, ["check", "--path", str(target)])
    # The freshly-scaffolded repo has no `describes` claims yet so nothing
    # should be flagged. (Source coverage is warning-level, not hard.)
    assert check_result.exit_code == 0, check_result.stdout


def test_a_fresh_scaffold_writes_the_decisions_index_alone(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    made = runner.invoke(
        app, ["init", "--language", "python", "--no-interactive", "--path", str(target)]
    )
    assert made.exit_code == 0, made.output

    indexes = sorted(path.relative_to(target).as_posix() for path in target.rglob("INDEX.md"))

    assert indexes == ["docs/decisions/INDEX.md"]


def test_the_scaffolded_readme_links_only_files_the_scaffold_writes(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    made = runner.invoke(
        app, ["init", "--language", "python", "--no-interactive", "--path", str(target)]
    )
    assert made.exit_code == 0, made.output

    readme = target / "docs" / "README.md"
    links = re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", readme.read_text(encoding="utf-8"))
    local = [link for link in links if "://" not in link]

    assert "decisions/INDEX.md" in local
    assert [link for link in local if not (readme.parent / link).is_file()] == []


def test_a_fresh_scaffold_reports_no_hollow_layer(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    (target / "src" / "demo.py").write_text("def x(): pass\n")
    made = runner.invoke(
        app, ["init", "--language", "python", "--no-interactive", "--path", str(target)]
    )
    assert made.exit_code == 0, made.output

    result = runner.invoke(app, ["check", "--format", "json", "--path", str(target)])
    codes = {finding["code"] for finding in json.loads(result.output)["findings"]}

    assert "phantom-layer/hollow-layer" not in codes
    assert result.exit_code == 0, result.output


def test_init_does_not_overwrite_without_force(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal

    # Pre-create a scaffold file with custom content.
    docs_dir = target / "docs" / "foundation"
    docs_dir.mkdir(parents=True)
    custom = docs_dir / "principles.md"
    custom.write_text("# my custom principles\n")

    result = runner.invoke(
        app,
        ["init", "--language", "python", "--no-interactive", "--path", str(target)],
    )
    assert result.exit_code == 0

    assert custom.read_text() == "# my custom principles\n"


def test_init_creates_agent_manifests(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal

    result = runner.invoke(
        app,
        ["init", "--language", "python", "--no-interactive", "--path", str(target)],
    )
    assert result.exit_code == 0, result.stdout

    docs_manifest = (target / "docs" / "AGENTS.md").read_text(encoding="utf-8")
    assert "<!-- agents-manifest:generated-start -->" in docs_manifest
    assert "<!-- agents-manifest:generated-end -->" in docs_manifest

    root_manifest = (target / "AGENTS.md").read_text(encoding="utf-8")
    assert "docs/AGENTS.md" in root_manifest
    assert "irminsul context --after-edit" in root_manifest
    assert "irminsul check" in root_manifest

    assert "AGENTS.md" in result.stdout


def test_init_fresh_creates_agent_manifests(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    result = runner.invoke(
        app,
        [
            "init",
            "--fresh",
            "--language",
            "python",
            "--no-interactive",
            "--path",
            str(target),
        ],
    )
    assert result.exit_code == 0, result.stdout

    docs_manifest = (target / "docs" / "AGENTS.md").read_text(encoding="utf-8")
    assert "<!-- agents-manifest:generated-start -->" in docs_manifest
    assert (target / "AGENTS.md").is_file()


# Spelled out rather than imported: an adopter's committed AGENTS.md carries these, so
# renaming one would orphan every section init already wrote.
_BLOCK_START = "<!-- irminsul:agents-start -->"
_BLOCK_END = "<!-- irminsul:agents-end -->"


def _init_demo(target: Path, *extra: str):
    return runner.invoke(
        app, ["init", "--language", "python", "--no-interactive", *extra, "--path", str(target)]
    )


def _block(text: str) -> str:
    assert text.count(_BLOCK_START) == 1, text
    assert text.count(_BLOCK_END) == 1, text
    return text[text.index(_BLOCK_START) : text.index(_BLOCK_END) + len(_BLOCK_END)]


def _fresh_block(tmp_path: Path) -> str:
    fresh = tmp_path / "fresh"
    (fresh / "src").mkdir(parents=True)
    assert _init_demo(fresh).exit_code == 0
    return _block((fresh / "AGENTS.md").read_text(encoding="utf-8"))


def test_init_writes_the_root_agents_md_with_its_loop_between_markers(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)

    assert _init_demo(target).exit_code == 0

    text = (target / "AGENTS.md").read_text(encoding="utf-8")
    block = _block(text)
    assert text.startswith("# AGENTS.md")
    assert "irminsul context --after-edit" in block
    assert "## What a finding tells you" in block


def test_init_ships_the_advice_to_anchor_a_sentence_to_the_test_that_asserts_it(
    tmp_path: Path,
) -> None:
    """Every adopter gets it: step 3 of the loop gives the advice, and the agent protocol
    the procedure, with the commands that find the test, the conditions under which they
    list one, which a fresh `init` does not meet, the search that finds it otherwise, and
    the step of seeing it fail."""
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    assert _init_demo(target).exit_code == 0

    loop = " ".join(_block((target / "AGENTS.md").read_text(encoding="utf-8")).split())
    step = loop[loop.index("3. Make the change") : loop.index("4. After editing")]
    assert "best anchored to the test that asserts it" in step
    assert "the test fails when the code stops doing it" in step
    assert "how to tie a sentence to a test" in loop

    protocol = (target / "docs" / "guides" / "agent-protocol.md").read_text(encoding="utf-8")
    start = protocol.index("## Tying a sentence to a test")
    procedure = " ".join(protocol[start : protocol.index("## Acting on a finding")].split())
    for expected in (
        "Once `irminsul.toml` declares the directories that hold the tests,",
        '`test_roots = ["tests"]` under `[paths]`',
        "`irminsul anchors --suggest --doc <doc>`",
        "`irminsul context <source file>`",
        "lists the tests that import the file, if a doc owns it.",
        "search the test files for the function's name.",
        "run the test and see it fail, then restore the code",
        "A test that does not fail is the wrong test, or the sentence has none yet.",
        "Paste the marker and pin it",
    ):
        assert expected in procedure


def test_this_repositorys_protocol_carries_the_procedure_its_scaffold_ships() -> None:
    """The scaffold is a shorter copy of this repository's own protocol, so the three numbered
    steps, which the two share word for word, are compared: an edit to one that leaves the
    other behind fails here."""
    from irminsul.init.command import render_scaffold

    def steps(text: str) -> list[str]:
        start = text.index("## Tying a sentence to a test")
        section = text[start : text.index("## Acting on a finding")]
        numbered = re.findall(r"^\d\. .*?(?=^\d\. |^\S|\Z)", section, re.M | re.S)
        return [" ".join(step.split()) for step in numbered]

    ours = (
        Path(__file__).resolve().parents[1] / "docs" / "guides" / "agent-protocol.md"
    ).read_text(encoding="utf-8")
    scaffold = render_scaffold("docs/guides/agent-protocol.md.j2", {})
    assert steps(ours) == steps(scaffold)
    assert [step.split("**")[1] for step in steps(ours)] == [
        "Find the test.",
        "See it fail once.",
        "Paste the marker and pin it,",
    ]


def test_the_protocol_has_a_reviewers_step_that_names_the_written_list() -> None:
    """The written list is a reviewer's: the protocol and its scaffold name it in one
    procedure, word for word, and say that a change with no second reader has its author
    read it once, before the pull request."""
    from irminsul.init.command import render_scaffold

    def steps(text: str) -> list[str]:
        start = text.index("## Reviewing a change")
        section = text[start : text.index("## Changing direction")]
        numbered = re.findall(r"^\d\. .*?(?=^\d\. |^\S|\Z)", section, re.M | re.S)
        return [" ".join(step.split()) for step in numbered]

    ours = (
        Path(__file__).resolve().parents[1] / "docs" / "guides" / "agent-protocol.md"
    ).read_text(encoding="utf-8")
    scaffold = render_scaffold("docs/guides/agent-protocol.md.j2", {})
    assert steps(ours) == steps(scaffold)
    review = " ".join(steps(ours))
    assert "`irminsul list review --written --base-ref origin/<base>`" in review
    assert (
        "A change with no second reader** has its author read that list once, before opening "
        "the pull request, and not after every edit." in review
    )


def test_init_asks_agents_to_check_the_rule_before_reporting_a_tool_bug(
    tmp_path: Path,
) -> None:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    assert _init_demo(target).exit_code == 0

    loop = " ".join(_block((target / "AGENTS.md").read_text(encoding="utf-8")).split())

    assert (
        "Before reporting a tool bug, check the rule and the inputs the command used, even "
        "if the result was empty. Start with the legend or suggestion. For a finding, try "
        "`irminsul explain <code>`. If the output leaves the rule unclear, check the "
        "command's help and Irminsul's documentation. Say what you expected, what happened "
        "and whether the rule itself or its implementation needs attention. Flag anything "
        "you could not verify."
    ) in loop


def test_init_appends_its_section_to_a_root_agents_md_without_markers(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    custom = target / "AGENTS.md"
    authored = b"# my agent notes\r\n\r\n- keep tests green\r\n"
    custom.write_bytes(authored)

    result = _init_demo(target)

    assert result.exit_code == 0, result.output
    written = custom.read_bytes()
    assert written.startswith(authored + b"\r\n" + _BLOCK_START.encode())
    assert b"\n" not in written.replace(b"\r\n", b""), "the file's CRLF endings were not kept"
    assert _block(written.decode("utf-8").replace("\r\n", "\n")) == _fresh_block(tmp_path)
    output = " ".join(unstyle(result.output).split())
    assert "appended" in output
    assert "left untouched: AGENTS.md" not in output

    assert _init_demo(target).exit_code == 0
    assert custom.read_bytes() == written


def test_init_force_refreshes_only_the_marked_section(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    custom = target / "AGENTS.md"
    before = f"# mine\n\n{_BLOCK_START}\nstale guidance\n{_BLOCK_END}\n\n## My section\n\nkept\n"
    custom.write_text(before, encoding="utf-8")

    result = _init_demo(target)
    assert result.exit_code == 0, result.output
    assert custom.read_text(encoding="utf-8") == before
    assert "left untouched: AGENTS.md" in unstyle(result.output)

    result = _init_demo(target, "--force")

    assert result.exit_code == 0, result.output
    text = custom.read_text(encoding="utf-8")
    assert text.startswith(f"# mine\n\n{_BLOCK_START}\n")
    assert text.endswith(f"{_BLOCK_END}\n\n## My section\n\nkept\n")
    assert "stale guidance" not in text
    assert _block(text) == _fresh_block(tmp_path)
    assert not (target / "AGENTS.md.irminsul-backup").exists()


_FENCED_EXAMPLE = f"```markdown\n{_BLOCK_START}\nan example\n{_BLOCK_END}\n```\n"


def test_init_appends_beside_a_fenced_example_of_the_markers(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    custom = target / "AGENTS.md"
    custom.write_text(f"# mine\n\n{_FENCED_EXAMPLE}", encoding="utf-8")

    result = _init_demo(target)

    assert result.exit_code == 0, result.output
    text = custom.read_text(encoding="utf-8")
    assert text.startswith(f"# mine\n\n{_FENCED_EXAMPLE}\n{_BLOCK_START}\n")
    assert text.count(_BLOCK_START) == 2


def test_init_force_refreshes_the_section_and_not_a_fenced_example(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    custom = target / "AGENTS.md"
    custom.write_text(
        f"# mine\n\n{_FENCED_EXAMPLE}\n{_BLOCK_START}\nstale guidance\n{_BLOCK_END}\n\nkept\n",
        encoding="utf-8",
    )

    result = _init_demo(target, "--force")

    assert result.exit_code == 0, result.output
    text = custom.read_text(encoding="utf-8")
    assert text.startswith(f"# mine\n\n{_FENCED_EXAMPLE}\n{_BLOCK_START}\n")
    assert "an example" in text
    assert "stale guidance" not in text
    assert text.endswith(f"{_BLOCK_END}\n\nkept\n")


@pytest.mark.parametrize(
    "authored",
    [
        f"# mine\n\n{_BLOCK_START}\nno end marker\n",
        f"# mine\n\nno start marker\n{_BLOCK_END}\n",
        f"# mine\n\n{_BLOCK_END}\nreversed\n{_BLOCK_START}\n",
        f"{_BLOCK_START}\na\n{_BLOCK_END}\n\n{_BLOCK_START}\nb\n{_BLOCK_END}\n",
    ],
    ids=["start-only", "end-only", "reversed", "two-sections"],
)
@pytest.mark.parametrize("force", [False, True], ids=["plain", "force"])
def test_init_refuses_a_root_agents_md_whose_markers_do_not_pair(
    tmp_path: Path, authored: str, force: bool
) -> None:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    custom = target / "AGENTS.md"
    custom.write_text(authored, encoding="utf-8")

    result = _init_demo(target, *(["--force"] if force else []))

    assert result.exit_code == 1, result.output
    assert "AGENTS.md" in cli_output(result)
    assert custom.read_text(encoding="utf-8") == authored
    assert not (target / "irminsul.toml").exists(), "init scaffolded before refusing"


def test_init_does_not_clobber_existing_docs_agents_md(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal
    docs_dir = target / "docs"
    docs_dir.mkdir()
    custom = docs_dir / "AGENTS.md"
    custom.write_text("# my curated manifest\n", encoding="utf-8")

    result = runner.invoke(
        app,
        ["init", "--language", "python", "--no-interactive", "--path", str(target)],
    )
    assert result.exit_code == 0, result.stdout

    assert custom.read_text(encoding="utf-8") == "# my curated manifest\n"


def test_init_writes_resolvable_mcp_registration(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    config = json.loads((target / ".mcp.json").read_text(encoding="utf-8"))
    entry = config["mcpServers"]["irminsul"]
    assert entry == {"command": "irminsul", "args": ["mcp", "--path", "."]}
    # Portable by contract: no absolute, virtual-environment, or drive-letter path.
    assert ":" not in entry["command"]
    assert all(":" not in arg for arg in entry["args"])


def test_init_writes_a_pointer_skill(tmp_path: Path) -> None:
    """The skill points at where the guidance lives rather than copying it."""
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    skill = (target / ".claude" / "skills" / "irminsul" / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\nname: irminsul\n")
    assert "AGENTS.md" in skill
    assert "irminsul orient" in skill
    assert "irminsul explain" in skill
    assert len(skill.split()) <= 250
    # A pointer, not a copy: it must not restate the command vocabulary.
    assert "irminsul refs" not in skill
    assert "irminsul context --topic" not in skill


def test_init_does_not_clobber_existing_mcp_registration(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal
    existing = target / ".mcp.json"
    original = '{"mcpServers": {"somethingelse": {"command": "other", "args": ["serve"]}}}\n'
    existing.write_text(original, encoding="utf-8")

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    assert existing.read_text(encoding="utf-8") == original
    assert "already present, left untouched: .mcp.json" in result.stdout
    assert "claude mcp add irminsul -- irminsul mcp --path ." in result.stdout
    # Step 4 says what actually happened rather than claiming the registration.
    assert "Register the MCP server with" in result.stdout
    assert ".mcp.json registers the MCP server" not in result.stdout
    # The skill is independent of the registration and still lands.
    assert (target / ".claude" / "skills" / "irminsul" / "SKILL.md").is_file()


def test_init_skips_the_manual_command_when_already_registered(tmp_path: Path) -> None:
    """A re-run over an adopted repo does not print the manual registration
    command when `.mcp.json` already names the server."""
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal
    existing = target / ".mcp.json"
    existing.write_text(json.dumps(_MCP_CONFIG, indent=2) + "\n", encoding="utf-8")

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    assert "already present, left untouched: .mcp.json" in result.stdout
    assert "claude mcp add" not in result.stdout
    assert ".mcp.json registers the MCP server" in result.stdout


def test_init_force_merges_into_an_existing_registration(tmp_path: Path) -> None:
    """`--force` must not replace `.mcp.json` wholesale and delete every other
    server the adopter registered. The file is the adopter's client config, not
    an irminsul-owned template, so the entry is merged in."""
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal
    existing = target / ".mcp.json"
    others = {
        "mcpServers": {
            "github": {"command": "gh-mcp", "args": ["serve"]},
            "postgres": {"command": "pg-mcp", "args": []},
        },
        "unrelated": True,
    }
    existing.write_text(json.dumps(others, indent=2) + "\n", encoding="utf-8")

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--force", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    config = json.loads(existing.read_text(encoding="utf-8"))
    assert config["unrelated"] is True
    assert set(config["mcpServers"]) == {"github", "postgres", "irminsul"}
    assert config["mcpServers"]["github"] == others["mcpServers"]["github"]
    assert config["mcpServers"]["irminsul"] == _MCP_CONFIG["mcpServers"]["irminsul"]


def test_init_never_rewrites_a_registration_it_cannot_parse(tmp_path: Path) -> None:
    """A file that is not a JSON object may still be the adopter's config —
    JSON with comments, say — so even `--force` leaves it alone, names it, and
    prints the manual command instead."""
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal
    existing = target / ".mcp.json"
    original = '// servers\n{"mcpServers": {"github": {"command": "gh-mcp"}}}\n'
    existing.write_text(original, encoding="utf-8")

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--force", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    assert existing.read_text(encoding="utf-8") == original
    output = unstyle(result.stdout)
    assert "already present, left untouched: .mcp.json" in output
    assert ".mcp.json is not a JSON object" in output
    assert _MCP_MANUAL_COMMAND in output
    assert "Register the MCP server with" in output


def test_init_force_merges_into_a_registration_with_a_bom(tmp_path: Path) -> None:
    """Notepad and Windows PowerShell 5 write a BOM, which `json.loads`
    rejects. The file must still merge rather than count as unparseable and be
    rewritten with only the `irminsul` entry."""
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal
    existing = target / ".mcp.json"
    others = {"mcpServers": {"github": {"command": "gh-mcp", "args": ["serve"]}}}
    existing.write_text(json.dumps(others, indent=2) + "\n", encoding="utf-8-sig")

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--force", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    config = json.loads(existing.read_text(encoding="utf-8"))
    assert set(config["mcpServers"]) == {"github", "irminsul"}
    assert config["mcpServers"]["github"] == others["mcpServers"]["github"]
    assert not existing.read_bytes().startswith(b"\xef\xbb\xbf")


def test_init_recognises_a_registration_with_a_bom_without_force(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal
    existing = target / ".mcp.json"
    existing.write_text(json.dumps(_MCP_CONFIG, indent=2) + "\n", encoding="utf-8-sig")

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    assert "claude mcp add" not in result.stdout
    assert ".mcp.json registers the MCP server" in result.stdout


def test_init_treats_a_blank_registration_as_absent(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal
    existing = target / ".mcp.json"
    existing.write_text("\n", encoding="utf-8")

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    assert json.loads(existing.read_text(encoding="utf-8")) == _MCP_CONFIG
    assert "left untouched" not in result.stdout


def test_init_harness_files_use_lf_newlines(tmp_path: Path) -> None:
    """Portable by contract means byte-identical on every platform, and
    `write_text` without `newline` wrote CRLF on Windows — for the scaffold
    templates as well as the harness constants, so one run produced mixed
    endings across the files it wrote."""
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    for rel in (
        ".mcp.json",
        ".claude/skills/irminsul/SKILL.md",
        "CLAUDE.md",
        "AGENTS.md",
        "irminsul.toml",
        "docs/foundation/principles.md",
        ".github/workflows/docs-pr.yml",
    ):
        assert b"\r" not in (target / rel).read_bytes(), rel


def test_init_writes_a_claude_pointer_that_references_the_router(tmp_path: Path) -> None:
    """Claude Code reads `CLAUDE.md`; the router is `AGENTS.md`. The pointer
    imports the router rather than restating it, the way this repository's
    own `CLAUDE.md` does, so the two cannot drift apart."""
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    pointer = (target / "CLAUDE.md").read_text(encoding="utf-8")
    assert "@AGENTS.md" in pointer
    assert "## " not in pointer


def test_init_does_not_clobber_an_existing_claude_md(tmp_path: Path) -> None:
    """A pre-existing `CLAUDE.md` is skipped with a note, so the adopter learns
    Claude Code sessions are not reaching the router."""
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal
    custom = target / "CLAUDE.md"
    custom.write_text("# my conventions\n", encoding="utf-8")

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    assert custom.read_text(encoding="utf-8") == "# my conventions\n"
    output = unstyle(result.stdout)
    assert "already present, left untouched: CLAUDE.md" in output
    assert "add a line `@AGENTS.md` to CLAUDE.md" in output
    assert "\n  CLAUDE.md\n" not in output  # not reported as created


def test_init_force_links_an_existing_claude_md_instead_of_replacing_it(tmp_path: Path) -> None:
    """`--force` must not overwrite an adopter's hand-written `CLAUDE.md`. The
    file is the adopter's, so only the router import is added, at the top, and
    the content and line endings survive."""
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal
    custom = target / "CLAUDE.md"
    custom.write_bytes(b"# my conventions\r\n\r\n- keep tests green\r\n")

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--force", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    assert (
        custom.read_bytes() == b"@AGENTS.md\r\n\r\n# my conventions\r\n\r\n- keep tests green\r\n"
    )
    assert "left untouched: CLAUDE.md" not in unstyle(result.stdout)


def test_init_force_leaves_a_claude_md_that_already_imports_the_router(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal
    custom = target / "CLAUDE.md"
    original = "# mine\n\n@AGENTS.md\n"
    custom.write_text(original, encoding="utf-8")

    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--force", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    assert custom.read_text(encoding="utf-8") == original
    output = unstyle(result.stdout)
    assert "already present, left untouched: CLAUDE.md" in output
    assert "add a line" not in output


def _fenced_blocks(page: str, language: str) -> list[str]:
    return re.findall(rf"```{language}\n(.*?)```", page, flags=re.S)


def test_tracked_harness_files_match_the_scaffold() -> None:
    """This repository dogfoods the wiring adoption writes. The tracked
    `.mcp.json` and `CLAUDE.md` and the component page's illustrative blocks
    are bound to the constants here, so a change to the invocation cannot leave
    this repo registering something different from what adopters get. The page
    is searched for a block equal to each constant rather than read
    positionally, so an example added above the registration cannot redirect
    the assertion."""
    repo_root = Path(__file__).resolve().parents[1]

    assert json.loads((repo_root / ".mcp.json").read_text(encoding="utf-8")) == _MCP_CONFIG
    assert (repo_root / "CLAUDE.md").read_text(encoding="utf-8") == _CLAUDE_POINTER_BODY

    page = (repo_root / "docs" / "components" / "mcp-server.md").read_text(encoding="utf-8")
    registrations = []
    for block in _fenced_blocks(page, "json"):
        try:
            registrations.append(json.loads(block))
        except ValueError:
            continue
    assert _MCP_CONFIG in registrations
    commands = [block.strip() for block in _fenced_blocks(page, "bash")]
    assert _MCP_MANUAL_COMMAND in commands


def test_this_repositorys_root_agents_md_carries_the_template_section() -> None:
    """The loop and the posture are written once, in the template. This repository's root
    `AGENTS.md` carries the section init writes for adopters, so the two cannot drift."""
    from irminsul.init.command import _ACTION_REPOSITORY, agents_block_span, render_scaffold

    def section(text: str) -> str:
        span = agents_block_span(text, "AGENTS.md")
        assert span is not None
        return text[span[0] : span[1]]

    rendered = render_scaffold(
        "AGENTS.md.j2", {"project_name": "Irminsul", "action_repository": _ACTION_REPOSITORY}
    )
    ours = (Path(__file__).resolve().parents[1] / "AGENTS.md").read_text(encoding="utf-8")
    assert section(ours) == section(rendered)


def test_the_loop_says_the_review_queue_lists_the_sentences_that_name_a_changed_function() -> None:
    """Step 4 is where an agent learns what to re-read after an edit, so it names the
    sentences the queue lists because the change touched a function or class they name."""
    from irminsul.init.command import _ACTION_REPOSITORY, render_scaffold

    rendered = render_scaffold(
        "AGENTS.md.j2", {"project_name": "demo", "action_repository": _ACTION_REPOSITORY}
    )
    start = rendered.index("\n4. After editing")
    step = " ".join(rendered[start : rendered.index("\n5. ", start)].split())

    assert "`irminsul list review --changed`" in step
    assert "those anywhere that name a function or class you changed" in step


def test_the_loop_names_what_the_change_may_have_made_stale_and_not_what_it_wrote() -> None:
    """The author's loop asks for the queue alone: step 4 names the sentences the change may
    have made stale and did not write, and not `--written`, which a reviewer reads."""
    from irminsul.init.command import _ACTION_REPOSITORY, render_scaffold

    rendered = render_scaffold(
        "AGENTS.md.j2", {"project_name": "demo", "action_repository": _ACTION_REPOSITORY}
    )
    start = rendered.index("\n4. After editing")
    step = " ".join(rendered[start : rendered.index("\n5. ", start)].split())
    loop = " ".join(_block(rendered).split())

    assert "the sentences it may have made stale and did not write" in step
    assert "the summary of a doc whose body you edited" in step
    assert "--written" not in loop
    assert "how to review a change, your own when no one else will" in loop


def test_init_force_overwrites_existing_files(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    target.mkdir()
    (target / "src").mkdir()  # code signal
    docs_dir = target / "docs" / "foundation"
    docs_dir.mkdir(parents=True)
    custom = docs_dir / "principles.md"
    custom.write_text("# my custom principles\n")

    result = runner.invoke(
        app,
        [
            "init",
            "--language",
            "python",
            "--no-interactive",
            "--force",
            "--path",
            str(target),
        ],
    )
    assert result.exit_code == 0
    assert "my custom principles" not in custom.read_text()
    # Not in git, so replacing it would lose it for good: the old text is kept beside it.
    backup = docs_dir / "principles.md.irminsul-backup"
    assert backup.read_text(encoding="utf-8") == "# my custom principles\n"
    assert "principles.md.irminsul-backup" in unstyle(result.output)


def _force_init(target: Path):
    return runner.invoke(
        app,
        ["init", "--language", "python", "--no-interactive", "--force", "--path", str(target)],
    )


def _git_repo_with_principles(tmp_path: Path, text: str) -> Path:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    (target / "docs" / "foundation").mkdir(parents=True)
    (target / "docs" / "foundation" / "principles.md").write_text(text, encoding="utf-8")
    seed_repo(target, "authored")
    return target


def test_init_force_replaces_a_committed_doc_and_says_git_holds_it(tmp_path: Path) -> None:
    target = _git_repo_with_principles(tmp_path, "# committed principles\n")

    result = _force_init(target)

    assert result.exit_code == 0, result.output
    principles = target / "docs" / "foundation" / "principles.md"
    assert "committed principles" not in principles.read_text(encoding="utf-8")
    assert not (principles.parent / "principles.md.irminsul-backup").exists()
    output = unstyle(result.output)
    assert "docs/foundation/principles.md" in output
    assert "git history" in output


def test_init_force_backs_up_a_doc_with_uncommitted_edits(tmp_path: Path) -> None:
    """Committed once, then edited: git holds only the old version, not the edits."""
    target = _git_repo_with_principles(tmp_path, "# committed principles\n")
    principles = target / "docs" / "foundation" / "principles.md"
    principles.write_text("# committed principles\n\nAn edit nobody committed.\n")

    result = _force_init(target)

    assert result.exit_code == 0, result.output
    backup = principles.parent / "principles.md.irminsul-backup"
    assert "An edit nobody committed." in backup.read_text(encoding="utf-8")


def test_init_force_leaves_scaffold_output_that_did_not_change(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    assert _force_init(target).exit_code == 0

    result = _force_init(target)

    assert result.exit_code == 0, result.output
    assert not list(target.rglob("*.irminsul-backup"))


def test_the_action_ref_follows_the_installed_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """A hardcoded pin is right for exactly one release and wrong after it."""
    import irminsul
    from irminsul.init.command import action_ref

    monkeypatch.setattr(irminsul, "__version__", "0.4.2")
    assert action_ref() == "v0.4.2"


def test_a_development_build_follows_main(monkeypatch: pytest.MonkeyPatch) -> None:
    """A dev version names no tag the repository has, so writing it would be a broken ref."""
    import irminsul
    from irminsul.init.command import action_ref

    monkeypatch.setattr(irminsul, "__version__", "0.4.2.dev17+gabc1234")
    assert action_ref() == "main"


def test_scaffolded_workflows_pass_only_inputs_the_action_declares(tmp_path: Path) -> None:
    """GitHub warns about an input the Action does not declare and runs the step without it,
    so a template that misspells `source-diff` would silently gate nothing."""
    from ruamel.yaml import YAML

    from irminsul.init.command import _ACTION_REPOSITORY, InitAnswers, Topology, write_scaffold

    yaml = YAML(typ="safe")
    action = yaml.load((Path(__file__).resolve().parents[1] / "action.yml").read_text("utf-8"))
    declared = set(action["inputs"])

    same_repo = tmp_path / "same"
    write_scaffold(
        same_repo,
        InitAnswers(
            project_name="demo", languages=["python"], source_roots=["src"], today="2026-09-17"
        ),
    )
    siblings = tmp_path / "siblings"
    write_scaffold(
        siblings,
        InitAnswers(
            project_name="demo",
            languages=["python"],
            source_roots=["../code/src"],
            today="2026-09-17",
            topology=Topology.siblings,
            code_repo_spec="acme/code",
            code_dir="../code",
        ),
    )

    gates = [
        step
        for root in (same_repo, siblings)
        for workflow in sorted((root / ".github").rglob("*.yml"))
        for job in yaml.load(workflow.read_text("utf-8"))["jobs"].values()
        for step in job["steps"]
        if str(step.get("uses", "")).startswith(f"{_ACTION_REPOSITORY}@")
    ]
    assert len(gates) == 5
    for step in gates:
        assert set(step["with"]) <= declared, step


def test_scaffolded_workflow_carries_no_hardcoded_version(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    (target / "src").mkdir(parents=True)
    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--path", str(target)]
    )
    assert result.exit_code == 0, result.stdout

    for name in ("docs-pr.yml", "docs-nightly.yml"):
        text = (target / ".github" / "workflows" / name).read_text(encoding="utf-8")
        assert "0.3.0" not in text, f"{name} still names a version the release will outgrow"


def test_the_scaffolded_config_loads_whatever_the_answers_hold(tmp_path: Path) -> None:
    """The config was written with the answers pasted between quotes or through `tojson`,
    so a quote or backslash in a name broke the TOML and a character outside the Basic
    Multilingual Plane became a surrogate escape TOML cannot read."""
    import tomllib

    from irminsul.init.command import InitAnswers, Topology, write_scaffold

    name = 'My "best" \\ project ' + chr(0x1F4B8)
    code_dir = "../" + chr(0x1F4B8) + "code"
    write_scaffold(
        tmp_path,
        InitAnswers(
            project_name=name,
            languages=["python"],
            source_roots=[code_dir + "/src", 'odd"root'],
            today="2026-09-17",
            topology=Topology.siblings,
            code_repo_spec="acme/" + chr(0x1F4B8) + "code",
            code_dir=code_dir,
        ),
    )

    config = tomllib.loads((tmp_path / "irminsul.toml").read_text(encoding="utf-8"))

    assert config["project_name"] == name
    assert config["paths"]["source_roots"] == [code_dir + "/src", 'odd"root']
    assert config["paths"]["sources"][0]["path"] == code_dir
    assert config["languages"]["enabled"] == ["python"]


def test_scaffolded_pr_workflows_run_on_every_pull_request(tmp_path: Path) -> None:
    """A required check whose workflow a path filter skipped stays Pending, so a filter
    that misses one file the gate reads makes a pull request touching only it unmergeable."""
    from ruamel.yaml import YAML

    from irminsul.init.command import InitAnswers, Topology, write_scaffold

    same_repo = tmp_path / "same"
    write_scaffold(
        same_repo,
        InitAnswers(
            project_name="demo",
            languages=["python"],
            source_roots=["src"],
            today="2026-09-17",
        ),
    )
    siblings = tmp_path / "siblings"
    write_scaffold(
        siblings,
        InitAnswers(
            project_name="demo",
            languages=["python"],
            source_roots=["../code/src"],
            today="2026-09-17",
            topology=Topology.siblings,
            code_repo_spec="acme/code",
            code_dir="../code",
        ),
    )

    for root in (same_repo, siblings):
        workflow = (root / ".github" / "workflows" / "docs-pr.yml").read_text(encoding="utf-8")
        trigger = YAML(typ="safe").load(workflow)["on"]["pull_request"] or {}
        assert not {"paths", "paths-ignore"} & set(trigger), f"{root.name}: {trigger}"


def test_a_working_launcher_raises_no_mcp_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    """`.mcp.json` names a bare command so the file stays committable, which means the
    harness resolves it on PATH. Init tries it once, because a harness cannot."""
    from irminsul.init import command as init_command

    monkeypatch.setattr(init_command.shutil, "which", lambda _: r"C:\bin\irminsul.exe")
    monkeypatch.setattr(
        init_command.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a[0], 0, "irminsul 0.3.0\n", ""),
    )

    assert init_command.check_mcp_launcher() is None


def test_an_absent_launcher_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    from irminsul.init import command as init_command

    monkeypatch.setattr(init_command.shutil, "which", lambda _: None)

    assert init_command.check_mcp_launcher() == "no `irminsul` on PATH"


def test_an_orphaned_console_script_is_reported_with_its_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real failure mode: the script outlives the package that installed it, so it
    dies inside its own generated `__main__` before any Irminsul code runs. No handler
    inside the MCP server can reach that, which is why it is caught here instead.

    The probe asks `mcp --probe` rather than `--version`, because a base CLI without the
    optional extra answers `--version` quite happily and then fails to serve."""
    from irminsul.init import command as init_command

    monkeypatch.setattr(init_command.shutil, "which", lambda _: r"C:\py\Scripts\irminsul.exe")
    monkeypatch.setattr(
        init_command.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(
            a[0], 1, "", "Traceback...\nModuleNotFoundError: No module named 'irminsul'\n"
        ),
    )
    # The probe is the serving probe, not `--version`.
    recorded: list[list[str]] = []
    monkeypatch.setattr(
        init_command.subprocess,
        "run",
        lambda *a, **k: (
            recorded.append(list(a[0])),
            subprocess.CompletedProcess(
                a[0], 1, "", "Traceback...\nModuleNotFoundError: No module named 'irminsul'\n"
            ),
        )[1],
    )

    reason = init_command.check_mcp_launcher()

    assert reason is not None
    assert "cannot serve MCP" in reason and "ModuleNotFoundError" in reason


def test_the_mcp_warning_does_not_send_you_back_to_the_broken_command(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The old advice was `irminsul mcp --path .`, which in this failure mode prints a
    traceback rather than a hint — and asks the broken thing to explain itself."""
    from irminsul.init.command import print_mcp_warning

    print_mcp_warning(r"`C:\py\Scripts\irminsul.exe` exits 1: ModuleNotFoundError")
    printed = capsys.readouterr().out

    assert "irminsul mcp --path ." not in printed
    assert 'python -c "import irminsul, irminsul.mcp_server"' in printed
    assert "pipx install --force irminsul" in printed


def test_a_scaffolded_repository_enables_the_check_that_keeps_its_manifest_current(
    tmp_path: Path,
) -> None:
    """`init` writes `docs/AGENTS.md`, whose table only `irminsul fix` rewrites, and `fix`
    runs the checks `checks.enabled` lists. A doc added later is in the table after `fix`."""
    target = tmp_path / "demo"
    target.mkdir()
    write(target, "src/ledger/store.py", "def put() -> None:\n    pass\n")
    init = runner.invoke(
        app, ["init", "--language", "python", "--no-interactive", "--path", str(target)]
    )
    assert init.exit_code == 0, init.output
    write(
        target,
        "docs/components/store.md",
        "---\nid: store\ntitle: Store\nstatus: stable\nsummary: The ledger store.\n"
        "describes:\n  - src/ledger/store.py\n---\n\n# Store\n",
    )
    assert "`store`" not in (target / "docs" / "AGENTS.md").read_text(encoding="utf-8")

    fixed = runner.invoke(app, ["fix", "--path", str(target)])

    assert fixed.exit_code == 0, cli_output(fixed)
    assert "`store`" in (target / "docs" / "AGENTS.md").read_text(encoding="utf-8")


def _init_in_layout(target: Path, layout: str, *extra: str) -> Result:
    """`init --no-interactive` for one of the three ways a project is started."""
    target.mkdir()
    args = ["--language", "python", "--no-interactive", "--path", str(target), *extra]
    if layout == "same-repo":
        (target / "src").mkdir()
        return runner.invoke(app, ["init", *args])
    if layout == "fresh":
        return runner.invoke(app, ["init", "--fresh", *args])
    return runner.invoke(app, ["init", "--topology", "siblings", "--code-repo", "../code", *args])


_LAYOUTS = ["same-repo", "fresh", "siblings"]


@pytest.mark.parametrize("layout", _LAYOUTS)
def test_every_layout_enables_agents_manifest(tmp_path: Path, layout: str) -> None:
    import tomllib

    assert _init_in_layout(tmp_path / "demo", layout).exit_code == 0

    enabled = tomllib.loads((tmp_path / "demo" / "irminsul.toml").read_text(encoding="utf-8"))[
        "checks"
    ]["enabled"]

    assert "agents-manifest" in enabled


@pytest.mark.parametrize("layout", _LAYOUTS)
def test_name_sets_the_project_name_instead_of_the_directory_name(
    tmp_path: Path, layout: str
) -> None:
    import tomllib

    target = tmp_path / "scratch-dir"
    result = _init_in_layout(target, layout, "--name", "Ledger")
    assert result.exit_code == 0, cli_output(result)

    assert (
        tomllib.loads((target / "irminsul.toml").read_text(encoding="utf-8"))["project_name"]
        == "Ledger"
    )
    principles = (target / "docs" / "foundation" / "principles.md").read_text(encoding="utf-8")
    assert "Ledger" in principles
    assert "scratch-dir" not in principles


def test_without_name_the_project_is_named_for_its_directory(tmp_path: Path) -> None:
    import tomllib

    target = tmp_path / "scratch-dir"
    assert _init_in_layout(target, "same-repo").exit_code == 0

    parsed = tomllib.loads((target / "irminsul.toml").read_text(encoding="utf-8"))
    assert parsed["project_name"] == "scratch-dir"


def test_name_answers_the_prompt_for_it(tmp_path: Path) -> None:
    """A name on the command line is the answer, so an interactive run does not ask for it."""
    import tomllib

    target = tmp_path / "scratch-dir"
    target.mkdir()
    (target / "src").mkdir()

    result = runner.invoke(
        app, ["init", "--language", "python", "--name", "Ledger", "--path", str(target)], input=""
    )

    assert result.exit_code == 0, cli_output(result)
    assert "Project name" not in result.output
    parsed = tomllib.loads((target / "irminsul.toml").read_text(encoding="utf-8"))
    assert parsed["project_name"] == "Ledger"


def test_an_empty_name_is_refused_before_anything_is_written(tmp_path: Path) -> None:
    target = tmp_path / "demo"

    result = _init_in_layout(target, "same-repo", "--name", "  ")

    assert result.exit_code == 2
    assert "--name" in unstyle(cli_output(result))
    assert "empty" in unstyle(cli_output(result))
    assert not (target / "irminsul.toml").exists()
