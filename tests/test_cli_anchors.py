"""Tests for the `irminsul anchors` report output formats."""

from __future__ import annotations

import json
import os
import re
import shlex
from pathlib import Path

import pytest
from typer.testing import CliRunner

from irminsul.anchors import parse_anchors, with_pins_of
from irminsul.cli import app

from .conftest import (
    anchor_repo,
    check_findings,
    cli_output,
    commit_all,
    findings_of,
    git_init,
    invoke,
    invoke_json,
    load_graph,
    write,
    write_config,
)

runner = CliRunner()


def test_anchors_report_plain(tmp_path: Path) -> None:
    repo = anchor_repo(tmp_path)
    result = runner.invoke(app, ["anchors", "--path", str(repo)])
    assert result.exit_code == 0, result.output
    assert "1 anchor finding(s)" in result.output


def test_anchors_report_json(tmp_path: Path) -> None:
    repo = anchor_repo(tmp_path)
    result = runner.invoke(app, ["anchors", "--format", "json", "--path", str(repo)])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["version"] == 1
    assert len(data["findings"]) == 1
    finding = data["findings"][0]
    assert finding["check"] == "claim-anchor"
    assert finding["severity"] == "info"
    assert data["summary"] == {"errors": 0, "warnings": 0, "info": 1}


def _two_doc_repo(tmp_path: Path) -> Path:
    repo = anchor_repo(tmp_path)
    (repo / "src" / "other.py").write_text("def beta():\n    return 1\n", encoding="utf-8")
    (repo / "docs" / "components" / "d.md").write_text(
        "---\nid: d\ntitle: D\nstatus: stable\n"
        "describes: [src/other.py]\n---\n\n# D\n\nBeta does a thing.\n"
        "<!-- anchor: src/other.py#beta @sha256:0000deadbeef -->\n",
        encoding="utf-8",
    )
    doc = repo / "docs" / "components" / "c.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace(
            "<!-- anchor: src/mod.py#alpha -->",
            "<!-- anchor: src/mod.py#alpha @sha256:0000deadbeef -->",
        ),
        encoding="utf-8",
    )
    return repo


def _pins(repo: Path) -> dict[str, str]:
    import re

    return {
        name: re.search(
            r"sha256:([0-9a-f]+)", (repo / "docs" / "components" / name).read_text("utf-8")
        ).group(1)
        for name in ("c.md", "d.md")
    }


def test_re_pin_without_a_doc_is_refused(tmp_path: Path) -> None:
    """One command used to stamp every drift signal in the repository."""
    repo = _two_doc_repo(tmp_path)
    before = _pins(repo)

    result = runner.invoke(app, ["anchors", "--re-pin", "--path", str(repo)])

    assert result.exit_code == 2
    assert "--doc" in result.output
    assert _pins(repo) == before


def test_re_pin_writes_only_the_named_doc(tmp_path: Path) -> None:
    repo = _two_doc_repo(tmp_path)
    before = _pins(repo)

    result = runner.invoke(
        app, ["anchors", "--re-pin", "--doc", "docs/components/c.md", "--path", str(repo)]
    )
    assert result.exit_code == 0, result.output

    after = _pins(repo)
    assert after["c.md"] != before["c.md"]
    assert after["d.md"] == before["d.md"], "re-pinned a doc the caller did not name"


def test_re_pin_takes_a_doc_id(tmp_path: Path) -> None:
    repo = _two_doc_repo(tmp_path)
    before = _pins(repo)

    result = runner.invoke(app, ["anchors", "--re-pin", "--doc", "c", "--path", str(repo)])
    assert result.exit_code == 0, result.output

    after = _pins(repo)
    assert after["c.md"] != before["c.md"]
    assert after["d.md"] == before["d.md"]


@pytest.mark.parametrize("mode", ["--re-pin", "--suggest"])
def test_a_doc_that_matches_nothing_is_refused(tmp_path: Path, mode: str) -> None:
    """An empty answer to a mistyped --doc read as "nothing to do"."""
    repo = _two_doc_repo(tmp_path)
    before = _pins(repo)

    result = runner.invoke(app, ["anchors", mode, "--doc", "no-such-doc", "--path", str(repo)])

    assert result.exit_code == 2
    assert "no doc with id or path no-such-doc" in result.output
    assert _pins(repo) == before


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("---\nid: [c\n---\n\n# C\n", "its frontmatter does not parse"),
        ("# C\n\nNo block.\n", "it has no frontmatter"),
    ],
)
def test_a_doc_the_graph_refused_is_said_to_be_not_loaded(
    tmp_path: Path, text: str, said: str
) -> None:
    """`no doc with id or path` sent the reader of a file that exists to look for a typo."""
    repo = _two_doc_repo(tmp_path)
    write(repo, "docs/components/c.md", text)

    result = runner.invoke(
        app, ["anchors", "--re-pin", "--doc", "docs/components/c.md", "--path", str(repo)]
    )

    assert result.exit_code == 2
    output = cli_output(result)
    assert f"docs/components/c.md is not loaded: {said}" in output
    assert "no doc with id or path" not in output


