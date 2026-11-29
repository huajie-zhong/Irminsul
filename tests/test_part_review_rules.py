"""Tests written from the rules: the review queue and the seals read evidence by its part."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from .conftest import (
    check_codes,
    check_findings,
    commit_all,
    git,
    git_init,
    invoke_json,
    replace_text,
    reviewed,
    write,
    write_config,
    write_doc,
)

DOC = "docs/components/rules.md"
CHANGED = "diff-integrity/governing-claim-changed"
REMOVED = "diff-integrity/claim-removed"
GOVERNS = "governs-evidence"
REVIEW = "review-on-divergence"
FOLLOWS = "follows-evidence"

Edit = tuple[str, str]

CLI = "def check(path):\n    return run(path)\n\n\ndef fix(path):\n    return apply(path)\n"
CLI_WITHOUT_FIX = "def check(path):\n    return run(path)\n"
UTIL = "def helper():\n    return 1\n"
UNREAD_RUBY = "def name\nend\n"
TSCONFIG = '{\n  // strict mode\n  "compilerOptions": {"strict": true}\n}\n'
MARKDOWN = (
    "---\nid: limits\ntitle: limits\nstatus: stable\ndescribes: []\n---\n\n"
    "# Rules\n\n## Daily limits\n\nFive a day.\n\n## Fees\n\nOne a day.\n"
)
RUBY = (
    "# irminsul:part first\ndef first\n  value = 10\nend\n# irminsul:end first\n\n"
    "# irminsul:part second\ndef second\n  value = 20\nend\n# irminsul:end second\n"
)


@dataclass(frozen=True)
class Kind:
    """One file type's evidence file: two parts, an edit to each, and how to make one vanish."""

    name: str
    file: str
    text: str
    a: str
    b: str
    edit_a: Edit
    edit_b: Edit
    vanish: tuple[Edit, ...]
    relayout: Edit

    @property
    def part_a(self) -> str:
        return f"{self.file}#{self.a}"

    @property
    def part_b(self) -> str:
        return f"{self.file}#{self.b}"

    def entry(self, shape: str) -> str:
        return self.file if shape == "bare" else self.part_a

    @property
    def vanished_text(self) -> str:
        return _apply_text(self.text, self.vanish)

    @property
    def reappear(self) -> tuple[Edit, ...]:
        return tuple((new, old) for old, new in self.vanish)


def _apply_text(text: str, edits: tuple[Edit, ...]) -> str:
    for old, new in edits:
        text = text.replace(old, new)
    return text


KINDS = [
    Kind(
        "python",
        "src/cli.py",
        CLI,
        "fix",
        "check",
        ("return apply(path)", "return apply(path, dry=True)"),
        ("return run(path)", "return run(path, strict=True)"),
        (("def fix(path):", "def repair(path):"),),
        ("return apply(path)", "return apply( path )"),
    ),
    Kind(
        "markdown",
        "docs/components/limits.md",
        MARKDOWN,
        "daily-limits",
        "fees",
        ("Five a day.", "Six a day."),
        ("One a day.", "Two a day."),
        (("## Daily limits", "## Quotas"),),
        ("Five a day.", "Five  a  day."),
    ),
    Kind(
        "toml",
        "src/settings.toml",
        "[limits]\ndaily = 5\nmonthly = 9\n",
        "limits.daily",
        "limits.monthly",
        ("daily = 5", "daily = 6"),
        ("monthly = 9", "monthly = 10"),
        (("daily = 5", "weekly = 5"),),
        ("daily = 5", "daily  =  5"),
    ),
    Kind(
        "yaml",
        "src/deploy.yml",
        "steps:\n  build: 1\n  test: 2\n",
        "steps.build",
        "steps.test",
        ("build: 1", "build: 11"),
        ("test: 2", "test: 22"),
        (("build: 1", "compile: 1"),),
        ("build: 1", "build:   1"),
    ),
    Kind(
        "json",
        "src/package.json",
        '{\n  "scripts": {\n    "build": "make",\n    "test": "pytest"\n  }\n}\n',
        "scripts.build",
        "scripts.test",
        ('"make"', '"make all"'),
        ('"pytest"', '"pytest -q"'),
        (('"build": "make"', '"compile": "make"'),),
        ('"build": "make"', '"build":   "make"'),
    ),
    Kind(
        "marker",
        "lib/session.rb",
        RUBY,
        "first",
        "second",
        ("value = 10", "value = 11"),
        ("value = 20", "value = 21"),
        (
            ("irminsul:part first", "irminsul:part third"),
            ("irminsul:end first", "irminsul:end third"),
        ),
        ("value = 10", "value  =  10"),
    ),
]
KIND = pytest.mark.parametrize("kind", KINDS, ids=lambda kind: kind.name)
# Where the type of the file does not decide the answer, one type stands for the six:
# how each type's parts are found and compared is the business of `tests/test_parts.py`.
SOME = pytest.mark.parametrize("kind", [KINDS[0]], ids=lambda kind: kind.name)
DELETED = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="BACKLOG.md list-review-changed-misses-a-claim-on-a-deleted-or-renamed-file",
)
SHAPE = pytest.mark.parametrize("shape", ["bare", "part"])
CITING = pytest.mark.parametrize("relation", [GOVERNS, REVIEW])
PYTHON = KINDS[0]
MARKER = KINDS[5]


