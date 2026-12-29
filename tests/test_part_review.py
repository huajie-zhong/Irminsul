"""The review queue and the two seal rules read an evidence entry by its path and its part."""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul.evidence import EvidenceReader, Sides
from irminsul.git.reader import GitReader

from .conftest import (
    check_codes,
    commit_all,
    git,
    git_init,
    invoke_json,
    load_graph,
    replace_text,
    reviewed,
    write,
    write_config,
    write_doc,
)

DOC = "docs/components/rules.md"
CHANGED = "diff-integrity/governing-claim-changed"
REMOVED = "diff-integrity/claim-removed"
CLI = """\
def check(path):
    return run(path)


def fix(path):
    return apply(path)
"""
LIMITS = """\
---
id: limits
title: limits
status: stable
describes: []
---

# Borrowing

## Limits

Five a day.

## Fees

One a day.
"""
TSCONFIG = '{\n  // strict mode\n  "compilerOptions": {"strict": true}\n}\n'


def _doc(
    root: Path,
    evidence: list[str],
    *,
    relation: str = "governs-evidence",
    doc: str = DOC,
    sentence: str = "A hint never fails a run.",
) -> None:
    write_doc(
        root,
        doc,
        doc_id=Path(doc).stem,
        body="Hints advise.",
        frontmatter_extra=[
            "claims:",
            "  - id: hints-advise",
            "    state: implemented",
            "    kind: invariant",
            f"    relation: {relation}",
            f"    claim: {sentence}",
            "    evidence:",
            *(f"      - {entry}" for entry in evidence),
        ],
    )


def _repo(
    root: Path, files: dict[str, str], evidence: list[str], *, relation: str = "governs-evidence"
) -> str:
    """A doc whose one claim cites `evidence`, committed with `files`: the base of a change."""
    write_config(root, source_roots=["src"], enabled=["frontmatter"])
    for rel, text in files.items():
        write(root, rel, text)
    _doc(root, evidence, relation=relation)
    git_init(root)
    return commit_all(root, "base")


def _queued(root: Path, base: str) -> list[str]:
    """The evidence entries `list review --changed` names for the claims it queues."""
    items = invoke_json(root, "list", "review", "--changed", "--base-ref", base)["items"]
    return sorted(
        marker.removeprefix("evidence:")
        for item in items
        if "governing-claim" in item["markers"]
        for marker in item["markers"]
        if marker.startswith("evidence:")
    )


def _asked(root: Path, base: str) -> list[str]:
    """The evidence entries `context --after-edit` names for the claims it asks about."""
    report = invoke_json(root, "context", "--after-edit", "--base-ref", base)
    return sorted(entry for review in report["claim_reviews"] for entry in review["evidence"])


def _edit(root: Path, rel: str, old: str, new: str) -> None:
    replace_text(root, rel, old, new)
    commit_all(root, f"edit {rel}")


@pytest.mark.parametrize("relation", ["governs-evidence", "review-on-divergence"])
def test_a_change_to_another_part_of_the_file_asks_nothing(tmp_path: Path, relation: str) -> None:
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"], relation=relation)
    _edit(tmp_path, "src/cli.py", "return run(path)", "return run(path, strict=True)")

    assert _queued(tmp_path, base) == []
    assert _asked(tmp_path, base) == []


@pytest.mark.parametrize("relation", ["governs-evidence", "review-on-divergence"])
def test_a_change_to_the_cited_part_asks_and_names_it(tmp_path: Path, relation: str) -> None:
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"], relation=relation)
    _edit(tmp_path, "src/cli.py", "return apply(path)", "return apply(path, dry=True)")

    assert _queued(tmp_path, base) == ["src/cli.py#fix"]
    assert _asked(tmp_path, base) == ["src/cli.py#fix"]


def test_a_comment_inside_the_cited_part_asks_nothing(tmp_path: Path) -> None:
    """A part is compared by the hash its pin takes, so what no pin sees asks nothing."""
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    _edit(tmp_path, "src/cli.py", "return apply(path)", "return apply(path)  # as before")

    assert _queued(tmp_path, base) == []


def test_uncommitted_work_is_read_against_head_where_no_base_is_given(tmp_path: Path) -> None:
    _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix", "src/cli.py#check"])
    replace_text(tmp_path, "src/cli.py", "return apply(path)", "return apply(path, dry=True)")

    items = invoke_json(tmp_path, "list", "review", "--changed")["items"]
    asked = invoke_json(tmp_path, "context", "--after-edit")["claim_reviews"]

    assert [item["markers"] for item in items] == [["governing-claim", "evidence:src/cli.py#fix"]]
    assert [review["evidence"] for review in asked] == [["src/cli.py#fix"]]


