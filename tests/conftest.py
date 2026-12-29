"""Shared pytest fixtures and the helpers every test module builds its repositories with."""

from __future__ import annotations

import datetime as _dt
import json
import os
import shutil
import stat
import subprocess
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from git import Repo
from typer.testing import CliRunner

from irminsul.change.gate import gate_run
from irminsul.checks.base import Check, Finding
from irminsul.cli import app
from irminsul.config import find_config, load
from irminsul.docgraph import DocGraph, build_graph

# What CI exports and the CLI reads, removed once for the whole run so that every test, and
# every subprocess one starts, sees the same environment on a laptop as on a runner: a base
# ref picks the change baseline, the step summary is a file the CLI appends to,
# `GITHUB_ACTIONS`, `FORCE_COLOR`, `PY_COLORS` and `TTY_COMPATIBLE` make typer and rich style
# help and usage errors with ANSI codes, and `COLUMNS` and `TERMINAL_WIDTH` move where they
# wrap. Typer reads its variables when it first renders, which is after this runs.
for _variable in (
    "IRMINSUL_BASE_REF",
    "GITHUB_BASE_REF",
    "GITHUB_STEP_SUMMARY",
    "GITHUB_ACTIONS",
    "FORCE_COLOR",
    "PY_COLORS",
    "TTY_COMPATIBLE",
    "COLUMNS",
    "TERMINAL_WIDTH",
):
    os.environ.pop(_variable, None)

FIXTURE_REPOS_DIR = Path(__file__).parent / "fixtures" / "repos"

# A fixture's test that imports the fixture's own package, which exists only inside the
# fixture, so collecting it here would fail at the import. `test_seeded_rot.py` runs it
# against the fixture's code instead.
collect_ignore = ["fixtures/repos/seeded-rot/tests/test_loans.py"]

_GIT_IDENTITY = (
    "-c",
    "user.name=T",
    "-c",
    "user.email=t@example.com",
    "-c",
    "commit.gpgsign=false",
)


def write(root: Path, rel: str, text: str) -> Path:
    """Write `text` to `root/rel`, creating the parent directories, and return the path."""
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def replace_text(root: Path, rel: str, old: str, new: str) -> None:
    """Replace the one occurrence of `old` in `root/rel` with `new`, leaving every other byte.

    Text that is absent or repeated fails here, so an edit a test names cannot change nothing
    or more than it says. The file is read and written as bytes because a fixture is copied
    with its own line endings, which a text-mode write would turn into the platform's.
    """
    path = root / rel
    text = path.read_bytes().decode("utf-8")
    count = text.count(old)
    assert count == 1, f"{rel} holds {old!r} {count} times, not once"
    path.write_bytes(text.replace(old, new).encode("utf-8"))


def line_of(root: Path, rel: str, needle: str) -> int:
    """The 1-based line of `root/rel` that first holds `needle`; text that is absent fails here."""
    lines = (root / rel).read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines, start=1):
        if needle in line:
            return number
    raise AssertionError(f"{rel} holds no line with {needle!r}")


def config_toml(
    *,
    project_name: str = "r",
    source_roots: Sequence[str] = (),
    enabled: Sequence[str] | None = None,
    extra: str = "",
) -> str:
    """An `irminsul.toml` body: the `[paths]` table, `[checks] enabled` when given, then `extra`."""
    text = (
        f'project_name = "{project_name}"\n[paths]\ndocs_root = "docs"\n'
        f"source_roots = {json.dumps(list(source_roots))}\n"
    )
    if enabled is not None:
        text += f"[checks]\nenabled = {json.dumps(list(enabled))}\n"
    return text + extra


def write_config(root: Path, **kwargs: Any) -> Path:
    """Write `config_toml(**kwargs)` as `root/irminsul.toml`."""
    return write(root, "irminsul.toml", config_toml(**kwargs))


def write_doc(
    repo: Path,
    rel: str,
    *,
    doc_id: str,
    body: str,
    status: str = "stable",
    frontmatter_extra: Sequence[str] | None = None,
) -> Path:
    """Write a doc with the common frontmatter; `frontmatter_extra` lines follow `describes: []`."""
    return write(
        repo,
        rel,
        "\n".join(
            [
                "---",
                f"id: {doc_id}",
                f"title: {doc_id}",
                f"status: {status}",
                "describes: []",
                *(frontmatter_extra or []),
                "---",
                "",
                f"# {doc_id}",
                "",
                body,
            ]
        ),
    )


def write_record(root: Path, doc_id: str, *entries: str, status: str = "stable") -> None:
    """Write a decision record that lists `entries` under `governs:`."""
    write_doc(
        root,
        f"docs/decisions/{doc_id}.md",
        doc_id=doc_id,
        body="## Decision\n\nIt is so.\n",
        status=status,
        frontmatter_extra=["governs:", *(f"  - '{entry}'" for entry in entries)],
    )