@dataclass(frozen=True)
class Claim:
    id: str = "hints-advise"
    relation: str = GOVERNS
    evidence: tuple[str, ...] = ()
    sentence: str = "A hint never fails a run."
    state: str = "implemented"
    claim_kind: str = "invariant"


def _write_claims(root: Path, *claims: Claim, doc: str = DOC) -> None:
    lines: list[str] = ["claims:"] if claims else []
    for claim in claims:
        lines += [
            f"  - id: {claim.id}",
            f"    state: {claim.state}",
            f"    kind: {claim.claim_kind}",
            f"    relation: {claim.relation}",
            f"    claim: {claim.sentence}",
            "    evidence:",
            *(f"      - {entry}" for entry in claim.evidence),
        ]
    write_doc(root, doc, doc_id=Path(doc).stem, body="Hints advise.", frontmatter_extra=lines)


def _doc(root: Path, evidence: list[str], *, doc: str = DOC, **fields: str) -> None:
    _write_claims(root, Claim(evidence=tuple(evidence), **fields), doc=doc)


def _files(*, omit: tuple[str, ...] = (), **override: str) -> dict[str, str]:
    files = {kind.file: kind.text for kind in KINDS}
    files |= {"src/util.py": UTIL, "lib/x.rb": UNREAD_RUBY}
    files |= override
    return {rel: text for rel, text in files.items() if rel not in omit}


def _repo(
    root: Path,
    evidence: list[str],
    *,
    omit: tuple[str, ...] = (),
    files: dict[str, str] | None = None,
    **fields: str,
) -> str:
    """A repository whose one claim cites `evidence`, committed: the base of a change."""
    write_config(root, source_roots=["src", "lib"], enabled=["frontmatter"])
    for rel, text in _files(omit=omit, **(files or {})).items():
        write(root, rel, text)
    _doc(root, evidence, **fields)
    git_init(root)
    return commit_all(root, "base")


def _edit(root: Path, rel: str, *edits: Edit, message: str = "edit") -> None:
    for old, new in edits:
        replace_text(root, rel, old, new)
    commit_all(root, message)


def _repoint(root: Path, evidence: list[str], *, message: str = "re-point", **fields: str) -> None:
    _doc(root, evidence, **fields)
    commit_all(root, message)


def _queued(root: Path, *args: str) -> list[str]:
    """The entries `list review --changed` names for the claims it queues."""
    items = invoke_json(root, "list", "review", "--changed", *args)["items"]
    return sorted(
        marker.removeprefix("evidence:")
        for item in items
        if "governing-claim" in item["markers"]
        for marker in item["markers"]
        if marker.startswith("evidence:")
    )


def _asked(root: Path, *args: str) -> list[str]:
    """The entries `context --after-edit` names for the claims it asks about."""
    reviews = invoke_json(root, "context", "--after-edit", *args)["claim_reviews"]
    return sorted(entry for review in reviews for entry in review["evidence"])


def _assert_names(root: Path, base: str | None, expected: list[str], *, both: bool = False) -> None:
    """What the queue names. One function selects the claims for `list review --changed`
    and `context --after-edit`, and the second runs every check besides, so it is asked
    with `both` where a rule first reaches a kind of change and not in every case."""
    args = ["--base-ref", base] if base else []
    assert _queued(root, *args) == sorted(expected), "list review --changed"
    if both:
        assert _asked(root, *args) == sorted(expected), "context --after-edit"


def _codes(root: Path, base: str) -> list[str]:
    return check_codes(root, "--diff", base)


def _severities(root: Path, base: str, code: str = CHANGED) -> list[str]:
    return [f["severity"] for f in check_findings(root, "--diff", base) if f["code"] == code]


# ---------------------------------------------------------------- R1: a report is never queued