def test_before_an_edit_a_file_lists_the_claims_on_its_parts(tmp_path: Path) -> None:
    """Nothing has changed yet, so every claim that cites the file is in hand, and its
    question names the part it rests on."""
    _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])

    [review] = invoke_json(tmp_path, "context", "src/cli.py")["claim_reviews"]

    assert review["evidence"] == ["src/cli.py#fix"]
    assert "src/cli.py#fix" in review["question"]


def test_a_file_cited_whole_and_by_a_part_is_asked_about_as_a_whole(tmp_path: Path) -> None:
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py", "src/cli.py#fix"])
    _edit(tmp_path, "src/cli.py", "return run(path)", "return run(path, strict=True)")

    assert _queued(tmp_path, base) == ["src/cli.py"]


def test_a_part_that_is_there_at_one_end_only_asks(tmp_path: Path) -> None:
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    _edit(tmp_path, "src/cli.py", "def fix(path):", "def repair(path):")

    assert _queued(tmp_path, base) == ["src/cli.py#fix"]


def test_a_part_that_cannot_be_read_asks_whenever_its_file_changes(tmp_path: Path) -> None:
    """A JSON file with comments is read by no key finder, before or after, so nothing can
    say whether the key changed, and the claim is asked about as for a whole file."""
    entry = "src/tsconfig.json#compilerOptions.strict"
    base = _repo(tmp_path, {"src/tsconfig.json": TSCONFIG, "src/cli.py": CLI}, [entry])
    _edit(tmp_path, "src/tsconfig.json", "// strict mode", "// the strict mode")

    assert _queued(tmp_path, base) == [entry]


def test_a_file_no_doc_owns_names_the_claims_on_its_parts(tmp_path: Path) -> None:
    """`governed by` under an unmatched path reads an entry by its path too."""
    _repo(tmp_path, {"src/cli.py": CLI, "deploy.yml": "steps:\n  run: 1\n"}, ["deploy.yml#steps"])

    report = invoke_json(tmp_path, "context", "deploy.yml")
    governed = [claim["claim_id"] for item in report["unmatched"] for claim in item["governed_by"]]

    assert governed == ["hints-advise"]


def _remove_the_claim(root: Path) -> None:
    write_doc(root, DOC, doc_id="rules", body="Hints advise.")
    commit_all(root, "drop the claim")


def test_removing_a_claim_whose_part_is_still_there_is_reported(tmp_path: Path) -> None:
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"], relation="review-on-divergence")
    _remove_the_claim(tmp_path)

    assert REMOVED in check_codes(tmp_path, "--diff", base)


def test_removing_a_claim_with_the_part_it_cited_is_allowed(tmp_path: Path) -> None:
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"], relation="review-on-divergence")
    replace_text(tmp_path, "src/cli.py", "def fix(path):", "def repair(path):")
    _remove_the_claim(tmp_path)

    assert REMOVED not in check_codes(tmp_path, "--diff", base)


def test_removing_a_claim_whose_part_cannot_be_read_is_reported(tmp_path: Path) -> None:
    """The part may be in what was not read, so it is not taken for gone."""
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"], relation="review-on-divergence")
    replace_text(tmp_path, "src/cli.py", "def check(path):", "def check(path:")
    _remove_the_claim(tmp_path)

    assert REMOVED in check_codes(tmp_path, "--diff", base)


def _repoint(root: Path, evidence: list[str], **doc: str) -> None:
    _doc(root, evidence, **doc)
    commit_all(root, "re-point the claim")


def test_repointing_from_a_renamed_function_is_a_repair_that_is_read(tmp_path: Path) -> None:
    """The entry names nothing once the function is renamed, and a certain finding forces
    the edit: the seal is quiet, and the queue names the new target for a reader."""
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    replace_text(tmp_path, "src/cli.py", "def fix(path):", "def repair(path):")
    _repoint(tmp_path, ["src/cli.py#repair"])

    assert CHANGED not in check_codes(tmp_path, "--diff", base)
    assert _queued(tmp_path, base) == ["src/cli.py#repair"]
    [review] = invoke_json(tmp_path, "context", "--after-edit", "--base-ref", base)["claim_reviews"]
    assert review["evidence"] == ["src/cli.py#repair"]
    assert review["question"].startswith("This change rewrote the claim's evidence")


