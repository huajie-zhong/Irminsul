"""Tests for CodeReferencesCheck."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from irminsul.checks import pipeline
from irminsul.checks.code_references import CodeReferencesCheck
from irminsul.config import load
from irminsul.inventory.base import SourceReader
from irminsul.source_tree import SourceTree

from .conftest import (
    check_codes,
    check_findings,
    commit_all,
    git,
    git_init,
    line_of,
    link_folder,
    load_graph,
    replace_text,
    run_check,
    write,
    write_config,
)

CLI_SRC = """\
from typing import Annotated

import typer

app = typer.Typer()
list_app = typer.Typer()
app.add_typer(list_app, name="list")


def find_config(start):
    return start


@app.command()
def check(strict: Annotated[bool, typer.Option("--strict")] = False) -> None:
    pass


@list_app.command("review")
def review(
    every: Annotated[bool, typer.Option("--all")] = False,
) -> None:
    import os

    os.environ.get("TOOL_HOME")
"""


def _repo(root: Path, body: str, *, layer: str = "components") -> Path:
    write_config(
        root,
        project_name="tool",
        source_roots=["src"],
        extra='[frameworks]\ncommand_names = ["tool"]\n',
    )
    write(root, "src/cli.py", CLI_SRC)
    write(
        root,
        f"docs/{layer}/usage.md",
        f"---\nid: usage\ntitle: Usage\nstatus: stable\n---\n\n# Usage\n\n{body}\n",
    )
    return root


def _found(root: Path) -> list[tuple[str, str, str]]:
    findings = pipeline.run_check(CodeReferencesCheck, load_graph(root))
    return [(f.code.split("/", 1)[1], (f.data or {})["name"], f.severity.value) for f in findings]


def test_live_names_pass(tmp_path: Path) -> None:
    body = "Run `tool check --strict`, `tool list review`, or `tool list`; see `find_config()`."
    assert _found(_repo(tmp_path, body)) == []


def test_a_name_that_only_a_history_file_in_a_source_root_holds_is_unknown(tmp_path: Path) -> None:
    root = _repo(tmp_path, "Call `old_helper()`, which reads `TOOL_ROOT`.")
    write(root, "src/CHANGELOG.md", "- Removed `old_helper()` and `TOOL_ROOT`.\n")
    assert _found(root) == []

    named = '[paths]\nhistory_docs = ["src/CHANGELOG.md"]'
    replace_text(root, "irminsul.toml", "[paths]", named)
    assert sorted(_found(root)) == [
        ("unknown-env-var", "TOOL_ROOT", "warning"),
        ("unknown-symbol", "old_helper", "warning"),
    ]


@pytest.mark.parametrize("name", ["docs/components/usage.md", "docs/CONTRIBUTING.md"])
def test_a_doc_or_a_guidance_file_named_as_history_is_still_searched(
    tmp_path: Path, name: str
) -> None:
    root = _repo(tmp_path, "See the guide.")
    write_config(root, project_name="tool", source_roots=["."])
    write(root, name, "---\nid: usage\ntitle: Usage\nstatus: stable\n---\n\nCall `old_helper()`.\n")
    assert _found(root) == []

    write_config(
        root, project_name="tool", source_roots=["."], extra=f'history_docs = ["{name}"]\n'
    )
    assert _found(root) == []


def test_dead_commands_and_options_are_errors_and_calls_are_hints(tmp_path: Path) -> None:
    body = "Run `tool publish`, `tool list bogus`, `tool check --dry-run`, and `load_graph()`."
    assert sorted(_found(_repo(tmp_path, body))) == [
        ("unknown-command", "list bogus", "error"),
        ("unknown-command", "publish", "error"),
        ("unknown-option", "--dry-run", "error"),
        ("unknown-symbol", "load_graph", "warning"),
    ]


def test_a_draft_is_asked_the_certain_codes_and_not_the_hints(tmp_path: Path) -> None:
    """A command or option that does not exist is wrong in any doc; a name no source defines
    may be one the draft is about to introduce."""
    body = "Run `tool publish`, `tool check --dry-run`, and `load_graph()`."
    root = _repo(tmp_path, body)
    doc = root / "docs" / "components" / "usage.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace("status: stable", "status: draft"),
        encoding="utf-8",
    )

    assert sorted(_found(root)) == [
        ("unknown-command", "publish", "error"),
        ("unknown-option", "--dry-run", "error"),
    ]


def test_the_check_asks_a_draft_every_code_and_the_pipeline_drops_its_hints(
    tmp_path: Path,
) -> None:
    """The check reads no status: what a draft is excused is declared in `drafts_exempt`."""
    root = _repo(tmp_path, "Call `load_graph()`, set `TOOL_ROOT` and see `src/gone.py`.")
    doc = root / "docs" / "components" / "usage.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace("status: stable", "status: draft"),
        encoding="utf-8",
    )

    asked = sorted(finding.code for finding in run_check(CodeReferencesCheck, root))

    assert asked == [
        "code-references/unknown-env-var",
        "code-references/unknown-path",
        "code-references/unknown-symbol",
    ]
    assert _found(root) == []


def test_a_draft_keeps_the_ignore_comment_its_hint_will_need(tmp_path: Path) -> None:
    """The hint is dropped after ignore comments are read, so a comment written while the
    doc is a draft is not reported as unused, and it answers the hint once the doc is
    stable."""
    comment = (
        "<!-- irminsul:ignore code-references/unknown-symbol "
        'reason="defined by the plugin a user writes" -->'
    )
    root = _repo(tmp_path, f"{comment}\nCall `load_graph()`.")
    doc = root / "docs" / "components" / "usage.md"
    stable = doc.read_text(encoding="utf-8")

    doc.write_text(stable.replace("status: stable", "status: draft"), encoding="utf-8")
    on_draft = check_codes(root)
    doc.write_text(stable, encoding="utf-8")
    on_stable = check_codes(root)

    doc.write_text(stable.replace(comment, ""), encoding="utf-8")
    uncommented = check_codes(root)

    assert "code-references/unknown-symbol" in uncommented
    for codes in (on_draft, on_stable):
        assert "ignore-comment/unused" not in codes
        assert "code-references/unknown-symbol" not in codes


def test_a_draft_record_is_not_read(tmp_path: Path) -> None:
    """A draft RFC proposes commands that do not exist yet."""
    root = _repo(tmp_path, "Run `tool publish`.", layer="rfcs")
    doc = root / "docs" / "rfcs" / "usage.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace("status: stable", "status: draft"),
        encoding="utf-8",
    )

    assert _found(root) == []


def test_every_layer_errors_and_other_programs_are_ignored(tmp_path: Path) -> None:
    body = "Run `tool publish`, then `git log --name-only` and `print()`."
    assert _found(_repo(tmp_path, body, layer="guides")) == [
        ("unknown-command", "publish", "error")
    ]


_MANIFEST = """\
# Agent Navigation Manifest