@SOME
@SHAPE
def test_a_follows_evidence_claim_is_never_queued(tmp_path: Path, kind: Kind, shape: str) -> None:
    base = _repo(tmp_path, [kind.entry(shape)], relation=FOLLOWS)
    _edit(tmp_path, kind.file, kind.edit_a)

    _assert_names(tmp_path, base, [])


def test_rewriting_the_evidence_of_a_follows_evidence_claim_queues_nothing(tmp_path: Path) -> None:
    base = _repo(tmp_path, [PYTHON.part_a], relation=FOLLOWS)
    _repoint(tmp_path, [PYTHON.part_b], relation=FOLLOWS)

    _assert_names(tmp_path, base, [])


# ------------------------------------------- R2: before an edit, a file lists the claims on it


@SOME
@SHAPE
def test_before_an_edit_a_file_lists_the_claims_that_cite_it_by_the_entry_as_written(
    tmp_path: Path, kind: Kind, shape: str
) -> None:
    entry = kind.entry(shape)
    write_config(tmp_path, source_roots=["src", "lib"], enabled=["frontmatter"])
    for rel, text in _files().items():
        write(tmp_path, rel, text)
    _write_claims(
        tmp_path,
        Claim(id="governs", relation=GOVERNS, evidence=(entry,)),
        Claim(id="reviews", relation=REVIEW, evidence=(entry,)),
        Claim(id="follows", relation=FOLLOWS, evidence=(entry,)),
    )
    git_init(tmp_path)
    commit_all(tmp_path, "base")

    reviews = invoke_json(tmp_path, "context", kind.file)["claim_reviews"]

    assert sorted(review["claim_id"] for review in reviews) == ["governs", "reviews"]
    for review in reviews:
        assert review["evidence"] == [entry]
        assert entry in review["question"]


def test_before_an_edit_a_claim_with_other_files_is_listed_for_the_file_asked_about(
    tmp_path: Path,
) -> None:
    _repo(tmp_path, [PYTHON.part_a, MARKER.part_a])

    [review] = invoke_json(tmp_path, "context", PYTHON.file)["claim_reviews"]

    assert PYTHON.part_a in review["evidence"]
    assert PYTHON.part_a in review["question"]


# --------------------------------------- R3: a bare path keeps its claim whenever its file changed


@SOME
@CITING
def test_a_bare_path_is_kept_by_a_change_to_any_part_of_its_file(
    tmp_path: Path, kind: Kind, relation: str
) -> None:
    base = _repo(tmp_path, [kind.file], relation=relation)
    _edit(tmp_path, kind.file, kind.edit_b)

    _assert_names(tmp_path, base, [kind.file])


@SOME
def test_a_bare_path_is_kept_by_a_change_that_no_hash_would_see(tmp_path: Path, kind: Kind) -> None:
    base = _repo(tmp_path, [kind.file])
    _edit(tmp_path, kind.file, kind.relayout)

    _assert_names(tmp_path, base, [kind.file])


@SOME
def test_a_bare_path_is_not_kept_by_a_change_to_another_file(tmp_path: Path, kind: Kind) -> None:
    base = _repo(tmp_path, [kind.file])
    _edit(tmp_path, "src/util.py", ("return 1", "return 2"))

    _assert_names(tmp_path, base, [])


@DELETED
@SOME
def test_a_bare_path_is_kept_when_its_file_is_deleted(tmp_path: Path, kind: Kind) -> None:
    base = _repo(tmp_path, [kind.file])
    git(tmp_path, "rm", "-q", kind.file)
    commit_all(tmp_path, "delete")

    _assert_names(tmp_path, base, [kind.file], both=True)


@SOME
def test_a_bare_path_is_kept_when_its_file_is_added(tmp_path: Path, kind: Kind) -> None:
    base = _repo(tmp_path, [kind.file], omit=(kind.file,))
    write(tmp_path, kind.file, kind.text)
    commit_all(tmp_path, "add")

    _assert_names(tmp_path, base, [kind.file])


# ------------------------------------------------ R4 and R5: a part keeps its claim by its hash


@KIND
@CITING
def test_a_change_to_another_part_of_the_file_queues_nothing(
    tmp_path: Path, kind: Kind, relation: str
) -> None:
    base = _repo(tmp_path, [kind.part_a], relation=relation)
    _edit(tmp_path, kind.file, kind.edit_b)

    _assert_names(tmp_path, base, [], both=True)


@KIND
@CITING
def test_a_change_to_the_cited_part_queues_the_entry_as_written(
    tmp_path: Path, kind: Kind, relation: str
) -> None:
    base = _repo(tmp_path, [kind.part_a], relation=relation)
    _edit(tmp_path, kind.file, kind.edit_a)

    _assert_names(tmp_path, base, [kind.part_a], both=kind is PYTHON)