def test_re_pin_all_writes_every_doc(tmp_path: Path) -> None:
    repo = _two_doc_repo(tmp_path)
    before = _pins(repo)

    result = runner.invoke(app, ["anchors", "--re-pin", "--all", "--path", str(repo)])
    assert result.exit_code == 0, result.output

    after = _pins(repo)
    assert after["c.md"] != before["c.md"] and after["d.md"] != before["d.md"]


def test_repin_never_leaves_a_doc_truncated(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """A write that fails mid-sweep leaves the doc exactly as it was, and is reported
    rather than escaping as a traceback."""
    repo = anchor_repo(tmp_path)
    doc = repo / "docs" / "components" / "c.md"
    (repo / "src" / "mod.py").write_text("def alpha():\n    return 2\n", encoding="utf-8")
    before = doc.read_text(encoding="utf-8")

    real_replace = os.replace

    def _boom(src, dst):  # type: ignore[no-untyped-def]
        if str(dst).endswith("c.md"):
            raise OSError("disk full")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", _boom)

    result = runner.invoke(app, ["anchors", "--re-pin", "--all", "--path", str(repo)])

    assert result.exit_code == 2
    assert doc.read_text(encoding="utf-8") == before, "the doc was left damaged"
    assert "could not re-pin" in cli_output(result)


def _drifted_claim_repo(tmp_path: Path) -> Path:
    """A foundation claim whose evidence was committed after the doc."""
    repo = tmp_path / "claims"
    (repo / "src").mkdir(parents=True)
    write_config(repo, project_name="claims", source_roots=["src"], enabled=["claim-provenance"])
    (repo / "src" / "mod.py").write_text("def alpha():\n    return 1\n", encoding="utf-8")
    (repo / "src" / "util.py").write_text("LIMIT = 1\n", encoding="utf-8")
    doc = repo / "docs" / "foundation" / "rules.md"
    doc.parent.mkdir(parents=True)
    doc.write_text(
        "---\nid: rules\ntitle: Rules\nstatus: stable\ndescribes: []\nclaims:\n"
        "  - id: alpha-works\n    state: implemented\n    kind: invariant\n"
        "    claim: Alpha returns a number.\n    evidence:\n"
        "      - src/mod.py\n      - src/util.py\n---\n\n# Rules\n\n"
        "Alpha returns a number. <!-- claim:alpha-works -->\n",
        encoding="utf-8",
    )

    git_init(repo)
    commit_all(repo, "seed", when="2024-01-01T00:00:00Z")
    (repo / "src" / "mod.py").write_text("def alpha():\n    return 2\n", encoding="utf-8")
    commit_all(repo, "alpha returns two", when="2024-02-01T00:00:00Z")
    return repo


def _drift(repo: Path) -> list[str]:
    result = runner.invoke(app, ["check", "--format", "json", "--path", str(repo)])
    findings = json.loads(result.stdout)["findings"]
    return [f["message"] for f in findings if f["code"] == "claim-provenance/evidence-drift"]


def test_re_pin_pins_a_claims_evidence_as_reread(tmp_path: Path) -> None:
    from irminsul.anchors import file_pin

    repo = _drifted_claim_repo(tmp_path)
    doc = repo / "docs" / "foundation" / "rules.md"
    before = doc.read_text(encoding="utf-8")
    assert _drift(repo) == [
        "claim 'alpha-works' cites evidence changed after the doc: 'src/mod.py'"
    ]

    result = runner.invoke(app, ["anchors", "--re-pin", "--doc", "rules", "--path", str(repo)])
    assert result.exit_code == 0, result.output
    assert "2 claim evidence pin(s)" in result.output

    pins = (
        "    pinned:\n"
        f"      src/mod.py: {file_pin(repo / 'src' / 'mod.py')}\n"
        f"      src/util.py: {file_pin(repo / 'src' / 'util.py')}\n"
    )
    expected = before.replace("      - src/util.py\n", "      - src/util.py\n" + pins)
    assert doc.read_text(encoding="utf-8") == expected
    assert _drift(repo) == []

    again = runner.invoke(app, ["anchors", "--re-pin", "--doc", "rules", "--path", str(repo)])
    assert "0 claim evidence pin(s)" in again.output
    assert doc.read_text(encoding="utf-8") == expected
    commit_all(repo, "re-pin", when="2024-02-15T00:00:00Z", paths=["docs/foundation/rules.md"])

    (repo / "src" / "mod.py").write_text(
        "def alpha():  # a comment\n    return 2\n", encoding="utf-8"
    )
    commit_all(repo, "comment alpha", when="2024-03-01T00:00:00Z", paths=["src/mod.py"])
    assert _drift(repo) == [], "a comment-only commit re-asked a re-read claim"

    (repo / "src" / "util.py").write_text("LIMIT = 2\n", encoding="utf-8")
    commit_all(repo, "raise the limit", when="2024-03-02T00:00:00Z", paths=["src/util.py"])
    assert _drift(repo) == [
        "claim 'alpha-works' cites evidence changed after the doc and since it was pinned: "
        "'src/util.py'"
    ]


def test_what_a_re_pin_writes_is_what_giving_its_pins_to_the_old_text_writes(
    tmp_path: Path,
) -> None:
    """The doc holds what a re-pin rewrites besides a pin: a marker spaced its own way, one
    shown in a fence and one in a code span, which it leaves, one inside the frontmatter,
    which it pins, and a claim with no pin in frontmatter the YAML writer changes. A second
    run finds a marker respaced by hand whose pin is current, and gives it its form back."""
    repo = _drifted_claim_repo(tmp_path)
    doc = repo / "docs" / "foundation" / "rules.md"
    before = (
        doc.read_text(encoding="utf-8").replace(
            "title: Rules\n",
            "title:    Rules\nsummary: 'Shown as <!-- anchor: src/mod.py#alpha -->' \n",
        )
        + "\n<!--anchor:src/mod.py#alpha-->\n\n`<!-- anchor: src/mod.py#alpha -->`\n\n"
        "```markdown\n<!-- anchor: src/mod.py#alpha -->\n```\n"
    )
    doc.write_text(before, encoding="utf-8", newline="\n")

    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "rules")

    after = doc.read_text(encoding="utf-8")
    assert code == 0, output
    assert after != before
    assert "\n`<!-- anchor: src/mod.py#alpha -->`\n" in after
    assert "```markdown\n<!-- anchor: src/mod.py#alpha -->\n```\n" in after
    assert "Shown as <!-- anchor: src/mod.py#alpha @sha256:" in after
    assert with_pins_of(before, after) == after
    reworded = after.replace("Alpha returns", "Alpha gives")
    assert with_pins_of(before, reworded) != reworded

    respaced = after.replace(
        "\n<!-- anchor: src/mod.py#alpha @", "\n<!--anchor:src/mod.py#alpha   @"
    )
    assert respaced != after
    doc.write_text(respaced, encoding="utf-8", newline="\n")
    code, output = invoke(repo, "anchors", "--re-pin", "--doc", "rules")

    assert code == 0, output
    assert doc.read_text(encoding="utf-8") == after
    assert with_pins_of(respaced, after) == after