<!-- agents-manifest:generated-start -->

| `old-choice` | [Old](decisions/old-choice.md) | Dropped the `tool publish` step. |

<!-- agents-manifest:generated-end -->

Run `tool bogus` first.
"""


def _summary_doc(doc_id: str, summary: str) -> str:
    return (
        f"---\nid: {doc_id}\ntitle: {doc_id}\nstatus: stable\nsummary: {summary}\n---\n\n"
        f"# {doc_id}\n\nNothing to see.\n"
    )


def test_the_manifests_generated_table_is_not_judged(tmp_path: Path) -> None:
    """The table repeats every doc's summary, including the decision and RFC summaries that
    are exempt in their own docs, and `irminsul fix` rewrites it; the sentence a finding
    there named could only be deleted from the source doc."""
    root = _repo(tmp_path, "Nothing to see.")
    write(root, "docs/AGENTS.md", _MANIFEST)

    findings = run_check(CodeReferencesCheck, root)

    assert [(f.path.as_posix(), f.line, (f.data or {})["name"]) for f in findings if f.path] == [
        ("docs/AGENTS.md", 9, "bogus")
    ]


def test_a_summary_is_judged_at_its_own_doc_by_that_docs_rules(tmp_path: Path) -> None:
    root = _repo(tmp_path, "Nothing to see.")
    write(
        root,
        "docs/decisions/old-choice.md",
        _summary_doc("old-choice", "Dropped the `tool publish` step."),
    )
    write(
        root,
        "docs/guides/walkthrough.md",
        _summary_doc("walkthrough", "Covers `tool publish`."),
    )
    write(root, "docs/AGENTS.md", _MANIFEST.replace("Run `tool bogus` first.", ""))

    findings = run_check(CodeReferencesCheck, root)

    assert [(f.path.as_posix(), f.line, (f.data or {})["name"]) for f in findings if f.path] == [
        ("docs/guides/walkthrough.md", 5, "publish")
    ]


def test_readme_code_blocks_are_read(tmp_path: Path) -> None:
    root = _repo(tmp_path, "Nothing to see.")
    write(root, "README.md", "```bash\ntool publish --every\n```\n")
    assert sorted(_found(root)) == [
        ("unknown-command", "publish", "error"),
        ("unknown-option", "--every", "error"),
    ]


def test_an_option_on_the_wrong_command_is_an_error(tmp_path: Path) -> None:
    body = "Run `tool check --all` and `tool list review --all`."
    assert _found(_repo(tmp_path, body)) == [("option-not-on-command", "--all", "error")]


DECLARED_CLI_SRC = """\
from typing import Annotated

import typer

app = typer.Typer()

PathOpt = Annotated[str, typer.Option("--path", "-p")]


@app.command()
def check(path: PathOpt = ".", strict: Annotated[bool, typer.Option("--strict")] = False) -> None:
    pass


@app.command()
def fix(path: PathOpt = ".", confirm: bool = typer.Option(False)) -> None:
    \"\"\"Mentions --strict, which `check` declares, in prose only.\"\"\"


@app.command()
def orient(path: Annotated[str, typer.Option("--path")] = ".") -> None:
    pass