def file_bytes(root: Path) -> dict[str, bytes]:
    """The bytes of every file under `root`, by path, to compare a run's before with its after."""
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def git(root: Path, *args: str, when: _dt.datetime | str | None = None) -> str:
    """Run `git -C root <args>` under a fixed identity and return its stripped stdout.

    `when` dates the author and committer of any commit the command makes: an ISO-8601
    string or a datetime. A failure raises with git's stderr, which a bare
    `CalledProcessError` would hide.
    """
    env = None
    if when is not None:
        stamp = when if isinstance(when, str) else when.isoformat()
        env = {**os.environ, "GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}
    proc = subprocess.run(
        ["git", "-C", str(root), *_GIT_IDENTITY, *args],
        capture_output=True,
        text=True,
        env=env,
    )
    if proc.returncode:
        raise AssertionError(f"git {' '.join(args)} failed in {root}:\n{proc.stderr}")
    return proc.stdout.strip()


def git_init(root: Path, *, branch: str | None = None) -> None:
    """`git init` at `root`, creating the directory first; `branch` names the initial branch."""
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q", *(["-b", branch] if branch else []))


def remove_git_dir(root: Path) -> None:
    """Delete `root/.git` without an external `rm`, which Windows lacks outside a Bash shell.

    Git marks its object files read-only, which `shutil.rmtree` on Windows cannot unlink
    without clearing the bit.
    """

    def _clear_readonly(func, path, _exc):  # type: ignore[no-untyped-def]
        Path(path).chmod(stat.S_IWRITE)
        func(path)

    shutil.rmtree(root / ".git", onexc=_clear_readonly)


def link_folder(link: Path, target: Path) -> None:
    """Make `link` lead to the folder `target`: a symlink, or on Windows, where one may need a
    privilege, a junction. Where neither can be made the test is skipped."""
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        made = (
            os.name == "nt"
            and not subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True
            ).returncode
        )
        if not made:
            pytest.skip(f"no link to a folder can be made: {exc}")


def commit_all(
    root: Path,
    message: str = "seed",
    *,
    when: _dt.datetime | str | None = None,
    paths: Sequence[str] = (),
) -> str:
    """Stage `paths` (everything by default), commit, and return the new HEAD sha."""
    git(root, "add", *(paths or ["-A"]))
    git(root, "commit", "-qm", message, when=when)
    return git(root, "rev-parse", "HEAD")


def commit_file(
    root: Path, rel: str, text: str, message: str, *, when: _dt.datetime | str | None = None
) -> str:
    """Write one file and commit just it, returning the new HEAD sha."""
    write(root, rel, text)
    return commit_all(root, message, when=when, paths=[rel])


def load_graph(repo: Path, **kwargs: Any) -> DocGraph:
    """The doc graph of the repository at `repo`, built from its own `irminsul.toml`."""
    return build_graph(repo, load(find_config(repo)), **kwargs)


def run_check(check: Callable[[], Check], repo: Path, **graph_kwargs: Any) -> list[Finding]:
    """Run one check class over the repository at `repo` and return its findings."""
    return check().run(load_graph(repo, **graph_kwargs))


def check_fixes(check: Callable[[], Check], repo: Path) -> list[Any]:
    """The fixes one check offers for its own findings in the repository at `repo`."""
    graph = load_graph(repo)
    instance: Any = check()
    return list(instance.fixes(instance.run(graph), graph))


def gate_codes(repo: Path) -> set[str]:
    """What the change-lifecycle gates block on, which is `gate_run`'s configured run."""
    return {f.code for f in gate_run(load_graph(repo)).run.findings}


_runner = CliRunner()


def invoke(root: Path, *args: str) -> tuple[int, str]:
    """Run `irminsul <args> --path root` and return the exit code and everything it printed."""
    result = _runner.invoke(app, [*args, "--path", str(root)])
    return result.exit_code, result.output


def legend_lines(output: str) -> list[str]:
    """The lines under `markers:`, one for each marker the output explains."""
    lines = output.splitlines()
    return lines[lines.index("markers:") + 1 :]


def invoke_json(root: Path, *args: str) -> Any:
    """What `irminsul <args> --format json` prints for the repository at `root`, parsed. The exit
    code is not read: a run that reports findings exits non-zero and still prints its report."""
    _, output = invoke(root, *args, "--format", "json")
    return json.loads(output)


def check_findings(root: Path, *args: str) -> list[dict[str, Any]]:
    """The findings `irminsul check --format json <args>` reports for the repository at `root`."""
    _, output = invoke(root, "check", "--format", "json", *args)
    return json.loads(output)["findings"]


def check_codes(root: Path, *args: str) -> list[str]:
    """The sorted finding codes `irminsul check <args>` reports for the repository at `root`."""
    return sorted(f["code"] for f in check_findings(root, *args))