def test_a_stale_pin_is_dropped_by_re_pin(tmp_path: Path) -> None:
    repo = _drifted_claim_repo(tmp_path)
    doc = repo / "docs" / "foundation" / "rules.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace(
            "      - src/util.py\n",
            "      - src/util.py\n    pinned:\n      src/gone.py: sha256:0\n",
        ),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["anchors", "--re-pin", "--doc", "rules", "--path", str(repo)])
    assert result.exit_code == 0, result.output
    assert "claim alpha-works: src/gone.py (dropped)" in result.output
    assert "src/gone.py" not in doc.read_text(encoding="utf-8")
    assert "src/util.py: sha256:" in doc.read_text(encoding="utf-8")


def test_anchors_report_keeps_an_anchor_an_ignore_comment_names(tmp_path: Path) -> None:
    """The report is `claim-anchor`'s findings as `irminsul check` reports them. Each of its
    hints is answered by a re-pin or a fix, so a comment on an anchor's line waives nothing
    and the report still lists the anchor."""
    repo = anchor_repo(tmp_path)
    doc = repo / "docs" / "components" / "c.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace(
            "<!-- anchor:",
            '<!-- irminsul:ignore claim-anchor/unpinned reason="pinned at release" -->\n'
            "<!-- anchor:",
        ),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["anchors", "--format", "json", "--path", str(repo)])

    assert result.exit_code == 0, result.output
    assert [found["code"] for found in json.loads(result.output)["findings"]] == [
        "claim-anchor/unpinned"
    ]


_RULES_DOC = (
    "---\nid: rules\ntitle: Rules\nstatus: stable\ndescribes: []\nclaims:\n"
    "  - id: alpha-works\n    state: implemented\n    kind: invariant\n"
    "    claim: Alpha returns a number.\n    evidence:\n"
    "      - src/mod.py\n      - src/util.py\n    pinned:\n"
    "      src/mod.py: sha256:0000\n      src/util.py: sha256:0000\n"
    "  - id: beta-works\n    state: implemented\n    kind: invariant\n"
    "    claim: Beta returns a number.\n    evidence:\n"
    "      - src/other.py\n    pinned:\n      src/other.py: sha256:0000\n"
    "---\n\n# Rules\n\n"
    "Alpha returns a number. <!-- claim:alpha-works -->\n"
    "<!-- anchor: src/mod.py#alpha @sha256:0000deadbeef -->\n\n"
    "Beta returns a number. <!-- claim:beta-works -->\n"
    "<!-- anchor: src/other.py#beta @sha256:0000deadbeef -->\n"
)


def _selector_repo(tmp_path: Path, *, newline: str = "\n") -> Path:
    """One doc with two claims and two anchors, every pin stale."""
    repo = tmp_path / "selectors"
    write_config(repo, project_name="selectors", source_roots=["src"])
    write(repo, "src/mod.py", "def alpha():\n    return 1\n")
    write(repo, "src/util.py", "LIMIT = 1\n")
    write(repo, "src/other.py", "def beta():\n    return 1\n")
    doc = repo / "docs" / "foundation" / "rules.md"
    doc.parent.mkdir(parents=True)
    doc.write_bytes(_RULES_DOC.replace("\n", newline).encode("utf-8"))
    return repo