"""


def test_an_option_is_read_on_a_command_however_it_is_declared(tmp_path: Path) -> None:
    """Through a module-level alias, inline, or by a default value that names no flag: one
    reading of a Typer option, the one `surface cli-options` uses."""
    body = (
        "Run `tool check --path .`, `tool fix --path .`, `tool fix --confirm` and "
        "`tool check --strict`; `tool check --confirm` and `tool fix --strict` are misplaced."
    )
    root = _repo(tmp_path, body)
    write(root, "src/cli.py", DECLARED_CLI_SRC)

    assert sorted(_found(root)) == [
        ("option-not-on-command", "--confirm", "error"),
        ("option-not-on-command", "--strict", "error"),
    ]


def test_an_env_var_no_code_reads_is_a_hint(tmp_path: Path) -> None:
    body = "Set `TOOL_HOME`, not `TOOL_ROOT`; the constant `CLI_SRC` is fine too."
    root = _repo(tmp_path, body)
    (root / "src" / "consts.py").write_text("CLI_SRC = 1\n", encoding="utf-8")
    assert _found(root) == [("unknown-env-var", "TOOL_ROOT", "warning")]


def test_env_vars_are_read_in_the_languages_with_a_profile_and_no_other(tmp_path: Path) -> None:
    from irminsul.inventory.env_vars import EnvVarsExtractor

    sources = {
        "main.go": 'x := os.Getenv("GO_VAR")\n_, ok := os.LookupEnv("GO_OTHER")\n',
        "main.rs": 'let v = std::env::var("RUST_VAR");\n',
        "app.rb": "a = ENV['RUBY_VAR']\nb = ENV.fetch(\"RUBY_OTHER\")\n",
    }
    files = []
    for name, text in sources.items():
        path = tmp_path / name
        path.write_text(text, encoding="utf-8")
        files.append((path, name))
    items = EnvVarsExtractor().extract(files, SourceReader())
    assert {item.identity for item in items} == {"GO_VAR", "GO_OTHER", "RUST_VAR"}


def test_words_after_a_shell_operator_or_in_quotes_are_not_this_program(tmp_path: Path) -> None:
    body = (
        "Run `tool check --strict | jq --raw-output .x`, `tool check && git commit --amend`, "
        "`tool check  # --later`, `tool check; echo $?`, `tool COMMAND --help`, "
        '`tool check --no-strict`, and `tool list review "use --strict"`.'
    )
    assert _found(_repo(tmp_path, body)) == []


def test_an_ambiguous_bare_method_name_does_not_resolve(tmp_path: Path) -> None:
    from irminsul.code_references import CodeResolver

    root = _repo(tmp_path, "x")
    (root / "src" / "two.py").write_text(
        "class A:\n    def run(self):\n        pass\n\n\nclass B:\n    def run(self):\n        pass\n",
        encoding="utf-8",
    )
    resolver = CodeResolver(SourceTree(root, load(root / "irminsul.toml")))
    assert resolver.resolve("run()") == []
    [ref] = resolver.resolve("B.run()")
    assert (ref.defined_at, ref.line) == ("src/two.py", 7)


def test_a_mention_pattern_with_a_global_flag_is_a_config_error(tmp_path: Path) -> None:
    import pytest

    from irminsul.config import ConfigError

    (tmp_path / "irminsul.toml").write_text(
        '[[surface.rules]]\nkind = "flags"\nglobs = ["*.py"]\n'
        'pattern = "x"\nmention_pattern = "(?i)flag_[a-z]+"\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigError):
        load(tmp_path / "irminsul.toml")


def _paths(root: Path) -> list[str]:
    return sorted(name for category, name, _ in _found(root) if category == "unknown-path")


@pytest.mark.parametrize("in_git", [True, False])
def test_a_span_longer_than_a_file_name_may_be_names_no_file(tmp_path: Path, in_git: bool) -> None:
    long = f"src/{'a' * 300}/x.py"
    root = _repo(tmp_path, f"See `{long}`.")
    if in_git:
        git_init(root)

    assert _paths(root) == [long]


@pytest.mark.skipif(os.name == "nt", reason="chmod takes no read right away on Windows")
def test_a_folder_that_cannot_be_read_names_no_file(tmp_path: Path) -> None:
    root = _repo(tmp_path, "See `private/notes.toml`.")
    private = root / "private"
    private.mkdir()
    private.chmod(0)
    try:
        assert _paths(root) == ["private/notes.toml"]
    finally:
        private.chmod(0o755)


def test_a_renamed_file_named_in_a_span_is_a_hint(tmp_path: Path) -> None:
    root = _repo(tmp_path, "See `docs/old-name.md` and `src/old_name.py`, now renamed.")
    write(root, "docs/new-name.md", "x\n")
    write(root, "src/new_name.py", "x = 1\n")

    assert sorted(_found(root)) == [
        ("unknown-path", "docs/old-name.md", "warning"),
        ("unknown-path", "src/old_name.py", "warning"),
    ]
    finding = run_check(CodeReferencesCheck, root)[0]
    assert finding.code == "code-references/unknown-path"
    assert (
        finding.suggestion
        == "correct the path; in a git repository a file counts when git lists it or the source walk holds it, not for being on your disk"
    )


def test_a_reported_unknown_path_names_the_comment_that_waives_it(tmp_path: Path) -> None:
    root = _repo(tmp_path, "See `docs/old-name.md`, now renamed.")

    (finding,) = check_findings(root, "--only", "code-references")

    assert finding["answer"] == "line"
    assert finding["suggestion"] == (
        "correct the path; in a git repository a file counts when git lists it or the source walk holds it, not for being on your disk; an example path, such as a file a command would create, keeps a "
        "reasoned ignore comment on its line: "
        '`<!-- irminsul:ignore code-references/unknown-path reason="..." -->`'
    )


def test_a_summary_is_asked_only_the_certain_codes(tmp_path: Path) -> None:
    """A summary's line is frontmatter, where no ignore comment reaches, so a hint reported
    there would have no answer."""
    root = _repo(tmp_path, "Nothing to see.")
    write(
        root,
        "docs/guides/walkthrough.md",
        _summary_doc("walkthrough", "Runs `tool publish`, reads `TOOL_GONE` and `docs/gone.md`."),
    )

    findings = run_check(CodeReferencesCheck, root)

    assert [(f.code, (f.data or {})["name"]) for f in findings] == [
        ("code-references/unknown-command", "publish")
    ]


def test_a_span_naming_a_file_passes(tmp_path: Path) -> None:
    body = (
        "`src/cli.py`, `cli.py`, `src/pkg/links.py`, `pkg/links.py` and `links.py` are files; "
        "`../../src/cli.py`, `./notes/extra.md` and `../guides/other.md` reach one from here."
    )
    root = _repo(tmp_path, body)
    write(root, "src/pkg/links.py", "x = 1\n")
    write(root, "docs/components/notes/extra.md", "x\n")
    write(root, "docs/guides/other.md", "x\n")

    assert _paths(root) == []


def test_a_span_not_written_like_a_path_is_not_looked_up(tmp_path: Path) -> None:
    body = (
        "`graph.git`, `config.paths`, `a/b`, `docs/`, `*.md`, `docs/**/*.md`, "
        "`https://example.org/gone.md`, `two words.md`, `.gitignore`, `v1.2`, `src/gone.py#sym`, "
        "`src/gone.py:12` and `[gone](src/gone.py)` name no file."
    )

    assert _paths(_repo(tmp_path, body)) == []


def test_a_quoted_default_value_is_read_without_its_quotes(tmp_path: Path) -> None:
    body = '| `"docs/components/usage.md"` | `".cache/gone.json"` | `\'src/cli.py\'` |'

    assert _paths(_repo(tmp_path, body)) == [".cache/gone.json"]


def test_a_bare_name_is_judged_only_for_an_enabled_language(tmp_path: Path) -> None:
    root = _repo(tmp_path, "See `gone.py`, `gone.go` and `gone.toml`.")
    assert _paths(root) == ["gone.py", "gone.toml"]

    write_config(
        root,
        project_name="tool",
        source_roots=["src"],
        extra='[frameworks]\ncommand_names = ["tool"]\n[languages]\nenabled = ["go"]\n',
    )
    assert _paths(root) == ["gone.go", "gone.toml"]


def test_a_generated_file_git_ignores_is_not_named_by_its_copy_on_disk(tmp_path: Path) -> None:
    """A fresh clone has no such copy, so every machine reports the span as CI does."""
    root = _repo(tmp_path, "See `gen/openapi.json`, `src/_version.py` and `_version.py`.")
    write(root, ".gitignore", "gen/\nsrc/_version.py\n")
    git_init(root)
    commit_all(root)
    write(root, "gen/openapi.json", "{}\n")
    write(root, "src/_version.py", "x = 1\n")

    assert _paths(root) == ["_version.py", "gen/openapi.json", "src/_version.py"]


def test_a_new_file_the_change_adds_is_named(tmp_path: Path) -> None:
    root = _repo(tmp_path, "See `src/new_module.py`, `new_module.py` and `conf/new.toml`.")
    git_init(root)
    commit_all(root)
    write(root, "src/new_module.py", "x = 1\n")
    write(root, "conf/new.toml", "x = 1\n")

    assert _paths(root) == []


def test_without_git_the_disk_names_a_file(tmp_path: Path) -> None:
    root = _repo(tmp_path, "See `gen/openapi.json`, `openapi.json` and `gen/gone.json`.")
    write(root, ".gitignore", "gen/\n")
    write(root, "gen/openapi.json", "{}\n")

    assert _paths(root) == ["gen/gone.json"]


def test_a_project_an_enclosing_repository_ignores_is_read_from_disk(tmp_path: Path) -> None:
    write(tmp_path, ".gitignore", "/scratch/\n")
    git_init(tmp_path)
    root = _repo(
        tmp_path / "scratch",
        "See `docs/notes.md`, `../notes.md`, `notes.md` and `docs/gone.md`.",
    )
    write(root, "docs/notes.md", "x\n")

    assert _paths(root) == ["docs/gone.md"]


def test_a_sibling_repository_answers_for_a_project_git_does_not_hold(tmp_path: Path) -> None:
    """The project is read from disk, and a file the sibling ignores is still not there."""
    root = _repo(tmp_path / "docs-repo", "See `../code/README.md` and `../code/gen/api.json`.")
    write_config(root, project_name="tool", source_roots=["src", "../code/src"])
    code = tmp_path / "code"
    write(code, "README.md", "x\n")
    write(code, "src/core.py", "x = 1\n")
    write(code, ".gitignore", "gen/\n")
    git_init(code)
    commit_all(code)
    write(code, "gen/api.json", "{}\n")

    assert _paths(root) == ["../code/gen/api.json"]


def test_a_project_below_its_git_root_is_named_by_that_repositorys_listing(tmp_path: Path) -> None:
    root = _repo(
        tmp_path / "packages" / "tool",
        "See `src/cli.py`, `gen/api.json`, `../shared/notes.md` and `README.md`.",
    )
    write(tmp_path, ".gitignore", "gen/\n")
    write(tmp_path, "packages/shared/notes.md", "x\n")
    write(tmp_path, "README.md", "x\n")
    git_init(tmp_path)
    commit_all(tmp_path)
    write(root, "gen/api.json", "{}\n")

    assert _paths(root) == ["README.md", "gen/api.json"]


def test_an_absolute_path_on_disk_is_named_only_without_git(tmp_path: Path) -> None:
    installed = write(tmp_path, "etc/tool.conf", "x\n").as_posix()
    root = _repo(tmp_path / "r", f"See `{installed}`.")

    assert _paths(root) == []
    git_init(root)
    assert _paths(root) == [installed]


def test_an_absolute_path_to_a_listed_file_is_not_named(tmp_path: Path) -> None:
    listed = (tmp_path / "docs/components/usage.md").as_posix()
    root = _repo(tmp_path, f"See `{listed}`.")
    git_init(root)
    commit_all(root)

    assert _paths(root) == [listed]


def test_an_ignored_file_the_source_walk_holds_is_named(tmp_path: Path) -> None:
    root = _repo(tmp_path, "See `gen/api/client.py`, `client.py` and `gen/api/notes.md`.")
    write_config(root, project_name="tool", source_roots=["src", "gen/api"])
    write(root, ".gitignore", "/gen/\n")
    git_init(root)
    commit_all(root)
    write(root, "gen/api/client.py", "x = 1\n")
    write(root, "gen/notes.md", "x\n")

    assert _paths(root) == ["gen/api/notes.md"]


def test_a_deleted_file_is_not_named_while_the_index_still_holds_it(tmp_path: Path) -> None:
    root = _repo(tmp_path, "See `src/old.py`, `old.py` and `src/cli.py`.")
    write(root, "src/old.py", "x = 1\n")
    git_init(root)
    commit_all(root)
    (root / "src" / "old.py").unlink()

    assert _paths(root) == ["old.py", "src/old.py"]


def test_a_path_is_named_in_the_letter_case_git_lists(tmp_path: Path) -> None:
    """Windows and macOS open `docs/Components/usage.md`; Linux does not."""
    root = _repo(tmp_path, "See `docs/Components/usage.md`, `Usage.md` and `usage.md`.")
    git_init(root)
    commit_all(root)

    assert _paths(root) == ["Usage.md", "docs/Components/usage.md"]


def test_a_directory_with_a_dot_in_its_name_is_named_by_a_listed_file(tmp_path: Path) -> None:
    root = _repo(tmp_path, "See `docs/v1.2` and `docs/v1.3`.")
    write(root, "docs/v1.2/notes.md", "x\n")
    git_init(root)
    commit_all(root)
    (root / "docs" / "v1.3").mkdir()

    assert _paths(root) == ["docs/v1.3"]


def test_a_path_into_a_sibling_repository_is_asked_of_that_repository(tmp_path: Path) -> None:
    root = _repo(
        tmp_path / "docs-repo",
        "See `../code/README.md`, `../code/gen/api.json` and `../code/x.md`.",
    )
    write_config(root, project_name="tool", source_roots=["src", "../code/src"])
    git_init(root)
    commit_all(root)
    code = tmp_path / "code"
    write(code, "README.md", "x\n")
    write(code, "src/core.py", "x = 1\n")
    write(code, ".gitignore", "gen/\n")
    git_init(code)
    commit_all(code)
    write(code, "gen/api.json", "{}\n")

    assert _paths(root) == ["../code/gen/api.json", "../code/x.md"]


def test_a_sibling_repository_that_holds_a_test_root_alone_names_its_files(
    tmp_path: Path,
) -> None:
    root = _repo(
        tmp_path / "docs-repo",
        "See `../suite/README.md`, `../suite/gone.md`, `unit/test_core.py` and `test_core.py`.",
    )
    write_config(
        root, project_name="tool", source_roots=["src"], extra='test_roots = ["../suite/tests"]\n'
    )
    suite = tmp_path / "suite"
    write(suite, "README.md", "x\n")
    write(suite, "tests/unit/test_core.py", "x = 1\n")
    for repository in (root, suite):
        git_init(repository)
        commit_all(repository)

    assert _paths(root) == ["../suite/gone.md"]


def test_a_tree_without_git_is_walked_including_its_hidden_directories(tmp_path: Path) -> None:
    root = _repo(tmp_path, "See `.github/workflows/ci.yml` and `.github/workflows/gone.yml`.")
    write(root, ".github/workflows/ci.yml", "on: push\n")

    assert _paths(root) == [".github/workflows/gone.yml"]


def test_decision_records_and_rfcs_are_not_judged(tmp_path: Path) -> None:
    for layer in ("decisions", "rfcs"):
        root = _repo(tmp_path / layer, "It once lived in `docs/gone.md`.", layer=layer)
        assert _paths(root) == []


def test_a_fenced_block_is_not_judged_for_paths(tmp_path: Path) -> None:
    assert _paths(_repo(tmp_path, "```text\nsrc/gone.py\n```")) == []


def test_a_draft_is_not_asked_for_paths(tmp_path: Path) -> None:
    root = _repo(tmp_path, "See `src/gone.py`.")
    doc = root / "docs" / "components" / "usage.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace("status: stable", "status: draft"),
        encoding="utf-8",
    )

    assert _paths(root) == []


def test_a_readme_is_judged_for_paths(tmp_path: Path) -> None:
    root = _repo(tmp_path, "Nothing to see.")
    write(root, "README.md", "See `docs/gone.md` and `docs/components/usage.md`.\n")

    assert _paths(root) == ["docs/gone.md"]


def test_the_shared_ignore_comment_answers_an_unknown_path(tmp_path: Path) -> None:
    body = (
        "Run `tool check` to write `out/report.json`. "
        '<!-- irminsul:ignore code-references reason="a file the command creates" -->\n\n'
        "See also `out/other.json`."
    )
    root = _repo(tmp_path, body)

    findings = check_findings(root, "--only", "code-references")

    assert [(f["code"], f["line"]) for f in findings] == [("code-references/unknown-path", 11)]
    assert "out/other.json" in findings[0]["message"]


REPO_ROOT = Path(__file__).resolve().parents[1]
SHIPPED = REPO_ROOT / "src" / "irminsul"


def _shipped_strings(path: Path) -> list[tuple[int, str]]:
    """The strings a Python module ships, with an f-string's fields as `{}` placeholders."""
    import ast

    out: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.JoinedStr):
            parts = (v.value if isinstance(v, ast.Constant) else " {} " for v in node.values)
            out.append((node.lineno, "".join(str(p) for p in parts)))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            out.append((node.lineno, node.value))
    return out