@SOME
def test_a_change_that_only_lays_the_cited_part_out_again_queues_nothing(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a])
    _edit(tmp_path, kind.file, kind.relayout)

    _assert_names(tmp_path, base, [])


@pytest.mark.parametrize(
    "edit",
    [
        ("return apply(path)", "return apply(path)  # as before"),
        ("    return apply(path)", "    # applies the fix\n    return apply(path)"),
        ("    return apply(path)", "\n    return apply(path)"),
    ],
    ids=["trailing comment", "comment on its own line", "blank line"],
)
def test_a_comment_or_blank_line_inside_a_cited_python_function_queues_nothing(
    tmp_path: Path, edit: Edit
) -> None:
    base = _repo(tmp_path, [PYTHON.part_a])
    _edit(tmp_path, PYTHON.file, edit)

    _assert_names(tmp_path, base, [])


@KIND
def test_a_part_that_is_gone_at_the_end_of_the_change_queues_the_entry(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a])
    _edit(tmp_path, kind.file, *kind.vanish)

    _assert_names(tmp_path, base, [kind.part_a], both=True)


@SOME
def test_a_part_that_is_there_only_at_the_end_of_the_change_queues_the_entry(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a], files={kind.file: kind.vanished_text})
    _edit(tmp_path, kind.file, *kind.reappear)

    _assert_names(tmp_path, base, [kind.part_a])


@DELETED
@SOME
def test_a_part_whose_file_is_deleted_queues_the_entry(tmp_path: Path, kind: Kind) -> None:
    base = _repo(tmp_path, [kind.part_a])
    git(tmp_path, "rm", "-q", kind.file)
    commit_all(tmp_path, "delete")

    _assert_names(tmp_path, base, [kind.part_a], both=True)


@SOME
def test_a_part_whose_file_is_added_queues_the_entry(tmp_path: Path, kind: Kind) -> None:
    base = _repo(tmp_path, [kind.part_a], omit=(kind.file,))
    write(tmp_path, kind.file, kind.text)
    commit_all(tmp_path, "add")

    _assert_names(tmp_path, base, [kind.part_a])


UNREADABLE = [
    pytest.param(
        "src/cli.py",
        None,
        ("def check(path):", "def check(path:"),
        "src/cli.py#fix",
        id="python syntax error introduced",
    ),
    pytest.param(
        "src/cli.py",
        CLI.replace("def check(path):", "def check(path:"),
        ("return run(path)", "return run(path, strict=True)"),
        "src/cli.py#fix",
        id="python syntax error before and after",
    ),
    pytest.param(
        "src/tsconfig.json",
        TSCONFIG,
        ("// strict mode", "// the strict mode"),
        "src/tsconfig.json#compilerOptions.strict",
        id="json with comments before and after",
    ),
    pytest.param(
        "src/settings.toml",
        None,
        ("monthly = 9", "monthly = "),
        "src/settings.toml#limits.daily",
        id="toml broken by the change",
    ),
    pytest.param(
        "src/deploy.yml",
        None,
        ("test: 2", "test: [2"),
        "src/deploy.yml#steps.build",
        id="yaml broken by the change",
    ),
]


@pytest.mark.parametrize(("file", "base_text", "edit", "entry"), UNREADABLE)
def test_a_part_that_cannot_be_read_at_either_end_queues_the_entry(
    tmp_path: Path, file: str, base_text: str | None, edit: Edit, entry: str
) -> None:
    """Nothing can say whether the part changed, so the file's change decides."""
    base = _repo(tmp_path, [entry], files={file: base_text} if base_text else None)
    _edit(tmp_path, file, edit)

    _assert_names(tmp_path, base, [entry])


# -------------------------------------------------------- R6: several entries on one claim


@SOME
def test_a_claim_with_several_entries_names_only_the_entries_that_kept_it(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a, kind.part_b])
    _edit(tmp_path, kind.file, kind.edit_b)

    _assert_names(tmp_path, base, [kind.part_b])


@SOME
def test_a_claim_with_several_entries_names_every_one_that_changed(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a, kind.part_b])
    _edit(tmp_path, kind.file, kind.edit_a, kind.edit_b)

    _assert_names(tmp_path, base, [kind.part_a, kind.part_b])


@SOME
def test_a_file_cited_bare_and_by_a_part_is_kept_by_the_bare_entry(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.file, kind.part_a])
    _edit(tmp_path, kind.file, kind.edit_b)

    _assert_names(tmp_path, base, [kind.file])