def _selector_pins(repo: Path) -> dict[str, str]:
    """Every pin in the doc, named as a re-pin names the pin it moves."""
    node = load_graph(repo).nodes["rules"]
    pins = {
        f"claim {claim.id}: {path}": pin
        for claim in node.frontmatter.claims
        for path, pin in claim.pinned.items()
    }
    pins.update({f"anchor {a.target}": a.pinned or "" for a in parse_anchors(node.body)})
    return pins


def _moved(before: dict[str, str], after: dict[str, str]) -> set[str]:
    assert before.keys() == after.keys()
    return {name for name in before if before[name] != after[name]}


def _re_pin(repo: Path, *selectors: str) -> tuple[int, str]:
    return invoke(repo, "anchors", "--re-pin", "--doc", "rules", *selectors)


def test_re_pin_claim_moves_only_that_claims_pins(tmp_path: Path) -> None:
    repo = _selector_repo(tmp_path)
    before = _selector_pins(repo)

    code, output = _re_pin(repo, "--claim", "alpha-works")

    assert code == 0, output
    assert _moved(before, _selector_pins(repo)) == {
        "claim alpha-works: src/mod.py",
        "claim alpha-works: src/util.py",
    }


def test_re_pin_evidence_narrows_a_claim_to_one_file(tmp_path: Path) -> None:
    repo = _selector_repo(tmp_path)
    before = _selector_pins(repo)

    code, output = _re_pin(repo, "--claim", "alpha-works", "--evidence", "src/util.py")

    assert code == 0, output
    assert _moved(before, _selector_pins(repo)) == {"claim alpha-works: src/util.py"}


def test_re_pin_anchor_moves_only_that_anchor(tmp_path: Path) -> None:
    repo = _selector_repo(tmp_path)
    before = _selector_pins(repo)

    code, output = _re_pin(repo, "--anchor", "src/mod.py#alpha")

    assert code == 0, output
    assert _moved(before, _selector_pins(repo)) == {"anchor src/mod.py#alpha"}


def test_re_pin_takes_a_claim_and_an_anchor_together(tmp_path: Path) -> None:
    repo = _selector_repo(tmp_path)
    before = _selector_pins(repo)

    code, output = _re_pin(repo, "--claim", "beta-works", "--anchor", "src/mod.py#alpha")

    assert code == 0, output
    assert _moved(before, _selector_pins(repo)) == {
        "claim beta-works: src/other.py",
        "anchor src/mod.py#alpha",
    }


def test_re_pin_with_no_selector_names_every_pin_it_moved(tmp_path: Path) -> None:
    repo = _selector_repo(tmp_path)
    before = _selector_pins(repo)

    code, output = _re_pin(repo)

    assert code == 0, output
    assert _moved(before, _selector_pins(repo)) == set(before)
    lines = [line.strip() for line in output.splitlines()]
    assert "docs/foundation/rules.md" in lines
    for name in before:
        assert name in lines
    assert "re-pinned 2 anchor(s), 3 claim evidence pin(s)" in lines


@pytest.mark.parametrize(
    ("selectors", "message"),
    [
        (["--claim", "gamma"], "no claim with id gamma"),
        (["--claim", "alpha-works", "--claim", "gamma"], "no claim with id gamma"),
        (["--anchor", "src/mod.py#gamma"], "no anchor src/mod.py#gamma"),
        (["--anchor", "src/mod.py#alpha", "--anchor", "src/mod.py"], "no anchor src/mod.py "),
        (
            ["--claim", "alpha-works", "--evidence", "src/other.py"],
            "no selected claim cites src/other.py",
        ),
    ],
)
def test_a_selector_that_names_nothing_in_the_doc_writes_nothing(
    tmp_path: Path, selectors: list[str], message: str
) -> None:
    repo = _selector_repo(tmp_path)
    doc = repo / "docs" / "foundation" / "rules.md"
    before = doc.read_bytes()

    code, output = _re_pin(repo, *selectors)

    assert code == 2
    assert message in output
    assert doc.read_bytes() == before


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--re-pin", "--all", "--claim", "alpha-works"], "inside one doc"),
        (["--re-pin", "--all", "--anchor", "src/mod.py#alpha"], "inside one doc"),
        (["--re-pin", "--doc", "rules", "--evidence", "src/mod.py"], "name it with --claim"),
        (["--suggest", "--doc", "rules", "--claim", "alpha-works"], "narrow --re-pin"),
        (["--doc", "rules", "--anchor", "src/mod.py#alpha"], "narrow --re-pin"),
    ],
)
def test_a_selector_needs_re_pin_its_doc_and_for_evidence_its_claim(
    tmp_path: Path, args: list[str], message: str
) -> None:
    repo = _selector_repo(tmp_path)
    doc = repo / "docs" / "foundation" / "rules.md"
    before = doc.read_bytes()

    code, output = invoke(repo, "anchors", *args)

    assert code == 2
    assert message in output
    assert doc.read_bytes() == before


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_re_pin_keeps_the_docs_line_endings(tmp_path: Path, newline: str) -> None:
    repo = _selector_repo(tmp_path, newline=newline)
    doc = repo / "docs" / "foundation" / "rules.md"
    before = doc.read_bytes()

    code, output = _re_pin(repo)

    assert code == 0, output
    after = doc.read_bytes()
    assert after != before
    assert after.count(b"\r\n") == (after.count(b"\n") if newline == "\r\n" else 0)