def _command_mentions(text: str) -> list[str]:
    """`irminsul …` code spans, and a string that is itself a one-line command."""
    from irminsul.checks.code_spans import code_spans
    from irminsul.markdown_layout import layout_of

    mentions = [span.text for span in code_spans(layout_of(text))]
    line = text.strip()
    if line.startswith("irminsul ") and "\n" not in line and not line.endswith("."):
        mentions.append(line)
    return mentions


def _stale_mentions(sources: list[tuple[str, str]]) -> list[str]:
    from irminsul.checks.code_references import _problems
    from irminsul.code_references import CodeResolver

    resolver = CodeResolver(SourceTree(REPO_ROOT, load(REPO_ROOT / "irminsul.toml")))
    commands = {i for k in resolver.command_kinds for i in resolver.surfaces.get(k, {})}
    options = {
        i for k in resolver.mentions for i in resolver.surfaces.get(k, {}) if i.startswith("--")
    }
    return [
        f"{where}: {message}"
        for where, text in sources
        for mention in _command_mentions(text)
        for _, _, message in _problems(resolver, commands, options, mention)
    ]


def test_a_stale_command_in_shipped_text_is_caught() -> None:
    planted = [
        ("skill", "Run `irminsul context --bogus-flag` before editing."),
        ("orient", "irminsul gone-command <path>"),
        ("suggestion", "run `irminsul fix --only  {} ` and re-check"),
    ]

    stale = _stale_mentions(planted)

    assert any(line.startswith("skill") and "--bogus-flag" in line for line in stale), stale
    assert any(line.startswith("orient") and "gone-command" in line for line in stale), stale
    assert not any(line.startswith("suggestion") for line in stale), stale