def test_a_claim_over_three_files_names_the_one_file_that_changed(tmp_path: Path) -> None:
    toml = KINDS[2]
    entries = [PYTHON.part_a, toml.part_a, MARKER.part_a]
    base = _repo(tmp_path, entries)
    _edit(tmp_path, toml.file, toml.edit_a)

    _assert_names(tmp_path, base, [toml.part_a])


# --------------------------------------- R7: a governing claim whose evidence list was rewritten


@SOME
def test_replacing_an_entry_queues_the_entry_written_in(tmp_path: Path, kind: Kind) -> None:
    base = _repo(tmp_path, [kind.part_a])
    _repoint(tmp_path, [kind.part_b])

    _assert_names(tmp_path, base, [kind.part_b], both=True)


@SOME
def test_adding_an_entry_queues_the_entry_written_in(tmp_path: Path, kind: Kind) -> None:
    base = _repo(tmp_path, [kind.part_a])
    _repoint(tmp_path, [kind.part_a, kind.part_b])

    _assert_names(tmp_path, base, [kind.part_b])


@SOME
def test_only_taking_an_entry_out_queues_what_the_claim_still_cites(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a, kind.part_b])
    _repoint(tmp_path, [kind.part_b])

    _assert_names(tmp_path, base, [kind.part_b])


@SOME
def test_narrowing_a_bare_path_to_a_part_queues_the_part(tmp_path: Path, kind: Kind) -> None:
    base = _repo(tmp_path, [kind.file])
    _repoint(tmp_path, [kind.part_a])

    _assert_names(tmp_path, base, [kind.part_a])


@SOME
def test_putting_the_entries_in_another_order_is_not_a_rewrite(tmp_path: Path, kind: Kind) -> None:
    base = _repo(tmp_path, [kind.part_a, kind.part_b])
    _repoint(tmp_path, [kind.part_b, kind.part_a])

    _assert_names(tmp_path, base, [])


def test_a_rewrite_is_read_when_the_change_also_renames_the_doc(tmp_path: Path) -> None:
    base = _repo(tmp_path, [PYTHON.part_a])
    git(tmp_path, "mv", DOC, "docs/components/rulebook.md")
    _doc(tmp_path, [PYTHON.part_b], doc="docs/components/rulebook.md")
    commit_all(tmp_path, "rename and re-point")

    _assert_names(tmp_path, base, [PYTHON.part_b], both=True)


def test_a_reorder_is_not_a_rewrite_when_the_change_also_renames_the_doc(tmp_path: Path) -> None:
    base = _repo(tmp_path, [PYTHON.part_a, PYTHON.part_b])
    git(tmp_path, "mv", DOC, "docs/components/rulebook.md")
    _doc(tmp_path, [PYTHON.part_b, PYTHON.part_a], doc="docs/components/rulebook.md")
    commit_all(tmp_path, "rename and reorder")

    _assert_names(tmp_path, base, [])


def test_a_claim_the_change_added_is_not_a_rewrite(tmp_path: Path) -> None:
    write_config(tmp_path, source_roots=["src", "lib"], enabled=["frontmatter"])
    for rel, text in _files().items():
        write(tmp_path, rel, text)
    _write_claims(tmp_path)
    git_init(tmp_path)
    base = commit_all(tmp_path, "base")

    _repoint(tmp_path, [PYTHON.part_a])

    _assert_names(tmp_path, base, [])


# ------------------------------------------------------ uncommitted work, with no base ref


def test_uncommitted_edits_are_read_against_head_by_part(tmp_path: Path) -> None:
    _repo(tmp_path, [MARKER.part_a])

    replace_text(tmp_path, MARKER.file, *MARKER.edit_b)
    _assert_names(tmp_path, None, [])

    replace_text(tmp_path, MARKER.file, *MARKER.edit_a)
    _assert_names(tmp_path, None, [MARKER.part_a])


def test_an_uncommitted_rewrite_of_the_evidence_is_queued_against_head(tmp_path: Path) -> None:
    _repo(tmp_path, [PYTHON.part_a, PYTHON.part_b])

    _doc(tmp_path, [PYTHON.part_b, KINDS[2].part_a])

    _assert_names(tmp_path, None, [KINDS[2].part_a])


def test_an_uncommitted_repair_is_quiet_and_an_uncommitted_re_pointing_is_not(
    tmp_path: Path,
) -> None:
    head = _repo(tmp_path, [PYTHON.part_b])
    _doc(tmp_path, [PYTHON.part_a])
    assert CHANGED in _codes(tmp_path, head)

    git(tmp_path, "checkout", "--", DOC)
    replace_text(tmp_path, PYTHON.file, "def check(path):", "def verify(path):")
    _doc(tmp_path, [PYTHON.part_a])
    assert CHANGED not in _codes(tmp_path, head)