def _run_suggested(repo: Path, suggestion: str) -> int:
    """Run the `irminsul ...` command a suggestion prints in a code span."""
    match = re.search(r"`irminsul ([^`]+)`", suggestion)
    assert match is not None, suggestion
    code, _ = invoke(repo, *shlex.split(match.group(1)))
    return code


def _anchor_findings(repo: Path) -> list[dict[str, str]]:
    _, output = invoke(repo, "anchors", "--format", "json")
    findings: list[dict[str, str]] = json.loads(output)["findings"]
    return findings


def test_the_evidence_drift_suggestion_re_pins_only_the_claim_it_reports(tmp_path: Path) -> None:
    repo = _drifted_claim_repo(tmp_path)
    (finding,) = [f for f in check_findings(repo) if f["code"] == "claim-provenance/evidence-drift"]

    assert (
        "`irminsul anchors --re-pin --doc docs/foundation/rules.md --claim alpha-works "
        "--evidence src/mod.py`"
    ) in (finding["suggestion"])
    assert _run_suggested(repo, finding["suggestion"]) == 0
    assert _drift(repo) == []


def _claim_pins(repo: Path) -> dict[str, str]:
    (claim,) = load_graph(repo).nodes["rules"].frontmatter.claims
    return dict(claim.pinned)


def _two_evidence_repo(tmp_path: Path, *, util_after_doc: bool) -> Path:
    """A claim pinned to both its evidence files, then both files changed: `src/util.py`
    before the doc's last commit, or after it with `util_after_doc`, and `src/mod.py` after."""
    from irminsul.anchors import file_pin

    repo = _drifted_claim_repo(tmp_path)
    doc = repo / "docs" / "foundation" / "rules.md"
    write(repo, "src/mod.py", "def alpha():\n    return 1\n")
    pins = (
        "    pinned:\n"
        f"      src/mod.py: {file_pin(repo / 'src' / 'mod.py')}\n"
        f"      src/util.py: {file_pin(repo / 'src' / 'util.py')}\n"
    )
    text = doc.read_text(encoding="utf-8")
    doc.write_text(
        text.replace("      - src/util.py\n", "      - src/util.py\n" + pins), encoding="utf-8"
    )
    commit_all(repo, "pin both", when="2024-03-01T00:00:00Z")
    util_at = "2024-03-20T00:00:00Z" if util_after_doc else "2024-03-02T00:00:00Z"
    write(repo, "src/util.py", "LIMIT = 2\n")
    commit_all(repo, "raise the limit", when=util_at, paths=["src/util.py"])
    doc.write_text(doc.read_text(encoding="utf-8") + "\nAnd more.\n", encoding="utf-8")
    commit_all(repo, "a doc edit", when="2024-03-10T00:00:00Z", paths=["docs/foundation/rules.md"])
    write(repo, "src/mod.py", "def alpha():\n    return 3\n")
    commit_all(repo, "alpha returns three", when="2024-04-01T00:00:00Z", paths=["src/mod.py"])
    return repo


def test_the_evidence_drift_suggestion_re_pins_only_the_evidence_it_names(
    tmp_path: Path,
) -> None:
    """A pin of the claim's other evidence that no longer matches, but changed before the
    doc did, is not reported, so the re-pin the finding suggests leaves it alone."""
    repo = _two_evidence_repo(tmp_path, util_after_doc=False)
    before = _claim_pins(repo)
    (finding,) = [f for f in check_findings(repo) if f["code"] == "claim-provenance/evidence-drift"]

    assert finding["message"] == (
        "claim 'alpha-works' cites evidence changed after the doc and since it was pinned: "
        "'src/mod.py'"
    )
    assert (
        "`irminsul anchors --re-pin --doc docs/foundation/rules.md --claim alpha-works "
        "--evidence src/mod.py`"
    ) in finding["suggestion"]
    assert _run_suggested(repo, finding["suggestion"]) == 0
    after = _claim_pins(repo)
    assert after["src/mod.py"] != before["src/mod.py"]
    assert after["src/util.py"] == before["src/util.py"]


def test_evidence_drift_names_every_evidence_file_that_drifted(tmp_path: Path) -> None:
    repo = _two_evidence_repo(tmp_path, util_after_doc=True)
    (finding,) = [f for f in check_findings(repo) if f["code"] == "claim-provenance/evidence-drift"]

    assert finding["message"] == (
        "claim 'alpha-works' cites evidence changed after the doc and since they were pinned: "
        "'src/mod.py', 'src/util.py'"
    )
    assert (
        "--claim alpha-works --evidence src/mod.py --evidence src/util.py`"
        in (finding["suggestion"])
    )
    assert _run_suggested(repo, finding["suggestion"]) == 0
    assert _drift(repo) == []