def test_repointing_from_a_renamed_file_is_a_repair_that_is_read(tmp_path: Path) -> None:
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py"])
    git(tmp_path, "mv", "src/cli.py", "src/command.py")
    _repoint(tmp_path, ["src/command.py"])

    assert CHANGED not in check_codes(tmp_path, "--diff", base)
    assert _queued(tmp_path, base) == ["src/command.py"]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (["src/cli.py#check"], ["src/cli.py#fix"]),
        (["src/cli.py"], ["src/cli.py#check"]),
        (["src/cli.py#check", "src/cli.py#fix"], ["src/cli.py#fix"]),
    ],
    ids=["another part", "narrowed", "one taken out"],
)
def test_taking_out_an_entry_whose_target_is_still_there_is_reported(
    tmp_path: Path, before: list[str], after: list[str]
) -> None:
    base = _repo(tmp_path, {"src/cli.py": CLI}, before)
    _repoint(tmp_path, after)

    assert CHANGED in check_codes(tmp_path, "--diff", base)


def test_a_trailer_naming_the_claim_answers_a_narrowed_entry(tmp_path: Path) -> None:
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py"])
    _doc(tmp_path, ["src/cli.py#check"])
    commit_all(tmp_path, f"narrow\n\n{reviewed(CHANGED, DOC, 'hints-advise')}")

    findings = [
        finding["severity"]
        for finding in invoke_json(tmp_path, "check", "--diff", base)["findings"]
        if finding["code"] == CHANGED
    ]
    assert findings == ["info"]


def test_adding_an_entry_is_quiet_and_read(tmp_path: Path) -> None:
    """A claim that cites more is asked about more: nothing it governed is let go."""
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#check"])
    _repoint(tmp_path, ["src/cli.py#check", "src/cli.py#fix"])

    assert CHANGED not in check_codes(tmp_path, "--diff", base)
    assert _queued(tmp_path, base) == ["src/cli.py#fix"]


def test_putting_the_entries_in_another_order_is_quiet_and_asks_nothing(tmp_path: Path) -> None:
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#check", "src/cli.py#fix"])
    _repoint(tmp_path, ["src/cli.py#fix", "src/cli.py#check"])

    assert CHANGED not in check_codes(tmp_path, "--diff", base)
    assert _queued(tmp_path, base) == []


def test_a_name_made_ambiguous_is_not_gone(tmp_path: Path) -> None:
    """A second heading of the same name stops the entry resolving, and the section it
    named is still there: the remedy is in the file, so re-pointing is still reported."""
    limits = "docs/components/limits.md"
    base = _repo(tmp_path, {limits: LIMITS, "src/cli.py": CLI}, [f"{limits}#limits"])
    replace_text(tmp_path, limits, "## Fees", "## Limits\n\nNone at night.\n\n## Fees")
    _repoint(tmp_path, [f"{limits}#fees"])

    assert CHANGED in check_codes(tmp_path, "--diff", base)


def test_a_repair_with_a_reworded_sentence_is_a_change_of_intent(tmp_path: Path) -> None:
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    replace_text(tmp_path, "src/cli.py", "def fix(path):", "def repair(path):")
    _repoint(tmp_path, ["src/cli.py#repair"], sentence="A hint may fail a run.")

    assert CHANGED in check_codes(tmp_path, "--diff", base)


def test_a_repair_that_stops_governing_is_reported(tmp_path: Path) -> None:
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    replace_text(tmp_path, "src/cli.py", "def fix(path):", "def repair(path):")
    _repoint(tmp_path, ["src/cli.py#repair"], relation="follows-evidence")

    assert CHANGED in check_codes(tmp_path, "--diff", base)


def test_a_repair_in_a_doc_the_change_renamed_is_read(tmp_path: Path) -> None:
    """The doc's evidence before the change is read at the path it had then. The cited
    file is only renamed, so no line of it changed and nothing but the rewritten evidence
    brings the claim to the queue."""
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py"])
    git(tmp_path, "mv", "src/cli.py", "src/command.py")
    git(tmp_path, "mv", DOC, "docs/components/rulebook.md")
    _repoint(tmp_path, ["src/command.py"], doc="docs/components/rulebook.md")

    assert CHANGED not in check_codes(tmp_path, "--diff", base)
    assert _queued(tmp_path, base) == ["src/command.py"]