# ------------------------------------------------------ S1 and S2: the removal seal


def _remove_the_claim(root: Path) -> None:
    _write_claims(root)
    commit_all(root, "drop the claim")


@SOME
@SHAPE
def test_removing_a_review_claim_whose_entry_still_exists_is_reported(
    tmp_path: Path, kind: Kind, shape: str
) -> None:
    base = _repo(tmp_path, [kind.entry(shape)], relation=REVIEW)
    _remove_the_claim(tmp_path)

    assert REMOVED in _codes(tmp_path, base)


@SOME
def test_removing_a_review_claim_whose_part_is_gone_is_not_reported(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a], relation=REVIEW)
    _edit(tmp_path, kind.file, *kind.vanish)
    _remove_the_claim(tmp_path)

    assert REMOVED not in _codes(tmp_path, base)


@SOME
def test_removing_a_review_claim_whose_file_is_deleted_is_not_reported(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.file], relation=REVIEW)
    git(tmp_path, "rm", "-q", kind.file)
    commit_all(tmp_path, "delete")
    _remove_the_claim(tmp_path)

    assert REMOVED not in _codes(tmp_path, base)


@SOME
def test_removing_a_review_claim_with_every_entry_still_there_is_reported(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a, kind.part_b], relation=REVIEW)
    _remove_the_claim(tmp_path)
    assert REMOVED in _codes(tmp_path, base)


@SOME
def test_removing_a_review_claim_with_one_entry_gone_is_not_reported(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a, kind.part_b], relation=REVIEW)
    _edit(tmp_path, kind.file, *kind.vanish)
    _remove_the_claim(tmp_path)

    assert REMOVED not in _codes(tmp_path, base)


@pytest.mark.parametrize(("file", "base_text", "edit", "entry"), UNREADABLE)
def test_removing_a_review_claim_whose_file_cannot_be_read_is_reported(
    tmp_path: Path, file: str, base_text: str | None, edit: Edit, entry: str
) -> None:
    """The part may be in what was not read, so it is not taken for gone."""
    base = _repo(tmp_path, [entry], relation=REVIEW, files={file: base_text} if base_text else None)
    _edit(tmp_path, file, edit)
    _remove_the_claim(tmp_path)

    assert REMOVED in _codes(tmp_path, base)


@SOME
@SHAPE
def test_removing_a_follows_evidence_claim_is_never_reported(
    tmp_path: Path, kind: Kind, shape: str
) -> None:
    base = _repo(tmp_path, [kind.entry(shape)], relation=FOLLOWS)
    _remove_the_claim(tmp_path)

    assert REMOVED not in _codes(tmp_path, base)


# ----------------------------------------------------- G1: the claim itself changed


@pytest.mark.parametrize(
    "fields",
    [
        {"sentence": "A hint may fail a run."},
        {"state": "available"},
        {"claim_kind": "contract"},
    ],
    ids=["sentence", "state", "kind"],
)
def test_changing_the_sentence_state_or_kind_of_a_governing_claim_is_reported(
    tmp_path: Path, fields: dict[str, str]
) -> None:
    base = _repo(tmp_path, [PYTHON.part_a])
    _repoint(tmp_path, [PYTHON.part_a], **fields)

    assert CHANGED in _codes(tmp_path, base)


def test_an_unchanged_governing_claim_is_not_reported(tmp_path: Path) -> None:
    base = _repo(tmp_path, [PYTHON.part_a])
    _edit(tmp_path, PYTHON.file, PYTHON.edit_a)

    assert CHANGED not in _codes(tmp_path, base)


# ------------------------------------- G2 and G9: a repair is quiet, and read by the queue


@KIND
def test_re_pointing_an_entry_whose_name_is_gone_is_a_quiet_repair_that_is_queued(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a])
    _edit(tmp_path, kind.file, *kind.vanish)
    _repoint(tmp_path, [kind.part_b])

    assert CHANGED not in _codes(tmp_path, base)
    _assert_names(tmp_path, base, [kind.part_b])


@SOME
def test_taking_out_only_an_entry_whose_name_is_gone_is_a_quiet_repair_that_is_queued(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a, kind.part_b])
    _edit(tmp_path, kind.file, *kind.vanish)
    _repoint(tmp_path, [kind.part_b])

    assert CHANGED not in _codes(tmp_path, base)
    _assert_names(tmp_path, base, [kind.part_b])