def test_shipped_guidance_names_only_commands_and_options_that_exist() -> None:
    """The skill body, scaffolds, `orient`'s vocabulary, MCP tool descriptions and finding
    suggestions reach adopters, and no doc check reads them: they live in the package."""
    sources: list[tuple[str, str]] = []
    for path in sorted(SHIPPED.rglob("*.py")):
        rel = path.relative_to(REPO_ROOT).as_posix()
        sources.extend((f"{rel}:{line}", text) for line, text in _shipped_strings(path))
    for path in sorted(SHIPPED.rglob("*.j2")):
        sources.append((path.relative_to(REPO_ROOT).as_posix(), path.read_text(encoding="utf-8")))

    assert _stale_mentions(sources) == []


def test_a_code_name_inside_a_comment_is_still_checked(tmp_path: Path) -> None:
    root = _repo(tmp_path, "<!-- Run `tool check --gone` after the edit. -->")

    assert _found(root) == [("unknown-option", "--gone", "error")]


def test_a_code_name_inside_a_comment_block_that_wraps_is_one_span(tmp_path: Path) -> None:
    root = _repo(tmp_path, "Prose.\n\n<!--\nRun `tool\n   check --gone` here.\n-->\n")

    [finding] = pipeline.run_check(CodeReferencesCheck, load_graph(root))

    assert (finding.code, (finding.data or {})["name"]) == (
        "code-references/unknown-option",
        "--gone",
    )
    assert finding.line == line_of(root, "docs/components/usage.md", "Run `tool")