@pytest.mark.parametrize("drifted", [False, True])
def test_the_claim_anchor_suggestion_re_pins_only_the_anchor_it_reports(
    tmp_path: Path, drifted: bool
) -> None:
    repo = anchor_repo(tmp_path)
    doc = repo / "docs" / "components" / "c.md"
    if drifted:
        doc.write_text(
            doc.read_text(encoding="utf-8").replace(
                "#alpha -->", "#alpha @sha256:0000deadbeef -->"
            ),
            encoding="utf-8",
        )
    (finding,) = _anchor_findings(repo)

    assert (
        "`irminsul anchors --re-pin --doc docs/components/c.md --anchor src/mod.py#alpha`"
        in (finding["suggestion"])
    )
    assert _run_suggested(repo, finding["suggestion"]) == 0
    assert _anchor_findings(repo) == []


def test_the_claim_anchor_suggestion_runs_as_printed_for_a_key_with_a_quoted_segment(
    tmp_path: Path,
) -> None:
    """A shell takes the quotes of `tool."a.b"` away, so the command quotes the target it
    names, and read as a shell reads it, it pins that anchor."""
    repo = anchor_repo(tmp_path)
    write(repo, "src/conf.toml", '[tool]\n"a.b" = 1\n')
    doc = repo / "docs" / "components" / "c.md"
    doc.write_text(
        doc.read_text(encoding="utf-8").replace(
            "src/mod.py#alpha -->", 'src/conf.toml#tool."a.b" -->'
        ),
        encoding="utf-8",
    )
    (finding,) = _anchor_findings(repo)

    assert finding["code"] == "claim-anchor/unpinned"
    assert _run_suggested(repo, finding["suggestion"]) == 0
    assert _anchor_findings(repo) == []


def test_the_claim_anchor_suggestion_runs_as_printed_for_a_doc_whose_path_has_a_space(
    tmp_path: Path,
) -> None:
    """The doc's path is a word of the command as its target is, and is quoted as one."""
    repo = anchor_repo(tmp_path)
    (repo / "docs" / "components" / "c.md").rename(repo / "docs" / "components" / "c d.md")
    (finding,) = _anchor_findings(repo)

    assert '--doc "docs/components/c d.md" --anchor src/mod.py#alpha`' in finding["suggestion"]
    assert _run_suggested(repo, finding["suggestion"]) == 0
    assert _anchor_findings(repo) == []


def _stale(repo: Path, *args: str) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = invoke_json(repo, "anchors", "--stale", *args)["stale"]
    return rows


def _line_of(repo: Path, rel: str, text: str) -> int:
    """The 1-based line of `rel` holding `text`."""
    lines = (repo / rel).read_text(encoding="utf-8").splitlines()
    return next(number for number, line in enumerate(lines, start=1) if text in line)


_LOANS_DOC = "docs/components/loans.md"


def _component_claim_repo(tmp_path: Path, *, marker: bool = True) -> Path:
    """A component doc whose claim pins `src/loans/policy.py`, which changed after the pin,
    and the doc committed after that change."""
    from irminsul.anchors import file_pin

    repo = tmp_path / "loans"
    write_config(repo, project_name="loans", source_roots=["src"])
    write(repo, "src/loans/policy.py", "def cap():\n    return 100\n")
    declared = " <!-- claim:loans-are-capped -->" if marker else ""
    write(
        repo,
        _LOANS_DOC,
        "---\nid: loans\ntitle: Loans\nstatus: stable\ndescribes: [src/loans/policy.py]\n"
        "claims:\n  - id: loans-are-capped\n    state: implemented\n    kind: invariant\n"
        "    claim: A loan is capped.\n    evidence:\n      - src/loans/policy.py\n"
        f"    pinned:\n      src/loans/policy.py: {file_pin(repo / 'src/loans/policy.py')}\n"
        f"---\n\n# Loans\n\nA loan is capped.{declared}\n",
    )
    git_init(repo)
    commit_all(repo, "seed", when="2024-01-01T00:00:00Z")
    write(repo, "src/loans/policy.py", "def cap():\n    return 200\n")
    commit_all(repo, "raise the cap", when="2024-02-01T00:00:00Z")
    doc = repo / _LOANS_DOC
    doc.write_text(doc.read_text(encoding="utf-8") + "\nA loan is listed.\n", encoding="utf-8")
    commit_all(repo, "a doc edit", when="2024-03-01T00:00:00Z")
    return repo


def test_stale_lists_a_component_claims_changed_evidence(tmp_path: Path) -> None:
    """Scenario: a component claim's evidence changed, with the doc committed after it, which
    no check reports."""
    from irminsul.anchors import file_pin

    repo = _component_claim_repo(tmp_path)
    assert findings_of(repo, "claim-provenance/evidence-drift") == []

    code, output = invoke(repo, "anchors", "--stale")

    assert code == 0, output
    assert "--claim loans-are-capped --evidence src/loans/policy.py" in output
    assert output.splitlines()[-1] == "1 stale pin(s), 0 reported by a check"
    (row,) = _stale(repo)
    assert row["re_pin"] == (
        f"irminsul anchors --re-pin --doc {_LOANS_DOC} --claim loans-are-capped "
        "--evidence src/loans/policy.py"
    )
    assert row["reported_by"] is None
    assert row["line"] == _line_of(repo, _LOANS_DOC, "<!-- claim:loans-are-capped -->")
    assert row["current"] == file_pin(repo / "src/loans/policy.py")