def test_a_claim_the_change_added_is_not_one_it_rewrote(tmp_path: Path) -> None:
    """A new claim had no evidence before the change to compare with."""
    write_config(tmp_path, source_roots=["src"], enabled=["frontmatter"])
    write(tmp_path, "src/cli.py", CLI)
    write_doc(tmp_path, DOC, doc_id="rules", body="Hints advise.")
    git_init(tmp_path)
    base = commit_all(tmp_path, "base")
    _repoint(tmp_path, ["src/cli.py#fix"])

    assert _queued(tmp_path, base) == []


def test_a_claim_that_does_not_govern_is_not_queued_for_its_rewritten_evidence(
    tmp_path: Path,
) -> None:
    """Only a governing claim's evidence is sealed, so only a governing claim's rewritten
    evidence is what the seal let through and a reader must confirm."""
    relation = "review-on-divergence"
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#check"], relation=relation)
    _repoint(tmp_path, ["src/cli.py#check", "src/cli.py#fix"], relation=relation)

    assert _queued(tmp_path, base) == []


def test_a_stray_end_marker_does_not_make_a_function_gone(tmp_path: Path) -> None:
    """A marker of a name is read before the finder, so one line closing a part that was
    never opened stops `fix` resolving. The function is untouched: it is not gone."""
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    replace_text(
        tmp_path,
        "src/cli.py",
        "    return apply(path)",
        "    return apply(path)\n# irminsul:end fix",
    )
    _repoint(tmp_path, ["src/cli.py#check"])

    assert CHANGED in check_codes(tmp_path, "--diff", base)


def test_a_function_moved_under_a_condition_is_not_gone(tmp_path: Path) -> None:
    """The reader lists a definition under an `if` and does not reach it, so the entry stops
    resolving while the function is still in the file."""
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    replace_text(tmp_path, "src/cli.py", "def fix(path):", "if True:\n    def fix(path):")
    replace_text(tmp_path, "src/cli.py", "    return apply(path)", "        return apply(path)")
    _repoint(tmp_path, ["src/cli.py#check"])

    assert CHANGED in check_codes(tmp_path, "--diff", base)


def test_two_keys_written_alike_do_not_make_a_key_gone(tmp_path: Path) -> None:
    rates = "rates:\n  1: low\n"
    base = _repo(tmp_path, {"src/rates.yaml": rates, "src/cli.py": CLI}, ["src/rates.yaml#rates.1"])
    replace_text(tmp_path, "src/rates.yaml", "  1: low", '  1: low\n  "1": high')
    _repoint(tmp_path, ["src/cli.py#fix"])

    assert CHANGED in check_codes(tmp_path, "--diff", base)


@pytest.mark.parametrize(
    ("rel", "text", "entry", "old", "new"),
    [
        ("docs/components/limits.md", LIMITS, "limits", "## Fees", "## Limits\n\nNone.\n\n## Fees"),
        (
            "src/cli.py",
            CLI,
            "fix",
            "    return apply(path)",
            "    return apply(path)\n# irminsul:end fix",
        ),
        ("src/cli.py", CLI, "fix", "def check(path):", "def check(path:"),
    ],
    ids=["shared heading", "stray end marker", "file that cannot be read"],
)
def test_removing_a_claim_whose_entry_is_not_gone_is_reported(
    tmp_path: Path, rel: str, text: str, entry: str, old: str, new: str
) -> None:
    """Both seals ask one question. A name the file still holds, and a part of a file that
    cannot be read, are not gone, so removing the claim that cites one is reported, as
    re-pointing it is."""
    files = {"src/cli.py": CLI, rel: text}
    base = _repo(tmp_path, files, [f"{rel}#{entry}"], relation="review-on-divergence")
    replace_text(tmp_path, rel, old, new)
    _remove_the_claim(tmp_path)

    assert REMOVED in check_codes(tmp_path, "--diff", base)


def test_a_part_that_is_at_neither_end_asks_nothing(tmp_path: Path) -> None:
    """`check` reports the entry as a missing part; a change to its file changed nothing
    the entry names."""
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#nope"])
    _edit(tmp_path, "src/cli.py", "return run(path)", "return run(path, strict=True)")

    assert _queued(tmp_path, base) == []


def test_the_end_of_a_change_is_read_at_head_under_committed_only(tmp_path: Path) -> None:
    """Uncommitted work is not part of a change that ends at `HEAD`: an edit to the cited
    part that no commit holds asks nothing there, and asks once it is read."""
    base = _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    _edit(tmp_path, "src/cli.py", "return run(path)", "return run(path, strict=True)")
    replace_text(tmp_path, "src/cli.py", "return apply(path)", "return apply(path, dry=True)")

    def queued(*flags: str) -> list[list[str]]:
        args = ("list", "review", "--changed", "--base-ref", base, *flags)
        return [item["markers"] for item in invoke_json(tmp_path, *args)["items"]]

    assert queued("--committed-only") == []
    assert queued() == [["governing-claim", "evidence:src/cli.py#fix"]]