def test_a_command_across_two_lines_is_one_span(tmp_path: Path) -> None:
    root = _repo(tmp_path, "Run `tool check\n--gone` and then `tool check --strict`.")

    [finding] = pipeline.run_check(CodeReferencesCheck, load_graph(root))

    assert (finding.code, (finding.data or {})["name"]) == (
        "code-references/unknown-option",
        "--gone",
    )
    assert finding.line == line_of(root, "docs/components/usage.md", "Run `tool check")


def test_a_span_after_the_manifests_generated_region_keeps_its_line(tmp_path: Path) -> None:
    from irminsul.regen.agents_md import GENERATED_END, GENERATED_START

    root = _repo(tmp_path, "Nothing wrong.")
    manifest = write(
        root,
        "docs/AGENTS.md",
        f"# Manifest\n\n{GENERATED_START}\n| a | `tool check --inside` |\n{GENERATED_END}\n\n"
        "Curated, and `tool check --after`.\n",
    )

    findings = pipeline.run_check(CodeReferencesCheck, load_graph(root))

    assert [((f.data or {})["name"], f.line) for f in findings] == [
        ("--after", line_of(root, "docs/AGENTS.md", "Curated"))
    ]
    assert manifest.exists()


def test_names_in_the_indented_lines_of_a_comment_are_checked(tmp_path: Path) -> None:
    body = (
        "Prose.\n\n<!-- Guiding text, with `tool check --gone` on the first line.\n"
        "     Another line, `tool check --also-gone`.\n\n"
        "    A line that would be code in a document of its own, `tool check --third`.\n-->\n"
    )

    assert sorted(_found(_repo(tmp_path, body))) == [
        ("unknown-option", "--also-gone", "error"),
        ("unknown-option", "--gone", "error"),
        ("unknown-option", "--third", "error"),
    ]


