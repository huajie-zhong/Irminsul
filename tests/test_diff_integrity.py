"""Tests for the diff-integrity pass that runs under `check --diff`."""

from __future__ import annotations

import datetime as _dt
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from irminsul.cli import app

from .conftest import (
    check_codes,
    check_findings,
    commit_all,
    config_toml,
    findings_of,
    git,
    git_init,
    implemented_rfc,
    invoke,
    load_graph,
    reviewed,
    severities_of,
    write,
    write_config,
)

runner = CliRunner()

_AT = _dt.datetime(2024, 1, 1, tzinfo=_dt.UTC)

_RFC = (
    "---\nid: 0001-x\ntitle: X\nstatus: stable\nsummary: A test doc.\n"
    "rfc_state: implemented\nresolved_by: docs/decisions/INDEX.md\n---\n\n# X\n\nProposal.\n"
)
_ADR = (
    "---\nid: 0001-choice\ntitle: Choice\nstatus: stable\nsummary: A test doc.\n---\n\n# Choice\n\n"
    "## Status\n\nAccepted.\n\n## Decision\n\nUse A.\n\n## Consequences\n\nFine.\n"
)


def _repo(root: Path) -> Path:
    git_init(root)
    write_config(root, enabled=["frontmatter"])
    write(
        root,
        "docs/decisions/INDEX.md",
        "---\nid: decisions\ntitle: D\nstatus: stable\nsummary: A test doc.\n---\n\n# D\n",
    )
    return root