def test_the_end_of_a_change_holds_what_its_commit_holds(tmp_path: Path) -> None:
    """A change that ends at a commit has the files of that commit: one the working tree
    deleted is still there, and one no commit holds is not."""
    _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    (tmp_path / "src" / "cli.py").unlink()
    write(tmp_path, "lib/new.py", "X = 1\n")
    at_head = Sides(GitReader(), tmp_path, "HEAD", "HEAD")
    on_disk = Sides(GitReader(), tmp_path, "HEAD", None)

    assert [at_head.holds(path) for path in ("src/cli.py", "src", "lib/new.py")] == [
        True,
        True,
        False,
    ]
    assert [on_disk.holds(path) for path in ("src/cli.py", "lib", "lib/new.py")] == [
        False,
        True,
        True,
    ]


def test_a_repository_with_no_commit_still_asks_about_a_part(tmp_path: Path) -> None:
    """With no commit there is no text before the change, so the part is at one end only."""
    write_config(tmp_path, source_roots=["src"], enabled=["frontmatter"])
    write(tmp_path, "src/cli.py", CLI)
    _doc(tmp_path, ["src/cli.py#fix"])
    git_init(tmp_path)

    reviews = invoke_json(tmp_path, "context", "--after-edit")["claim_reviews"]

    assert [review["evidence"] for review in reviews] == [["src/cli.py#fix"]]


def _ends(root: Path, roots: list[str]) -> EvidenceReader:
    write_config(root, source_roots=roots, enabled=["frontmatter"])
    return EvidenceReader(Sides(GitReader(), root, "HEAD", None), load_graph(root))


def test_a_file_whose_text_cannot_be_decoded_is_not_gone(tmp_path: Path) -> None:
    _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    (tmp_path / "src" / "cli.py").write_bytes(
        "def fix(path):\n    return 'caf\u00e9'\n".encode("latin-1")
    )
    ends = _ends(tmp_path, ["src"])

    assert ends.after("src/cli.py#fix").status == "unreadable"
    assert not ends.gone("src/cli.py#fix")
    assert ends.part_changed("src/cli.py#fix")


def test_a_part_of_a_file_in_a_sibling_source_root_is_read_on_disk(tmp_path: Path) -> None:
    """No commit of this repository holds that file, so nothing can say it did not change."""
    root = tmp_path / "docs-repo"
    _repo(root, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    write(tmp_path / "code", "lib/mod.py", "def alpha():\n    return 1\n")
    ends = _ends(root, ["../code/lib"])

    assert ends.part_changed("mod.py#alpha")
    assert not ends.gone("mod.py#alpha")
    assert ends.gone("mod.py#beta")


def test_a_path_is_read_with_either_slash_and_never_out_of_the_repository(tmp_path: Path) -> None:
    _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    ends = _ends(tmp_path, ["src"])

    assert not ends.gone("src\\cli.py#fix")
    assert ends.gone("src/../src/cli.py#fix")
    assert ends.gone("src/../src/cli.py")


def test_a_marker_opened_twice_is_a_name_the_file_still_holds(tmp_path: Path) -> None:
    ruby = "# irminsul:part fetch\ndef fetch\nend\n# irminsul:end fetch\n\ndef other\nend\n"
    base = _repo(tmp_path, {"lib/session.rb": ruby, "src/cli.py": CLI}, ["lib/session.rb#fetch"])
    replace_text(tmp_path, "lib/session.rb", "def other", "# irminsul:part fetch\ndef other")
    _repoint(tmp_path, ["src/cli.py#fix"])

    assert CHANGED in check_codes(tmp_path, "--diff", base)


def test_evidence_git_no_longer_lists_is_gone_though_it_is_on_disk(tmp_path: Path) -> None:
    _repo(tmp_path, {"src/cli.py": CLI}, ["src/cli.py#fix"])
    git(tmp_path, "rm", "-q", "--cached", "src/cli.py")
    write(tmp_path, ".gitignore", "src/cli.py\n")
    ends = _ends(tmp_path, ["src"])

    assert (tmp_path / "src" / "cli.py").is_file()
    assert ends.gone("src/cli.py") and ends.gone("src/cli.py#fix")