def findings_of(root: Path, code: str, *args: str) -> list[dict[str, Any]]:
    """The findings with `code` that `irminsul check --format json <args>` reports. A finding a
    trailer accepts is still reported, at info, so a test that wants it gone checks severity."""
    return [f for f in check_findings(root, *args) if f["code"] == code]


def severities_of(root: Path, code: str, *args: str) -> list[str]:
    """The severity of each finding with `code` that `irminsul check --format json <args>`
    reports, in the order the run gives them."""
    return [f["severity"] for f in findings_of(root, code, *args)]


DECISIONS_INDEX = "---\nid: decisions\ntitle: D\nstatus: stable\n---\n\n# D\n"


def component_doc(slug: str, *describes: str) -> str:
    """A stable component doc that claims each path in `describes`."""
    claims = "\n".join(f'  - "{d}"' for d in describes)
    return (
        f'---\nid: {slug}\ntitle: "{slug.title()}"\nstatus: stable\n'
        f"describes:\n{claims}\n---\n\n# {slug.title()}\n\nIt does arithmetic.\n"
    )


def implemented_rfc(
    slug: str = "0001-x",
    *,
    body: str | None = None,
    anchor_pin: str | None = None,
    claim_pin: str | None = None,
) -> str:
    """An implemented RFC whose text differs from every other slug's, long enough that git
    still reads a rename that changes its `id:` line as one.

    With `anchor_pin` it ends in an anchor on `src/a.py#run` pinned to that hash, and with
    `claim_pin` it declares a claim whose `pinned` map holds that hash for `src/a.py`.
    """
    claim = (
        "claims:\n  - id: runs\n    state: implemented\n    kind: invariant\n"
        "    claim: A runs.\n    evidence:\n      - src/a.py\n"
        f"    pinned:\n      src/a.py: sha256:{claim_pin}\n"
        if claim_pin is not None
        else ""
    )
    anchor = (
        f"\n<!-- anchor: src/a.py#run @sha256:{anchor_pin} -->\n" if anchor_pin is not None else ""
    )
    return (
        f"---\nid: {slug}\ntitle: X\nstatus: stable\nsummary: A test doc.\n"
        f"rfc_state: implemented\nresolved_by: docs/decisions/INDEX.md\n{claim}---\n\n# X\n\n"
        f"{body or f'Proposal {slug}.'}\n\n"
        "The proposal is long enough that git still sees one file after a few words\n"
        "change: every other sentence here stays exactly as it was written, so a rename\n"
        "of the file is detected as a rename and not as a deletion beside an addition.\n"
        f"{anchor}"
    )


def reviewed(code: str, path: str, subject: str | None = None, reason: str = "re-read") -> str:
    """The `Irminsul-Reviewed` trailer line that acknowledges one finding, for a commit message:
    `commit_all(root, f"msg\\n\\n{reviewed(...)}")`."""
    subject_part = f" {subject}" if subject is not None else ""
    return f'Irminsul-Reviewed: {code} {path}{subject_part} reason="{reason}"'


def anchor_repo(tmp_path: Path) -> Path:
    """A repository whose one doc anchors a sentence to `src/mod.py#alpha`, unpinned."""
    repo = tmp_path / "anchors"
    write_config(repo, project_name="anchors", source_roots=["src"])
    write(repo, "src/mod.py", "def alpha():\n    return 1\n")
    write(
        repo,
        "docs/components/c.md",
        "---\nid: c\ntitle: C\nstatus: stable\n"
        "describes: [src/mod.py]\n---\n\n# C\n\nAlpha does a thing.\n"
        "<!-- anchor: src/mod.py#alpha -->\n",
    )
    return repo


def set_rfc_tasks(root: Path, rfc_id: str, *items: str) -> None:
    """Replace what stands under the line `## Tasks` of `docs/rfcs/<rfc_id>.md`, up to the
    next heading of that level or the end of the file, with `items`, one per line.

    The file keeps its own line endings.
    """
    path = root / "docs" / "rfcs" / f"{rfc_id}.md"
    text = path.read_bytes().decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(newline)
    start = lines.index("## Tasks") + 1
    end = next((at for at in range(start, len(lines)) if lines[at].startswith("## ")), len(lines))
    lines[start:end] = ["", *items, ""]
    path.write_bytes(newline.join(lines).encode("utf-8"))


def by_doc(findings: Sequence[Finding], doc_id: str) -> list[Finding]:
    """The findings reported on one doc."""
    return [finding for finding in findings if finding.doc_id == doc_id]