def test_a_growing_baseline_is_an_error(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    entry = {"check": "links", "path": "docs/a.md", "message": "broken", "fingerprint": "x"}
    write(root, ".irminsul-baseline.json", json.dumps({"version": 1, "findings": [entry]}))
    base = commit_all(root, "baseline")
    grown = [entry, {**entry, "message": "also broken"}]
    write(root, ".irminsul-baseline.json", json.dumps({"version": 1, "findings": grown}))
    commit_all(root, "grow baseline")

    assert "diff-integrity/baseline-grew" in check_codes(root, "--diff", base)


_DEBT = {"check": "links", "path": "docs/a.md", "message": "broken", "fingerprint": "x"}
_MORE_DEBT = {**_DEBT, "message": "also broken"}
_GREW = "diff-integrity/baseline-grew"


def _baseline(root: Path, *entries: dict[str, str], path: str = ".irminsul-baseline.json") -> None:
    write(root, path, json.dumps({"version": 1, "findings": list(entries)}))


def _before_irminsul(root: Path) -> str:
    git_init(root)
    write(root, "README.md", "# r\n")
    return commit_all(root, "before irminsul")


def test_adopting_irminsul_with_a_baseline_is_not_growth(tmp_path: Path) -> None:
    """A repository with no config and no baseline has no ratchet to hold, so the baseline
    its adopting change records is a first one rather than a bigger one."""
    base = _before_irminsul(tmp_path)
    _repo(tmp_path)
    _baseline(tmp_path, _DEBT, _MORE_DEBT)
    commit_all(tmp_path, "adopt irminsul, recording the debt already there")

    assert _GREW not in check_codes(tmp_path, "--diff", base)


def test_the_change_after_adoption_may_shrink_the_baseline(tmp_path: Path) -> None:
    _before_irminsul(tmp_path)
    _repo(tmp_path)
    _baseline(tmp_path, _DEBT, _MORE_DEBT)
    adopted = commit_all(tmp_path, "adopt")
    _baseline(tmp_path, _DEBT)
    commit_all(tmp_path, "pay some debt down")

    assert _GREW not in check_codes(tmp_path, "--diff", adopted)


def test_the_change_after_adoption_may_not_grow_the_baseline(tmp_path: Path) -> None:
    _before_irminsul(tmp_path)
    _repo(tmp_path)
    _baseline(tmp_path, _DEBT)
    adopted = commit_all(tmp_path, "adopt")
    _baseline(tmp_path, _DEBT, _MORE_DEBT)
    commit_all(tmp_path, "record new debt")

    assert _GREW in check_codes(tmp_path, "--diff", adopted)


def test_recreating_the_config_in_one_change_does_not_reset_the_ratchet(tmp_path: Path) -> None:
    _repo(tmp_path)
    _baseline(tmp_path, _DEBT)
    base = commit_all(tmp_path, "adopted")
    config = (tmp_path / "irminsul.toml").read_text(encoding="utf-8")
    write(tmp_path, "irminsul.toml", config.replace('"r"', '"renamed"'))
    _baseline(tmp_path, _DEBT, _MORE_DEBT)
    commit_all(tmp_path, "rewrite the config and the baseline together")

    assert _GREW in check_codes(tmp_path, "--diff", base)


def test_dropping_the_config_first_does_not_reset_the_ratchet(tmp_path: Path) -> None:
    """A run with no config still honours the baseline at its default path, so a base that
    holds one is an adopter however its config came to be missing."""
    _repo(tmp_path)
    _baseline(tmp_path, _DEBT)
    commit_all(tmp_path, "adopted")
    config = (tmp_path / "irminsul.toml").read_text(encoding="utf-8")
    (tmp_path / "irminsul.toml").unlink()
    without_config = commit_all(tmp_path, "drop the config, keep the baseline")
    write(tmp_path, "irminsul.toml", config)
    _baseline(tmp_path, _DEBT, _MORE_DEBT)
    commit_all(tmp_path, "bring the config back with a bigger baseline")

    assert _GREW in check_codes(tmp_path, "--diff", without_config)


def test_pointing_a_returning_config_at_a_new_baseline_file_is_still_growth(
    tmp_path: Path,
) -> None:
    _repo(tmp_path)
    _baseline(tmp_path, _DEBT)
    commit_all(tmp_path, "adopted")
    config = (tmp_path / "irminsul.toml").read_text(encoding="utf-8")
    (tmp_path / "irminsul.toml").unlink()
    without_config = commit_all(tmp_path, "drop the config, keep the baseline")
    write(
        tmp_path, "irminsul.toml", config.replace("[paths]\n", '[paths]\nbaseline = "debt.json"\n')
    )
    _baseline(tmp_path, _DEBT, _MORE_DEBT, path="debt.json")
    commit_all(tmp_path, "bring the config back, pointed at a new baseline file")

    assert _GREW in check_codes(tmp_path, "--diff", without_config)


def test_recreating_a_deleted_baseline_is_growth(tmp_path: Path) -> None:
    """An adopter's first baseline is created once; one recorded later hides findings the
    gate was already reporting."""
    _repo(tmp_path)
    base = commit_all(tmp_path, "adopted with no baseline")
    _baseline(tmp_path, _DEBT)
    commit_all(tmp_path, "record debt after the fact")

    assert _GREW in check_codes(tmp_path, "--diff", base)


def _grown_baseline_repo(root: Path) -> str:
    _repo(root)
    _baseline(root, _DEBT)
    base = commit_all(root, "adopted")
    _baseline(root, _DEBT, _MORE_DEBT)
    return base


def test_a_trailer_naming_the_baseline_clears_its_growth(tmp_path: Path) -> None:
    base = _grown_baseline_repo(tmp_path)
    commit_all(
        tmp_path,
        "re-create the baseline, and say why the findings wait\n\n"
        + reviewed(_GREW, ".irminsul-baseline.json", reason="the upgrade's new rules wait"),
    )

    assert severities_of(tmp_path, _GREW, "--diff", base) == ["info"]


def test_a_grown_baseline_without_a_trailer_is_still_growth(tmp_path: Path) -> None:
    base = _grown_baseline_repo(tmp_path)
    commit_all(tmp_path, "re-create the baseline")

    assert severities_of(tmp_path, _GREW, "--diff", base) == ["error"]


def test_a_trailer_naming_another_file_does_not_clear_baseline_growth(tmp_path: Path) -> None:
    base = _grown_baseline_repo(tmp_path)
    commit_all(
        tmp_path,
        "re-create the baseline, explain another file\n\n"
        + reviewed(_GREW, "irminsul.toml", reason="the wrong file"),
    )

    assert severities_of(tmp_path, _GREW, "--diff", base) == ["error"]


def test_a_trailer_naming_the_configured_baseline_path_clears_its_growth(tmp_path: Path) -> None:
    _repo(tmp_path)
    config = (tmp_path / "irminsul.toml").read_text(encoding="utf-8")
    write(
        tmp_path, "irminsul.toml", config.replace("[paths]\n", '[paths]\nbaseline = "debt.json"\n')
    )
    _baseline(tmp_path, _DEBT, path="debt.json")
    base = commit_all(tmp_path, "adopted, baseline at debt.json")
    _baseline(tmp_path, _DEBT, _MORE_DEBT, path="debt.json")
    commit_all(
        tmp_path,
        "grow it, naming the default path instead\n\n"
        + reviewed(_GREW, ".irminsul-baseline.json", reason="the wrong file"),
    )
    assert severities_of(tmp_path, _GREW, "--diff", base) == ["error"]

    git(
        tmp_path,
        "commit",
        "--allow-empty",
        "-qm",
        "name the file the baseline really is\n\n"
        + reviewed(_GREW, "debt.json", reason="the baseline's real path"),
    )
    assert severities_of(tmp_path, _GREW, "--diff", base) == ["info"]


def _moved_baseline(root: Path) -> str:
    _repo(root)
    config = (root / "irminsul.toml").read_text(encoding="utf-8")
    write(root, "irminsul.toml", config.replace("[paths]\n", '[paths]\nbaseline = "debt.json"\n'))
    _baseline(root, _DEBT, path="debt.json")
    return commit_all(root, "adopted, baseline at debt.json")


def _move_and_grow(root: Path) -> None:
    config = (root / "irminsul.toml").read_text(encoding="utf-8")
    write(root, "irminsul.toml", config.replace('baseline = "debt.json"', 'baseline = "new.json"'))
    _baseline(root, _DEBT, _MORE_DEBT, path="new.json")


def test_a_trailer_naming_a_moved_baseline_accepts_its_growth(tmp_path: Path) -> None:
    base = _moved_baseline(tmp_path)
    _move_and_grow(tmp_path)
    commit_all(
        tmp_path,
        "move the baseline, and grow it\n\n"
        + reviewed(_GREW, "new.json", reason="the new file waits"),
    )

    assert severities_of(tmp_path, _GREW, "--diff", base) == ["info"]


def test_a_later_change_to_the_old_baseline_path_lapses_a_trailer_naming_the_new_one(
    tmp_path: Path,
) -> None:
    base = _moved_baseline(tmp_path)
    _move_and_grow(tmp_path)
    commit_all(
        tmp_path,
        "move the baseline, and grow it\n\n"
        + reviewed(_GREW, "new.json", reason="the new file waits"),
    )
    _baseline(tmp_path, _MORE_DEBT, path="debt.json")
    commit_all(tmp_path, "rewrite the old baseline")

    assert severities_of(tmp_path, _GREW, "--diff", base) == ["error"]


def test_editing_an_implemented_rfc_is_an_error(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "docs/rfcs/0001-x.md", _RFC)
    base = commit_all(root, "implemented rfc")
    write(root, "docs/rfcs/0001-x.md", _RFC.replace("Proposal.", "Better proposal."))
    commit_all(root, "edit")

    assert "diff-integrity/implemented-rfc-changed" in check_codes(root, "--diff", base)


def test_flipping_an_implemented_rfc_back_to_draft_is_still_a_change(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "docs/rfcs/0001-x.md", _RFC)
    base = commit_all(root, "implemented rfc")
    write(root, "docs/rfcs/0001-x.md", _RFC.replace("implemented", "draft"))
    commit_all(root, "flip")

    assert "diff-integrity/implemented-rfc-changed" in check_codes(root, "--diff", base)


def test_deleting_an_implemented_rfc_is_an_error(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "docs/rfcs/0001-x.md", _RFC)
    base = commit_all(root, "implemented rfc")
    (root / "docs" / "rfcs" / "0001-x.md").unlink()
    commit_all(root, "delete")

    assert "diff-integrity/implemented-rfc-removed" in check_codes(root, "--diff", base)


def test_renaming_and_editing_an_implemented_rfc_is_an_error(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "docs/rfcs/0001-x.md", _RFC)
    base = commit_all(root, "implemented rfc")
    (root / "docs" / "rfcs" / "0001-x.md").unlink()
    write(
        root,
        "docs/rfcs/0001-y.md",
        _RFC.replace("id: 0001-x", "id: 0001-y").replace("Proposal.", "Other."),
    )
    commit_all(root, "rename and edit")

    assert "diff-integrity/implemented-rfc-changed" in check_codes(root, "--diff", base)


def test_a_pure_rename_of_an_implemented_rfc_passes(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "docs/rfcs/0001-x.md", _RFC)
    base = commit_all(root, "implemented rfc")
    (root / "docs" / "rfcs" / "0001-x.md").unlink()
    write(root, "docs/rfcs/0001-y.md", _RFC.replace("id: 0001-x", "id: 0001-y"))
    commit_all(root, "rename")

    assert not [
        code for code in check_codes(root, "--diff", base) if code.startswith("diff-integrity/")
    ]


_RFC_CHANGED = "diff-integrity/implemented-rfc-changed"
_PIN = "000000000000"
_MOVED_PIN = "111111111111"
_RFC_PATH = "docs/rfcs/0001-x.md"
_PINNED_RFC = implemented_rfc(anchor_pin=_PIN, claim_pin=_PIN)


def _pinned_rfc_repo(root: Path) -> str:
    _repo(root)
    write(root, _RFC_PATH, _PINNED_RFC)
    return commit_all(root, "an implemented RFC with pins", when=_AT)


def _diff_integrity_codes(root: Path, base: str) -> list[str]:
    return [
        code for code in check_codes(root, "--diff", base) if code.startswith("diff-integrity/")
    ]


def test_moving_an_anchors_pin_in_an_implemented_rfc_is_not_a_change(tmp_path: Path) -> None:
    base = _pinned_rfc_repo(tmp_path)
    write(tmp_path, _RFC_PATH, implemented_rfc(anchor_pin=_MOVED_PIN, claim_pin=_PIN))
    commit_all(tmp_path, "re-pin the anchor", when=_AT)

    assert _diff_integrity_codes(tmp_path, base) == []


def test_moving_a_claims_pin_in_an_implemented_rfc_is_not_a_change(tmp_path: Path) -> None:
    base = _pinned_rfc_repo(tmp_path)
    write(tmp_path, _RFC_PATH, implemented_rfc(anchor_pin=_PIN, claim_pin=_MOVED_PIN))
    commit_all(tmp_path, "re-pin the claim", when=_AT)

    assert _diff_integrity_codes(tmp_path, base) == []


def test_moving_a_pin_together_with_a_prose_edit_is_still_a_change(tmp_path: Path) -> None:
    base = _pinned_rfc_repo(tmp_path)
    write(
        tmp_path,
        _RFC_PATH,
        implemented_rfc(body="Better.", anchor_pin=_MOVED_PIN, claim_pin=_MOVED_PIN),
    )
    commit_all(tmp_path, "re-pin and reword", when=_AT)

    assert _RFC_CHANGED in _diff_integrity_codes(tmp_path, base)


_ANCHOR_GONE = "diff-integrity/anchor-removed"


@pytest.mark.parametrize(
    ("code_after", "expected"),
    [
        pytest.param("def run():\n    return 1\n", [_ANCHOR_GONE], id="the-code-is-there"),
        pytest.param("def walk():\n    return 1\n", [], id="the-code-was-renamed"),
    ],
)
@pytest.mark.parametrize("anchor_after", ["<!-- anchor: src/a.py#walk -->", ""])
def test_an_anchor_of_an_implemented_rfc_may_change_once_its_code_is_gone(
    tmp_path: Path, anchor_after: str, code_after: str, expected: list[str]
) -> None:
    write(tmp_path, "src/a.py", "def run():\n    return 1\n")
    base = _pinned_rfc_repo(tmp_path)
    write(tmp_path, "src/a.py", code_after)
    write(tmp_path, _RFC_PATH, _PINNED_RFC.replace(_MARKER, anchor_after))
    commit_all(tmp_path, "respell or remove the anchor", when=_AT)

    assert _diff_integrity_codes(tmp_path, base) == expected


_NOTE = '<!-- irminsul:ignore claim-anchor reason="the symbol is generated" -->'
_WHERE_A_COMMENT_STANDS: list[Any] = [
    pytest.param("One.\n\n@\n\nTwo.\n", "One.\n\nTwo.\n", id="between-paragraphs"),
    pytest.param("One.\n\n@\n\nTwo.\n", "One.\n\n\n\nTwo.\n", id="blank-lines-left"),
    pytest.param("One.\n@\nTwo.\n", "One.\nTwo.\n", id="between-lines"),
    pytest.param("One.\n@\nTwo.\n", "One.\n\nTwo.\n", id="an-empty-line-left"),
    pytest.param("One @ two.\n", "One two.\n", id="inside-a-sentence"),
    pytest.param("One @ two.\n", "One  two.\n", id="two-spaces-left"),
    pytest.param("One. @\n", "One.\n", id="at-the-end-of-a-line"),
    pytest.param("- One.\n  @\n- Two.\n", "- One.\n- Two.\n", id="in-a-list"),
    pytest.param(
        "| A | B |\n| --- | --- |\n| one @ | two |\n",
        "| A | B |\n| --- | --- |\n| one | two |\n",
        id="in-a-table",
    ),
    pytest.param(
        "One.\n\n<!--\n@\nanother note\n-->\n", "One.\n", id="a-comment-that-wraps-at-the-end"
    ),
]


@pytest.mark.parametrize(("with_comment", "without"), _WHERE_A_COMMENT_STANDS)
@pytest.mark.parametrize("removed", [True, False], ids=["removed", "added"])
def test_a_comment_removed_from_or_added_to_an_implemented_rfc_is_not_a_change(
    tmp_path: Path, with_comment: str, without: str, removed: bool
) -> None:
    note = "a note" if "<!--" in with_comment else _NOTE
    texts = [implemented_rfc(body=with_comment.replace("@", note)), implemented_rfc(body=without)]
    before, after = texts if removed else reversed(texts)
    _repo(tmp_path)
    write(tmp_path, _RFC_PATH, before)
    base = commit_all(tmp_path, "an implemented RFC", when=_AT)
    write(tmp_path, _RFC_PATH, after)
    commit_all(tmp_path, "edit its comment", when=_AT)

    assert _diff_integrity_codes(tmp_path, base) == []


@pytest.mark.parametrize(
    ("one", "other"),
    [
        pytest.param("One. Two.\n", "One. <!-- Two. -->\n", id="a-sentence"),
        pytest.param("One.\n\nTwo.\n", "One.\n\n<!--\nTwo.\n-->\n", id="a-paragraph"),
        pytest.param("One.\n\nTwo.\n", "One.\n\n<!--\n\nTwo.\n", id="everything-after-an-opener"),
        pytest.param("`<!-- a -->` is one.\n", "`<!-- b -->` is one.\n", id="one-in-a-code-span"),
        pytest.param("- One.\n  - Two.\n", "- One.\n- Two.\n", id="a-list-items-level"),
        pytest.param("```\na  b\n```\n", "```\na b\n```\n", id="a-space-in-code"),
        pytest.param("```\na\n\nb\n```\n", "```\na\nb\n```\n", id="a-blank-line-in-code"),
        pytest.param(
            "[One](https://a.example)\n", "[One](https://b.example)\n", id="a-links-target"
        ),
    ],
)
@pytest.mark.parametrize("forward", [True, False], ids=["there", "back"])
def test_what_a_reader_of_an_implemented_rfc_sees_is_still_sealed(
    tmp_path: Path, one: str, other: str, forward: bool
) -> None:
    before, after = (one, other) if forward else (other, one)
    _repo(tmp_path)
    write(tmp_path, _RFC_PATH, implemented_rfc(body=before))
    base = commit_all(tmp_path, "an implemented RFC", when=_AT)
    write(tmp_path, _RFC_PATH, implemented_rfc(body=after))
    commit_all(tmp_path, "edit what it shows", when=_AT)

    assert _diff_integrity_codes(tmp_path, base) == [_RFC_CHANGED]


def test_removing_an_ignore_comment_that_waives_nothing_answers_it_in_an_implemented_rfc(
    tmp_path: Path,
) -> None:
    unused = "ignore-comment/unused"
    git_init(tmp_path)
    write_config(tmp_path, source_roots=["src"], enabled=["claim-anchor"])
    write(tmp_path, "src/a.py", "def run():\n    return 1\n")
    write(tmp_path, _RFC_PATH, implemented_rfc(body=f"Proposal 0001-x.\n\n{_NOTE}"))
    base = commit_all(tmp_path, "an implemented RFC with a comment nothing needs", when=_AT)
    assert unused in check_codes(tmp_path, "--diff", base)

    write(tmp_path, _RFC_PATH, implemented_rfc())
    commit_all(tmp_path, "remove the comment", when=_AT)

    codes = check_codes(tmp_path, "--diff", base)
    assert unused not in codes
    assert _RFC_CHANGED not in codes


def _renamed_pinned_rfc(root: Path, base: str, **kwargs: str | None) -> list[str]:
    git(root, "mv", _RFC_PATH, "docs/rfcs/0001-y.md")
    write(root, "docs/rfcs/0001-y.md", implemented_rfc("0001-y", **kwargs))
    commit_all(root, "rename and re-pin", when=_AT)
    return _diff_integrity_codes(root, base)


def test_renaming_and_re_pinning_an_implemented_rfc_is_not_a_change(tmp_path: Path) -> None:
    base = _pinned_rfc_repo(tmp_path)

    codes = _renamed_pinned_rfc(
        tmp_path, base, body="Proposal 0001-x.", anchor_pin=_MOVED_PIN, claim_pin=_MOVED_PIN
    )

    assert codes == []


def test_renaming_and_re_pinning_an_implemented_rfc_with_a_prose_edit_is_still_a_change(
    tmp_path: Path,
) -> None:
    base = _pinned_rfc_repo(tmp_path)

    codes = _renamed_pinned_rfc(
        tmp_path, base, body="Better.", anchor_pin=_MOVED_PIN, claim_pin=_MOVED_PIN
    )

    assert _RFC_CHANGED in codes


_MARKER = f"<!-- anchor: src/a.py#run @sha256:{_PIN} -->"
_WORDS = "anchor src/a.py#run"


@pytest.mark.parametrize(
    ("code_after", "expected"),
    [
        pytest.param(
            "def run():\n    return 1\n", [_ANCHOR_GONE, _RFC_CHANGED], id="the-code-is-there"
        ),
        pytest.param("def walk():\n    return 1\n", [_RFC_CHANGED], id="the-code-is-gone"),
    ],
)
def test_an_anchor_swapped_for_the_words_that_spell_it_is_a_change(
    tmp_path: Path, code_after: str, expected: list[str]
) -> None:
    """A reading that leaves pins out by turning a marker into words would read those words,
    written in the marker's place, as the same record."""
    write(tmp_path, "src/a.py", "def run():\n    return 1\n")
    base = _pinned_rfc_repo(tmp_path)
    assert _MARKER in _PINNED_RFC
    write(tmp_path, "src/a.py", code_after)
    write(tmp_path, _RFC_PATH, _PINNED_RFC.replace(_MARKER, _WORDS))
    commit_all(tmp_path, "swap the marker for its words", when=_AT)

    assert _diff_integrity_codes(tmp_path, base) == expected


def test_words_that_spell_an_anchor_turned_into_one_are_a_change(tmp_path: Path) -> None:
    _repo(tmp_path)
    write(tmp_path, _RFC_PATH, _PINNED_RFC.replace(_MARKER, _WORDS))
    base = commit_all(tmp_path, "an implemented RFC that spells an anchor in words", when=_AT)
    write(tmp_path, _RFC_PATH, _PINNED_RFC)
    commit_all(tmp_path, "turn the words into a marker", when=_AT)

    assert _RFC_CHANGED in _diff_integrity_codes(tmp_path, base)


_CLAIM_PIN = f"      src/a.py: sha256:{_PIN}\n"
_NOT_A_PIN: list[Any] = [
    pytest.param(("title: X\n", "title:     X\n"), id="spaces-after-a-key"),
    pytest.param(("summary: A test doc.\n", "summary: A test doc. \n"), id="a-space-after-a-value"),
    pytest.param((_CLAIM_PIN, _CLAIM_PIN + "# a note\n"), id="a-comment-after-the-pins"),
    pytest.param(
        ("    claim: A runs.\n", "    claim: A runs.  # checked\n"), id="a-comment-on-a-line"
    ),
    pytest.param(
        ("Proposal 0001-x.\n", "Proposal 0001-x.\n\n```markdown\n" + _MARKER + "\n```\n"),
        id="an-anchor-shown-in-a-fence",
    ),
]


@pytest.mark.parametrize("edit", _NOT_A_PIN)
@pytest.mark.parametrize("claim_pin", [_PIN, _MOVED_PIN], ids=["alone", "beside-a-moved-pin"])
def test_an_edit_of_an_implemented_rfc_that_is_not_a_pin_is_a_change(
    tmp_path: Path, edit: tuple[str, str], claim_pin: str
) -> None:
    """Each edit is one the YAML writer or a pattern for comments would pass over:
    frontmatter that reads the same to a parser, and a comment shown as code."""
    base = _pinned_rfc_repo(tmp_path)
    old, new = edit
    assert _PINNED_RFC.count(old) == 1
    edited = _PINNED_RFC.replace(old, new).replace(_CLAIM_PIN, _CLAIM_PIN.replace(_PIN, claim_pin))
    write(tmp_path, _RFC_PATH, edited)
    commit_all(tmp_path, "edit the record", when=_AT)

    assert _RFC_CHANGED in _diff_integrity_codes(tmp_path, base)


def test_an_implemented_rfc_whose_pinned_value_is_no_map_is_still_compared(
    tmp_path: Path,
) -> None:
    _repo(tmp_path)
    odd = _PINNED_RFC.replace("    pinned:\n" + _CLAIM_PIN, "    pinned: 5\n")
    assert odd != _PINNED_RFC
    write(tmp_path, _RFC_PATH, odd)
    base = commit_all(tmp_path, "an implemented RFC whose pins are a number", when=_AT)
    write(tmp_path, _RFC_PATH, odd.replace("Proposal 0001-x.", "Another proposal."))
    commit_all(tmp_path, "reword the record", when=_AT + _dt.timedelta(days=1))

    assert _RFC_CHANGED in _diff_integrity_codes(tmp_path, base)


@pytest.mark.parametrize(
    ("anchor_pin", "claim_pin", "changed"),
    [
        pytest.param(_PIN, _PIN, True, id="alone"),
        pytest.param(_MOVED_PIN, _PIN, True, id="beside-a-moved-anchor-pin"),
        pytest.param(_PIN, _MOVED_PIN, False, id="beside-a-moved-claim-pin"),
    ],
)
def test_frontmatter_laid_out_again_is_a_change_where_no_claims_pin_moved(
    tmp_path: Path, anchor_pin: str, claim_pin: str, changed: bool
) -> None:
    """A claim's changed pin goes through the YAML writer, which writes the whole frontmatter
    back, so beside one the layout is what the re-pin wrote. An anchor's pin is in the body,
    and moving it writes no frontmatter."""
    _repo(tmp_path)
    spaced = _PINNED_RFC.replace("title: X\n", "title:     X\n")
    assert spaced != _PINNED_RFC
    write(tmp_path, _RFC_PATH, spaced)
    base = commit_all(tmp_path, "an implemented RFC with spaces after a key", when=_AT)
    write(
        tmp_path,
        _RFC_PATH,
        _PINNED_RFC.replace(_CLAIM_PIN, _CLAIM_PIN.replace(_PIN, claim_pin)).replace(
            _MARKER, _MARKER.replace(_PIN, anchor_pin)
        ),
    )
    commit_all(tmp_path, "lay the frontmatter out again", when=_AT)

    assert (_RFC_CHANGED in _diff_integrity_codes(tmp_path, base)) is changed


def test_the_hash_of_an_anchor_shown_in_a_fence_is_not_a_pin(tmp_path: Path) -> None:
    _repo(tmp_path)
    shown = _PINNED_RFC.replace(
        "Proposal 0001-x.\n", "Proposal 0001-x.\n\n```markdown\n" + _MARKER + "\n```\n"
    )
    assert shown.count(_MARKER) == 2
    write(tmp_path, _RFC_PATH, shown)
    base = commit_all(tmp_path, "an implemented RFC that shows an anchor", when=_AT)
    first = shown.index(_MARKER)
    write(tmp_path, _RFC_PATH, shown[:first] + shown[first:].replace(_PIN, _MOVED_PIN, 1))
    commit_all(tmp_path, "change the hash the example shows", when=_AT)

    assert _RFC_CHANGED in _diff_integrity_codes(tmp_path, base)


def test_taking_a_pin_off_an_anchor_of_an_implemented_rfc_is_not_a_change(tmp_path: Path) -> None:
    base = _pinned_rfc_repo(tmp_path)
    write(tmp_path, _RFC_PATH, _PINNED_RFC.replace(_MARKER, "<!-- anchor: src/a.py#run -->"))
    commit_all(tmp_path, "take the pin off", when=_AT)

    assert _diff_integrity_codes(tmp_path, base) == []


@pytest.mark.parametrize(
    "summary",
    [
        "A summary longer than the width a YAML writer wraps at. " * 3 + "It ends here.",
        "A summary with a space after it, which the YAML writer drops. ",
    ],
)
def test_re_pinning_a_drifted_claim_of_an_implemented_rfc_answers_the_drift_and_trips_no_seal(
    tmp_path: Path, summary: str
) -> None:
    """The claim holds no pin before, so the re-pin writes its first one, and with it
    whatever else its YAML writer changes in the frontmatter."""
    git_init(tmp_path)
    write_config(tmp_path, source_roots=["src"], enabled=["claim-provenance"])
    write(tmp_path, "src/a.py", "def run():\n    return 1\n")
    unpinned = _PINNED_RFC.replace(f"    pinned:\n      src/a.py: sha256:{_PIN}\n", "").replace(
        "summary: A test doc.", f"summary: {summary}"
    )
    assert "pinned:" not in unpinned
    write(tmp_path, _RFC_PATH, unpinned)
    base = commit_all(tmp_path, "an implemented RFC with a claim", when=_AT)
    write(tmp_path, "src/a.py", "def run():\n    return 2\n")
    commit_all(tmp_path, "change the evidence", when=_AT + _dt.timedelta(days=1))
    drift = "claim-provenance/evidence-drift"
    assert drift in check_codes(tmp_path)

    code, output = invoke(tmp_path, "anchors", "--re-pin", "--doc", _RFC_PATH, "--claim", "runs")
    assert code == 0, output
    commit_all(tmp_path, "re-pin the claim", when=_AT + _dt.timedelta(days=2))

    assert "pinned:" in (tmp_path / _RFC_PATH).read_text(encoding="utf-8")
    codes = check_codes(tmp_path, "--diff", base)
    assert drift not in codes
    assert _RFC_CHANGED not in codes


def test_a_bare_re_pin_of_an_implemented_rfc_trips_no_seal(tmp_path: Path) -> None:
    """The marker is spaced by hand and its pin is current, and the claim's pin is stale, so
    the re-pin moves the claim's pin and gives the marker its own form with the pin it had."""
    git_init(tmp_path)
    write_config(tmp_path, source_roots=["src"], enabled=["claim-provenance"])
    write(tmp_path, "src/a.py", "def run():\n    return 1\n")
    write(tmp_path, _RFC_PATH, _PINNED_RFC)
    code, output = invoke(tmp_path, "anchors", "--re-pin", "--doc", _RFC_PATH)
    assert code == 0, output
    current = (tmp_path / _RFC_PATH).read_text(encoding="utf-8")
    spaced = current.replace("<!-- anchor: src/a.py#run @", "<!--anchor:src/a.py#run   @")
    assert spaced != current
    write(tmp_path, _RFC_PATH, spaced)
    base = commit_all(tmp_path, "an implemented RFC whose marker is spaced by hand", when=_AT)
    write(tmp_path, "src/a.py", "def run():\n    return 1\n\n\ndef walk():\n    return 2\n")
    commit_all(tmp_path, "add a function beside the anchored one", when=_AT + _dt.timedelta(days=1))

    code, output = invoke(tmp_path, "anchors", "--re-pin", "--doc", _RFC_PATH)
    assert code == 0, output
    commit_all(tmp_path, "re-pin the record", when=_AT + _dt.timedelta(days=2))

    after = (tmp_path / _RFC_PATH).read_text(encoding="utf-8")
    assert "<!--anchor:" not in after
    assert after != current
    assert _RFC_CHANGED not in check_codes(tmp_path, "--diff", base)


@pytest.mark.parametrize("ending", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
@pytest.mark.parametrize(
    "selector",
    [[], ["--anchor", "src/a.py#run"], ["--claim", "runs"]],
    ids=["bare", "anchor", "claim"],
)
def test_a_re_pin_of_an_implemented_rfc_trips_no_seal_in_any_line_ending(
    tmp_path: Path, ending: str, selector: list[str]
) -> None:
    """The check reads both versions with every line ending as a newline, so the re-pin
    has to write what it writes for a file that ends its lines with one."""
    git_init(tmp_path)
    git(tmp_path, "config", "core.autocrlf", "false")
    write_config(tmp_path, source_roots=["src"], enabled=["claim-provenance"])
    write(tmp_path, "src/a.py", "def run():\n    return 1\n")
    record = tmp_path / _RFC_PATH
    record.parent.mkdir(parents=True, exist_ok=True)
    stale = _PINNED_RFC.replace("\n", ending).encode("utf-8")
    record.write_bytes(stale)
    base = commit_all(tmp_path, "an implemented RFC whose pins are stale", when=_AT)

    code, output = invoke(tmp_path, "anchors", "--re-pin", "--doc", _RFC_PATH, *selector)
    assert code == 0, output
    commit_all(tmp_path, "re-pin the record", when=_AT + _dt.timedelta(days=1))

    after = record.read_bytes()
    assert after != stale
    other_endings = after.replace(ending.encode("utf-8"), b"")
    assert b"\r" not in other_endings and b"\n" not in other_endings
    assert _RFC_CHANGED not in check_codes(tmp_path, "--diff", base)


_GOOD_ADR = "docs/decisions/0001-good-adr.md"
_BETTER_ADR = "docs/decisions/0001-better.md"
_LINKING_RFC = (
    "---\nid: 0001-x\ntitle: X\nstatus: stable\nsummary: A test doc.\n"
    f"rfc_state: implemented\nresolved_by: {_GOOD_ADR}\n---\n\n# X\n\n"
    "Settled by [the ADR](../decisions/0001-good-adr.md#decision) and `docs/decisions/"
    "0001-good-adr.md`,\nrecorded as `0001-good-adr`.\n\n"
    "## Proposal\n\nThe proposal is long enough that git still sees one file after a few of its\n"
    "references change: every sentence here stays exactly as it was written, so a rename\n"
    "of the file is detected as a rename and not as a deletion beside an addition.\n"
)


def _linked_repo(root: Path, rfc: str = _LINKING_RFC) -> str:
    """An implemented RFC that links an ADR by its relative path, its repo path and its id."""
    _repo(root)
    config = (root / "irminsul.toml").read_text(encoding="utf-8")
    write(root, "irminsul.toml", config.replace('["frontmatter"]', '["frontmatter", "links"]'))
    write(root, _GOOD_ADR, _ADR.replace("id: 0001-choice", "id: 0001-good-adr"))
    write(root, "docs/rfcs/0001-x.md", rfc)
    return commit_all(root, "an ADR and the implemented RFC that links it")


def _rename_the_adr(root: Path) -> None:
    git(root, "mv", _GOOD_ADR, _BETTER_ADR)
    write(root, _BETTER_ADR, _ADR.replace("id: 0001-choice", "id: 0001-better"))


def _retarget(text: str) -> str:
    return text.replace("0001-good-adr", "0001-better")


def test_retargeting_an_implemented_rfcs_links_to_a_renamed_doc_is_not_a_change(
    tmp_path: Path,
) -> None:
    """Renaming the ADR breaks the link in the RFC, and fixing the link must not trip the
    seal on the RFC, or the change has no way to pass."""
    base = _linked_repo(tmp_path)
    _rename_the_adr(tmp_path)
    write(tmp_path, "docs/rfcs/0001-x.md", _retarget(_LINKING_RFC))
    commit_all(tmp_path, "rename the ADR and retarget the RFC that links it")

    codes = check_codes(tmp_path, "--diff", base)

    assert _RFC_CHANGED not in codes
    assert "links/broken-link" not in codes


def test_the_rename_alone_leaves_the_link_broken_and_the_rfc_untouched(tmp_path: Path) -> None:
    base = _linked_repo(tmp_path)
    _rename_the_adr(tmp_path)
    commit_all(tmp_path, "rename the ADR")

    codes = check_codes(tmp_path, "--diff", base)

    assert "links/broken-link" in codes
    assert _RFC_CHANGED not in codes


def test_a_retarget_with_one_other_word_changed_is_still_a_change(tmp_path: Path) -> None:
    base = _linked_repo(tmp_path)
    _rename_the_adr(tmp_path)
    write(tmp_path, "docs/rfcs/0001-x.md", _retarget(_LINKING_RFC).replace("Settled", "Closed"))
    commit_all(tmp_path, "rename the ADR, retarget the RFC, and reword it")

    assert _RFC_CHANGED in check_codes(tmp_path, "--diff", base)


def test_retargeting_a_link_and_moving_a_pin_in_one_change_is_not_a_change(tmp_path: Path) -> None:
    rfc = _LINKING_RFC + f"\n<!-- anchor: src/a.py#run @sha256:{_PIN} -->\n"
    base = _linked_repo(tmp_path, rfc)
    _rename_the_adr(tmp_path)
    write(tmp_path, "docs/rfcs/0001-x.md", _retarget(rfc).replace(_PIN, _MOVED_PIN))
    commit_all(tmp_path, "rename the ADR, retarget the RFC and re-pin its anchor")

    assert _RFC_CHANGED not in check_codes(tmp_path, "--diff", base)


def test_retargeting_a_link_to_a_doc_nobody_renamed_is_a_change(tmp_path: Path) -> None:
    base = _linked_repo(tmp_path)
    write(tmp_path, "docs/decisions/0002-other.md", _ADR.replace("0001-choice", "0002-other"))
    write(
        tmp_path,
        "docs/rfcs/0001-x.md",
        _LINKING_RFC.replace("0001-good-adr", "0002-other"),
    )
    commit_all(tmp_path, "point the RFC at another ADR")

    assert _RFC_CHANGED in check_codes(tmp_path, "--diff", base)


def test_retargeting_to_a_doc_that_is_not_the_one_renamed_is_a_change(tmp_path: Path) -> None:
    base = _linked_repo(tmp_path)
    write(tmp_path, "docs/decisions/0002-other.md", _ADR.replace("0001-choice", "0002-other"))
    commit_all(tmp_path, "another ADR")
    _rename_the_adr(tmp_path)
    write(
        tmp_path,
        "docs/rfcs/0001-x.md",
        _LINKING_RFC.replace("0001-good-adr", "0002-other"),
    )
    commit_all(tmp_path, "rename the ADR, point the RFC at a different one")

    assert _RFC_CHANGED in check_codes(tmp_path, "--diff", base)


def test_a_renamed_implemented_rfc_may_retarget_its_links_too(tmp_path: Path) -> None:
    base = _linked_repo(tmp_path)
    _rename_the_adr(tmp_path)
    git(tmp_path, "mv", "docs/rfcs/0001-x.md", "docs/rfcs/0001-y.md")
    write(
        tmp_path,
        "docs/rfcs/0001-y.md",
        _retarget(_LINKING_RFC).replace("id: 0001-x", "id: 0001-y"),
    )
    commit_all(tmp_path, "rename both, retarget the RFC")

    codes = check_codes(tmp_path, "--diff", base)

    assert not [code for code in codes if code.startswith("diff-integrity/")]
    assert "links/broken-link" not in codes


def test_an_id_is_retargeted_only_as_a_whole_token(tmp_path: Path) -> None:
    rfc = _LINKING_RFC + "A longer id, `0001-good-adr-extended`, is another doc.\n"
    base = _linked_repo(tmp_path, rfc)
    _rename_the_adr(tmp_path)
    retargeted = _retarget(rfc).replace("0001-better-extended", "0001-good-adr-extended")
    write(tmp_path, "docs/rfcs/0001-x.md", retargeted)
    commit_all(tmp_path, "retarget the whole tokens")
    assert _RFC_CHANGED not in check_codes(tmp_path, "--diff", base)

    write(tmp_path, "docs/rfcs/0001-x.md", _retarget(rfc))
    commit_all(tmp_path, "retarget the longer id too")
    assert _RFC_CHANGED in check_codes(tmp_path, "--diff", base)


def test_a_link_retarget_passes_when_the_renamed_docs_id_is_also_a_prose_word(
    tmp_path: Path,
) -> None:
    """The id `choice` is an ordinary word in the RFC, so only the path is retargeted."""
    rfc = (
        "---\nid: 0001-x\ntitle: X\nstatus: stable\nsummary: A test doc.\n"
        "rfc_state: implemented\nresolved_by: docs/decisions/INDEX.md\n---\n\n# X\n\n"
        "The choice is recorded in [the ADR](../decisions/choice.md).\n"
    )
    _linked_repo(tmp_path, rfc)
    git(tmp_path, "mv", _GOOD_ADR, "docs/decisions/choice.md")
    write(tmp_path, "docs/decisions/choice.md", _ADR.replace("id: 0001-choice", "id: choice"))
    base = commit_all(tmp_path, "the ADR is called choice")
    git(tmp_path, "mv", "docs/decisions/choice.md", "docs/decisions/pick-one.md")
    write(tmp_path, "docs/decisions/pick-one.md", _ADR.replace("id: 0001-choice", "id: pick-one"))
    write(tmp_path, "docs/rfcs/0001-x.md", rfc.replace("choice.md", "pick-one.md"))
    commit_all(tmp_path, "rename the ADR and retarget the link")

    codes = check_codes(tmp_path, "--diff", base)

    assert _RFC_CHANGED not in codes
    assert "links/broken-link" not in codes


def test_retitling_an_accepted_decision_renames_its_file_and_passes(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "docs/decisions/choice.md", _ADR)
    base = commit_all(root, "adr")
    git(root, "mv", "docs/decisions/choice.md", "docs/decisions/pick-a-lane.md")
    write(
        root,
        "docs/decisions/pick-a-lane.md",
        _ADR.replace("id: 0001-choice", "id: pick-a-lane")
        .replace("title: Choice", "title: Pick a lane")
        .replace("# Choice", "# Pick a lane"),
    )
    commit_all(root, "retitle")

    assert not [
        code for code in check_codes(root, "--diff", base) if code.startswith("diff-integrity/")
    ]


def test_a_renamed_decision_is_still_held_to_its_decision_section(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "docs/decisions/choice.md", _ADR)
    base = commit_all(root, "adr")
    git(root, "mv", "docs/decisions/choice.md", "docs/decisions/pick-a-lane.md")
    write(
        root,
        "docs/decisions/pick-a-lane.md",
        _ADR.replace("id: 0001-choice", "id: pick-a-lane").replace("Use A.", "Use B."),
    )
    commit_all(root, "retitle and rewrite the decision")

    [found] = findings_of(root, "diff-integrity/decision-rewritten", "--diff", base)
    moved = "docs/decisions/pick-a-lane.md"
    assert (found["path"], found["subject"]) == (moved, moved)
    assert "diff-integrity/accepted-decision-removed" not in check_codes(root, "--diff", base)


def test_deleting_an_accepted_decision_is_an_error(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "docs/decisions/0001-choice.md", _ADR)
    base = commit_all(root, "adr")
    (root / "docs" / "decisions" / "0001-choice.md").unlink()
    commit_all(root, "delete adr")

    assert "diff-integrity/accepted-decision-removed" in check_codes(root, "--diff", base)


def test_rewriting_an_accepted_decision_is_reported_but_other_sections_are_not(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    write(root, "docs/decisions/0001-choice.md", _ADR)
    base = commit_all(root, "adr")
    write(root, "docs/decisions/0001-choice.md", _ADR.replace("Fine.", "Fine enough."))
    middle = commit_all(root, "edit consequences")
    assert "diff-integrity/decision-rewritten" not in check_codes(root, "--diff", base)

    write(root, "docs/decisions/0001-choice.md", _ADR.replace("Use A.", "Use B."))
    commit_all(root, "rewrite decision")
    assert "diff-integrity/decision-rewritten" in check_codes(root, "--diff", middle)


def test_a_rewritten_decision_is_quoted_where_it_differs(tmp_path: Path) -> None:
    """After a later commit that only adds an alternative, quoting the words that differ
    shows it is the earlier commit's Decision the finding asks about, not the alternative."""
    root = _repo(tmp_path)
    path = "docs/decisions/0001-choice.md"
    write(root, path, _ADR)
    base = commit_all(root, "adr", when=_AT)
    rewritten = _ADR.replace("Use A.", "Use B.")
    write(root, path, rewritten)
    commit_all(root, "rewrite decision", when=_AT)
    write(
        root,
        path,
        rewritten.replace(
            "## Consequences", "## Alternatives Considered\n\n- C.\n\n## Consequences"
        ),
    )
    commit_all(root, "add an alternative", when=_AT)

    (finding,) = findings_of(root, "diff-integrity/decision-rewritten", "--diff", base)

    assert finding["message"] == (
        "the `## Decision` section of this accepted record was rewritten since "
        f'{base}: it now reads "Use B." where it read "Use A."; its `## Changes` holds no more items than it did then'
    )


def _owned_repo(root: Path) -> str:
    _repo(root)
    write_config(root, source_roots=["src"], enabled=["frontmatter"])
    write(root, "src/a.py", "A = 1\n")
    write(root, "src/b.py", "B = 1\n")
    write(
        root,
        "docs/components/big.md",
        "---\nid: big\ntitle: Big\nstatus: stable\nsummary: A test doc.\ndescribes:\n  - src/*.py\n---\n\n"
        "# Big\n\nThe parser lives in `a.py` and reads input.\n\nThe writer is separate.\n",
    )
    return commit_all(root, "base")


def _give(root: Path, *files: str, text: str = "# Small\n") -> None:
    """A new doc claims `files`, and the doc whose glob matches them leaves them out of it."""
    claims = "".join(f"  - {file}\n" for file in files)
    write(
        root,
        "docs/components/small.md",
        "---\nid: small\ntitle: Small\nstatus: stable\nsummary: A test doc.\n"
        f"describes:\n{claims}---\n\n{text}",
    )
    left_out = "".join(f'  - "!{file}"\n' for file in files)
    write(root, _BIG, _read(root, _BIG).replace("  - src/*.py\n", f"  - src/*.py\n{left_out}"))


def test_a_file_moved_to_another_doc_is_a_hint_and_its_old_prose_is_listed(
    tmp_path: Path,
) -> None:
    base = _owned_repo(tmp_path)
    _give(tmp_path, "src/a.py")
    commit_all(tmp_path, "split")
    [found] = findings_of(tmp_path, _OWNER_CHANGED, "--diff", base)
    assert (found["path"], found["line"], found["subject"]) == (_BIG, 13, "src/a.py")
    assert found["severity"] == "warning"
    assert found["answer"] == "trailer"
    assert found["message"] == (
        f"src/a.py is claimed by docs/components/small.md and no longer by this doc, as it "
        f'was at {base}, and this doc still names it: "The parser lives in `a.py` and reads '
        'input."'
    )
    assert reviewed(_OWNER_CHANGED, _BIG, "src/a.py", "...") in found["suggestion"]

    result = runner.invoke(
        app, ["list", "review", "--base-ref", base, "--format", "json", "--path", str(tmp_path)]
    )
    moved = [i for i in json.loads(result.output)["items"] if "moved-file" in i["markers"]]
    assert [(i["path"], i["sentence"]) for i in moved] == [
        ("docs/components/big.md", "The parser lives in `a.py` and reads input.")
    ]


_OWNER_CHANGED = "diff-integrity/owner-changed"
_BIG = "docs/components/big.md"


def test_a_second_claim_narrowed_away_is_not_reported_as_a_move(tmp_path: Path) -> None:
    """The other doc claimed the file at the base too, so nothing moved to it."""
    _owned_repo(tmp_path)
    write(
        tmp_path,
        "docs/components/small.md",
        "---\nid: small\ntitle: Small\nstatus: stable\nsummary: A test doc.\n"
        "describes:\n  - src/a.py\n---\n\n# Small\n",
    )
    base = commit_all(tmp_path, "two docs claim a file")
    write(
        tmp_path, _BIG, _read(tmp_path, _BIG).replace("src/*.py\n", 'src/*.py\n  - "!src/a.py"\n')
    )
    commit_all(tmp_path, "narrow the broad claim")

    [found] = findings_of(tmp_path, _OWNER_CHANGED, "--diff", base)

    assert found["message"].startswith(
        "src/a.py is claimed by docs/components/small.md and no longer by this doc"
    )
    assert "moved" not in found["message"]


def test_a_moved_file_the_old_owner_no_longer_names_is_not_reported(tmp_path: Path) -> None:
    """A clean split: the file goes to the new doc and the old doc's sentence about it goes
    too. Its frontmatter still names the file, and frontmatter is no sentence of the body."""
    base = _owned_repo(tmp_path)
    _give(tmp_path, "src/a.py")
    text = _read(tmp_path, _BIG).replace("summary: A test doc.", "summary: Once held a.py.")
    assert "a.py.\ndescribes" in text
    write(tmp_path, _BIG, text.replace("The parser lives in `a.py` and reads input.\n\n", ""))
    commit_all(tmp_path, "split, and move the prose")

    assert findings_of(tmp_path, _OWNER_CHANGED, "--diff", base) == []


_SENTENCE = "The parser lives in `a.py` and reads input."


def _split(tmp_path: Path, sentence: str) -> list[dict[str, Any]]:
    """The `owner-changed` findings of a split that leaves `sentence` in the old owner where
    its sentence about the moved file stood."""
    base = _owned_repo(tmp_path)
    _give(tmp_path, "src/a.py")
    write(tmp_path, _BIG, _read(tmp_path, _BIG).replace(_SENTENCE, sentence))
    commit_all(tmp_path, "split")
    return findings_of(tmp_path, _OWNER_CHANGED, "--diff", base)


def test_a_sentence_corrected_to_say_where_the_file_went_still_names_it(tmp_path: Path) -> None:
    found = _split(tmp_path, "The parser, `a.py`, is now described by [Small](small.md).")

    assert [(f["severity"], f["line"]) for f in found] == [("warning", 13)]


@pytest.mark.parametrize(
    "sentence",
    [
        pytest.param("A backup is kept as `a.py.bak`.", id="a-longer-name-the-name-opens"),
        pytest.param("Every plugin ships its own `a.py`.", id="the-bare-name-of-another-file"),
        pytest.param("The writer is new. <!-- once a.py -->", id="a-comment-inside-a-line"),
    ],
)
def test_a_name_shared_with_another_file_or_opening_a_longer_one_is_reported(
    tmp_path: Path, sentence: str
) -> None:
    """The reading is by name, so it cannot tell these from a sentence about the moved file."""
    assert [f["severity"] for f in _split(tmp_path, sentence)] == ["warning"]


def test_a_name_under_another_directory_is_not_the_moved_file(tmp_path: Path) -> None:
    assert _split(tmp_path, "The tests keep their own `tests/a.py`.") == []


def test_the_quote_of_a_long_sentence_holds_the_files_name(tmp_path: Path) -> None:
    """The quote starts four words before the one the finding itself read as the file's name,
    which a longer name that merely holds it, as `metadata.py` holds `a.py`, is not."""
    lead = "The metadata.py reader that every command of this tool calls before it prints a line"
    (found,) = _split(tmp_path, f"{lead} lives in `a.py` and reads input.")

    assert found["message"].split('"')[1] == "... a line lives in `a.py` and reads input."


def test_a_link_between_the_two_docs_does_not_answer_a_leftover_mention(tmp_path: Path) -> None:
    base = _owned_repo(tmp_path)
    _give(tmp_path, "src/a.py", text="# Small\n\nSplit from [Big](big.md).\n")
    write(tmp_path, _BIG, _read(tmp_path, _BIG) + "\nSee [Small](small.md).\n")
    commit_all(tmp_path, "split and link")

    assert severities_of(tmp_path, _OWNER_CHANGED, "--diff", base) == ["warning"]


def test_a_trailer_that_names_the_moved_file_acknowledges_the_old_owners_mention(
    tmp_path: Path,
) -> None:
    base = _owned_repo(tmp_path)
    _give(tmp_path, "src/a.py")
    commit_all(tmp_path, "split\n\n" + reviewed(_OWNER_CHANGED, _BIG, "src/b.py"))
    assert severities_of(tmp_path, _OWNER_CHANGED, "--diff", base) == ["warning"]

    git(tmp_path, "reset", "-q", "--soft", base)
    commit_all(tmp_path, "split\n\n" + reviewed(_OWNER_CHANGED, _BIG, "src/a.py"))
    assert severities_of(tmp_path, _OWNER_CHANGED, "--diff", base) == ["info"]


def test_a_doc_that_still_owns_the_file_is_not_asked_about_it(tmp_path: Path) -> None:
    """Two docs claim one file and both name it. One drops its claim: it is asked about its
    sentence, and the doc that owns the file still is not."""
    _repo(tmp_path)
    write_config(tmp_path, source_roots=["src"], enabled=["frontmatter"])
    write(tmp_path, "src/a.py", "A = 1\n")
    for doc in ("first", "second"):
        write(
            tmp_path,
            f"docs/components/{doc}.md",
            f"---\nid: {doc}\ntitle: {doc}\nstatus: stable\nsummary: A test doc.\n"
            "describes:\n  - src/a.py\n---\n\n# Doc\n\nIt reads `a.py`.\n",
        )
    base = commit_all(tmp_path, "base")
    second = "docs/components/second.md"
    write(tmp_path, second, _read(tmp_path, second).replace("describes:\n  - src/a.py\n", ""))
    commit_all(tmp_path, "one owner")

    found = findings_of(tmp_path, _OWNER_CHANGED, "--diff", base)

    assert [(f["path"], f["subject"]) for f in found] == [(second, "src/a.py")]


def test_each_moved_file_the_old_owner_names_is_reported_once_at_its_first_sentence(
    tmp_path: Path,
) -> None:
    """Two files move. The old owner names one in two sentences and the other, by its path, in
    one of those two; a third sentence names a file that stayed."""
    _repo(tmp_path)
    write_config(tmp_path, source_roots=["src"], enabled=["frontmatter"])
    for name in ("a", "b", "c"):
        write(tmp_path, f"src/{name}.py", "X = 1\n")
    write(
        tmp_path,
        _BIG,
        "---\nid: big\ntitle: Big\nstatus: stable\nsummary: A test doc.\ndescribes:\n"
        "  - src/*.py\n---\n\n# Big\n\n"
        "The writer is in `c.py`.\n\n"
        "The parser lives in `a.py`.\n\n"
        "It hands `a.py` what `src/b.py` wrote. Nothing else reads `ab.py` or `lib/a.py`.\n",
    )
    base = commit_all(tmp_path, "base")
    _give(tmp_path, "src/a.py", "src/b.py")
    commit_all(tmp_path, "split")

    found = findings_of(tmp_path, _OWNER_CHANGED, "--diff", base)

    assert [(f["path"], f["line"], f["subject"]) for f in found] == [
        (_BIG, 16, "src/a.py"),
        (_BIG, 18, "src/b.py"),
    ]
    assert 'still names it: "The parser lives in `a.py`."' in found[0]["message"]

    result = runner.invoke(
        app,
        ["list", "review", "--base-ref", base, "--format", "json", "--path", str(tmp_path)],
    )
    moved = [i for i in json.loads(result.output)["items"] if "moved-file" in i["markers"]]
    assert [(i["path"], i["line"]) for i in moved] == [(_BIG, 16), (_BIG, 18)]


def test_an_unchanged_owner_is_not_reported(tmp_path: Path) -> None:
    base = _owned_repo(tmp_path)
    write(
        tmp_path, "docs/components/big.md", _read(tmp_path, "docs/components/big.md") + "\nMore.\n"
    )
    commit_all(tmp_path, "edit")
    assert "diff-integrity/owner-changed" not in check_codes(tmp_path, "--diff", base)


def _read(root: Path, rel: str) -> str:
    return (root / rel).read_text(encoding="utf-8")


_CONFIG = config_toml()


def _config_repo(root: Path) -> str:
    _repo(root)
    write(root, "irminsul.toml", _CONFIG + '[checks]\nenabled = ["frontmatter", "links"]\n')
    return commit_all(root, "base")


def _config_codes(root: Path, base: str) -> list[str]:
    weakening = {
        "diff-integrity/check-disabled",
        "diff-integrity/layer-rule-disabled",
        "diff-integrity/source-excluded",
        "diff-integrity/extra-doc-removed",
        "diff-integrity/setting-weakened",
        "diff-integrity/unreviewed-setting-change",
    }
    return [code for code in check_codes(root, "--diff", base) if code in weakening]


def test_removing_a_check_or_a_layer_rule_is_an_error(tmp_path: Path) -> None:
    base = _config_repo(tmp_path)
    write(
        tmp_path,
        "irminsul.toml",
        _CONFIG
        + '[checks]\nenabled = ["frontmatter"]\n[layers.components]\nrequire_tests = false\n',
    )
    commit_all(tmp_path, "weaken")
    assert _config_codes(tmp_path, base) == [
        "diff-integrity/check-disabled",
        "diff-integrity/layer-rule-disabled",
    ]


def test_removing_a_check_this_version_no_longer_has_is_still_reported(tmp_path: Path) -> None:
    """Deleting a check takes its name and settings out of the schema, so the base config
    names a check and a table this version does not know. The base is still its own record."""
    _repo(tmp_path)
    write(
        tmp_path,
        "irminsul.toml",
        _CONFIG
        + '[checks]\nenabled = ["frontmatter", "retired-check"]\n'
        + "[checks.retired_check]\nthreshold = 3\n",
    )
    base = commit_all(tmp_path, "base")
    write(tmp_path, "irminsul.toml", _CONFIG + '[checks]\nenabled = ["frontmatter"]\n')
    commit_all(tmp_path, "delete the check")

    codes = check_codes(tmp_path, "--diff", base)

    assert "diff-integrity/check-disabled" in codes
    assert "diff-integrity/base-config-unreadable" not in codes


def test_deleting_mtime_drift_and_its_setting_is_one_check_disabled_a_trailer_answers(
    tmp_path: Path,
) -> None:
    """The upgrade an adopter makes: the base config enables a check this version no longer
    has and sets its table, and the head deletes both."""
    _repo(tmp_path)
    write(
        tmp_path,
        "irminsul.toml",
        _CONFIG
        + '[checks]\nenabled = ["frontmatter", "mtime-drift"]\n'
        + "[overrides]\nmtime_drift_days = 30\n",
    )
    base = commit_all(tmp_path, "base")
    write(tmp_path, "irminsul.toml", _CONFIG + '[checks]\nenabled = ["frontmatter"]\n')
    commit_all(tmp_path, "delete the check and its setting")

    found = [
        (f["code"], f["severity"], f.get("subject"))
        for f in check_findings(tmp_path, "--diff", base)
        if f["check"] == "diff-integrity"
    ]
    assert found == [("diff-integrity/check-disabled", "error", "mtime-drift")]

    answer = "answer it\n\n" + reviewed(
        "diff-integrity/check-disabled",
        "irminsul.toml",
        "mtime-drift",
        reason="the check was deleted",
    )
    git(tmp_path, "commit", "--allow-empty", "-qm", answer)

    assert severities_of(tmp_path, "diff-integrity/check-disabled", "--diff", base) == ["info"]


_NOT_TOML = "project_name = 'r'\nthis is not toml\n"
_REFUSED = (
    _CONFIG
    + '[checks]\nenabled = ["frontmatter"]\n'
    + '[checks.parent_child]\nlength_warning_lines = "many"\n'
)
_WEAKENED = ("diff-integrity/setting-weakened", "error")
_UNREADABLE = ("diff-integrity/base-config-unreadable", "info")


def _warns_at(lines: int) -> str:
    """A config that loads, with the length at which `parent-child` warns."""
    return (
        _CONFIG
        + '[checks]\nenabled = ["frontmatter"]\n'
        + f"[checks.parent_child]\nlength_warning_lines = {lines}\n"
    )


def _config_history(root: Path, *versions: str) -> str:
    """A repository whose `irminsul.toml` held each of `versions` in turn, one commit
    each, and the commit of the last."""
    _repo(root)
    base = ""
    for number, text in enumerate(versions, start=1):
        write(root, "irminsul.toml", text)
        base = commit_all(root, f"config version {number}")
    return base


@pytest.mark.parametrize(
    ("versions", "lines", "expected"),
    [
        pytest.param([_warns_at(200), _NOT_TOML], 200, [], id="repaired"),
        pytest.param(
            [_warns_at(200), _NOT_TOML], 400, [_WEAKENED], id="loosened-beside-the-repair"
        ),
        pytest.param([_warns_at(200), _REFUSED], 400, [_WEAKENED], id="a-value-the-schema-refuses"),
        pytest.param(
            [_warns_at(200), _warns_at(400), _NOT_TOML, _REFUSED],
            400,
            [],
            id="the-newest-that-loads",
        ),
        pytest.param(
            [_warns_at(400), _warns_at(200), _NOT_TOML],
            400,
            [_WEAKENED],
            id="not-the-oldest",
        ),
        pytest.param([_NOT_TOML, _REFUSED], 400, [_UNREADABLE], id="none-loads"),
    ],
)
def test_a_base_config_that_does_not_load_is_read_as_the_newest_earlier_one_that_loads(
    tmp_path: Path, versions: list[str], lines: int, expected: list[tuple[str, str]]
) -> None:
    """The change that repairs the file is compared with the config from before it broke,
    and the base is reported unreadable, at info, only where no version loads."""
    base = _config_history(tmp_path, *versions)
    write(tmp_path, "irminsul.toml", _warns_at(lines))
    commit_all(tmp_path, "repair the config")

    found = [
        (f["code"], f["severity"])
        for f in check_findings(tmp_path, "--diff", base)
        if f["check"] == "diff-integrity"
    ]

    assert found == expected


def test_a_base_whose_config_was_deleted_is_read_as_holding_none(tmp_path: Path) -> None:
    """Only a file that does not load is read back through its history: a base with no
    `irminsul.toml` has no setting to compare, whatever an earlier commit held."""
    _config_history(tmp_path, _warns_at(200))
    (tmp_path / "irminsul.toml").unlink()
    base = commit_all(tmp_path, "the config is deleted")
    write(tmp_path, "irminsul.toml", _warns_at(400))
    commit_all(tmp_path, "a config again")

    found = [
        f["code"]
        for f in check_findings(tmp_path, "--diff", base)
        if f["check"] == "diff-integrity"
    ]

    assert found == []


def test_a_base_no_version_of_whose_config_loads_fails_no_run(tmp_path: Path) -> None:
    """No change can repair its own base, so the one that repairs the file is not failed
    for it, under any gate."""
    base = _config_history(tmp_path, _NOT_TOML)
    write(tmp_path, "irminsul.toml", _warns_at(400))
    commit_all(tmp_path, "repair the config")

    [found] = findings_of(tmp_path, _UNREADABLE[0], "--diff", base)
    code, _ = invoke(tmp_path, "check", "--diff", base, "--fail-on", "hint,time")

    assert (found["class"], found["effective_class"], found["path"]) == (
        "hint",
        None,
        "irminsul.toml",
    )
    assert code == 0


def test_trailers_naming_the_settings_allow_them(tmp_path: Path) -> None:
    base = _config_repo(tmp_path)
    write(
        tmp_path,
        "irminsul.toml",
        _CONFIG
        + '[checks]\nenabled = ["frontmatter"]\n[layers.components]\nrequire_tests = false\n',
    )
    commit_all(
        tmp_path,
        "weaken, and say why\n\n"
        + reviewed("diff-integrity/check-disabled", "irminsul.toml", "links", reason="not used")
        + "\n"
        + reviewed(
            "diff-integrity/layer-rule-disabled",
            "irminsul.toml",
            "layers.components.require_tests",
            reason="components are not tested here",
        ),
    )
    assert sorted(
        (f["code"], f["severity"])
        for f in check_findings(tmp_path, "--diff", base)
        if f["check"] == "diff-integrity"
    ) == [
        ("diff-integrity/check-disabled", "info"),
        ("diff-integrity/layer-rule-disabled", "info"),
    ]


def test_excluding_source_or_dropping_a_guidance_file_is_a_hint(tmp_path: Path) -> None:
    base = _config_repo(tmp_path)
    write(
        tmp_path,
        "irminsul.toml",
        'project_name = "r"\n[paths]\ndocs_root = "docs"\nsource_roots = []\n'
        'source_excludes = ["gen/**"]\nextra_docs = ["README.md"]\n'
        '[checks]\nenabled = ["frontmatter", "links"]\n',
    )
    commit_all(tmp_path, "narrow")
    assert sorted(_config_codes(tmp_path, base)) == [
        "diff-integrity/extra-doc-removed",
        "diff-integrity/extra-doc-removed",
        "diff-integrity/source-excluded",
    ]


def test_a_doc_moved_to_another_path_keeps_its_files(tmp_path: Path) -> None:
    base = _owned_repo(tmp_path)
    text = _read(tmp_path, "docs/components/big.md")
    (tmp_path / "docs/components/big.md").unlink()
    write(tmp_path, "docs/architecture/big.md", text)
    commit_all(tmp_path, "move")
    assert "diff-integrity/owner-changed" not in check_codes(tmp_path, "--diff", base)


def test_moving_the_rfcs_folder_in_config_does_not_unseal_a_record(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "docs/rfcs/0001-x.md", _RFC)
    base = commit_all(root, "implemented rfc")
    config = _read(root, "irminsul.toml") + '[layers.rfcs]\npath = "proposals"\n'
    write(root, "irminsul.toml", config)
    write(root, "docs/rfcs/0001-x.md", _RFC.replace("Proposal.", "Better proposal."))
    commit_all(root, "move folder and edit")

    assert "diff-integrity/implemented-rfc-changed" in check_codes(root, "--diff", base)


def test_a_baseline_path_spelled_with_dotdot_still_counts(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    entry = {"check": "links", "path": "docs/a.md", "message": "broken", "fingerprint": "x"}
    write(root, ".irminsul-baseline.json", json.dumps({"version": 1, "findings": [entry]}))
    base = commit_all(root, "baseline")
    config = _read(root, "irminsul.toml").replace(
        "source_roots = []\n", 'source_roots = []\nbaseline = "docs/../.irminsul-baseline.json"\n'
    )
    write(root, "irminsul.toml", config)
    grown = [entry, {**entry, "message": "also broken"}]
    write(root, ".irminsul-baseline.json", json.dumps({"version": 1, "findings": grown}))
    commit_all(root, "grow baseline")

    assert "diff-integrity/baseline-grew" in check_codes(root, "--diff", base)


def test_a_baseline_cannot_hide_diff_integrity_findings(tmp_path: Path) -> None:
    root = _config_repo(tmp_path)
    write(tmp_path, "irminsul.toml", _CONFIG + '[checks]\nenabled = ["frontmatter"]\n')
    entry = {
        "check": "diff-integrity",
        "path": "irminsul.toml",
        "message": f"check 'links' was removed from checks.enabled since {root}",
    }
    write(tmp_path, ".irminsul-baseline.json", json.dumps({"version": 1, "findings": [entry]}))
    commit_all(tmp_path, "weaken and baseline it")

    assert "diff-integrity/check-disabled" in _config_codes(tmp_path, root)


def test_adopting_irminsul_is_not_a_weakening(tmp_path: Path) -> None:
    git_init(tmp_path)
    write(tmp_path, "README.md", "# r\n")
    base = commit_all(tmp_path, "before irminsul")
    _repo(tmp_path)
    commit_all(tmp_path, "adopt")

    assert _config_codes(tmp_path, base) == []


def test_an_ignore_comment_for_a_time_code_is_not_unused_under_diff(tmp_path: Path) -> None:
    from irminsul.checks.pipeline import finish

    write(tmp_path, "irminsul.toml", _CONFIG)
    write(
        tmp_path,
        "docs/guides/g.md",
        "---\nid: g\ntitle: G\nstatus: stable\nsummary: A test doc.\n---\n\n# G\n\n"
        "See https://example.invalid. "
        '<!-- irminsul:ignore external-links/unreachable reason="flaky host" -->\n',
    )
    graph = load_graph(tmp_path)
    assert finish([], graph, ran=["external-links"], diff=True) == []


_ANCHORED = (
    "---\nid: widget\ntitle: Widget\nstatus: stable\nsummary: A test doc.\n"
    "claims:\n  - id: widget-runs\n    state: implemented\n    kind: invariant\n"
    "    claim: The widget runs.\n    evidence:\n      - src/widget.py\n"
    "---\n\n# Widget\n\nIt runs.\n<!-- anchor: src/widget.py#run -->\n"
)


def _anchored_repo(root: Path) -> tuple[Path, str]:
    _repo(root)
    write(root, "src/widget.py", "def run():\n    return 1\n")
    write(root, "docs/components/widget.md", _ANCHORED)
    return root, commit_all(root, "anchored doc")


def test_removing_an_anchor_whose_code_survives_is_an_error(tmp_path: Path) -> None:
    root, base = _anchored_repo(tmp_path)
    write(
        root,
        "docs/components/widget.md",
        _ANCHORED.replace("\n<!-- anchor: src/widget.py#run -->", ""),
    )
    commit_all(root, "drop the anchor")

    assert "diff-integrity/anchor-removed" in check_codes(root, "--diff", base)


def test_removing_an_anchor_with_its_code_is_allowed(tmp_path: Path) -> None:
    root, base = _anchored_repo(tmp_path)
    write(
        root,
        "docs/components/widget.md",
        _ANCHORED.replace("\n<!-- anchor: src/widget.py#run -->", ""),
    )
    write(root, "src/widget.py", "def other():\n    return 2\n")
    commit_all(root, "drop the anchor and the code")

    assert "diff-integrity/anchor-removed" not in check_codes(root, "--diff", base)


_RUNS = "def run():\n    return 1\n"
_GUIDE = (
    "---\nid: guide\ntitle: Guide\nstatus: stable\nsummary: A test doc.\n---\n\n"
    "# Guide\n\n## Run\n\nIt runs.\n"
)


def _drop_the_anchor(root: Path, target: str, anchor: str, before: str, after: str | None) -> str:
    """A doc anchored on `anchor`; one change then leaves `target` as `after`, or deletes it,
    and drops the anchor. Returns the commit before that change."""
    _repo(root)
    doc = (
        "---\nid: widget\ntitle: Widget\nstatus: stable\nsummary: A test doc.\n---\n\n"
        f"# Widget\n\nIt runs.\n<!-- anchor: {anchor} -->\n"
    )
    write(root, target, before)
    write(root, "docs/components/widget.md", doc)
    base = commit_all(root, "anchored doc")
    if after is None:
        (root / target).unlink()
    else:
        write(root, target, after)
    write(root, "docs/components/widget.md", doc.replace(f"\n<!-- anchor: {anchor} -->", ""))
    commit_all(root, "change the target and drop the anchor")
    return base


@pytest.mark.parametrize(
    ("target", "anchor", "before", "after"),
    [
        pytest.param(
            "src/widget.py",
            "src/widget.py#run",
            _RUNS,
            _RUNS + "# irminsul:end run\n",
            id="a-marker-closed-and-never-opened",
        ),
        pytest.param(
            "src/widget.py",
            "src/widget.py#run",
            _RUNS,
            _RUNS + "def (\n",
            id="a-part-of-a-file-that-no-longer-parses",
        ),
        pytest.param(
            "src/widget.py",
            "src/widget.py",
            _RUNS,
            _RUNS + "def (\n",
            id="a-whole-file-that-no-longer-parses",
        ),
        pytest.param(
            "docs/guide.md",
            "docs/guide.md#run",
            _GUIDE,
            _GUIDE + "\n## Run\n\nAgain.\n",
            id="a-heading-two-now-share",
        ),
    ],
)
def test_removing_an_anchor_whose_target_only_stopped_resolving_is_an_error(
    tmp_path: Path, target: str, anchor: str, before: str, after: str
) -> None:
    """Gone has to be shown: a target that fails to resolve is still there until its file is
    missing or its file's finder read it and found no such name."""
    base = _drop_the_anchor(tmp_path, target, anchor, before, after)

    [found] = findings_of(tmp_path, _ANCHOR_GONE, "--diff", base)

    assert found["severity"] == "error"
    assert found["subject"] == anchor
    assert "does not resolve" in found["message"]


def test_removing_a_whole_file_anchor_whose_file_survives_is_an_error(tmp_path: Path) -> None:
    base = _drop_the_anchor(tmp_path, "src/widget.py", "src/widget.py", _RUNS, _RUNS)

    [found] = findings_of(tmp_path, _ANCHOR_GONE, "--diff", base)

    assert found["severity"] == "error"
    assert "still there" in found["message"]


@pytest.mark.parametrize(
    ("target", "anchor", "before", "after"),
    [
        pytest.param("src/widget.py", "src/widget.py", _RUNS, None, id="a-whole-file-deleted"),
        pytest.param(
            "src/widget.py", "src/widget.py#run", _RUNS, None, id="a-part-of-a-file-deleted"
        ),
        pytest.param(
            "docs/guide.md",
            "docs/guide.md#run",
            _GUIDE,
            _GUIDE.replace("## Run", "## Walk"),
            id="a-heading-renamed",
        ),
        pytest.param(
            "data/widget.txt",
            "data/widget.txt#run",
            "It runs.\n",
            "It runs.\n",
            id="a-part-of-a-file-whose-type-has-no-finder",
        ),
    ],
)
def test_removing_an_anchor_whose_target_is_gone_is_allowed(
    tmp_path: Path, target: str, anchor: str, before: str, after: str | None
) -> None:
    base = _drop_the_anchor(tmp_path, target, anchor, before, after)

    assert findings_of(tmp_path, _ANCHOR_GONE, "--diff", base) == []


def test_removing_an_anchor_on_a_directory_is_allowed(tmp_path: Path) -> None:
    """An anchor names a file, so one on a directory never resolved, and correcting it removes
    an anchor on nothing."""
    base = _drop_the_anchor(tmp_path, "src/widget.py", "src", _RUNS, _RUNS)

    assert findings_of(tmp_path, _ANCHOR_GONE, "--diff", base) == []


def test_a_trailer_answers_an_anchor_whose_code_went_from_a_file_that_cannot_be_read(
    tmp_path: Path,
) -> None:
    """The function is gone, and what is left of its file does not parse, so nothing can show
    it: the removal is reported, and a reader who knows signs it off."""
    _repo(tmp_path)
    doc = (
        "---\nid: widget\ntitle: Widget\nstatus: stable\nsummary: A test doc.\n---\n\n"
        "# Widget\n\nIt runs.\n<!-- anchor: src/widget.py#run -->\n"
    )
    write(tmp_path, "src/widget.py", _RUNS)
    write(tmp_path, "docs/components/widget.md", doc)
    base = commit_all(tmp_path, "anchored doc")
    write(tmp_path, "src/widget.py", "def (\n")
    write(
        tmp_path,
        "docs/components/widget.md",
        doc.replace("\n<!-- anchor: src/widget.py#run -->", ""),
    )
    commit_all(
        tmp_path,
        "delete the function and its paragraph\n\n"
        + reviewed(
            _ANCHOR_GONE,
            "docs/components/widget.md",
            "src/widget.py#run",
            reason="run was deleted",
        ),
    )

    assert severities_of(tmp_path, _ANCHOR_GONE, "--diff", base) == ["info"]


def test_removing_a_claim_whose_evidence_survives_is_an_error(tmp_path: Path) -> None:
    root, base = _anchored_repo(tmp_path)
    stripped = (
        _ANCHORED[: _ANCHORED.index("claims:")] + _ANCHORED[_ANCHORED.index("---\n\n# Widget") :]
    )
    write(root, "docs/components/widget.md", stripped)
    commit_all(root, "drop the claim")

    assert "diff-integrity/claim-removed" in check_codes(root, "--diff", base)


def test_an_uncommitted_deletion_does_not_excuse_a_claim_removed_in_a_commit(
    tmp_path: Path,
) -> None:
    root, base = _anchored_repo(tmp_path)
    stripped = (
        _ANCHORED[: _ANCHORED.index("claims:")] + _ANCHORED[_ANCHORED.index("---\n\n# Widget") :]
    )
    write(root, "docs/components/widget.md", stripped)
    commit_all(root, "drop the claim")
    (root / "src" / "widget.py").unlink()

    assert "diff-integrity/claim-removed" in check_codes(root, "--diff", base, "--committed-only")


def test_removing_a_claim_with_its_evidence_is_allowed(tmp_path: Path) -> None:
    root, base = _anchored_repo(tmp_path)
    stripped = (
        _ANCHORED[: _ANCHORED.index("claims:")] + _ANCHORED[_ANCHORED.index("---\n\n# Widget") :]
    )
    write(
        root,
        "docs/components/widget.md",
        stripped.replace("\n<!-- anchor: src/widget.py#run -->", ""),
    )
    (root / "src" / "widget.py").unlink()
    commit_all(root, "drop the claim and the code")

    assert "diff-integrity/claim-removed" not in check_codes(root, "--diff", base)


_INVENTORIED = (
    "---\nid: widget\ntitle: Widget\nstatus: stable\nsummary: A test doc.\n"
    "inventory:\n  - kind: cli\n    source: src/widget.py\n    explained_in: any\n"
    "---\n\n# Widget\n\nIt runs.\n"
)


def test_hollowing_out_an_inventory_contract_is_a_weakening(tmp_path: Path) -> None:
    """The removal seal keys on `(kind, source)`, so every field that makes the entry a
    contract could be dropped while the entry stayed — silencing live identities without
    tripping anything. Deleting one `explained_in:` line was enough."""
    root = _repo(tmp_path)
    write(root, "src/widget.py", "def run():\n    return 1\n")
    write(root, "docs/components/widget.md", _INVENTORIED)
    base = commit_all(root, "inventoried doc")

    write(root, "docs/components/widget.md", _INVENTORIED.replace("    explained_in: any\n", ""))
    commit_all(root, "drop the explained_in contract")

    assert "diff-integrity/inventory-weakened" in check_codes(root, "--diff", base)


def test_tightening_an_inventory_contract_is_silent(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "src/widget.py", "def run():\n    return 1\n")
    write(root, "docs/components/widget.md", _INVENTORIED)
    base = commit_all(root, "inventoried doc")

    write(
        root,
        "docs/components/widget.md",
        _INVENTORIED.replace("explained_in: any", "explained_in: self").replace(
            "    explained_in: self\n", "    explained_in: self\n    complete: true\n"
        ),
    )
    commit_all(root, "ask for more")

    assert "diff-integrity/inventory-weakened" not in check_codes(root, "--diff", base)


def test_renaming_a_doc_does_not_hide_the_governance_it_dropped(tmp_path: Path) -> None:
    """`--find-renames` lists a renamed doc under its new path only, so reading the base
    side at that path found nothing and the doc was skipped — making a rename the
    cheapest way to drop every anchor and claim it held."""
    root, _ = _anchored_repo(tmp_path)
    # Enough shared prose that git scores the pair as a rename rather than add+delete.
    padded = _ANCHORED.replace("It runs.", "It runs. " + "Stable prose that survives. " * 40)
    write(root, "docs/components/widget.md", padded)
    base = commit_all(root, "pad the doc so the rename is detected")

    stripped = padded[: padded.index("claims:")] + padded[padded.index("---\n\n# Widget") :]
    git(root, "mv", "docs/components/widget.md", "docs/components/gadget.md")
    write(
        root,
        "docs/components/gadget.md",
        stripped.replace("id: widget", "id: gadget").replace(
            "\n<!-- anchor: src/widget.py#run -->", ""
        ),
    )
    commit_all(root, "rename and drop the claim and anchor")

    codes = check_codes(root, "--diff", base)
    assert "diff-integrity/claim-removed" in codes
    assert "diff-integrity/anchor-removed" in codes


def test_rewording_a_claim_is_not_removing_it(tmp_path: Path) -> None:
    """Fixing the wording of a claim is maintenance, and had no green route.

    Identity was the `(id, text)` pair, so any edit to the sentence read as a deletion
    of the claim and an addition of a different one.
    """
    root, base = _anchored_repo(tmp_path)
    write(
        root,
        "docs/components/widget.md",
        _ANCHORED.replace("The widget runs.", "The widget runs on demand."),
    )
    commit_all(root, "reword the claim")

    assert "diff-integrity/claim-removed" not in check_codes(root, "--diff", base)


def test_neutering_a_claim_in_place_is_reported(tmp_path: Path) -> None:
    """Keeping the id and emptying the sentence is how a claim stops saying anything.

    Reading a rewording as a deletion had no green route, but treating it as silent let
    `The widget runs` become `The widget exists` unreported.
    """
    root, base = _anchored_repo(tmp_path)
    write(
        root,
        "docs/components/widget.md",
        _ANCHORED.replace("The widget runs.", "The widget exists."),
    )
    commit_all(root, "empty the claim")

    codes = check_codes(root, "--diff", base)
    assert "diff-integrity/claim-reworded" in codes
    assert "diff-integrity/claim-removed" not in codes


def test_rewording_a_governing_claim_raises_one_finding(tmp_path: Path) -> None:
    root, _ = _anchored_repo(tmp_path)
    governing = _ANCHORED.replace(
        "    kind: invariant\n", "    kind: invariant\n    relation: governs-evidence\n"
    )
    write(root, "docs/components/widget.md", governing)
    base = commit_all(root, "make the claim govern")
    write(
        root,
        "docs/components/widget.md",
        governing.replace("The widget runs.", "The widget exists."),
    )
    commit_all(root, "empty the governing claim")

    codes = check_codes(root, "--diff", base)
    assert "diff-integrity/governing-claim-changed" in codes
    assert "diff-integrity/claim-reworded" not in codes


_DOWNGRADED = "diff-integrity/claim-downgraded"
_CLAIM_KIND = "    kind: invariant\n"
_CLAIMS_BLOCK = _ANCHORED[_ANCHORED.index("claims:") : _ANCHORED.index("---\n\n# Widget")]


def _related(relation: str | None) -> str:
    """`_ANCHORED` with its claim's relation stated, or left out for None."""
    if relation is None:
        return _ANCHORED
    return _ANCHORED.replace(_CLAIM_KIND, f"{_CLAIM_KIND}    relation: {relation}\n")


def _claim_change(root: Path, before: str, after: str) -> str:
    """A repository whose one change takes the widget doc from `before` to `after`."""
    _repo(root)
    write(root, "src/widget.py", "def run():\n    return 1\n")
    write(root, "docs/components/widget.md", before)
    base = commit_all(root, "the claim at the base")
    write(root, "docs/components/widget.md", after)
    commit_all(root, "the claim now")
    return base


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        pytest.param(None, "follows-evidence", [_DOWNGRADED], id="omitted"),
        pytest.param("review-on-divergence", "follows-evidence", [_DOWNGRADED], id="stated"),
        pytest.param(
            "governs-evidence",
            "follows-evidence",
            ["diff-integrity/governing-claim-changed"],
            id="governing",
        ),
        pytest.param(None, "governs-evidence", [], id="raised-to-governing"),
        pytest.param("follows-evidence", None, [], id="raised-to-review"),
        pytest.param(None, "review-on-divergence", [], id="stated-as-it-was"),
    ],
)
def test_a_claim_is_downgraded_when_it_asked_for_review_at_the_base_and_follows_now(
    tmp_path: Path, before: str | None, after: str | None, expected: list[str]
) -> None:
    base = _claim_change(tmp_path, _related(before), _related(after))

    found = [f for f in check_findings(tmp_path, "--diff", base) if f["check"] == "diff-integrity"]

    assert [f["code"] for f in found] == expected


def _as_gadget(doc: str) -> str:
    """The widget doc's text as a second doc, which declares the same claims."""
    return doc.replace("id: widget\ntitle: Widget", "id: gadget\ntitle: Gadget").replace(
        "# Widget", "# Gadget"
    )


_GADGET = "docs/components/gadget.md"


@pytest.mark.parametrize(
    ("relation", "expected"),
    [
        pytest.param("follows-evidence", [(_DOWNGRADED, _GADGET)], id="lowered-on-the-way"),
        pytest.param(None, [], id="as-it-was"),
        pytest.param("governs-evidence", [], id="raised-on-the-way"),
    ],
)
def test_a_claim_moved_to_another_doc_is_judged_where_it_is_declared_now(
    tmp_path: Path, relation: str | None, expected: list[tuple[str, str]]
) -> None:
    """Moving is not removing, so a move is no way round the downgrade: the claim of the
    same id and sentence in another doc is the same claim."""
    _repo(tmp_path)
    write(tmp_path, "src/widget.py", "def run():\n    return 1\n")
    write(tmp_path, "docs/components/widget.md", _ANCHORED)
    base = commit_all(tmp_path, "the claim at the base")
    write(tmp_path, "docs/components/widget.md", _ANCHORED.replace(_CLAIMS_BLOCK, ""))
    write(tmp_path, _GADGET, _as_gadget(_related(relation)))
    commit_all(tmp_path, "the claim moves")

    found = [
        (f["code"], f["path"])
        for f in check_findings(tmp_path, "--diff", base)
        if f["check"] == "diff-integrity"
    ]

    assert found == expected


def test_a_moved_claim_that_was_downgraded_says_where_it_came_from(tmp_path: Path) -> None:
    _repo(tmp_path)
    write(tmp_path, "src/widget.py", "def run():\n    return 1\n")
    write(tmp_path, "docs/components/widget.md", _ANCHORED)
    base = commit_all(tmp_path, "the claim at the base")
    write(tmp_path, "docs/components/widget.md", _ANCHORED.replace(_CLAIMS_BLOCK, ""))
    write(tmp_path, _GADGET, _as_gadget(_related("follows-evidence")))
    commit_all(tmp_path, "the claim moves")

    [found] = findings_of(tmp_path, _DOWNGRADED, "--diff", base)

    assert found["message"].startswith(
        "claim 'widget-runs', moved here from docs/components/widget.md, asked for review"
    )
    assert f"{_DOWNGRADED} {_GADGET} widget-runs" in found["suggestion"]


def test_a_downgraded_claim_is_a_hint_that_names_the_claim(tmp_path: Path) -> None:
    base = _claim_change(tmp_path, _ANCHORED, _related("follows-evidence"))

    [found] = findings_of(tmp_path, _DOWNGRADED, "--diff", base)

    assert (found["severity"], found["class"], found["path"]) == (
        "warning",
        "hint",
        "docs/components/widget.md",
    )
    assert f"{_DOWNGRADED} docs/components/widget.md widget-runs" in found["suggestion"]


@pytest.mark.parametrize(
    ("before", "expected"),
    [
        pytest.param("follows-evidence", [], id="followed"),
        pytest.param(None, ["diff-integrity/claim-removed"], id="asked-for-review"),
    ],
)
def test_removing_a_claim_that_already_followed_its_evidence_is_not_reported(
    tmp_path: Path, before: str | None, expected: list[str]
) -> None:
    """The downgrade was the decision, and it was reported when it was made. Removing a
    claim that asked for review is `claim-removed` and no downgrade as well: only a claim
    that is still there can follow its evidence."""
    base = _claim_change(tmp_path, _related(before), _ANCHORED.replace(_CLAIMS_BLOCK, ""))

    assert [
        f["code"]
        for f in check_findings(tmp_path, "--diff", base)
        if f["check"] == "diff-integrity"
    ] == expected


def test_repointing_a_governing_claims_evidence_is_a_change_of_intent(tmp_path: Path) -> None:
    """The words of a contract are not the whole contract: aiming it at a file that
    trivially satisfies it leaves the sentence intact and governs nothing."""
    root, _ = _anchored_repo(tmp_path)
    governing = _ANCHORED.replace(
        "    kind: invariant\n", "    kind: invariant\n    relation: governs-evidence\n"
    )
    write(root, "docs/components/widget.md", governing)
    write(root, "src/trivial.py", "X = 1\n")
    base = commit_all(root, "make the claim govern")

    write(
        root,
        "docs/components/widget.md",
        governing.replace("      - src/widget.py", "      - src/trivial.py"),
    )
    commit_all(root, "aim it somewhere harmless")

    assert "diff-integrity/governing-claim-changed" in check_codes(root, "--diff", base)


def test_renaming_a_claim_id_is_still_a_removal(tmp_path: Path) -> None:
    root, base = _anchored_repo(tmp_path)
    write(root, "docs/components/widget.md", _ANCHORED.replace("widget-runs", "widget-executes"))
    commit_all(root, "rename the claim id")

    assert "diff-integrity/claim-removed" in check_codes(root, "--diff", base)


def test_a_trailer_naming_the_claim_accepts_removing_it(tmp_path: Path) -> None:
    root, base = _anchored_repo(tmp_path)
    stripped = (
        _ANCHORED[: _ANCHORED.index("claims:")] + _ANCHORED[_ANCHORED.index("---\n\n# Widget") :]
    )
    write(root, "docs/components/widget.md", stripped)
    commit_all(
        root,
        "drop the claim, and say why\n\n"
        + reviewed(
            "diff-integrity/claim-removed",
            "docs/components/widget.md",
            "widget-runs",
            reason="the widget no longer runs",
        ),
    )

    assert severities_of(root, "diff-integrity/claim-removed", "--diff", base) == ["info"]


def test_repointing_docs_root_is_an_error(tmp_path: Path) -> None:
    """A fresh folder with one stub INDEX used to give 0 findings and exit 0."""
    base = _config_repo(tmp_path)
    write(tmp_path, "irminsul.toml", _CONFIG.replace('docs_root = "docs"', 'docs_root = "notes"'))
    write(
        tmp_path,
        "notes/decisions/INDEX.md",
        "---\nid: decisions\ntitle: D\nstatus: stable\nsummary: A test doc.\n---\n\n# D\n",
    )
    commit_all(tmp_path, "repoint docs_root")

    assert "diff-integrity/check-disabled" in _config_codes(tmp_path, base)


def test_moving_a_layer_folder_is_an_error(tmp_path: Path) -> None:
    base = _config_repo(tmp_path)
    write(
        tmp_path,
        "irminsul.toml",
        _CONFIG + '[layers.decisions]\npath = "adr"\n',
    )
    commit_all(tmp_path, "move the decisions folder")

    assert "diff-integrity/layer-rule-disabled" in _config_codes(tmp_path, base)


def test_respelling_a_layer_folder_is_no_change(tmp_path: Path) -> None:
    base = _config_repo(tmp_path)
    write(
        tmp_path,
        "irminsul.toml",
        _CONFIG
        + '[checks]\nenabled = ["frontmatter", "links"]\n[layers.decisions]\npath = "./decisions/"\n',
    )
    commit_all(tmp_path, "respell the decisions folder")

    assert _config_codes(tmp_path, base) == []


_GOVERNING = (
    "---\nid: widget\ntitle: Widget\nstatus: stable\nsummary: A test doc.\n"
    "claims:\n  - id: widget-stateless\n    state: implemented\n    kind: invariant\n"
    "    relation: governs-evidence\n"
    "    claim: The widget never persists state between calls.\n"
    "    evidence:\n      - src/widget.py\n"
    "---\n\n# Widget\n\nIt runs.\n"
)


def _governing_repo(root: Path) -> str:
    _repo(root)
    write(root, "src/widget.py", "def run():\n    return 1\n")
    write(root, "docs/components/widget.md", _GOVERNING)
    return commit_all(root, "governing claim")


def test_rewording_a_governing_claim_is_an_error(tmp_path: Path) -> None:
    """Editing the contract to match the code it forbids must not pass quietly."""
    base = _governing_repo(tmp_path)
    write(
        tmp_path,
        "docs/components/widget.md",
        _GOVERNING.replace("never persists state", "may persist state"),
    )
    commit_all(tmp_path, "reword the contract")

    assert "diff-integrity/governing-claim-changed" in check_codes(tmp_path, "--diff", base)


def test_downgrading_the_relation_is_an_error(tmp_path: Path) -> None:
    """Protection is read from the base, so a change cannot lower its own."""
    base = _governing_repo(tmp_path)
    write(
        tmp_path,
        "docs/components/widget.md",
        _GOVERNING.replace("relation: governs-evidence", "relation: follows-evidence").replace(
            "never persists state", "may persist state"
        ),
    )
    commit_all(tmp_path, "downgrade then reword")

    assert "diff-integrity/governing-claim-changed" in check_codes(tmp_path, "--diff", base)


def test_a_trailer_naming_the_claim_authorizes_the_change(tmp_path: Path) -> None:
    base = _governing_repo(tmp_path)
    write(
        tmp_path,
        "docs/components/widget.md",
        _GOVERNING.replace("never persists state", "may persist state"),
    )
    commit_all(
        tmp_path,
        "authorize the intent change\n\n"
        + reviewed(
            "diff-integrity/governing-claim-changed",
            "docs/components/widget.md",
            "widget-stateless",
            reason="widgets may keep state now",
        ),
    )

    assert [
        f["severity"]
        for f in findings_of(tmp_path, "diff-integrity/governing-claim-changed", "--diff", base)
    ] == ["info"]


def test_an_untouched_governing_claim_is_silent(tmp_path: Path) -> None:
    base = _governing_repo(tmp_path)
    write(tmp_path, "src/widget.py", "def run():\n    return 2\n")
    commit_all(tmp_path, "change the code only")

    assert "diff-integrity/governing-claim-changed" not in check_codes(tmp_path, "--diff", base)


def _without_claims(text: str) -> str:
    return text[: text.index("claims:")] + text[text.index("---\n\n# Widget") :]


def test_removing_a_governing_claim_with_its_evidence_is_an_error(tmp_path: Path) -> None:
    """Deleting the code releases a claim that only described it, but a contract does not
    end because the code it governed was deleted alongside it."""
    base = _governing_repo(tmp_path)
    write(tmp_path, "docs/components/widget.md", _without_claims(_GOVERNING))
    (tmp_path / "src" / "widget.py").unlink()
    commit_all(tmp_path, "drop the contract and the code together")

    assert "diff-integrity/governing-claim-removed" in check_codes(tmp_path, "--diff", base)


def test_removing_a_governing_claim_whose_evidence_survives_is_an_error(tmp_path: Path) -> None:
    base = _governing_repo(tmp_path)
    write(tmp_path, "docs/components/widget.md", _without_claims(_GOVERNING))
    commit_all(tmp_path, "drop the contract")

    assert "diff-integrity/governing-claim-removed" in check_codes(tmp_path, "--diff", base)


def test_renaming_a_governing_claim_while_deleting_its_evidence_is_an_error(
    tmp_path: Path,
) -> None:
    base = _governing_repo(tmp_path)
    write(
        tmp_path,
        "docs/components/widget.md",
        _GOVERNING.replace("widget-stateless", "widget-stateful").replace(
            "      - src/widget.py\n", "      - src/other.py\n"
        ),
    )
    write(tmp_path, "src/other.py", "Y = 1\n")
    (tmp_path / "src" / "widget.py").unlink()
    commit_all(tmp_path, "rename the contract away")

    assert "diff-integrity/governing-claim-removed" in check_codes(tmp_path, "--diff", base)


def test_deleting_the_doc_and_code_of_a_governing_claim_is_an_error(tmp_path: Path) -> None:
    base = _governing_repo(tmp_path)
    (tmp_path / "docs" / "components" / "widget.md").unlink()
    (tmp_path / "src" / "widget.py").unlink()
    commit_all(tmp_path, "delete the doc and the code")

    assert "diff-integrity/governing-claim-removed" in check_codes(tmp_path, "--diff", base)


def test_downgrading_before_deleting_a_governing_claim_is_still_an_error(tmp_path: Path) -> None:
    """Protection is read from the base, so lowering it in an earlier commit of the same
    change does not release the claim in a later one."""
    base = _governing_repo(tmp_path)
    write(
        tmp_path,
        "docs/components/widget.md",
        _GOVERNING.replace("relation: governs-evidence", "relation: follows-evidence"),
    )
    commit_all(tmp_path, "downgrade first")
    write(tmp_path, "docs/components/widget.md", _without_claims(_GOVERNING))
    (tmp_path / "src" / "widget.py").unlink()
    commit_all(tmp_path, "then delete it with its code")

    assert "diff-integrity/governing-claim-removed" in check_codes(tmp_path, "--diff", base)


def test_a_trailer_naming_the_claim_ends_a_governing_claim_with_its_code(tmp_path: Path) -> None:
    base = _governing_repo(tmp_path)
    write(tmp_path, "docs/components/widget.md", _without_claims(_GOVERNING))
    (tmp_path / "src" / "widget.py").unlink()
    commit_all(
        tmp_path,
        "retire the widget, and say so\n\n"
        + reviewed(
            "diff-integrity/governing-claim-removed",
            "docs/components/widget.md",
            "widget-stateless",
            reason="the widget is removed",
        ),
    )

    codes = check_codes(tmp_path, "--diff", base)
    assert "diff-integrity/claim-removed" not in codes
    assert [
        f["severity"]
        for f in findings_of(tmp_path, "diff-integrity/governing-claim-removed", "--diff", base)
    ] == ["info"]


@pytest.mark.parametrize(
    ("moved", "said"),
    [
        pytest.param(
            ("relation: governs-evidence", "relation: follows-evidence"),
            "claim 'widget-stateless', moved here from docs/components/widget.md, stopped "
            "governing its evidence",
            id="relation",
        ),
        pytest.param(
            ("state: implemented", "state: planned"),
            "governing claim 'widget-stateless', moved here from docs/components/widget.md, "
            "had its state changed",
            id="state",
        ),
    ],
)
def test_a_governing_claim_moved_to_another_doc_may_not_be_weakened_on_the_way(
    tmp_path: Path, moved: tuple[str, str], said: str
) -> None:
    base = _governing_repo(tmp_path)
    write(tmp_path, "docs/components/widget.md", _without_claims(_GOVERNING))
    write(tmp_path, _GADGET, _as_gadget(_GOVERNING.replace(*moved)))
    commit_all(tmp_path, "move the contract and loosen it")

    [found] = findings_of(tmp_path, "diff-integrity/governing-claim-changed", "--diff", base)

    assert (found["path"], found["severity"]) == (_GADGET, "error")
    assert found["message"].startswith(said)


def test_moving_a_governing_claim_to_another_doc_is_not_a_removal(tmp_path: Path) -> None:
    base = _governing_repo(tmp_path)
    write(tmp_path, "docs/components/widget.md", _without_claims(_GOVERNING))
    write(
        tmp_path,
        "docs/components/gadget.md",
        _GOVERNING.replace("id: widget\ntitle: Widget", "id: gadget\ntitle: Gadget").replace(
            "# Widget", "# Gadget"
        ),
    )
    commit_all(tmp_path, "move the contract to the doc that now owns it")

    assert [
        f["code"]
        for f in check_findings(tmp_path, "--diff", base)
        if f["check"] == "diff-integrity"
    ] == []


_GATE_FILE = "diff-integrity/gate-file-changed"
_DOCS_PR = ".github/workflows/docs-pr.yml"
_NIGHTLY = ".github/workflows/docs-nightly.yml"
_GATE_STEP = 'irminsul check --diff "origin/main"'


def _gate(*steps: str) -> str:
    return (
        "name: docs\n\non: pull_request\n\njobs:\n  check:\n    runs-on: ubuntu-latest\n"
        "    steps:\n      - uses: actions/checkout@v4\n        with:\n"
        "          fetch-depth: 0\n" + "".join(f"      - run: {step}\n" for step in steps)
    )


def _gated_repo(root: Path, *paths: str) -> str:
    _repo(root)
    for path in paths or (_DOCS_PR,):
        write(root, path, _gate(_GATE_STEP))
    return commit_all(root, "gated workflow")


def _sealed(root: Path, base: str) -> tuple[int, list[dict[str, str]]]:
    result = runner.invoke(app, ["check", "--diff", base, "--format", "json", "--path", str(root)])
    findings = json.loads(result.output)["findings"]
    return result.exit_code, [f for f in findings if f["code"] == _GATE_FILE]


def _sealed_paths(root: Path, base: str) -> list[str]:
    return [f["path"] for f in _sealed(root, base)[1]]


def test_discarding_the_gates_exit_status_is_reported(tmp_path: Path) -> None:
    """`|| echo` discards the exit status as surely as `|| true` does, and the seal reports
    the file without reading what the edit means."""
    base = _gated_repo(tmp_path)
    write(tmp_path, _DOCS_PR, _gate(_GATE_STEP + " || echo docs drift"))
    commit_all(tmp_path, "let the gate fail quietly")

    code, sealed = _sealed(tmp_path, base)

    assert code == 1
    assert [(f["path"], f["severity"], f["class"]) for f in sealed] == [
        (_DOCS_PR, "error", "certain")
    ]


@pytest.mark.parametrize(
    "edit",
    [
        lambda text: "# The docs gate.\n" + text,
        lambda text: text.replace("jobs:\n", "jobs: [\n"),
    ],
    ids=["comment-only", "stops-parsing"],
)
def test_any_edit_to_a_gate_workflow_is_reported(
    tmp_path: Path, edit: Callable[[str], str]
) -> None:
    """The seal reads text, not YAML, so neither a harmless comment nor a file GitHub can
    no longer run is told apart from any other edit."""
    base = _gated_repo(tmp_path)
    write(tmp_path, _DOCS_PR, edit(_gate(_GATE_STEP)))
    commit_all(tmp_path, "edit the gate")

    assert _sealed_paths(tmp_path, base) == [_DOCS_PR]


def test_a_workflow_that_never_mentions_irminsul_is_not_sealed(tmp_path: Path) -> None:
    _repo(tmp_path)
    write(tmp_path, _DOCS_PR, _gate(_GATE_STEP))
    write(tmp_path, ".github/workflows/lint.yml", _gate("ruff check ."))
    base = commit_all(tmp_path, "a gate and a lint workflow")
    write(tmp_path, ".github/workflows/lint.yml", _gate("ruff check .", "ruff format --check ."))
    commit_all(tmp_path, "lint the formatting too")

    assert _sealed_paths(tmp_path, base) == []


def test_a_workflow_that_stops_mentioning_irminsul_is_still_sealed(tmp_path: Path) -> None:
    """Mentioned at the base is enough: deleting the gate step is the edit the seal exists
    to stop, and it leaves no trace of the tool in the file."""
    base = _gated_repo(tmp_path)
    write(tmp_path, _DOCS_PR, _gate("echo docs"))
    commit_all(tmp_path, "drop the gate step")

    assert _sealed_paths(tmp_path, base) == [_DOCS_PR]


@pytest.mark.parametrize("trailered", [True, False], ids=["trailer", "no-trailer"])
def test_a_trailer_naming_the_file_clears_it(tmp_path: Path, trailered: bool) -> None:
    base = _gated_repo(tmp_path)
    write(tmp_path, _DOCS_PR, _gate(_GATE_STEP + " --fail-on hint"))
    message = "fail on hints, and say why"
    if trailered:
        message += "\n\n" + reviewed(_GATE_FILE, _DOCS_PR, reason="hints are read in review")
    commit_all(tmp_path, message)

    code, sealed = _sealed(tmp_path, base)

    assert (code, [f["severity"] for f in sealed]) == (
        (0, ["info"]) if trailered else (1, ["error"])
    )


def test_a_trailer_clears_only_the_file_it_names(tmp_path: Path) -> None:
    base = _gated_repo(tmp_path, _DOCS_PR, _NIGHTLY)
    for path in (_DOCS_PR, _NIGHTLY):
        write(tmp_path, path, _gate(_GATE_STEP, "echo done"))
    commit_all(
        tmp_path,
        "edit both gates, explain one\n\n"
        + reviewed(_GATE_FILE, _DOCS_PR, reason="the docs gate reads the same"),
    )

    _, sealed = _sealed(tmp_path, base)

    assert sorted((f["path"], f["severity"]) for f in sealed) == sorted(
        [(_DOCS_PR, "info"), (_NIGHTLY, "error")]
    )


_MOVED = ".github/workflows/docs-moved.yml"
_UNRELATED_GATE = (
    "name: other\n\non: push\n\njobs:\n  build:\n    runs-on: windows-latest\n    steps:\n"
    + "".join(f"      - run: echo step {n}\n" for n in range(1, 6))
)


def test_a_later_move_of_a_rewritten_gate_file_lapses_its_trailer(tmp_path: Path) -> None:
    """The trailer on the rewrite covers the file at its old path, so moving that file later
    lapses it. Unless renames are off, `git log` shows the move as a rename to the new path
    alone, and the old path would read as untouched."""
    base = _gated_repo(tmp_path)
    write(tmp_path, _DOCS_PR, _UNRELATED_GATE)
    commit_all(
        tmp_path,
        "rewrite the gate\n\n" + reviewed(_GATE_FILE, _DOCS_PR, reason="the gate reads the same"),
    )
    git(tmp_path, "mv", _DOCS_PR, "attic.txt")
    commit_all(tmp_path, "park the workflow")

    _, sealed = _sealed(tmp_path, base)

    assert [(f["path"], f["severity"]) for f in sealed] == [(_DOCS_PR, "error")]


def test_a_trailer_naming_a_renamed_gate_file_accepts_its_rename(tmp_path: Path) -> None:
    base = _gated_repo(tmp_path)
    git(tmp_path, "mv", _DOCS_PR, _MOVED)
    commit_all(
        tmp_path,
        "move the gate\n\n" + reviewed(_GATE_FILE, _MOVED, reason="the same gate, a new name"),
    )

    _, sealed = _sealed(tmp_path, base)

    assert [(f["path"], f["severity"]) for f in sealed] == [(_MOVED, "info")]


def test_a_later_delete_of_a_gate_files_original_lapses_the_trailer_on_its_copy(
    tmp_path: Path,
) -> None:
    """A copy and then a delete of the original reads at the base as one rename, whose finding
    the trailer on the copy signs off. The delete is a later change to the original's path."""
    base = _gated_repo(tmp_path)
    write(tmp_path, _MOVED, _gate(_GATE_STEP))
    commit_all(
        tmp_path,
        "copy the gate\n\n" + reviewed(_GATE_FILE, _MOVED, reason="the copy reads the same"),
    )
    git(tmp_path, "rm", "-q", _DOCS_PR)
    commit_all(tmp_path, "remove the original")

    _, sealed = _sealed(tmp_path, base)

    assert [(f["path"], f["severity"]) for f in sealed] == [(_MOVED, "error")]


def test_an_adopting_change_is_not_sealed(tmp_path: Path) -> None:
    """A base with no config has no gate to weaken, as with the first baseline."""
    git_init(tmp_path)
    write(tmp_path, "README.md", "# r\n")
    base = commit_all(tmp_path, "before irminsul")
    _repo(tmp_path)
    write(tmp_path, _DOCS_PR, _gate(_GATE_STEP))
    commit_all(tmp_path, "adopt irminsul with its gate")

    assert _sealed_paths(tmp_path, base) == []


def test_a_base_that_dropped_its_config_but_kept_its_baseline_is_sealed(tmp_path: Path) -> None:
    """Deleting the config in one change must not unseal the gate for the next."""
    git_init(tmp_path)
    _baseline(tmp_path)
    base = commit_all(tmp_path, "config deleted, baseline left")
    _repo(tmp_path)
    write(tmp_path, _DOCS_PR, _gate(_GATE_STEP))
    commit_all(tmp_path, "config back, gate edited")

    assert _sealed_paths(tmp_path, base) == [_DOCS_PR]


def test_adding_a_gate_workflow_after_adoption_is_reported(tmp_path: Path) -> None:
    _repo(tmp_path)
    base = commit_all(tmp_path, "adopted, no gate yet")
    write(tmp_path, _DOCS_PR, _gate(_GATE_STEP))
    commit_all(tmp_path, "add the gate")

    assert _sealed_paths(tmp_path, base) == [_DOCS_PR]


def test_a_deleted_gate_file_is_named_by_the_path_it_had(tmp_path: Path) -> None:
    base = _gated_repo(tmp_path)
    (tmp_path / _DOCS_PR).unlink()
    commit_all(tmp_path, "delete the gate")

    _, sealed = _sealed(tmp_path, base)

    assert [f["path"] for f in sealed] == [_DOCS_PR] and "deleted" in sealed[0]["message"]


@pytest.mark.parametrize("moved_to", [".github/workflows/gate.yml", "ci/docs-pr.yml.disabled"])
def test_a_renamed_gate_file_is_reported_once_by_its_new_path(
    tmp_path: Path, moved_to: str
) -> None:
    """Moving a workflow out of the folder GitHub reads switches it off, so the new path
    being outside that folder does not unseal it."""
    base = _gated_repo(tmp_path)
    (tmp_path / moved_to).parent.mkdir(parents=True, exist_ok=True)
    git(tmp_path, "mv", _DOCS_PR, moved_to)
    commit_all(tmp_path, "move the gate")

    _, sealed = _sealed(tmp_path, base)

    assert [f["path"] for f in sealed] == [moved_to] and _DOCS_PR in sealed[0]["message"]


@pytest.mark.parametrize("action", ["action.yml", ".github/actions/docs-gate/action.yaml"])
def test_an_action_definition_that_runs_irminsul_is_sealed(tmp_path: Path, action: str) -> None:
    definition = (
        "name: docs gate\nruns:\n  using: composite\n  steps:\n"
        f"    - shell: bash\n      run: {_GATE_STEP}\n"
    )
    _repo(tmp_path)
    write(tmp_path, action, definition)
    base = commit_all(tmp_path, "a local action that gates")
    write(tmp_path, action, definition.replace(_GATE_STEP, "echo skipped"))
    commit_all(tmp_path, "stop gating inside the action")

    assert _sealed_paths(tmp_path, base) == [action]


@pytest.mark.parametrize(
    "code",
    [
        "diff-integrity/gate-weakened",
        "diff-integrity/filter-unreadable",
        "diff-integrity/filter-not-compared",
    ],
)
def test_the_scoring_codes_are_unknown(code: str) -> None:
    result = runner.invoke(app, ["explain", code])

    assert result.exit_code == 2 and f"unknown code '{code}'" in result.output


def test_a_freshly_initialized_repo_seals_its_scaffolded_gate(tmp_path: Path) -> None:
    """The scaffold gates through the published Action, so the file names the tool in a
    `uses:` line rather than in a command."""
    root = tmp_path / "adopter"
    (root / "src").mkdir(parents=True)
    (root / "src" / "app.py").write_text("X = 1\n", encoding="utf-8")
    git_init(root)
    result = runner.invoke(
        app, ["init", "--no-interactive", "--language", "python", "--path", str(root)]
    )
    assert result.exit_code == 0, result.output
    base = commit_all(root, "adopt irminsul")
    workflow = root / _DOCS_PR
    workflow.write_text(workflow.read_text(encoding="utf-8") + "# edited\n", encoding="utf-8")
    commit_all(root, "edit the scaffolded gate")

    assert _sealed_paths(root, base) == [_DOCS_PR]


def test_linking_unchanged_words_of_an_accepted_decision_is_not_a_rewrite(tmp_path: Path) -> None:
    """Pointing a phrase at the record that now governs it changes no word of the decision,
    so it is not the in-place rewrite the seal exists to catch."""
    root = _repo(tmp_path)
    decided = _ADR.replace("Use A.", "Use A with `--strict` on.")
    write(root, "docs/decisions/0001-choice.md", decided)
    base = commit_all(root, "adr")
    write(
        root,
        "docs/decisions/0001-choice.md",
        decided.replace("`--strict`", "[`--strict`](trim-the-surface.md)"),
    )
    commit_all(root, "link the flag to the record that retired it")

    assert "diff-integrity/decision-rewritten" not in check_codes(root, "--diff", base)


def test_a_word_changed_inside_a_new_link_is_still_a_rewrite(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    decided = _ADR.replace("Use A.", "Use A with `--strict` on.")
    write(root, "docs/decisions/0001-choice.md", decided)
    base = commit_all(root, "adr")
    write(
        root,
        "docs/decisions/0001-choice.md",
        decided.replace("`--strict` on", "[`--fail-on`](trim-the-surface.md) on"),
    )
    commit_all(root, "change the flag while linking it")

    assert "diff-integrity/decision-rewritten" in check_codes(root, "--diff", base)


def test_linking_one_flag_of_a_longer_code_span_is_not_a_rewrite(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    decided = _ADR.replace("Use A.", "Run `context --before-edit <path...>` first.")
    write(root, "docs/decisions/0001-choice.md", decided)
    base = commit_all(root, "adr")
    write(
        root,
        "docs/decisions/0001-choice.md",
        decided.replace(
            "`context --before-edit <path...>`",
            "`context` [`--before-edit`](trim-the-surface.md) `<path...>`",
        ),
    )
    commit_all(root, "link the flag")

    assert "diff-integrity/decision-rewritten" not in check_codes(root, "--diff", base)


_PINNED_ADR = _ADR.replace("Use A.", "Use A.\n<!-- anchor: src/a.py#run @sha256:000000000000 -->")


def test_re_pinning_an_anchor_of_an_accepted_decision_is_not_a_rewrite(tmp_path: Path) -> None:
    """A pin says which version of the code was re-read and changes no word of the decision;
    reading it as a rewrite would leave the anchor drifted for good."""
    root = _repo(tmp_path)
    write(root, "docs/decisions/0001-choice.md", _PINNED_ADR)
    base = commit_all(root, "adr")
    write(root, "docs/decisions/0001-choice.md", _PINNED_ADR.replace("0" * 12, "1" * 12))
    commit_all(root, "re-pin")

    assert "diff-integrity/decision-rewritten" not in check_codes(root, "--diff", base)


def test_retargeting_an_anchor_of_an_accepted_decision_is_a_rewrite(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "docs/decisions/0001-choice.md", _PINNED_ADR)
    base = commit_all(root, "adr")
    write(root, "docs/decisions/0001-choice.md", _PINNED_ADR.replace("#run", "#walk"))
    commit_all(root, "point the anchor elsewhere")

    assert "diff-integrity/decision-rewritten" in check_codes(root, "--diff", base)


def test_an_anchor_line_above_a_rule_does_not_hide_a_rewrite_of_the_decision(
    tmp_path: Path,
) -> None:
    """Left out of the words, the anchor line would read as a heading its rule underlines, and
    the section would end there; the section is cut from the record as written."""
    root = _repo(tmp_path)
    decided = _ADR.replace(
        "Use A.", "Use A.\n<!-- anchor: src/a.py#run @sha256:000000000000 -->\n---\nThen B."
    )
    write(root, "docs/decisions/0001-choice.md", decided)
    base = commit_all(root, "adr")
    write(root, "docs/decisions/0001-choice.md", decided.replace("Then B.", "Then C."))
    commit_all(root, "change the decision")

    assert "diff-integrity/decision-rewritten" in check_codes(root, "--diff", base)


def test_an_anchor_on_the_decision_heading_does_not_hide_a_rewrite_of_the_decision(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    decided = _ADR.replace(
        "## Decision\n", "## Decision <!-- anchor: src/a.py#run @sha256:000000000000 -->\n"
    )
    write(root, "docs/decisions/0001-choice.md", decided)
    base = commit_all(root, "adr")
    write(root, "docs/decisions/0001-choice.md", decided.replace("Use A.", "Use B."))
    commit_all(root, "change the decision")

    assert "diff-integrity/decision-rewritten" in check_codes(root, "--diff", base)


def _suggestion(root: Path, base: str, code: str) -> str:
    findings = [f for f in check_findings(root, "--diff", base) if f["code"] == code]
    assert len(findings) == 1
    return findings[0]["suggestion"]


def _offers_the_edit_in_place(suggestion: str) -> bool:
    return (
        "keep the code it names" in suggestion
        and "dated item at the end of" in suggestion
        and "YYYY-MM-DD" in suggestion
        and "Irminsul-Reviewed" not in suggestion
        and "supersed" not in suggestion
    )


def test_a_rewritten_decision_is_offered_the_edit_in_place(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    write(root, "docs/decisions/0001-choice.md", _ADR)
    base = commit_all(root, "adr", when=_AT)
    write(root, "docs/decisions/0001-choice.md", _ADR.replace("Use A.", "Use B."))
    commit_all(root, "rewrite decision", when=_AT)

    suggestion = _suggestion(root, base, "diff-integrity/decision-rewritten")

    assert _offers_the_edit_in_place(suggestion), suggestion


def test_a_rewritten_and_renamed_decision_is_offered_the_same(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "docs/decisions/choice.md", _ADR)
    base = commit_all(root, "adr", when=_AT)
    git(root, "mv", "docs/decisions/choice.md", "docs/decisions/pick-a-lane.md")
    write(
        root,
        "docs/decisions/pick-a-lane.md",
        _ADR.replace("id: 0001-choice", "id: pick-a-lane").replace("Use A.", "Use B."),
    )
    commit_all(root, "retitle and rewrite the decision", when=_AT)

    suggestion = _suggestion(root, base, "diff-integrity/decision-rewritten")

    assert _offers_the_edit_in_place(suggestion), suggestion


def test_explain_decision_rewritten_names_the_edit_in_place() -> None:
    result = runner.invoke(app, ["explain", "diff-integrity/decision-rewritten"])

    assert result.exit_code == 0, result.output
    assert "answer: fix" in result.output
    assert "acknowledge with" not in result.output
    assert "Irminsul-Reviewed" not in result.output
    assert "edited in place" in result.output
    assert "supersed" not in result.output


_PATH = "docs/decisions/0001-choice.md"
_NEW_PATH = "docs/decisions/pick-a-lane.md"
_ALTERED = "diff-integrity/changes-rewritten"
_REMOVED = "diff-integrity/accepted-decision-removed"
_REWRITTEN = "diff-integrity/decision-rewritten"
_FIRST = "- 2024-01-02: Accepted [the RFC](../rfcs/0001-x.md): A it is, `now`.\n"
_SECOND = "- 2024-01-03: A second item\n  that wraps.\n"
_THIRD = "- 2024-01-04: B replaced A.\n"
_LOGGED = _ADR + "\n## Changes\n\n" + _FIRST + _SECOND


def _record_change(root: Path, before: str, after: str | None, message: str = "change") -> str:
    """Commit `before` as a record, then `after` over it, or its deletion, and return the base."""
    _repo(root)
    write(root, _PATH, before)
    base = commit_all(root, "record", when=_AT)
    if after is None:
        (root / _PATH).unlink()
    else:
        write(root, _PATH, after)
    commit_all(root, message, when=_AT)
    return base


def _seals(root: Path, base: str) -> list[str]:
    """The diff-integrity findings of the change, without the check's name."""
    return sorted(
        code.removeprefix("diff-integrity/")
        for code in check_codes(root, "--diff", base)
        if code.startswith("diff-integrity/")
    )


@pytest.mark.parametrize(
    "after",
    [
        _LOGGED.replace("A second", "A later"),
        _LOGGED.replace(_SECOND, ""),
        _LOGGED.replace("2024-01-03", "2024-01-05"),
        _LOGGED.replace(_SECOND, _THIRD),
        _LOGGED.split("\n## Changes")[0],
        "",
    ],
    ids=["reworded", "removed", "redated", "traded", "section-gone", "emptied"],
)
def test_altering_a_merged_changes_item_is_an_error(tmp_path: Path, after: str) -> None:
    base = _record_change(tmp_path, _LOGGED, after)

    found = findings_of(tmp_path, _ALTERED, "--diff", base)

    assert found and {f["severity"] for f in found} == {"error"}


@pytest.mark.parametrize(
    "after",
    [
        _LOGGED.replace("A second item\n  that wraps.", "A second item that\n  wraps."),
        _LOGGED.replace("[the RFC](../rfcs/0001-x.md)", "the RFC"),
        _LOGGED.replace("0001-x.md", "0001-y.md"),
        _LOGGED.replace("`now`", "now"),
        _LOGGED.replace(_FIRST, "").replace(_SECOND, _SECOND + _FIRST),
        _LOGGED + _THIRD,
        _LOGGED.replace("- 2024", "* 2024"),
        _LOGGED.replace("\n", "\r\n"),
    ],
    ids=["rewrapped", "unlinked", "retargeted", "unquoted", "moved", "added", "marker", "crlf"],
)
def test_an_edit_that_changes_no_word_of_an_item_passes(tmp_path: Path, after: str) -> None:
    base = _record_change(tmp_path, _LOGGED, after)

    assert _seals(tmp_path, base) == []


def test_one_of_two_equal_items_removed_is_an_error(tmp_path: Path) -> None:
    base = _record_change(tmp_path, _LOGGED + _THIRD + _THIRD, _LOGGED + _THIRD)

    assert _seals(tmp_path, base) == ["changes-rewritten"]


def test_an_item_that_lacked_the_colon_may_gain_it(tmp_path: Path) -> None:
    before = _LOGGED.replace("2024-01-03:", "2024-01-03")
    base = _record_change(tmp_path, before, _LOGGED)

    assert _seals(tmp_path, base) == []


_UNDATED = "- Raised the cache.\n"


@pytest.mark.parametrize(
    "dated",
    ["- 2024-01-05: Raised the cache.\n", "- 2024-01-05 Raised the cache.\n"],
    ids=["colon", "no-colon"],
)
def test_an_item_with_no_date_may_be_put_under_one(tmp_path: Path, dated: str) -> None:
    base = _record_change(tmp_path, _LOGGED + _UNDATED, _LOGGED + dated)

    assert _seals(tmp_path, base) == []


@pytest.mark.parametrize(
    "after",
    [
        _LOGGED,
        _LOGGED + "- 2024-01-05: Lowered the cache.\n",
        _LOGGED + "- Lowered the cache.\n",
        _LOGGED.split("\n## Changes")[0],
    ],
    ids=["removed", "reworded-and-dated", "reworded", "section-gone"],
)
def test_an_item_with_no_date_at_the_base_keeps_its_words(tmp_path: Path, after: str) -> None:
    base = _record_change(tmp_path, _LOGGED + _UNDATED, after)

    assert "changes-rewritten" in _seals(tmp_path, base)


@pytest.mark.parametrize("blank", ["- 2024-01-05:\n", "-\n"], ids=["date-alone", "nothing"])
def test_an_item_that_said_nothing_may_gain_its_words(tmp_path: Path, blank: str) -> None:
    said = _LOGGED + "- 2024-01-05: Raised the cache.\n"
    base = _record_change(tmp_path, _LOGGED + blank, said)

    assert check_codes(tmp_path, "--diff", base) == []


def test_a_date_alone_does_not_confirm_a_rewritten_decision(tmp_path: Path) -> None:
    after = _LOGGED.replace("Use A.", "Use B.") + "- 2024-01-05:\n"
    base = _record_change(tmp_path, _LOGGED, after)

    write_config(tmp_path, enabled=["frontmatter", "adr-structure"])

    [found] = findings_of(tmp_path, "adr-structure/malformed-changes", "--diff", base)

    assert found["severity"] == "error"
    assert "says nothing after its date" in found["message"]


def test_one_item_cannot_stand_for_a_dated_and_an_undated_one(tmp_path: Path) -> None:
    dated = "- 2024-01-05: Raised the cache.\n"
    base = _record_change(tmp_path, _LOGGED + _UNDATED + dated, _LOGGED + dated)

    assert _seals(tmp_path, base) == ["changes-rewritten"]


def test_an_undated_item_does_not_take_the_place_of_a_dated_one_with_its_words(
    tmp_path: Path,
) -> None:
    dated = "- 2024-01-05: Raised the cache.\n"
    now_dated = "- 2024-01-06: Raised the cache.\n"
    base = _record_change(tmp_path, _LOGGED + _UNDATED + dated, _LOGGED + dated + now_dated)

    assert _seals(tmp_path, base) == []


@pytest.mark.parametrize("status", ["draft", "deprecated"])
def test_deleting_a_record_that_was_not_stable_is_not_reported(tmp_path: Path, status: str) -> None:
    base = _record_change(tmp_path, _LOGGED.replace("status: stable", f"status: {status}"), None)

    assert _seals(tmp_path, base) == []


def test_a_record_that_gains_its_first_decision_is_not_rewritten(tmp_path: Path) -> None:
    before = _LOGGED.replace("## Decision\n", "## Notes\n")
    base = _record_change(tmp_path, before, _LOGGED)

    assert _seals(tmp_path, base) == []


@pytest.mark.parametrize("indent", ["  ", "    "])
def test_re_pinning_an_anchor_inside_an_item_changes_no_word_of_it(
    tmp_path: Path, indent: str
) -> None:
    pin = f"\n{indent}<!-- anchor: src/a.py#run @sha256:000000000000 -->\n"
    before = _LOGGED + "- 2024-01-05: C.\n" + pin
    base = _record_change(tmp_path, before, before.replace("0" * 12, "1" * 12))

    assert _seals(tmp_path, base) == []


def test_a_renamed_draft_rfc_may_be_edited(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    old, new = "docs/rfcs/0001-x.md", "docs/rfcs/pick-x.md"
    text = "---\nid: 0001-x\ntitle: X\nstatus: draft\nrfc_state: draft\n---\n\n# X\n\n" + (
        "A paragraph that stays as it is, so git pairs the two paths.\n" * 4
    )
    write(root, old, text)
    base = commit_all(root, "rfc", when=_AT)
    git(root, "mv", old, new)
    write(root, new, text.replace("id: 0001-x", "id: pick-x") + "\nMore.\n")
    commit_all(root, "rename and edit", when=_AT)

    assert _seals(root, base) == []


@pytest.mark.parametrize("status", ["draft", "deprecated"])
def test_the_items_of_a_record_are_kept_whatever_its_status(tmp_path: Path, status: str) -> None:
    before = _LOGGED.replace("status: stable", f"status: {status}")
    base = _record_change(tmp_path, before, before.replace("A second", "A later"))

    assert _seals(tmp_path, base) == ["changes-rewritten"]


def test_the_items_of_a_renamed_record_are_kept_whatever_its_status(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    before = _LOGGED.replace("status: stable", "status: deprecated")
    write(root, _PATH, before)
    base = commit_all(root, "record", when=_AT)
    git(root, "mv", _PATH, _NEW_PATH)
    write(
        root, _NEW_PATH, before.replace("0001-choice", "pick-a-lane").replace("A second", "A later")
    )
    commit_all(root, "rename", when=_AT)

    [found] = findings_of(root, _ALTERED, "--diff", base)

    assert found["path"] == _NEW_PATH
    assert f"where it was {_PATH}" in found["message"]
    assert _seals(root, base) == ["changes-rewritten"]


def test_the_decisions_index_is_no_record(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    index = "docs/decisions/INDEX.md"
    text = (root / index).read_text(encoding="utf-8")
    text += "\n## Decision\n\nA.\n\n## Changes\n\n" + _FIRST
    write(root, index, text)
    base = commit_all(root, "index", when=_AT)
    edited = text.replace("\nA.\n", "\nB.\n").replace("A it is", "B it is")
    write(root, index, edited)
    commit_all(root, "rewrite the index", when=_AT)

    assert _seals(root, base) == []


@pytest.mark.parametrize(
    ("status", "reads"),
    [
        ("status: draft\n", "its `status` is `draft`"),
        ("status: deprecated\n", "its `status` is `deprecated`"),
        ("status: retired\n", "its `status` is `retired`"),
        ("", "it has no readable `status`"),
    ],
    ids=["draft", "deprecated", "unknown", "none"],
)
def test_a_record_no_longer_stable_is_reported_as_removed(
    tmp_path: Path, status: str, reads: str
) -> None:
    base = _record_change(tmp_path, _LOGGED, _LOGGED.replace("status: stable\n", status))

    [found] = findings_of(tmp_path, _REMOVED, "--diff", base)

    assert (found["severity"], found["path"], found["subject"]) == ("error", _PATH, _PATH)
    assert reads in found["message"]
    assert _seals(tmp_path, base) == ["accepted-decision-removed"]


def test_a_record_renamed_and_deprecated_is_named_by_its_path_at_the_base(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, _PATH, _LOGGED)
    base = commit_all(root, "record", when=_AT)
    git(root, "mv", _PATH, _NEW_PATH)
    after = _LOGGED.replace("id: 0001-choice", "id: pick-a-lane")
    write(root, _NEW_PATH, after.replace("status: stable", "status: deprecated"))
    commit_all(root, "rename and deprecate", when=_AT)

    [found] = findings_of(root, _REMOVED, "--diff", base)

    assert (found["path"], found["subject"]) == (_PATH, _PATH)
    assert f"now {_NEW_PATH}" in found["message"]


@pytest.mark.parametrize(("was", "now"), [("draft", "deprecated"), ("deprecated", "draft")])
def test_a_record_that_was_not_stable_may_change_its_status(
    tmp_path: Path, was: str, now: str
) -> None:
    before = _LOGGED.replace("status: stable", f"status: {was}")
    base = _record_change(tmp_path, before, before.replace(f"status: {was}", f"status: {now}"))

    assert _seals(tmp_path, base) == []


def test_a_decision_edit_with_no_changes_item_is_reported(tmp_path: Path) -> None:
    base = _record_change(tmp_path, _LOGGED, _LOGGED.replace("Use A.", "Use B."))

    [found] = findings_of(tmp_path, _REWRITTEN, "--diff", base)

    assert (found["severity"], found["path"], found["subject"]) == ("error", _PATH, _PATH)
    assert _seals(tmp_path, base) == ["decision-rewritten"]


def test_a_record_with_no_changes_section_is_reported_until_it_gains_one(
    tmp_path: Path,
) -> None:
    base = _record_change(tmp_path, _ADR, _ADR.replace("Use A.", "Use B."))
    assert _REWRITTEN in check_codes(tmp_path, "--diff", base)

    write(tmp_path, _PATH, _ADR.replace("Use A.", "Use B.") + "\n## Changes\n\n" + _THIRD)

    assert _REWRITTEN not in check_codes(tmp_path, "--diff", base)


def test_a_decision_edit_with_its_item_is_answered(tmp_path: Path) -> None:
    base = _record_change(tmp_path, _LOGGED, _LOGGED.replace("Use A.", "Use B.") + _THIRD)

    assert _seals(tmp_path, base) == []


def test_an_undated_item_answers_where_adr_structure_is_left_out(tmp_path: Path) -> None:
    after = _LOGGED.replace("Use A.", "Use B.") + "- B replaced A.\n"
    base = _record_change(tmp_path, _LOGGED, after)

    assert check_codes(tmp_path, "--diff", base) == []


def test_one_new_item_answers_every_edit_of_the_change(tmp_path: Path) -> None:
    edited = _LOGGED.replace("Use A.", "Use B.") + _THIRD
    base = _record_change(tmp_path, _LOGGED, edited)
    write(tmp_path, _PATH, edited.replace("Use B.", "Use C."))
    commit_all(tmp_path, "rewrite again", when=_AT)

    assert _seals(tmp_path, base) == []


def test_a_decision_edit_that_drops_an_item_is_reported(tmp_path: Path) -> None:
    after = _LOGGED.replace("Use A.", "Use B.").replace(_SECOND, "")
    base = _record_change(tmp_path, _LOGGED, after)

    assert _seals(tmp_path, base) == [
        "changes-rewritten",
        "decision-rewritten",
    ]


def test_rewording_an_old_item_is_no_gain(tmp_path: Path) -> None:
    after = _LOGGED.replace("Use A.", "Use B.").replace("A second", "A later")
    base = _record_change(tmp_path, _LOGGED, after)

    assert _seals(tmp_path, base) == [
        "changes-rewritten",
        "decision-rewritten",
    ]


_FOUNDATION = "docs/foundation/principles.md"
_FOUNDATION_CHANGED = "diff-integrity/foundation-changed"


def _principles(
    body: str = "## Non-goals\n\nNo budgets.\n",
    *,
    summary: str = "What it is for.",
    claim_pin: str = _PIN,
    anchor_pin: str = _PIN,
    slug: str = "principles",
) -> str:
    return (
        f"---\nid: {slug}\ntitle: Principles\nstatus: stable\nsummary: {summary}\n"
        "claims:\n  - id: runs\n    state: implemented\n    kind: invariant\n"
        "    claim: A runs.\n    evidence:\n      - src/a.py\n"
        f"    pinned:\n      src/a.py: sha256:{claim_pin}\n---\n\n# Principles\n\n{body}\n"
        "Every other sentence of this doc stays as it was, so that a rename of the file\n"
        "is read as a rename and not as a deletion beside an addition.\n\n"
        f"<!-- anchor: src/a.py#run @sha256:{anchor_pin} -->\n"
    )


def _foundation_repo(root: Path, text: str | None = None) -> str:
    _repo(root)
    git(root, "config", "core.autocrlf", "false")
    write(root, "src/a.py", "def run():\n    return 1\n")
    (root / _FOUNDATION).parent.mkdir(parents=True)
    (root / _FOUNDATION).write_bytes((text or _principles()).encode("utf-8"))
    return commit_all(root, "a foundation doc", when=_AT)


def _foundation_reports(root: Path, base: str) -> list[tuple[str, str]]:
    return [
        (found["path"], found["severity"])
        for found in findings_of(root, _FOUNDATION_CHANGED, "--diff", base)
    ]


def _narrowed() -> str:
    return _principles("## Non-goals\n\nNo budgets, except ours.\n")


def test_a_narrowed_non_goal_is_a_hint_naming_the_doc(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    write(tmp_path, _FOUNDATION, _narrowed())
    commit_all(tmp_path, "narrow the non-goal", when=_AT)

    assert _foundation_reports(tmp_path, base) == [(_FOUNDATION, "warning")]
    (found,) = findings_of(tmp_path, _FOUNDATION_CHANGED, "--diff", base)
    assert f'{_FOUNDATION_CHANGED} {_FOUNDATION} reason="..."' in found["suggestion"]


def test_an_uncommitted_foundation_edit_is_reported(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    write(tmp_path, _FOUNDATION, _narrowed())

    assert _foundation_reports(tmp_path, base) == [(_FOUNDATION, "warning")]


@pytest.mark.parametrize(
    "head",
    [
        _principles(claim_pin=_MOVED_PIN),
        _principles(anchor_pin=_MOVED_PIN),
        _principles(claim_pin=_MOVED_PIN, anchor_pin=_MOVED_PIN),
        _principles(summary="Said otherwise."),
        _principles().replace("No budgets.\n", "No\nbudgets.\n"),
        _principles().replace("\n", "\r\n"),
        _principles() + "<!-- anchor: src/a.py @sha256:" + _PIN + " -->\n",
        _principles().replace("src/a.py#run @", "src/a.py#start @"),
        _principles().replace("No budgets.\n", "No budgets.\n<!-- claim:runs -->\n"),
        _principles().replace(
            "No budgets.\n",
            'No budgets.<!-- irminsul:ignore links reason="a wrap\nover lines" -->\n',
        ),
    ],
    ids=[
        "claim-pin",
        "body-pin",
        "both-pins",
        "frontmatter",
        "reflow",
        "crlf",
        "anchor-added",
        "anchor-retargeted",
        "claim-marker",
        "ignore-comment",
    ],
)
def test_an_edit_that_leaves_the_body_prose_is_not_reported(tmp_path: Path, head: str) -> None:
    base = _foundation_repo(tmp_path)
    (tmp_path / _FOUNDATION).write_bytes(head.encode("utf-8"))

    assert _foundation_reports(tmp_path, base) == []


def test_prose_put_inside_a_comment_is_reported(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    write(tmp_path, _FOUNDATION, _principles().replace("No budgets.", "<!-- No budgets. -->"))

    (found,) = findings_of(tmp_path, _FOUNDATION_CHANGED, "--diff", base)
    assert "had its body prose changed" in found["message"]


def test_an_edit_to_a_doc_outside_the_foundation_is_not_reported(tmp_path: Path) -> None:
    _foundation_repo(tmp_path)
    write(tmp_path, "docs/guides/g.md", _principles(slug="g"))
    base = commit_all(tmp_path, "a guide", when=_AT)
    write(tmp_path, "docs/guides/g.md", _principles("Other words.\n", slug="g"))
    commit_all(tmp_path, "reword the guide", when=_AT)

    assert _foundation_reports(tmp_path, base) == []


def test_a_new_foundation_doc_is_reported(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    write(tmp_path, "docs/foundation/more.md", _principles("One more.\n", slug="more"))

    (found,) = findings_of(tmp_path, _FOUNDATION_CHANGED, "--diff", base)
    assert found["path"] == "docs/foundation/more.md"
    assert "was added to the foundation" in found["message"]


def test_a_file_that_is_no_doc_in_the_foundation_folder_is_not_reported(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    write(tmp_path, "docs/foundation/notes.txt", "One more.\n")

    assert _foundation_reports(tmp_path, base) == []


def _adopt(root: Path) -> None:
    write_config(root, enabled=["frontmatter"])
    write(root, _FOUNDATION, _principles())
    commit_all(root, "adopt irminsul", when=_AT)


def test_adopting_irminsul_is_not_told_of_the_foundation_docs_it_adds(tmp_path: Path) -> None:
    base = _before_irminsul(tmp_path)
    _adopt(tmp_path)

    assert _foundation_reports(tmp_path, base) == []


def test_an_uncommitted_adoption_is_not_told_of_the_foundation_docs_it_adds(
    tmp_path: Path,
) -> None:
    base = _before_irminsul(tmp_path)
    write_config(tmp_path, enabled=["frontmatter"])
    write(tmp_path, _FOUNDATION, _principles())

    assert _foundation_reports(tmp_path, base) == []


def test_adopting_irminsul_is_not_told_of_a_doc_it_moves_into_the_foundation(
    tmp_path: Path,
) -> None:
    git_init(tmp_path)
    write(tmp_path, "docs/principles.md", _principles())
    base = commit_all(tmp_path, "principles, before irminsul", when=_AT)
    write_config(tmp_path, enabled=["frontmatter"])
    (tmp_path / _FOUNDATION).parent.mkdir(parents=True)
    git(tmp_path, "mv", "docs/principles.md", _FOUNDATION)
    commit_all(tmp_path, "adopt irminsul", when=_AT)

    assert _foundation_reports(tmp_path, base) == []


@pytest.mark.parametrize(
    "held",
    ["irminsul.toml", ".irminsul-baseline.json"],
    ids=["a-config-and-no-foundation", "a-baseline-and-no-config"],
)
def test_a_repository_that_already_uses_irminsul_is_told_of_a_new_foundation_doc(
    tmp_path: Path, held: str
) -> None:
    _before_irminsul(tmp_path)
    if held == "irminsul.toml":
        write_config(tmp_path, enabled=["frontmatter"])
    else:
        _baseline(tmp_path)
    base = commit_all(tmp_path, "irminsul, with no foundation doc", when=_AT)
    _adopt(tmp_path)

    assert _foundation_reports(tmp_path, base) == [(_FOUNDATION, "warning")]


@pytest.mark.parametrize("head", [_narrowed, None], ids=["edited", "deleted"])
def test_adopting_irminsul_is_told_of_a_change_to_a_foundation_doc_it_found(
    tmp_path: Path, head: Callable[[], str] | None
) -> None:
    git_init(tmp_path)
    write(tmp_path, _FOUNDATION, _principles())
    base = commit_all(tmp_path, "principles, before irminsul", when=_AT)
    write_config(tmp_path, enabled=["frontmatter"])
    if head is None:
        (tmp_path / _FOUNDATION).unlink()
    else:
        write(tmp_path, _FOUNDATION, head())
    commit_all(tmp_path, "adopt irminsul", when=_AT)

    assert _foundation_reports(tmp_path, base) == [(_FOUNDATION, "warning")]


def test_a_deleted_foundation_doc_is_reported(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    git(tmp_path, "rm", "-q", _FOUNDATION)
    commit_all(tmp_path, "drop the principles", when=_AT)

    (found,) = findings_of(tmp_path, _FOUNDATION_CHANGED, "--diff", base)
    assert found["path"] == _FOUNDATION
    assert "was taken out of the foundation" in found["message"]


def test_a_foundation_doc_renamed_inside_the_layer_is_not_reported(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    git(tmp_path, "mv", _FOUNDATION, "docs/foundation/values.md")
    write(tmp_path, "docs/foundation/values.md", _principles(slug="values"))
    commit_all(tmp_path, "rename it", when=_AT)

    assert _foundation_reports(tmp_path, base) == []


def test_a_foundation_doc_renamed_and_reworded_is_reported_once(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    git(tmp_path, "mv", _FOUNDATION, "docs/foundation/values.md")
    write(
        tmp_path,
        "docs/foundation/values.md",
        _principles("## Non-goals\n\nNo budgets, except ours.\n", slug="values"),
    )
    commit_all(tmp_path, "rename and narrow", when=_AT)

    assert _foundation_reports(tmp_path, base) == [("docs/foundation/values.md", "warning")]


def test_a_doc_written_where_a_renamed_foundation_doc_was_is_reported(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    git(tmp_path, "mv", _FOUNDATION, "docs/foundation/values.md")
    write(tmp_path, "docs/foundation/values.md", _principles(slug="values"))
    commit_all(tmp_path, "rename it", when=_AT)
    write(tmp_path, _FOUNDATION, _narrowed())

    assert _foundation_reports(tmp_path, base) == [(_FOUNDATION, "warning")]


@pytest.mark.parametrize(
    ("source", "destination"),
    [(_FOUNDATION, "docs/guides/principles.md"), ("docs/guides/principles.md", _FOUNDATION)],
    ids=["out-of-the-layer", "into-the-layer"],
)
def test_a_doc_moved_across_the_foundation_boundary_is_reported(
    tmp_path: Path, source: str, destination: str
) -> None:
    _repo(tmp_path)
    write(tmp_path, source, _principles())
    base = commit_all(tmp_path, "a doc", when=_AT)
    (tmp_path / destination).parent.mkdir(parents=True, exist_ok=True)
    git(tmp_path, "mv", source, destination)
    commit_all(tmp_path, "move it", when=_AT)

    assert _foundation_reports(tmp_path, base) == [(_FOUNDATION, "warning")]


def test_moving_the_foundation_folder_leaves_its_docs_unreported(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    (tmp_path / "docs/base").mkdir()
    git(tmp_path, "mv", _FOUNDATION, "docs/base/principles.md")
    write_config(tmp_path, enabled=["frontmatter"], extra='[layers.foundation]\npath = "base"\n')
    commit_all(tmp_path, "move the layer", when=_AT)

    assert _foundation_reports(tmp_path, base) == []
    write(tmp_path, "docs/base/principles.md", _narrowed())
    assert _foundation_reports(tmp_path, base) == [("docs/base/principles.md", "warning")]


def test_repointing_the_foundation_layer_takes_no_doc_out_of_it(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    write_config(tmp_path, enabled=["frontmatter"], extra='[layers.foundation]\npath = "base"\n')
    commit_all(tmp_path, "repoint the layer", when=_AT)

    assert _foundation_reports(tmp_path, base) == []
    write(tmp_path, _FOUNDATION, _narrowed())
    (found,) = findings_of(tmp_path, _FOUNDATION_CHANGED, "--diff", base)
    assert found["path"] == _FOUNDATION
    assert "had its body prose changed" in found["message"]


def test_an_edit_of_a_doc_moved_out_of_the_foundation_lapses_the_trailer(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    moved = "docs/guides/principles.md"
    (tmp_path / moved).parent.mkdir(parents=True, exist_ok=True)
    git(tmp_path, "mv", _FOUNDATION, moved)
    commit_all(
        tmp_path,
        f"move it out\n\n{reviewed(_FOUNDATION_CHANGED, _FOUNDATION)}",
        when=_AT,
    )
    assert _foundation_reports(tmp_path, base) == [(_FOUNDATION, "info")]

    write(tmp_path, moved, _narrowed())
    commit_all(tmp_path, "narrow it where it went", when=_AT)

    assert _foundation_reports(tmp_path, base) == [(_FOUNDATION, "warning")]


def test_a_trailer_naming_the_doc_accepts_its_foundation_edit(tmp_path: Path) -> None:
    base = _foundation_repo(tmp_path)
    write(tmp_path, _FOUNDATION, _narrowed())
    commit_all(
        tmp_path,
        f"narrow the non-goal\n\n{reviewed(_FOUNDATION_CHANGED, _FOUNDATION)}",
        when=_AT,
    )

    assert _foundation_reports(tmp_path, base) == [(_FOUNDATION, "info")]


def test_a_repository_git_dir_names_keeps_its_records_below_another_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git_init(tmp_path)
    write(tmp_path, ".gitignore", "/w/\n")
    root = _repo(tmp_path / "w" / "project")
    write(root, "docs/decisions/0001-choice.md", _ADR)
    base = commit_all(root, "adr")
    (root / ".git").rename(tmp_path / "w" / "store.git")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "w" / "store.git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(root))
    write(root, "README.md", "x\n")

    assert "diff-integrity/accepted-decision-removed" not in check_codes(root, "--diff", base)