def test_a_claim_no_paragraph_declares_is_listed_at_line_1(tmp_path: Path) -> None:
    repo = _component_claim_repo(tmp_path, marker=False)

    (row,) = _stale(repo)

    assert row["line"] == 1


def test_stale_lists_nothing_when_every_pin_matches(tmp_path: Path) -> None:
    """Scenario: every pin matches. The re-pin and the listing read a pin the same way, so
    nothing a re-pin just wrote is stale."""
    repo = _selector_repo(tmp_path)
    assert len(_stale(repo)) == 5
    code, output = _re_pin(repo)
    assert code == 0, output

    code, output = invoke(repo, "anchors", "--stale")

    assert code == 0, output
    assert output.splitlines() == ["0 stale pin(s), 0 reported by a check"]
    assert invoke_json(repo, "anchors", "--stale") == {"version": 1, "stale": []}


@pytest.mark.parametrize("action", ["--re-pin", "--suggest"])
def test_stale_with_another_action_exits_2_and_writes_nothing(tmp_path: Path, action: str) -> None:
    """Scenario: two actions in one run."""
    repo = _selector_repo(tmp_path)
    doc = repo / "docs" / "foundation" / "rules.md"
    before = doc.read_bytes()

    code, output = invoke(repo, "anchors", "--stale", action, "--doc", "rules")

    assert code == 2
    assert "--stale" in output
    assert doc.read_bytes() == before


def test_stale_lists_a_changed_anchor_with_its_finding(tmp_path: Path) -> None:
    from irminsul.anchors import Anchor, resolve

    repo = _two_doc_repo(tmp_path)
    current = resolve(repo, Anchor(0, "", "src/mod.py", "alpha", None)).current

    rows = _stale(repo)

    assert [(row["doc"], row["target"]) for row in rows] == [
        ("docs/components/c.md", "src/mod.py#alpha"),
        ("docs/components/d.md", "src/other.py#beta"),
    ]
    assert rows[0] == {
        "doc": "docs/components/c.md",
        "line": _line_of(repo, "docs/components/c.md", "<!-- anchor: src/mod.py#alpha"),
        "kind": "anchor",
        "target": "src/mod.py#alpha",
        "claim": None,
        "pinned": "sha256:0000deadbeef",
        "current": f"sha256:{current}",
        "reported_by": "claim-anchor/pinned-drift",
        "re_pin": (
            "irminsul anchors --re-pin --doc docs/components/c.md --anchor 'src/mod.py#alpha'"
        ),
    }
    code, _ = invoke(repo, *shlex.split(str(rows[0]["re_pin"]))[1:])
    assert code == 0
    assert [row["target"] for row in _stale(repo)] == ["src/other.py#beta"]


def test_anchors_that_share_a_target_are_each_listed_with_one_re_pin(tmp_path: Path) -> None:
    """Two paragraphs of one doc anchor the same definition: the listing shows both, their
    command is the same, and running it re-pins both, since `--anchor` names a target."""
    repo = _two_doc_repo(tmp_path)
    doc = repo / "docs" / "components" / "d.md"
    doc.write_text(
        doc.read_text(encoding="utf-8")
        + "\nBeta also does another thing.\n"
        + "<!-- anchor: src/other.py#beta @sha256:0000deadbeef -->\n",
        encoding="utf-8",
    )

    rows = _stale(repo, "--doc", "d")

    assert [(row["target"], row["line"]) for row in rows] == [
        ("src/other.py#beta", _line_of(repo, "docs/components/d.md", "<!-- anchor:")),
        ("src/other.py#beta", len(doc.read_text(encoding="utf-8").splitlines())),
    ]
    assert rows[0]["re_pin"] == rows[1]["re_pin"]
    code, _ = invoke(repo, *shlex.split(str(rows[0]["re_pin"]))[1:])
    assert code == 0
    assert _stale(repo, "--doc", "d") == []


def test_only_the_evidence_a_drift_finding_names_is_reported_by_it(tmp_path: Path) -> None:
    """Both of a claim's pins are stale, and `evidence-drift` names only the file that changed
    after the doc, so only that row is reported by it."""
    repo = _two_evidence_repo(tmp_path, util_after_doc=False)
    marker = _line_of(repo, "docs/foundation/rules.md", "<!-- claim:alpha-works -->")

    rows = _stale(repo)

    assert [(r["kind"], r["claim"], r["target"], r["reported_by"], r["line"]) for r in rows] == [
        ("claim-evidence", "alpha-works", "src/mod.py", "claim-provenance/evidence-drift", marker),
        ("claim-evidence", "alpha-works", "src/util.py", None, marker),
    ]
    assert rows[1]["re_pin"] == (
        "irminsul anchors --re-pin --doc docs/foundation/rules.md --claim alpha-works "
        "--evidence src/util.py"
    )