def test_re_pointing_from_a_deleted_function_is_a_quiet_repair(tmp_path: Path) -> None:
    base = _repo(tmp_path, [PYTHON.part_a])
    write(tmp_path, PYTHON.file, CLI_WITHOUT_FIX)
    _repoint(tmp_path, [PYTHON.part_b])

    assert CHANGED not in _codes(tmp_path, base)
    _assert_names(tmp_path, base, [PYTHON.part_b])


@pytest.mark.parametrize("entry", ["src/util.py#helper", "src/util.py"])
def test_re_pointing_from_a_deleted_file_is_a_quiet_repair(tmp_path: Path, entry: str) -> None:
    base = _repo(tmp_path, [entry])
    git(tmp_path, "rm", "-q", "src/util.py")
    _repoint(tmp_path, [PYTHON.part_a])

    assert CHANGED not in _codes(tmp_path, base)
    _assert_names(tmp_path, base, [PYTHON.part_a])


def test_re_pointing_from_a_part_of_a_file_no_finder_reads_is_a_quiet_repair(
    tmp_path: Path,
) -> None:
    """`lib/x.rb` has no finder and no marker, so `#name` never named anything."""
    base = _repo(tmp_path, ["lib/x.rb#name"])
    _repoint(tmp_path, [PYTHON.part_a])

    assert CHANGED not in _codes(tmp_path, base)
    _assert_names(tmp_path, base, [PYTHON.part_a])


# ------------------------------------------------- G3: taking nothing out is quiet


@SOME
def test_adding_an_entry_is_quiet_and_queued(tmp_path: Path, kind: Kind) -> None:
    base = _repo(tmp_path, [kind.part_a])
    _repoint(tmp_path, [kind.part_a, kind.part_b])

    assert CHANGED not in _codes(tmp_path, base)
    _assert_names(tmp_path, base, [kind.part_b])


@SOME
def test_putting_the_entries_in_another_order_is_quiet_and_asks_nothing(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a, kind.part_b])
    _repoint(tmp_path, [kind.part_b, kind.part_a])

    assert CHANGED not in _codes(tmp_path, base)
    _assert_names(tmp_path, base, [])


# ---------------------------------------- G4: taking out an entry whose target is still there


@SOME
def test_re_pointing_an_entry_whose_target_is_still_there_is_reported(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a])
    _repoint(tmp_path, [kind.part_b])

    assert CHANGED in _codes(tmp_path, base)


@SOME
def test_narrowing_a_bare_path_to_a_part_is_reported(tmp_path: Path, kind: Kind) -> None:
    base = _repo(tmp_path, [kind.file])
    _repoint(tmp_path, [kind.part_a])

    assert CHANGED in _codes(tmp_path, base)


@SOME
def test_dropping_one_of_two_entries_that_both_resolve_is_reported(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a, kind.part_b])
    _repoint(tmp_path, [kind.part_b])

    assert CHANGED in _codes(tmp_path, base)


def test_replacing_a_part_with_a_part_of_another_file_is_reported(tmp_path: Path) -> None:
    base = _repo(tmp_path, [PYTHON.part_a])
    _repoint(tmp_path, [MARKER.part_a])

    assert CHANGED in _codes(tmp_path, base)


# ------------------------------------- G5: a name that became ambiguous is not gone


AMBIGUOUS = [
    pytest.param(
        KINDS[1],
        (("## Fees", "## Daily limits\n\nNone at night.\n\n## Fees"),),
        id="second markdown heading of the slug",
    ),
    pytest.param(
        MARKER,
        (
            (
                "# irminsul:end second",
                "# irminsul:end second\n# irminsul:part first\nvalue = 99\n# irminsul:end first",
            ),
        ),
        id="marker opened twice",
    ),
    pytest.param(MARKER, (("# irminsul:end first", ""),), id="marker never closed"),
]


@pytest.mark.parametrize(("kind", "edits"), AMBIGUOUS)
def test_re_pointing_an_entry_that_became_ambiguous_is_reported(
    tmp_path: Path, kind: Kind, edits: tuple[Edit, ...]
) -> None:
    base = _repo(tmp_path, [kind.part_a])
    _edit(tmp_path, kind.file, *edits)
    _repoint(tmp_path, [PYTHON.part_a])

    assert CHANGED in _codes(tmp_path, base)


# --------------------------------- G6: an entry in a file that could not be read is not gone