@contextmanager
def open_repo(root: Path) -> Iterator[Repo]:
    """A `git.Repo` handle that is always released.

    A handle a test forgets keeps a git process and its pipes alive until the garbage
    collector reaches it, and the collection that reaches it is usually the `gc.collect()`
    inside some *later* `Repo.close()`. The ResourceWarning then surfaces during an
    unrelated test, which `filterwarnings = ["error"]` fails. Coverage shifts collection
    timing, which is why the symptom only appeared under `--cov`.
    """
    repo = Repo(root)
    try:
        yield repo
    finally:
        repo.close()


def seed_repo(root: Path, message: str = "seed", *, when: _dt.datetime | str | None = None) -> str:
    """Init a git repo at `root`, commit everything already in it, and return the sha.

    Returns the sha rather than a handle, so there is nothing for a caller to leak.
    Reach for `open_repo` when a test needs the repo afterwards.
    """
    git_init(root)
    return commit_all(root, message, when=when)


@pytest.fixture
def fixture_repo(tmp_path: Path) -> Callable[[str], Path]:
    """Copy a fixture repo into `tmp_path` and return the destination root.

    Tests can mutate the copy freely without polluting the source tree.
    """

    def _copy(name: str) -> Path:
        src = FIXTURE_REPOS_DIR / name
        if not src.exists():
            raise FileNotFoundError(f"unknown fixture repo: {name} (looked in {src})")
        dst = tmp_path / name
        shutil.copytree(src, dst)
        return dst

    return _copy


@pytest.fixture
def aged_deprecated_repo(tmp_path: Path) -> Path:
    """A git repo whose one deprecated doc was committed in 2020, so it is past the
    stale-reaper threshold: a time finding on any day the tests run."""
    root = tmp_path / "aged"
    write(
        root,
        "docs/components/widget.md",
        "---\nid: widget\ntitle: Widget\nstatus: deprecated\n---\n\n# Widget\n",
    )
    write(
        root,
        "irminsul.toml",
        'project_name = "aged"\n[paths]\ndocs_root = "docs"\nsource_roots = []\n'
        '[checks]\nenabled = ["frontmatter", "stale-reaper"]\n',
    )
    seed_repo(root, "init", when="2020-01-01T12:00:00")
    return root


def answer_violations(findings: Sequence[Finding], graph: DocGraph) -> list[str]:
    """The findings that break their code's declared answer: one of a code declared `line`
    with no line an ignore comment can cover, and one of a code declared `trailer` with no
    subject for a trailer to name."""
    from irminsul.checks.base import AnswerKind
    from irminsul.checks.ignore_comments import coverable_lines
    from irminsul.checks.pipeline import answer_of

    out: list[str] = []
    for finding in findings:
        kind = answer_of(finding.code).kind
        where = f"{finding.path.as_posix() if finding.path else '<repo>'}:{finding.line}"
        if kind is AnswerKind.line:
            lines = coverable_lines(graph).get(finding.path) if finding.path else None
            if finding.line is None or not lines or finding.line not in lines:
                out.append(f"{finding.code} at {where}: no line an ignore comment covers")
        elif kind is AnswerKind.trailer and not finding.subject:
            out.append(f"{finding.code} at {where}: no subject for a trailer to name")
    return out


_answer_violations: list[str] = []


def take_answer_violations() -> list[str]:
    """What the guard recorded since the test began, which it then no longer fails on."""
    taken = list(_answer_violations)
    _answer_violations.clear()
    return taken


@pytest.fixture(scope="session", autouse=True)
def _guard_declared_answers() -> Iterator[None]:
    """Records every finding that breaks its code's declared answer on its way to a report.

    Every surface reports through `pipeline.finish`, and every caller looks it up on the
    module, so wrapping it there sees the CLI, `context --after-edit`, the MCP server and the
    change gates alike. It records rather than raises, because `invoke` turns an exception
    into an exit code a test may not read.
    """
    from irminsul.checks import pipeline

    finish = pipeline.finish

    def guarded(findings: list[Finding], graph: DocGraph, **kwargs: Any) -> list[Finding]:
        _answer_violations.extend(answer_violations(findings, graph))
        return finish(findings, graph, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(pipeline, "finish", guarded)
        yield


@pytest.fixture(autouse=True)
def _fail_on_answer_violations() -> Iterator[None]:
    _answer_violations.clear()
    yield
    found = take_answer_violations()
    if found:
        pytest.fail("findings broke their code's declared answer:\n" + "\n".join(found))


def cli_output(result: object) -> str:
    """Everything a CLI invocation printed, on either stream.

    Click 8.1 merged stderr into `stdout` for the test runner and 8.2 separated them, so
    a test that asserts on an error message has to read both or it passes on one Click
    and fails on the next.
    """
    out = getattr(result, "output", "") or ""
    try:
        err = result.stderr or ""  # type: ignore[attr-defined]
    except ValueError:
        err = ""  # Click 8.1 with mix_stderr=True: already part of `output`.
    return out if err in out else out + err