def test_a_fenced_block_inside_a_comment_is_read_line_by_line(tmp_path: Path) -> None:
    body = "Prose.\n\n<!--\nRun it:\n\n```bash\ntool check --gone\n```\n-->\n"

    assert _found(_repo(tmp_path, body)) == [("unknown-option", "--gone", "error")]


def test_a_fenced_line_in_a_quote_is_the_code_line_itself(tmp_path: Path) -> None:
    body = "> ```bash\n> tool check --gone\n> ```\n"

    assert _found(_repo(tmp_path, body)) == [("unknown-option", "--gone", "error")]


def test_a_fenced_line_in_a_comment_in_a_quote_is_the_code_line_itself(tmp_path: Path) -> None:
    body = "> <!--\n> ```bash\n> tool check --gone\n> ```\n> -->\n"

    assert _found(_repo(tmp_path, body)) == [("unknown-option", "--gone", "error")]


def test_a_clone_in_an_ignored_folder_names_no_file(tmp_path: Path) -> None:
    """A fresh clone of the project has no such folder."""
    root = _repo(tmp_path, "See `third_party/lib/README.md`.")
    write(root, ".gitignore", "third_party/\n")
    git_init(root)
    commit_all(root)
    library = root / "third_party" / "lib"
    write(library, "README.md", "x\n")
    git_init(library)
    commit_all(library)

    assert _paths(root) == ["third_party/lib/README.md"]


def test_a_file_no_repository_holds_is_not_named_from_a_project_in_git(tmp_path: Path) -> None:
    """A fresh clone elsewhere has nothing beside it. A configured root that no repository
    holds is read from disk, for a file its walk leaves out too."""
    root = _repo(
        tmp_path / "r",
        "See `../outside.md`, `../../outside.md`, `../tools/gen.json`, "
        "`../code/.github/ci.yml` and `../checks/.github/ci.yml`.",
    )
    write_config(
        root,
        project_name="tool",
        source_roots=["src", "../code"],
        extra='test_roots = ["../checks"]\n',
    )
    write(tmp_path, "code/.github/ci.yml", "x\n")
    write(tmp_path, "checks/.github/ci.yml", "x\n")
    write(tmp_path, "outside.md", "x\n")
    write(tmp_path, "tools/gen.json", "{}\n")

    assert _paths(root) == ["../../outside.md"]
    git_init(root)
    commit_all(root)
    assert _paths(root) == ["../../outside.md", "../outside.md", "../tools/gen.json"]


def test_a_sibling_folder_in_another_letter_case_is_not_named(tmp_path: Path) -> None:
    root = _repo(tmp_path / "docs-repo", "See `../code/README.md` and `../CODE/README.md`.")
    write_config(root, project_name="tool", source_roots=["src", "../code/src"])
    git_init(root)
    commit_all(root)
    code = tmp_path / "code"
    write(code, "README.md", "x\n")
    write(code, "src/core.py", "x = 1\n")
    git_init(code)
    commit_all(code)

    assert _paths(root) == ["../CODE/README.md"]


@pytest.mark.parametrize(
    ("source_roots", "extra"),
    [
        pytest.param(["src", "../code/src"], "", id="source"),
        pytest.param(["src"], 'test_roots = ["../code/src"]\n', id="test"),
    ],
)
@pytest.mark.parametrize("link", ["code", "code/src"])
def test_a_configured_root_is_reached_through_the_link_the_config_spells(
    tmp_path: Path, link: str, source_roots: list[str], extra: str
) -> None:
    """A docs worktree reaches the checkout beside the main one through such a link."""
    root = _repo(
        tmp_path / "docs-repo",
        "See `../code/src/core.py`, `core.py`, `../code/src/data.json`, "
        "`../code/src/built.json` and `../CODE/src/core.py`.",
    )
    write_config(root, project_name="tool", source_roots=source_roots, extra=extra)
    git_init(root)
    commit_all(root)
    code = tmp_path / "elsewhere" / "code"
    write(code, ".gitignore", "built.json\n")
    write(code, "src/core.py", "x = 1\n")
    write(code, "src/data.json", "{}\n")
    git_init(code)
    commit_all(code)
    write(code, "src/built.json", "{}\n")
    link_folder(tmp_path / link, tmp_path / "elsewhere" / link)

    assert _paths(root) == ["../CODE/src/core.py", "../code/src/built.json"]