UNREADABLE_BY_THE_CHANGE = [
    pytest.param(
        "src/cli.py",
        ("def check(path):", "def check(path:"),
        "src/cli.py#fix",
        id="python syntax error",
    ),
    pytest.param(
        "src/package.json",
        ('  "scripts"', '  // a note\n  "scripts"'),
        "src/package.json#scripts.build",
        id="json comment",
    ),
    pytest.param(
        "src/settings.toml",
        ("monthly = 9", "monthly = "),
        "src/settings.toml#limits.daily",
        id="broken toml",
    ),
    pytest.param(
        "src/deploy.yml",
        ("test: 2", "test: [2"),
        "src/deploy.yml#steps.build",
        id="broken yaml",
    ),
]


@pytest.mark.parametrize(("file", "edit", "entry"), UNREADABLE_BY_THE_CHANGE)
def test_taking_out_an_entry_in_a_file_that_could_not_be_read_is_reported(
    tmp_path: Path, file: str, edit: Edit, entry: str
) -> None:
    base = _repo(tmp_path, [entry])
    _edit(tmp_path, file, edit)
    _repoint(tmp_path, ["src/util.py#helper"])

    assert CHANGED in _codes(tmp_path, base)


# --------------------------------------- G7: a repair beside any other change is reported


MODIFIERS = [
    pytest.param({"sentence": "A hint may fail a run."}, id="sentence"),
    pytest.param({"state": "available"}, id="state"),
    pytest.param({"claim_kind": "contract"}, id="kind"),
    pytest.param({"relation": FOLLOWS}, id="stops governing as a report"),
    pytest.param({"relation": REVIEW}, id="stops governing as a review"),
]


@pytest.mark.parametrize("fields", MODIFIERS)
def test_a_repair_that_also_changes_the_claim_is_reported(
    tmp_path: Path, fields: dict[str, str]
) -> None:
    base = _repo(tmp_path, [PYTHON.part_a])
    _edit(tmp_path, PYTHON.file, *PYTHON.vanish)
    _repoint(tmp_path, [PYTHON.part_b], **fields)

    assert CHANGED in _codes(tmp_path, base)


@SOME
def test_a_repair_in_any_file_type_that_rewords_the_sentence_is_reported(
    tmp_path: Path, kind: Kind
) -> None:
    base = _repo(tmp_path, [kind.part_a])
    _edit(tmp_path, kind.file, *kind.vanish)
    _repoint(tmp_path, [kind.part_b], sentence="A hint may fail a run.")

    assert CHANGED in _codes(tmp_path, base)


# ---------------------------------------------------------- G8: a trailer answers the finding


TRAILER_CASES = [
    pytest.param([PYTHON.part_a], {"sentence": "A hint may fail a run."}, id="sentence"),
    pytest.param([PYTHON.part_b], {}, id="re-pointed while both resolve"),
    pytest.param([PYTHON.file], {}, id="widened to the bare path"),
]


@pytest.mark.parametrize(("after", "fields"), TRAILER_CASES)
def test_a_trailer_naming_the_claim_turns_the_finding_into_info(
    tmp_path: Path, after: list[str], fields: dict[str, str]
) -> None:
    base = _repo(tmp_path, [PYTHON.part_a])
    _doc(tmp_path, after, **fields)
    commit_all(tmp_path, f"change\n\n{reviewed(CHANGED, DOC, 'hints-advise')}")

    assert _severities(tmp_path, base) == ["info"]


def test_the_same_change_without_a_trailer_is_not_info(tmp_path: Path) -> None:
    base = _repo(tmp_path, [PYTHON.part_a])
    _repoint(tmp_path, [PYTHON.part_a], sentence="A hint may fail a run.")

    severities = _severities(tmp_path, base)

    assert severities
    assert "info" not in severities


def test_a_trailer_naming_another_claim_does_not_answer_the_finding(tmp_path: Path) -> None:
    base = _repo(tmp_path, [PYTHON.part_a])
    _doc(tmp_path, [PYTHON.part_a], sentence="A hint may fail a run.")
    commit_all(tmp_path, f"change\n\n{reviewed(CHANGED, DOC, 'some-other-claim')}")

    assert "info" not in _severities(tmp_path, base)


def test_a_trailer_in_an_earlier_commit_than_the_change_does_not_answer_it(
    tmp_path: Path,
) -> None:
    base = _repo(tmp_path, [PYTHON.part_a])
    write(tmp_path, "notes.txt", "x")
    commit_all(tmp_path, f"note\n\n{reviewed(CHANGED, DOC, 'hints-advise')}")
    _repoint(tmp_path, [PYTHON.part_a], sentence="A hint may fail a run.")

    assert "info" not in _severities(tmp_path, base)