@pytest.mark.parametrize("doc", ["d", "docs/components/d.md"])
def test_stale_doc_lists_one_doc_by_id_or_path(tmp_path: Path, doc: str) -> None:
    repo = _two_doc_repo(tmp_path)

    rows = _stale(repo, "--doc", doc)

    assert [(row["doc"], row["target"]) for row in rows] == [
        ("docs/components/d.md", "src/other.py#beta")
    ]


def test_stale_json_has_a_version_and_one_row_per_pin(tmp_path: Path) -> None:
    repo = _selector_repo(tmp_path)

    report = invoke_json(repo, "anchors", "--stale")

    assert set(report) == {"version", "stale"} and report["version"] == 1
    assert [list(row) for row in report["stale"]] == [
        [
            "doc",
            "line",
            "kind",
            "target",
            "claim",
            "pinned",
            "current",
            "reported_by",
            "re_pin",
        ]
    ] * 5
    assert sorted((row["kind"], row["claim"], row["target"]) for row in report["stale"]) == [
        ("anchor", None, "src/mod.py#alpha"),
        ("anchor", None, "src/other.py#beta"),
        ("claim-evidence", "alpha-works", "src/mod.py"),
        ("claim-evidence", "alpha-works", "src/util.py"),
        ("claim-evidence", "beta-works", "src/other.py"),
    ]


def test_every_evidence_file_a_drift_finding_names_is_reported_by_it(tmp_path: Path) -> None:
    repo = _two_evidence_repo(tmp_path, util_after_doc=True)

    rows = _stale(repo)

    assert [(row["target"], row["reported_by"]) for row in rows] == [
        ("src/mod.py", "claim-provenance/evidence-drift"),
        ("src/util.py", "claim-provenance/evidence-drift"),
    ]


def test_reported_by_names_only_a_finding_of_an_enabled_check(tmp_path: Path) -> None:
    """With `claim-provenance` off, `check` reports no `evidence-drift`, so no row says one."""
    repo = _two_evidence_repo(tmp_path, util_after_doc=True)
    write_config(repo, project_name="claims", source_roots=["src"], enabled=["claim-anchor"])
    assert findings_of(repo, "claim-provenance/evidence-drift") == []

    rows = _stale(repo)

    assert [(row["target"], row["reported_by"]) for row in rows] == [
        ("src/mod.py", None),
        ("src/util.py", None),
    ]


def test_a_drafts_stale_pins_are_listed_and_reported_by_nothing(tmp_path: Path) -> None:
    """A draft is excused `evidence-drift`, so `check` reports none about it and no row says
    one, while its stale pins are listed all the same."""
    repo = _two_evidence_repo(tmp_path, util_after_doc=True)
    doc = repo / "docs" / "foundation" / "rules.md"
    text = doc.read_text(encoding="utf-8")
    assert text.count("status: stable") == 1
    doc.write_text(text.replace("status: stable", "status: draft"), encoding="utf-8")
    commit_all(
        repo,
        "the doc is a draft",
        when="2024-03-11T00:00:00Z",
        paths=["docs/foundation/rules.md"],
    )
    assert findings_of(repo, "claim-provenance/evidence-drift") == []

    rows = _stale(repo)

    assert [(row["target"], row["reported_by"]) for row in rows] == [
        ("src/mod.py", None),
        ("src/util.py", None),
    ]


def test_an_anchor_whose_target_no_longer_resolves_is_not_listed(tmp_path: Path) -> None:
    """A renamed symbol or a removed file is `claim-anchor`'s certain finding, not a stale pin."""
    repo = _two_doc_repo(tmp_path)
    write(repo, "src/other.py", "def gamma():\n    return 1\n")
    (repo / "src" / "mod.py").unlink()

    assert _stale(repo) == []
    assert {f["code"] for f in _anchor_findings(repo)} == {
        "claim-anchor/missing-file",
        "claim-anchor/missing-symbol",
    }


def test_the_re_pin_of_a_row_runs_as_printed_when_a_path_holds_a_space(tmp_path: Path) -> None:
    repo = tmp_path / "spaces"
    write_config(repo, project_name="spaces", source_roots=["src"])
    write(repo, "src/my file.py", "LIMIT = 1\n")
    write(
        repo,
        "docs/components/limits.md",
        "---\nid: limits\ntitle: Limits\nstatus: stable\ndescribes: [src/my file.py]\n"
        "claims:\n  - id: limit-is-one\n    state: implemented\n    kind: invariant\n"
        "    claim: The limit is one.\n    evidence:\n      - src/my file.py\n"
        "    pinned:\n      src/my file.py: sha256:0000\n"
        "---\n\n# Limits\n\nThe limit is one. <!-- claim:limit-is-one -->\n",
    )
    (row,) = _stale(repo)

    code, output = invoke(repo, *shlex.split(str(row["re_pin"]))[1:])

    assert code == 0, output
    assert "claim limit-is-one: src/my file.py" in output
    assert _stale(repo) == []