def test_a_sibling_repository_behind_a_link_lists_its_files_outside_the_configured_root(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path / "docs-repo", "See `../code/README.md` and `../code/gone.md`.")
    write_config(root, project_name="tool", source_roots=["src", "../code/src"])
    git_init(root)
    commit_all(root)
    code = tmp_path / "elsewhere"
    write(code, "README.md", "x\n")
    write(code, "src/core.py", "x = 1\n")
    git_init(code)
    commit_all(code)
    link_folder(tmp_path / "code", code)

    assert _paths(root) == ["../code/gone.md"]


@pytest.mark.parametrize("initialise_sibling", [False, True])
def test_a_repository_that_holds_no_configured_root_names_no_file(
    tmp_path: Path, initialise_sibling: bool
) -> None:
    """A fresh clone of the project has no checkout beside it."""
    root = _repo(tmp_path / "r", "See `../other/README.md`.")
    git_init(root)
    commit_all(root)
    write(tmp_path, "other/README.md", "x\n")
    if initialise_sibling:
        git_init(tmp_path / "other")
        commit_all(tmp_path / "other")

    assert _paths(root) == ["../other/README.md"]


def test_a_worktree_in_an_ignored_folder_does_not_name_the_checkout_around_it(
    tmp_path: Path,
) -> None:
    outer = _repo(tmp_path / "outer", "x")
    write(outer, ".gitignore", "worktrees/\n")
    git_init(outer)
    commit_all(outer)
    git(outer, "worktree", "add", "-q", "worktrees/one")
    root = outer / "worktrees" / "one"
    write(outer, "notes.md", "x\n")
    _repo(root, "See `../../notes.md`.")

    assert _paths(root) == ["../../notes.md"]


@pytest.mark.parametrize("own_repository", [False, True])
def test_a_sibling_folder_beside_an_ignored_project_is_read_from_disk(
    tmp_path: Path, own_repository: bool
) -> None:
    """The enclosing repository lists no file of the folder, as it lists none of the project.
    A file beside both is there only for a project git does not hold."""
    write(tmp_path, ".gitignore", "/scratch/\n")
    git_init(tmp_path)
    root = _repo(tmp_path / "scratch" / "docs", "See `../code/.github/ci.yml` and `../notes.md`.")
    write_config(root, project_name="tool", source_roots=["../code"])
    write(tmp_path, "scratch/code/.github/ci.yml", "x\n")
    write(tmp_path, "scratch/notes.md", "x\n")
    if own_repository:
        git_init(root)

    assert _paths(root) == (["../notes.md"] if own_repository else [])


@pytest.mark.parametrize("one_repository", [False, True])
def test_a_repository_answers_for_a_configured_root_it_ignores(
    tmp_path: Path, one_repository: bool
) -> None:
    root = _repo(
        tmp_path / "docs-repo",
        "See `../code/gen/openapi.json`, `openapi.json`, `../code/tests/test_x.py`, "
        "`test_x.py`, `../code/gen/client.py` and `client.py`.",
    )
    write_config(
        root,
        project_name="tool",
        source_roots=["src", "../code/src", "../code/gen"],
        extra='test_roots = ["../code/tests"]\nsource_includes = ["*.py"]\n',
    )
    code = tmp_path / "code"
    write(code, "src/core.py", "x = 1\n")
    write(code, ".gitignore", "gen/\ntests/\n")
    write(code, "gen/client.py", "x = 1\n")
    write(code, "gen/openapi.json", "{}\n")
    write(code, "tests/test_x.py", "x = 1\n")
    for repository in [tmp_path] if one_repository else [root, code]:
        git_init(repository)
        commit_all(repository)

    assert _paths(root) == [
        "../code/gen/openapi.json",
        "../code/tests/test_x.py",
        "openapi.json",
        "test_x.py",
    ]


def test_an_ignored_test_file_is_not_named_by_the_walk_of_the_test_roots(tmp_path: Path) -> None:
    root = _repo(tmp_path, "See `gen/tests/test_a.py`, `test_a.py` and `test_b.py`.")
    write_config(
        root, project_name="tool", source_roots=["src"], extra='test_roots = ["gen/tests"]\n'
    )
    write(root, ".gitignore", "/gen/\n")
    write(root, "gen/tests/test_b.py", "x = 1\n")
    git_init(root)
    commit_all(root)
    git(root, "add", "-f", "gen/tests/test_b.py")
    write(root, "gen/tests/test_a.py", "x = 1\n")

    assert _paths(root) == ["gen/tests/test_a.py", "test_a.py"]


def test_a_clone_that_holds_a_source_root_inside_the_project_names_only_walked_files(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path, "See `third_party/lib/src/a.py` and `third_party/lib/NOTES.md`.")
    write_config(root, project_name="tool", source_roots=["src", "third_party/lib/src"])
    write(root, ".gitignore", "third_party/\n")
    git_init(root)
    commit_all(root)
    library = root / "third_party" / "lib"
    write(library, "NOTES.md", "x\n")
    write(library, "src/a.py", "x = 1\n")
    git_init(library)
    commit_all(library)

    assert _paths(root) == ["third_party/lib/NOTES.md"]
