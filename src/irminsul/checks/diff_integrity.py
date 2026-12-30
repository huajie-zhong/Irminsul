"""Diff integrity — a change must not quietly lower the gates it is judged by.

A pass, not a registered graph check: like `co-change`, it needs the diff range, which
`--diff <base>` or `context --after-edit` puts on the graph; with no base, `--after-edit`
judges the uncommitted work against `HEAD`. It compares files with their content at the
merge base, which a pull request cannot rewrite, and always reports what it finds. The
acknowledgement step accepts a finding by a commit trailer only where its code declares that
answer, so the lists below say what the pass reports, not what a trailer can answer.

- the baseline gained entries, so new findings were recorded instead of fixed;
- an RFC that was implemented at the base changed, or no longer exists. A change whose
  only difference is a reference pointed at a doc the same diff renamed, a comment, or a
  claim's pin and the frontmatter as a re-pin lays it out with one, is not a change;
- a decision record that was accepted at the base no longer exists, or is no longer stable;
- an accepted decision record's `## Decision` was rewritten while its `## Changes` holds no
  more items than it did at the base;
- a decision record the change keeps lost or altered an item its `## Changes` held at the base;
- the body prose of a doc in the foundation layer changed, or such a doc was added,
  deleted or moved across the layer's edge: a hint, since what it says is the owner's. A
  doc added to the layer, or moved into it, by the change that adopts Irminsul is not
  reported;
- a source file's claiming docs changed, so a former owner's prose about it may stay behind;
- the config moved a setting the way that makes a check ask less — a check or a layer rule
  turned off, a threshold widened, the tree moved, the source walk or guidance files
  narrowed — or changed a setting nothing here judges;
- a workflow or action file that mentions irminsul was added, deleted, renamed or edited;
- an anchor, a `claims:` entry, or an `inventory:` entry was deleted while the code it
  named is still there, so a doc stopped asking about code that still exists. The same
  removal is not reported when that code went away in the same change — except for a
  claim that governed its evidence at the base, which only a trailer naming the claim ends;
- a claim was reworded rather than removed — a hint, since nothing separates correcting
  a sentence from emptying it of meaning — unless it is `follows-evidence`, where the
  evidence wins and correcting the report is routine, or `governs-evidence`, where
  `governing-claim-changed` reports the rewording instead;
- a `governs-evidence` claim had its wording, state, kind or relation changed, or lost an
  evidence entry whose target is still there, each of which stops it governing what it
  governed at the base. Re-pointing an entry that names nothing any more is a repair, and
  adding one lets go of nothing: neither is reported, and the review queue lists the claim;
- a claim that asked for review at the base follows its evidence now: a hint, since
  the change may be right that the sentence only reports what the code does. For this
  and for the governing rule above, a claim moved to another doc is the same claim and
  is judged where it is declared now;
- an `inventory:` entry kept its kind and source but asks less than it did — it dropped
  `explained_in`, dropped `complete`, or gained an `omit`. The removal seal keys on
  `(kind, source)` alone, so a contract could otherwise be hollowed out in place.

A record missing at its old path is not reported when git reports it as renamed, or
when a record at another path holds the same text apart from its `id`. A renamed record
is still read at its old path, so the governance it dropped along the way is caught, and
compared without its `id:` line, which has to change with the filename.

The seal on the adoption record is in `adoption_seal`, with its own codes, and what both
modules read of the change is in `judged_change`.
"""

from __future__ import annotations

import json
import posixpath
import re
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, ClassVar, Final, Literal

from pathspec import GitIgnoreSpec
from pydantic import BaseModel

from irminsul.anchors import without_anchor_pins
from irminsul.checks import adoption_seal
from irminsul.checks.base import Answer, Finding, FindingClass, Severity, excerpt
from irminsul.checks.change_range import after_paths
from irminsul.checks.judged_change import (
    CHECK_NAME,
    JudgedChange,
    finding,
    frontmatter_of,
    joined,
    parsed_config,
    read_change,
)
from irminsul.checks.sections import ChangesItem, changes_items, without_opening_day
from irminsul.config import (
    CONFIG_FILENAME,
    LAYER_NAMES,
    IrminsulConfig,
    LayerName,
    in_layer,
    layer_of,
    layer_prefix,
    normalize_layer_path,
    repo_path,
)
from irminsul.declared_tests import governed_as_test, is_test_path
from irminsul.docgraph import DocGraph
from irminsul.evidence import EvidenceReader, Sides
from irminsul.frontmatter_edit import with_claim_pins_of
from irminsul.git.changes import exists_at_ref
from irminsul.markdown_layout import file_body
from irminsul.source_tree import SourceTree

if TYPE_CHECKING:
    from irminsul.git.reader import GitReader

CODE_BASELINE_GREW: Final = "diff-integrity/baseline-grew"
CODE_IMPLEMENTED_RFC_CHANGED: Final = "diff-integrity/implemented-rfc-changed"
CODE_IMPLEMENTED_RFC_REMOVED: Final = "diff-integrity/implemented-rfc-removed"
CODE_ACCEPTED_DECISION_REMOVED: Final = "diff-integrity/accepted-decision-removed"
CODE_DECISION_REWRITTEN: Final = "diff-integrity/decision-rewritten"
CODE_CHANGES_REWRITTEN: Final = "diff-integrity/changes-rewritten"
CODE_FOUNDATION_CHANGED: Final = "diff-integrity/foundation-changed"
CODE_OWNER_CHANGED: Final = "diff-integrity/owner-changed"
CODE_CHECK_DISABLED: Final = "diff-integrity/check-disabled"
CODE_LAYER_RULE_DISABLED: Final = "diff-integrity/layer-rule-disabled"
CODE_SOURCE_EXCLUDED: Final = "diff-integrity/source-excluded"
CODE_EXTRA_DOC_REMOVED: Final = "diff-integrity/extra-doc-removed"
CODE_FILES_DROPPED: Final = "diff-integrity/files-dropped"
CODE_BASE_CONFIG_UNREADABLE: Final = "diff-integrity/base-config-unreadable"
CODE_GATE_FILE_CHANGED: Final = "diff-integrity/gate-file-changed"
CODE_ANCHOR_REMOVED: Final = "diff-integrity/anchor-removed"
CODE_CLAIM_REMOVED: Final = "diff-integrity/claim-removed"
CODE_GOVERNING_CLAIM_CHANGED: Final = "diff-integrity/governing-claim-changed"
CODE_GOVERNING_CLAIM_REMOVED: Final = "diff-integrity/governing-claim-removed"
CODE_CLAIM_REWORDED: Final = "diff-integrity/claim-reworded"
CODE_CLAIM_DOWNGRADED: Final = "diff-integrity/claim-downgraded"
CODE_INVENTORY_REMOVED: Final = "diff-integrity/inventory-removed"
CODE_INVENTORY_WEAKENED: Final = "diff-integrity/inventory-weakened"
CODE_SETTING_WEAKENED: Final = "diff-integrity/setting-weakened"
CODE_UNREVIEWED_SETTING_CHANGE: Final = "diff-integrity/unreviewed-setting-change"
CODE_RULES_NARROWED: Final = "diff-integrity/rules-narrowed"

_DECISION_SLUG: Final = "decision"
_INLINE_LINK_RE = re.compile(r"(?<!!)\[([^\]\n]*)\]\([^)\n]*\)")
_ID_LINE_RE = re.compile(r"(?m)^id:[^\n]*\n")
_GAP_RE = re.compile(r"(?<=\S)[ \t]+")


_EXPLANATIONS: Final[Mapping[str, str]] = {
    CODE_BASELINE_GREW: (
        "The baseline file records findings it did not record at the base of the diff, "
        "so new findings were recorded rather than fixed. Fix them and restore the "
        "baseline, or shrink it. An upgrade whose new rules find problems in old docs "
        "may not be able to fix them all in one change."
    ),
    CODE_IMPLEMENTED_RFC_CHANGED: (
        "An RFC that was implemented at the base of the diff changed. Restore the record "
        "and propose the change in a new RFC. A reference pointed at a doc the same "
        "change renamed is not a change, and neither is an HTML comment added, edited or removed, "
        "which is where an anchor and an ignore comment are written, nor the blank lines and the "
        "gaps between words that taking one out leaves. A claim's pin, and the frontmatter laid "
        "out again as `irminsul anchors --re-pin` writes it with one, is no change either. Any "
        "other edit is."
    ),
    CODE_IMPLEMENTED_RFC_REMOVED: (
        "An RFC that was implemented at the base of the diff no longer exists, and no "
        "record elsewhere holds its text. Restore it, or, when a decision record now "
        "holds what it decided, name its path in a trailer whose reason points at that "
        "record."
    ),
    CODE_ACCEPTED_DECISION_REMOVED: (
        "A decision record that was accepted at the base of the diff no longer exists, "
        "and no record elsewhere holds its text, or its `status` is no longer `stable`. "
        "Either way its decision stops being in force. Restore the record or its status, "
        "or, when another record now holds what it decided or the decision is given up, "
        "name the path the record had at the base in a trailer whose reason says which."
    ),
    CODE_DECISION_REWRITTEN: (
        "The `## Decision` of a decision record that was accepted at the base of the diff "
        "reads differently now, and its `## Changes` holds no more items than it did there. A "
        "changed decision is edited in place: rewrite the Decision and add an item at the end "
        "of `## Changes`, the record's last section, such as `- 2026-11-02: What changed.`: "
        "today's date, one sentence on what changed in the Decision, and a link to the RFC it "
        "came from where there is one. A record that has no `## Changes` yet gains the "
        "section. An edit that changes no decision, such as a corrected typo or an accepted "
        "rule marked as implemented, takes the same item. The items are counted over the "
        "whole change, so rewording an old one adds none and one new item answers every edit "
        "the change made to that Decision. Restore the Decision when the edit was not meant."
    ),
    CODE_CHANGES_REWRITTEN: (
        "An item that a decision record's `## Changes` held at the base of the diff is gone "
        "or reads differently now. An item says what was decided on its day, so it is not "
        "edited once merged: restore its words, and add an item at the end for what changed "
        "since. Rewrapping an item, moving it, retargeting a link in it and reducing an inline "
        "link to its text change no word of it. An item that opened with no `YYYY-MM-DD:` "
        "date at the base may gain one, as `adr-structure/malformed-changes` asks: put it "
        "before the item's words, in place of a `YYYY-MM-DD` day written without the colon, "
        "and keep the rest, a day in another form included. An item that said nothing at the "
        "base is not compared, so it may gain its words. A record the change deletes has "
        "no item compared."
    ),
    CODE_FOUNDATION_CHANGED: (
        "The body prose of a doc in the foundation layer differs from the base of the "
        "diff: it was edited, added or deleted, or moved into or out of the layer. The "
        "foundation is what the other docs answer to, so what it says is the owner's to "
        "change, and nothing here judges whether this change is right. Frontmatter, "
        "comments such as an anchor or a claim marker, white space, backticks and "
        "where an inline link points are not read as prose, and neither is a rename "
        "inside the layer once git sees it. Undo the change, or, when the owner agreed "
        "to it, name the doc in a trailer. A doc added to the layer, or moved into it, by "
        "a change whose base holds neither irminsul.toml nor a baseline is not reported, "
        "since that change adopts Irminsul."
    ),
    CODE_OWNER_CHANGED: (
        "A doc no longer claims a source file it claimed at the base, another doc does, "
        "and the first still names it in a sentence, which the finding quotes; `irminsul list "
        "review --changed` lists every such sentence. The finding stands while any sentence "
        "of that doc names the file, so take the name out of what the doc no longer has to "
        "say. A sentence that rightly still names it, as one that says where the file went, "
        "is acknowledged by the trailer that names the file."
    ),
    CODE_CHECK_DISABLED: (
        "The change removed a check from `checks.enabled`, or moved `paths.docs_root` so "
        "a different tree is judged, and the gate that judges this change got weaker. "
        "Restore it."
    ),
    CODE_LAYER_RULE_DISABLED: (
        "The change turned off a layer rule, or moved a layer's folder so its rules judge "
        "a different one, and the gate that judges this change got weaker. Restore it."
    ),
    CODE_SOURCE_EXCLUDED: (
        "The change made the source walk read fewer files: an added source exclude or "
        "include, a removed source root, test root or language, emptied test patterns, or "
        "gitignore honoured. Whether the files no longer read hold documented code is "
        "not something a check can tell. A removed root or emptied patterns that leave "
        "their files on disk are `diff-integrity/files-dropped` instead."
    ),
    CODE_EXTRA_DOC_REMOVED: (
        "The change removed a file from `paths.extra_docs`, so the checks that read "
        "guidance files no longer read it, or from `paths.history_docs`, so `links` no "
        "longer checks it as a history file; the message names the list. Whether it held "
        "guidance to keep true, or links to keep working, is not something a check can "
        "tell. An entry removed while its file is still on disk is "
        "`diff-integrity/files-dropped` instead, unless it left `paths.history_docs` and "
        "the file is still read as a doc or a guidance file."
    ),
    CODE_FILES_DROPPED: (
        "The change narrowed a setting that names files, and files it covered are still "
        "on disk with nothing the change keeps doing for them what the setting did: a "
        "source root removed "
        "while it holds files no remaining source or test root reaches, which the checks "
        "stop reading; a test root removed while it holds test files no remaining test "
        "root reaches, which leaves them outside the rule that every test has an owner; "
        "`paths.test_patterns` emptied while files only they named as tests are there, "
        "which the checks now read as source; a file removed from `paths.extra_docs` "
        "that still exists, which is no longer read as guidance, though `links` still "
        "checks its links when `paths.history_docs` names it (one read as guidance "
        "without the setting, such as `docs/CONTRIBUTING.md`, is reported too); or a "
        "file removed from "
        "`paths.history_docs` that still exists and is read as neither a doc nor a "
        "guidance file, whose links are no longer checked. Restore the setting, or "
        "remove the files in the same change. "
        "The finding names the files, and its subject is the setting's dotted name."
    ),
    CODE_GATE_FILE_CHANGED: (
        "The change added, deleted, renamed or edited a file under `.github/workflows/`, "
        "or an `action.yml` or `action.yaml`, whose text mentions irminsul at the base "
        "of the diff or now. The passes that compare a change with its base run only "
        "when CI asks for them, so a change that edits the file asking can switch off "
        "the thing judging it. What the edit means is not read: a comment counts the "
        "same as a dropped flag. The finding's subject is the file's path: the path it "
        "had when deleted, otherwise its path now. Not reported when the base holds "
        "neither irminsul.toml nor a baseline, since a change that adopts Irminsul has "
        "nothing to weaken."
    ),
    CODE_ANCHOR_REMOVED: (
        "An `<!-- anchor: ... -->` marker was deleted while the code it pinned is not "
        "known to be gone: it still resolves, or it fails to resolve in a way that does "
        "not show the code went, as a heading two share, a marker left open or a file "
        "that does not parse. An anchor is how a doc asks to be told when that code "
        "changes, so removing it silences the question instead of answering it. Restore "
        "the marker, or, when the paragraph it bound is gone on purpose, or the code went "
        "and nothing can show it, name the anchor in a trailer as `path#symbol`, or as the "
        "path alone when it bound a whole file."
    ),
    CODE_CLAIM_REMOVED: (
        "A `claims:` entry was deleted while none of the evidence it cited is gone: "
        "each file is still there, and each part it named, or a part that stopped "
        "resolving without leaving its file, as a heading two now share. The claim is "
        "what makes the prose around it checkable. Restore it, or, if the behaviour "
        "really went away, remove the code it cited in the same change."
    ),
    CODE_GOVERNING_CLAIM_REMOVED: (
        "A claim that governed its evidence at the base of the diff was deleted, "
        "renamed, or deleted along with its doc. A contract does not end because the "
        "code it governed was deleted in the same change: that is exactly the change "
        "it would forbid. Restore the claim."
    ),
    CODE_CLAIM_REWORDED: (
        "A claim's sentence changed while its id stayed the same, so it is a "
        "rewording rather than a removal. Nothing can tell a correction from a "
        "claim quietly emptied of meaning, so re-read it against the evidence it "
        "cites. A `follows-evidence` claim is exempt: the evidence wins there, and "
        "correcting the report is routine. A `governs-evidence` claim is exempt too, and "
        "`governing-claim-changed` reports its rewording instead."
    ),
    CODE_GOVERNING_CLAIM_CHANGED: (
        "A claim that governs its evidence was rewritten, or stopped governing it. "
        "Such a claim is a contract: the implementation answers to it, so changing "
        "its words — or its `relation` — is a change of intent, not doc maintenance, "
        "and it must not ride along with the change it would otherwise forbid. Restore "
        "the wording. A change to its evidence alone is reported only where it takes "
        "out an entry whose target is still there."
    ),
    CODE_INVENTORY_WEAKENED: (
        "An `inventory:` entry kept its kind and source but asks less of the code "
        "than it did at the base of the diff: it stopped requiring the prose to "
        "explain each item, stopped demanding completeness, or added an `omit`. "
        "Each of those silences a live identity without removing the entry, which "
        "the removal seal watches. Restore the contract."
    ),
    CODE_SETTING_WEAKENED: (
        "A setting that decides how much a check asks was weakened: the check was "
        "switched off through its own `enabled` key, a threshold it fires above was "
        "widened, the glossary it reads was repointed, a declared source was removed "
        "or given another path or ref, or the link cache was moved, kept longer or given "
        "a longer request timeout. None of these touch `checks.enabled`, so the check stays listed while "
        "asking less. Restore the setting."
    ),
    CODE_RULES_NARROWED: (
        "A configured rule stopped watching something: a `surface.rules` entry's "
        "`(kind, globs)` pair, or a framework pack. Compared by what the rule watched "
        "rather than by list length, since an edited rule and a deleted one shorten the "
        "list alike. Whether anything documented depended on it is not something a "
        "check can tell."
    ),
    CODE_UNREVIEWED_SETTING_CHANGE: (
        "A setting changed and no rule here judges whether that weakens the gate. Every "
        "field of the config schema is compared, so a setting added later is reported "
        "from the day it exists instead of being a free bypass until somebody seals it. "
        "Nothing is asserted to be wrong: it asks a reader to confirm."
    ),
    CODE_INVENTORY_REMOVED: (
        "An `inventory:` entry was deleted while its source still exists, so a "
        "watched surface stopped being watched. Restore it, narrowing it with `omit` "
        "if some items should not be listed, or, when the doc gives the surface up on "
        "purpose, name the entry in a trailer as `source#kind`."
    ),
    CODE_CLAIM_DOWNGRADED: (
        "A claim that asked for a review when it and its evidence part, by stating "
        "`relation: review-on-divergence` or no relation at the base of the diff, now "
        "has `relation: follows-evidence`. A claim that follows its evidence is a "
        "report: nothing asks which side is wrong when they part, and removing it "
        "later is not reported. The relation is read at the base, so this is asked once, "
        "in the change that makes the move. Restore the relation, or, when the sentence "
        "only reports what the code does, name the claim in a trailer."
    ),
    CODE_BASE_CONFIG_UNREADABLE: (
        "The config at the base of the diff does not load with this version, and no "
        "earlier version of it does, so config weakening is not compared, and sealed "
        "folders and the rules the adoption record is judged by come from the change's "
        "own config. A base config that does not load while an earlier version does is "
        "read as that version, and nothing is reported. Review the config changes by "
        "hand."
    ),
}
_CLASSES: Final[Mapping[str, FindingClass]] = {
    CODE_BASELINE_GREW: FindingClass.certain,
    CODE_IMPLEMENTED_RFC_CHANGED: FindingClass.certain,
    CODE_IMPLEMENTED_RFC_REMOVED: FindingClass.certain,
    CODE_ACCEPTED_DECISION_REMOVED: FindingClass.certain,
    CODE_DECISION_REWRITTEN: FindingClass.certain,
    CODE_CHANGES_REWRITTEN: FindingClass.certain,
    CODE_FOUNDATION_CHANGED: FindingClass.hint,
    CODE_OWNER_CHANGED: FindingClass.hint,
    CODE_CHECK_DISABLED: FindingClass.certain,
    CODE_LAYER_RULE_DISABLED: FindingClass.certain,
    CODE_SOURCE_EXCLUDED: FindingClass.hint,
    CODE_EXTRA_DOC_REMOVED: FindingClass.hint,
    CODE_FILES_DROPPED: FindingClass.certain,
    CODE_BASE_CONFIG_UNREADABLE: FindingClass.hint,
    CODE_GATE_FILE_CHANGED: FindingClass.certain,
    CODE_ANCHOR_REMOVED: FindingClass.certain,
    CODE_CLAIM_REMOVED: FindingClass.certain,
    CODE_GOVERNING_CLAIM_CHANGED: FindingClass.certain,
    CODE_GOVERNING_CLAIM_REMOVED: FindingClass.certain,
    CODE_CLAIM_REWORDED: FindingClass.hint,
    CODE_CLAIM_DOWNGRADED: FindingClass.hint,
    CODE_INVENTORY_REMOVED: FindingClass.certain,
    CODE_INVENTORY_WEAKENED: FindingClass.certain,
    CODE_SETTING_WEAKENED: FindingClass.certain,
    CODE_UNREVIEWED_SETTING_CHANGE: FindingClass.hint,
    CODE_RULES_NARROWED: FindingClass.hint,
}
_ANSWERS: Final[Mapping[str, Answer]] = {
    CODE_ACCEPTED_DECISION_REMOVED: Answer.trailer(
        "if another record now holds what it decided, or the decision is given up, add this "
        "trailer and say which"
    ),
    CODE_FOUNDATION_CHANGED: Answer.trailer("once the owner agreed, add this trailer and say why"),
    CODE_OWNER_CHANGED: Answer.trailer(
        "if you re-read each sentence of this doc that still names the file and it is right, "
        "add this trailer"
    ),
    CODE_BASE_CONFIG_UNREADABLE: Answer.fix(
        "review the config changes by hand; it ends once the change that repairs the config merges"
    ),
    CODE_BASELINE_GREW: Answer.trailer(
        "if the new findings have to wait, add this trailer and say why"
    ),
    CODE_CLAIM_REWORDED: Answer.trailer(
        "if you re-read the new wording against its evidence and it is right, add this trailer"
    ),
    CODE_CLAIM_DOWNGRADED: Answer.trailer(
        "if the claim only reports what its evidence does, add this trailer"
    ),
    CODE_IMPLEMENTED_RFC_REMOVED: Answer.trailer(
        "if a decision record now holds what the RFC decided, add this trailer and name that record"
    ),
    CODE_ANCHOR_REMOVED: Answer.trailer(
        "if the paragraph the anchor bound is gone on purpose, or its code went and nothing "
        "can show it, add this trailer and say why"
    ),
    CODE_INVENTORY_REMOVED: Answer.trailer(
        "if the doc gives that surface up on purpose, add this trailer and say why"
    ),
    CODE_CLAIM_REMOVED: Answer.trailer("if the claim no longer applies, add this trailer"),
    CODE_GOVERNING_CLAIM_REMOVED: Answer.trailer(
        "if the contract is retired on purpose, add this trailer and say why"
    ),
    CODE_GOVERNING_CLAIM_CHANGED: Answer.trailer(
        "if the change of intent is deliberate, add this trailer and say why"
    ),
    CODE_INVENTORY_WEAKENED: Answer.trailer(
        "if the weaker contract is deliberate, add this trailer and say why"
    ),
    CODE_GATE_FILE_CHANGED: Answer.trailer(
        "if the edit does not weaken the gate, add this trailer"
    ),
    CODE_CHECK_DISABLED: Answer.trailer(
        "if the weaker gate is deliberate, add this trailer and say why"
    ),
    CODE_LAYER_RULE_DISABLED: Answer.trailer(
        "if the weaker rule is deliberate, add this trailer and say why"
    ),
    CODE_SETTING_WEAKENED: Answer.trailer(
        "if the weaker setting is deliberate, add this trailer and say why"
    ),
    CODE_SOURCE_EXCLUDED: Answer.trailer(
        "if the files no longer read hold no documented code, add this trailer"
    ),
    CODE_EXTRA_DOC_REMOVED: Answer.trailer(
        "if the file holds no guidance that must stay true and no link that must keep "
        "working, or is still read as a doc or a guidance file, add this trailer"
    ),
    CODE_FILES_DROPPED: Answer.trailer(
        "if those files are to be left out on purpose, add this trailer and say why"
    ),
    CODE_RULES_NARROWED: Answer.trailer(
        "if nothing documented depended on the rule, add this trailer"
    ),
    CODE_UNREVIEWED_SETTING_CHANGE: Answer.trailer(
        "if the change does not weaken the gate, add this trailer"
    ),
}


class DiffIntegrityPass:
    """A change must not quietly lower the gates it is judged by."""

    name: ClassVar[str] = CHECK_NAME
    explanations: ClassVar[dict[str, str]] = joined(_EXPLANATIONS, adoption_seal.EXPLANATIONS)
    classes: ClassVar[dict[str, FindingClass]] = joined(_CLASSES, adoption_seal.CLASSES)
    answers: ClassVar[dict[str, Answer]] = joined(_ANSWERS, adoption_seal.ANSWERS)

    def run(self, graph: DocGraph, selected: Collection[str]) -> list[Finding]:
        change = graph.change
        if change is None:
            return []
        judged = read_change(graph, change)
        if judged is None:
            return []
        return [
            *_base_config_and_baseline(judged),
            *adoption_seal.run_adoption_seal(graph, judged),
            *run_diff_integrity(graph, judged),
        ]


def _base_config_and_baseline(judged: JudgedChange) -> list[Finding]:
    """A configuration at the merge base that does not load, and a baseline that grew."""
    config = judged.config
    change = judged.change
    sides = judged.sides
    git, repo_root = sides.git, sides.repo_root
    changed = change.changed
    base_ref, base = change.base, change.merge_base
    before, after = sides.before, sides.after
    base_text, base_config = judged.base_text, judged.base_config
    out: list[Finding] = []
    if base_text is not None and base_config is None:
        out.append(
            finding(
                CODE_BASE_CONFIG_UNREADABLE,
                Severity.info,
                CONFIG_FILENAME,
                f"no version of {CONFIG_FILENAME} that this checkout holds at or before "
                f"{base_ref} loads, so config changes, sealed folders and the adoption "
                "record are judged by this change's own config",
                "review the config changes by hand",
            )
        )
    base_baseline = judged.base_baseline
    head_baseline = repo_path(config.paths.baseline)
    out.extend(
        _baseline_ratchet(
            changed,
            base_baseline,
            head_baseline,
            git,
            repo_root,
            base,
            base_ref,
            before,
            after,
        )
    )
    return out


def run_diff_integrity(graph: DocGraph, judged: JudgedChange) -> list[Finding]:
    """Findings for the gates the change weakened, but for the baseline and the adoption
    record, whose seals `DiffIntegrityPass.run` calls before this.

    The before side is the merge base, and the after side is the working tree, or `HEAD`
    when the range ends there. Which folders hold sealed records is read from the config at
    the merge base, so a change cannot move them out of its own way.
    """
    config = judged.config
    change = judged.change
    sides = judged.sides
    git, repo_root = sides.git, sides.repo_root
    changed = change.changed
    base_ref, base = change.base, change.merge_base
    ends = EvidenceReader(sides, graph)
    before, after = sides.before, sides.after

    def _read(ref: str, path: str) -> str | None:
        return Sides(git, repo_root, ref, change.head).before(path)

    def listed_after(directory: str) -> list[str]:
        return after_paths(git, repo_root, change.head, directory)

    out: list[Finding] = []
    declared = _declared_now(graph)
    base_config = judged.base_config
    sealing = judged.sealing
    base_baseline = judged.base_baseline
    listed_before = judged.listed_before

    renames = sides.renames
    # `changed_since` passes `--find-renames`, so a renamed doc appears under its new
    # path only, so the base side is read at the old one.
    renamed_from = sides.renamed_from
    renamed_docs = {
        old_path: new_path
        for old_path, new_path in renames.items()
        if old_path.endswith(".md") and new_path.endswith(".md")
    }

    @cache
    def renamed_ids() -> dict[str, str]:
        return {
            _stem(old_path): _stem(new_path)
            for old_path, new_path in renamed_docs.items()
            if _stem(old_path) != _stem(new_path)
            and (text := before(old_path)) is not None
            and frontmatter_of(text).get("id") == _stem(old_path)
        }

    def retargeted(old: str, new: str, path: str, same: Callable[[str], str]) -> bool:
        return _only_retargeted(old, new, path, renamed_docs, renamed_ids, same)

    source_displays = [display for _, display in graph.source.files]

    for path in sorted(changed):
        if not path.endswith(".md"):
            continue
        was_renamed = path in renamed_from
        old = before(renamed_from.get(path, path))
        new = after(path)
        if old is None:
            continue
        # A renamed doc must change its `id:` to match the new filename, so a pure
        # rename is compared without that line — the same tolerance the sealed-record
        # sweep already applies.
        same = _without_id if was_renamed else _normalized
        if new is not None and same(old) == same(new):
            continue
        if (
            new is not None
            and not was_renamed
            and in_layer(sealing, path, "rfcs")
            and _implemented(frontmatter_of(old))
            and retargeted(old, new, path, same)
        ):
            continue
        # A deleted doc is the cheapest way to drop every anchor, claim and inventory
        # entry it held, so it is judged as a removal of all of them rather than
        # skipped. `declared` is tree-wide, so a doc that was split or moved rather
        # than deleted still finds its governance alive somewhere and reports nothing.
        surviving = new if new is not None else ""
        out.extend(
            _removed_governance(
                repo_root,
                config,
                path,
                old,
                surviving,
                declared,
                base_ref,
                source_displays,
                ends.gone,
            )
        )
        claims = _claims_then_and_now(path, old, surviving, declared[1], after)
        out.extend(_rewritten_governing_claims(claims, base_ref, ends.gone))
        out.extend(_downgraded_claims(claims, base_ref))
        if new is None or was_renamed:
            # A renamed sealed record is the `sealed_layers` sweep's business: it finds
            # the record at its new path through the same rename map and says where it
            # moved from. Reporting here too would say the same thing twice.
            continue
        out.extend(_sealed_rewrites(sealing, path, old, new, base_ref, retargeted))

    out.extend(
        _sealed_records(
            sealing,
            config,
            renames,
            before,
            after,
            listed_before,
            listed_after,
            retargeted,
            base_ref,
        )
    )
    adopting = _adopting(git, repo_root, base, base_baseline)
    out.extend(
        _foundation_changes(
            sealing, config, changed, renamed_from, before, after, base_ref, adopting
        )
    )
    out.extend(_owner_changes(graph, changed, base, base_ref, _read, after))
    head_text = after(CONFIG_FILENAME)
    head_config = parsed_config(head_text) if head_text is not None else IrminsulConfig()
    if CONFIG_FILENAME in changed and base_config is not None and head_config is not None:
        disk = _Disk(base_config, head_config, graph, sides)
        out.extend(_config_weakening(base_config, head_config, base_ref, disk.dropped))
    # A change that adopts Irminsul has no gate to weaken, as with its first baseline.
    if not adopting:
        out.extend(_changed_gate_files(changed, renames, renamed_from, before, after, base_ref))
    return out


def _baseline_ratchet(
    changed: frozenset[str],
    base_baseline: str,
    head_baseline: str,
    git: GitReader,
    repo_root: Path,
    base: str,
    base_ref: str,
    before: Callable[[str], str | None],
    after: Callable[[str], str | None],
) -> list[Finding]:
    """A baseline that gained entries since the base, unless the change adopts Irminsul."""
    out: list[Finding] = []
    if base_baseline in changed or head_baseline in changed or base_baseline != head_baseline:
        added = _entries(after(head_baseline)) - _entries(before(base_baseline))
        if added and not _adopting(git, repo_root, base, base_baseline):
            out.append(
                finding(
                    CODE_BASELINE_GREW,
                    Severity.error,
                    head_baseline,
                    f"baseline gained {len(added)} entr{'y' if len(added) == 1 else 'ies'} "
                    f"since {base_ref}",
                    "fix the new findings instead of recording them",
                    subject=head_baseline,
                    about=(base_baseline, head_baseline),
                )
            )
    return out


def _sealed_records(
    sealing: IrminsulConfig,
    config: IrminsulConfig,
    renames: dict[str, str],
    before: Callable[[str], str | None],
    after: Callable[[str], str | None],
    listed_before: Callable[[str], list[str]],
    listed_after: Callable[[str], list[str]],
    retargeted: Callable[[str, str, str, Callable[[str], str]], bool],
    base_ref: str,
) -> list[Finding]:
    """Sealed records the base held that the head no longer has, or whose move weakened them."""
    out: list[Finding] = []
    for kind in _SEALED_KINDS:
        layer = kind.layer
        directory = layer_prefix(sealing, layer)
        head_paths = {
            path
            for folder in sorted({directory, layer_prefix(config, layer)})
            for path in listed_after(folder)
            if _is_record(path)
        }
        head_texts: set[str] | None = None
        for path in sorted(listed_before(directory)):
            if not _is_record(path) or path in head_paths:
                continue
            old = before(path)
            if old is None:
                continue
            moved = renames.get(path)
            if moved is not None and moved in head_paths:
                out.extend(
                    _renamed_record(layer, path, moved, old, after(moved), base_ref, retargeted)
                )
                continue
            if not kind.sealed(frontmatter_of(old)):
                continue
            if head_texts is None:
                head_texts = {
                    _without_id(text)
                    for text in (after(candidate) for candidate in sorted(head_paths))
                    if text is not None
                }
            if _without_id(old) in head_texts:
                continue
            out.append(
                finding(
                    kind.removed,
                    Severity.error,
                    path,
                    f"{kind.noun} at {base_ref} no longer exists",
                    "restore the record",
                    subject=path,
                )
            )
    return out


def _sealed_rewrites(
    sealing: IrminsulConfig,
    path: str,
    old: str,
    new: str,
    base_ref: str,
    retargeted: Callable[[str, str, str, Callable[[str], str]], bool],
) -> list[Finding]:
    """A sealed record edited in place: an implemented RFC, or a decision record.

    An implemented RFC is read as `_sealed_reading` reads it, here and nowhere before: the
    seals on what a doc declares have already read this change as it is written.
    """
    if in_layer(sealing, path, "rfcs") and _implemented(frontmatter_of(old)):
        same = _sealed_reading(new, _normalized)
        if same(old) == same(new) or retargeted(old, new, path, same):
            return []
        return [
            finding(
                CODE_IMPLEMENTED_RFC_CHANGED,
                Severity.error,
                path,
                f"RFC was implemented at {base_ref} and has changed since",
                "restore the record and propose the change in a new RFC",
            )
        ]
    if in_layer(sealing, path, "decisions") and _is_record(path):
        return _record_edits(old, new, path, path, base_ref)
    return []


def _record_edits(old: str, new: str, old_path: str, path: str, base_ref: str) -> list[Finding]:
    """What this change did to a decision record it keeps, at `path` now, that asks for an
    answer.

    Only a record that was accepted at the base is held to its status and its Decision. Its
    `## Changes` is a log whatever its status, so each dated item the base held is looked for
    among the items of now, wherever it stands there: the order is `adr-structure`'s to judge.
    An item with no date is looked for by its words alone, since that check asks for the edit
    that puts one before them, and one with no words is not looked for, since it asks for those.
    """
    since = base_ref if old_path == path else f"{base_ref}, where it was {old_path}"
    about = (old_path, path)
    out: list[Finding] = []
    was, now = _changes_items(old), _changes_items(new)
    if _accepted(frontmatter_of(old)):
        meta = frontmatter_of(new)
        if not _accepted(meta):
            status = meta.get("status")
            reads = f"its `status` is `{status}`" if status else "it has no readable `status`"
            moved = "" if old_path == path else f", now {path},"
            out.append(
                finding(
                    CODE_ACCEPTED_DECISION_REMOVED,
                    Severity.error,
                    old_path,
                    f"accepted decision record at {base_ref}{moved} is no longer stable: {reads}",
                    "restore `status: stable`",
                    subject=old_path,
                    about=about,
                )
            )
        if (
            len(now) <= len(was)
            and _decision(old) is not None
            and _decision_wording(old) != _decision_wording(new)
        ):
            out.append(
                finding(
                    CODE_DECISION_REWRITTEN,
                    Severity.error,
                    path,
                    f"{_decision_rewritten_message(old, new, since)}; its `## Changes` holds "
                    "no more items than it did then",
                    "restore the Decision and keep the code it names, so the two still agree as "
                    "accepted, or keep the edit in place and add a dated item at the end of "
                    "`## Changes`, the record's last section, in the form "
                    "`- YYYY-MM-DD: what changed`",
                    subject=path,
                )
            )
    unmatched = [_unpinned_wording(item.text) for item in now]
    for item in sorted(was, key=lambda item: item.date is None):
        if item.blank:
            continue
        words = _unpinned_wording(item.text)
        read: Callable[[str], str] = without_opening_day if item.date is None else str
        match = next((other for other in unmatched if read(other) == read(words)), None)
        if match is not None:
            unmatched.remove(match)
            continue
        out.append(
            finding(
                CODE_CHANGES_REWRITTEN,
                Severity.error,
                path,
                f"since {since}, an item of its `## Changes` was removed or altered: "
                f'"{excerpt(words.split())}"',
                "restore the item's words, and say what changed since in a new item at the end",
            )
        )
    return out


def _foundation_changes(
    sealing: IrminsulConfig,
    config: IrminsulConfig,
    changed: frozenset[str],
    renamed_from: dict[str, str],
    before: Callable[[str], str | None],
    after: Callable[[str], str | None],
    base_ref: str,
    adopting: bool,
) -> list[Finding]:
    """Each doc of the foundation layer whose body prose the change edited, added or took
    away. The layer is the merge base's, and for the head the change's own too, so a moved
    layer folder, which `layer-rule-disabled` reports, edits no doc. A doc added to the
    layer, or moved into it, by the change that adopts Irminsul is not reported."""

    def doc_in_layer(path: str, *configs: IrminsulConfig) -> bool:
        return path.endswith(".md") and any(layer_of(c, path) == "foundation" for c in configs)

    out: list[Finding] = []
    for path in sorted(changed):
        old_path = renamed_from.get(path, path)
        old = before(old_path) if doc_in_layer(old_path, sealing) else None
        new = after(path) if doc_in_layer(path, sealing, config) else None
        if old is None and (new is None or adopting):
            continue
        if old is not None and new is not None and _body_wording(old) == _body_wording(new):
            continue
        named = old_path if new is None else path
        if old is None:
            how = "was added to the foundation"
        elif new is None:
            how = "was taken out of the foundation"
        else:
            how = "had its body prose changed"
        out.append(
            finding(
                CODE_FOUNDATION_CHANGED,
                Severity.warning,
                named,
                f"`{named}` {how} since {base_ref}",
                "ask the owner whether this change of the foundation stands, and undo it if not",
                subject=named,
                about=(old_path, path),
            )
        )
    return out


def _declared_now(
    graph: DocGraph,
) -> tuple[set[tuple[str, str | None]], dict[tuple[object, object], str], set[object]]:
    """Every anchor, claim, and inventory entry the head tree declares, in any doc.

    Gathered tree-wide rather than per-doc so splitting a doc, which moves declarations
    from one file to another, is not read as deleting them — but each is identified by
    its *content*, not by its name. `Claim.id` is unique only within one document, so
    matching on the bare id would let an unrelated doc reusing a name mask a real removal.
    A claim is given with the doc that declares it, the first by path where several do.
    """
    from irminsul.anchors import parse_anchors

    anchors: set[tuple[str, str | None]] = set()
    claims: dict[tuple[object, object], str] = {}
    kinds: set[object] = set()
    for node in sorted(graph.nodes.values(), key=lambda node: node.path.as_posix()):
        anchors.update((a.path, a.symbol) for a in parse_anchors(node.layout))
        for claim in getattr(node.frontmatter, "claims", None) or []:
            key = (getattr(claim, "id", None), getattr(claim, "claim", None))
            claims.setdefault(key, node.path.as_posix())
        for entry in getattr(node.frontmatter, "inventory", None) or []:
            kinds.add((getattr(entry, "kind", None), getattr(entry, "source", None)))
    return anchors, claims, kinds


def _removed_governance(
    repo_root: Path,
    config: IrminsulConfig,
    path: str,
    old: str,
    new: str,
    declared: tuple[set[tuple[str, str | None]], dict[tuple[object, object], str], set[object]],
    base_ref: str,
    source_displays: list[str],
    gone: Callable[[str], bool],
) -> list[Finding]:
    """What a doc stopped asking about code that is still there.

    A doc governs code by declaring things about it: an anchor pins a symbol, a `claims:`
    entry cites evidence, an `inventory:` entry watches a surface. Every check verifies
    that such a declaration is true, and none notices it being deleted — so the cheapest
    way to clear a finding would be to delete the declaration that raised it. Removing one is
    only reported when what it named is still present: when the code went away too, the
    doc is right to stop describing it.
    """
    from irminsul.anchors import parse_anchors, resolve

    out: list[Finding] = []
    live_anchors, live_claims, live_kinds = declared
    surviving = live_anchors | {(a.path, a.symbol) for a in parse_anchors(file_body(new).layout)}
    for anchor in parse_anchors(file_body(old).layout):
        if (anchor.path, anchor.symbol) in surviving:
            continue
        found = resolve(repo_root, anchor)
        if found.gone:
            continue
        still = (
            "that code is still there"
            if found.status == "ok"
            else "its target does not resolve, which does not show the code is gone"
        )
        out.append(
            finding(
                CODE_ANCHOR_REMOVED,
                Severity.error,
                path,
                f"anchor on '{anchor.target}' was removed while {still}",
                "restore the anchor",
                subject=anchor.target,
            )
        )

    old_meta, new_meta = frontmatter_of(old), frontmatter_of(new)
    kept_claims = set(live_claims) | {
        (claim.get("id"), claim.get("claim")) for claim in _entries_of(new_meta, "claims")
    }
    # Content identity is what makes a doc *split* readable as a move rather than a
    # deletion, but within one doc a surviving id means the sentence was reworded, not
    # removed. A rewording is still reported — as a hint, since no rule separates a
    # correction from a claim quietly emptied of meaning, and reading "The widget runs
    # on demand" as a deletion would leave ordinary maintenance with no green route.
    surviving_by_id = {claim.get("id"): claim for claim in _entries_of(new_meta, "claims")}
    for claim in _entries_of(old_meta, "claims"):
        claim_id = claim.get("id")
        evidence = [str(item) for item in _listed(claim.get("evidence"))]
        if (kept := surviving_by_id.get(claim_id)) is not None:
            if kept.get("claim") != claim.get("claim") and claim.get("relation") not in (
                _FOLLOWS,
                _GOVERNS,
            ):
                out.append(
                    finding(
                        CODE_CLAIM_REWORDED,
                        Severity.warning,
                        path,
                        f"claim '{claim_id}' was reworded since {base_ref}",
                        "re-read the new wording against the evidence the claim cites, "
                        "and the prose it governs",
                        subject=str(claim_id),
                    )
                )
            continue
        if (claim_id, claim.get("claim")) in kept_claims or not evidence:
            continue
        if claim.get("relation") == _GOVERNS:
            # Read from the base, so downgrading the relation earlier in the same change
            # does not release it, and never excused by deleting the evidence: removing
            # the code a contract governs is the change the contract exists to stop.
            out.append(
                finding(
                    CODE_GOVERNING_CLAIM_REMOVED,
                    Severity.error,
                    path,
                    f"governing claim '{claim_id}' was removed since {base_ref}",
                    "restore it",
                    subject=str(claim_id),
                )
            )
            continue
        if claim.get("relation") == _FOLLOWS:
            # A report answers to its evidence, and a report cheap enough to derive
            # should not have been persisted: dropping one is hygiene, not loss.
            continue
        if any(gone(item) for item in evidence):
            continue
        out.append(
            finding(
                CODE_CLAIM_REMOVED,
                Severity.error,
                path,
                f"claim '{claim_id}' was removed while all of its evidence still exists",
                "restore the claim, or remove the evidence it cited in the same change",
                subject=str(claim_id),
            )
        )

    kept_kinds = live_kinds | {
        (entry.get("kind"), entry.get("source")) for entry in _entries_of(new_meta, "inventory")
    }
    surviving_entries = {
        (entry.get("kind"), entry.get("source")): entry
        for entry in _entries_of(new_meta, "inventory")
    }
    for entry in _entries_of(old_meta, "inventory"):
        kind, source = entry.get("kind"), entry.get("source")
        still_here = surviving_entries.get((kind, source))
        if still_here is not None:
            weakening = _inventory_weakening(entry, still_here)
            if weakening is not None:
                out.append(
                    finding(
                        CODE_INVENTORY_WEAKENED,
                        Severity.error,
                        path,
                        f"inventory entry '{kind}' {weakening} since {base_ref}",
                        "restore the contract",
                        subject=path,
                    )
                )
            continue
        if (kind, source) in kept_kinds or not isinstance(source, str):
            continue
        if not _glob_matches_anything(source_displays, source):
            continue
        out.append(
            finding(
                CODE_INVENTORY_REMOVED,
                Severity.error,
                path,
                f"inventory entry '{kind}' was removed while '{source}' still exists",
                "restore the entry, narrowing it with `omit` if some items should not be listed",
                subject=f"{source}#{kind}",
            )
        )
    return out


def _inventory_weakening(before: dict[str, object], after: dict[str, object]) -> str | None:
    """How a surviving `inventory:` entry asks less of the code than it did at the base.

    The removal seal keys on `(kind, source)`, so every field that makes the entry a
    contract — `explained_in`, `complete`, `omit` — could be dropped while the entry
    itself stayed, silencing live identities without tripping anything.
    """
    was, now = before.get("explained_in"), after.get("explained_in")
    if was and not now:
        return "stopped requiring its items to be explained in prose"
    if was == "self" and now == "any":
        return "stopped requiring its own prose to explain its items"
    if before.get("complete") and not after.get("complete"):
        return "stopped requiring the list to be complete"
    added = {str(item) for item in _listed(after.get("omit"))} - {
        str(item) for item in _listed(before.get("omit"))
    }
    if added:
        return f"added {len(added)} entr{'y' if len(added) == 1 else 'ies'} to `omit`"
    return None


def _glob_matches_anything(displays: list[str], pattern: str) -> bool:
    """Whether an `inventory.source` glob from the base ref still matches a walked file.

    Matched against the walk's display paths the way `inventory-drift` matches them, not
    joined to the repository root: outside the docs repo — the code repo of the
    `siblings` layout — a display is source-root-relative, so a join finds nothing and
    the removal goes unreported.

    The pattern is raw YAML read through `git show`, so it never passed the schema, and
    the schema would admit an empty or absolute one anyway. `GitIgnoreSpec` takes any
    string without raising, where `Path.glob` raises on "", on an absolute path, and
    (with `IndexError`) on ".".
    """
    spec = pattern.replace("\\", "/").strip()
    if not spec:
        return False
    try:
        matcher = GitIgnoreSpec.from_lines([spec])
    except Exception:
        return False
    return any(matcher.match_file(display) for display in displays)


_WORKFLOW_DIR: Final = ".github/workflows/"
_ACTION_FILES: Final = ("action.yml", "action.yaml")


def _is_gate_path(path: str) -> bool:
    return path.startswith(_WORKFLOW_DIR) or posixpath.basename(path) in _ACTION_FILES


def _changed_gate_files(
    changed: frozenset[str],
    renames: dict[str, str],
    renamed_from: dict[str, str],
    before: Callable[[str], str | None],
    after: Callable[[str], str | None],
    base_ref: str,
) -> list[Finding]:
    """Every workflow or action file mentioning irminsul that this change touched.

    The passes that judge a change run only when CI asks for them, so the files that ask
    are sealed whole. What an edit means is not read: git reports that a file changed
    exactly, and a reading of the change would have to guess at the semantics of GitHub
    and of the shell. The text is searched rather than parsed, so a file that stops parsing
    is still sealed, and a file that mentions irminsul on either side counts, so one that
    stops mentioning it is sealed too.
    """
    out: list[Finding] = []
    for path in sorted(changed):
        if renames.get(path) in changed:
            continue  # reported once, under the path it moved to
        old_path = renamed_from.get(path, path)
        if not (_is_gate_path(path) or _is_gate_path(old_path)):
            continue
        old, new = before(old_path), after(path)
        if not any(text is not None and "irminsul" in text.lower() for text in (old, new)):
            continue
        if (
            old_path == path
            and old is not None
            and new is not None
            and _normalized(old) == _normalized(new)
        ):
            continue
        named = old_path if new is None else path
        if old is None:
            how = "was added"
        elif new is None:
            how = "was deleted"
        elif old_path != path:
            how = f"was renamed from `{old_path}`"
        else:
            how = "was edited"
        out.append(
            finding(
                CODE_GATE_FILE_CHANGED,
                Severity.error,
                named,
                f"`{named}` mentions irminsul and {how} since {base_ref}",
                "undo the change if it weakens the gate",
                subject=named,
                about=(old_path, path),
            )
        )
    return out


def _adopting(git: GitReader, repo_root: Path, base: str, default_baseline: str) -> bool:
    """Whether the base is a repository that has not adopted Irminsul yet: no config, and
    no baseline where a run without a config would read one.

    Such a base holds no ratchet, so the baseline the adopting change records is a first
    one rather than a bigger one. A missing config alone is not the test. Deleting the
    config leaves the default baseline in force, so one change could drop the config and
    the next bring it back beside a bigger baseline. Each absence is asked of git rather
    than read off a failed read, which a base that cannot be read produces too.
    """
    return (
        exists_at_ref(git, repo_root, base, CONFIG_FILENAME) is False
        and exists_at_ref(git, repo_root, base, default_baseline) is False
    )


_GOVERNS: Final = "governs-evidence"
_FOLLOWS: Final = "follows-evidence"
_REVIEWS: Final = "review-on-divergence"


@dataclass(frozen=True)
class _ClaimNow:
    """A claim a doc declared at the base, beside what it is now."""

    before: dict[str, object]
    after: dict[str, object]
    path: str
    """The doc that declares it now."""
    moved_from: str | None
    """The doc that declared it at the base, where that is another one."""

    @property
    def named(self) -> str:
        origin = f", moved here from {self.moved_from}," if self.moved_from else ""
        return f"claim '{self.before.get('id')}'{origin}"


def _claims_then_and_now(
    path: str,
    old: str,
    new: str,
    declared: Mapping[tuple[object, object], str],
    read: Callable[[str], str | None],
) -> list[_ClaimNow]:
    """Each claim `path` declared at the base that the tree still declares, beside what
    it is now: the entry of the same id in this doc or, for one this doc no longer has,
    the claim of the same id and sentence that another doc declares, which is the same
    claim moved. Moving is not removing, so a move may lower no relation either.
    """
    here = {claim.get("id"): claim for claim in _entries_of(frontmatter_of(new), "claims")}
    out: list[_ClaimNow] = []
    for before in _entries_of(frontmatter_of(old), "claims"):
        key = (before.get("id"), before.get("claim"))
        if (kept := here.get(key[0])) is not None:
            out.append(_ClaimNow(before, kept, path, None))
            continue
        holder = declared.get(key)
        if holder is None or holder == path:
            continue
        text = read(holder)
        if text is None:
            continue
        out.extend(
            _ClaimNow(before, moved, holder, path)
            for moved in _entries_of(frontmatter_of(text), "claims")
            if (moved.get("id"), moved.get("claim")) == key
        )
    return out


def _rewritten_governing_claims(
    claims: list[_ClaimNow], base_ref: str, gone: Callable[[str], bool]
) -> list[Finding]:
    """Governing claims whose wording or authority changed since the base, in the doc
    that declares each now.

    Protection is judged from the claim *at the base*: reading `relation` from the
    version under review would let a change downgrade its own protection and then edit
    freely — the same reason sealed folders and the baseline path are read from the
    merge base rather than from the change being judged.

    A change to the evidence alone is no change of intent where every entry it took out
    is gone, as `gone` answers: a renamed function or file leaves an entry that names
    nothing, a certain finding forces the edit, and re-pointing is the only way out. So is
    one that takes nothing out, since a claim that cites more is asked about more. The
    review queue lists the claim either way. Taking out or replacing an entry whose
    target is still there is reported.
    """
    out: list[Finding] = []
    for claim in claims:
        before, after = claim.before, claim.after
        if before.get("relation") != _GOVERNS:
            continue
        claim_id = before.get("id")
        changed = [
            field
            for field in ("claim", "evidence", "state", "kind")
            if after.get(field) != before.get(field)
        ]
        if changed == ["evidence"]:
            kept = {str(entry) for entry in _listed(after.get("evidence"))}
            taken = [str(entry) for entry in _listed(before.get("evidence"))]
            if all(gone(entry) for entry in taken if entry not in kept):
                changed = []
        changed_field = changed[0] if changed else None
        if changed_field is not None:
            # Not the wording alone: repointing `evidence` at a file that trivially
            # satisfies the sentence, or dropping `state` back to `planned`, leaves the
            # contract's words intact while it stops governing anything real.
            out.append(
                finding(
                    CODE_GOVERNING_CLAIM_CHANGED,
                    Severity.error,
                    claim.path,
                    f"governing {claim.named} had its {changed_field} changed since {base_ref}",
                    "restore it",
                    subject=str(claim_id),
                )
            )
        elif after.get("relation") != _GOVERNS:
            out.append(
                finding(
                    CODE_GOVERNING_CLAIM_CHANGED,
                    Severity.error,
                    claim.path,
                    f"{claim.named} stopped governing its evidence since {base_ref}",
                    f"restore `relation: {_GOVERNS}`",
                    subject=str(claim_id),
                )
            )
    return out


def _downgraded_claims(claims: list[_ClaimNow], base_ref: str) -> list[Finding]:
    """Claims that asked for a review at the base, by stating so or stating no relation,
    and follow their evidence now.

    The relation is read at the base, as the governing rules read it, so removing a
    claim that already followed its evidence is not reported: the downgrade was the
    decision, and it was asked about when it was made. A claim moved to another doc is
    reported there."""
    return [
        finding(
            CODE_CLAIM_DOWNGRADED,
            Severity.warning,
            claim.path,
            f"{claim.named} asked for review when it and its evidence part at {base_ref}, "
            "and follows its evidence now",
            f"restore `relation: {_REVIEWS}`",
            subject=str(claim.before.get("id")),
        )
        for claim in claims
        if claim.before.get("relation", _REVIEWS) == _REVIEWS
        and claim.after.get("relation") == _FOLLOWS
    ]


def _entries_of(meta: dict[str, object], key: str) -> list[dict[str, object]]:
    return [item for item in _listed(meta.get(key)) if isinstance(item, dict)]


def _listed(value: object) -> list[object]:
    return value if isinstance(value, list) else []


def _renamed_record(
    layer: LayerName,
    old_path: str,
    new_path: str,
    old: str,
    new: str | None,
    base_ref: str,
    retargeted: Callable[[str, str, str, Callable[[str], str]], bool],
) -> list[Finding]:
    """What a record's move to `new_path` weakened, if anything.

    The move itself is allowed — a record is named by the slug of its title, so retitling
    one renames its file — but the content that arrives at the new path is still held to
    the seal.
    """
    if new is None:
        return []
    if layer == "decisions":
        return _record_edits(old, new, old_path, new_path, base_ref)
    if not _implemented(frontmatter_of(old)):
        return []
    same = _sealed_reading(new, _without_id)
    if same(old) == same(new) or retargeted(old, new, old_path, same):
        return []
    return [
        finding(
            CODE_IMPLEMENTED_RFC_CHANGED,
            Severity.error,
            new_path,
            f"RFC was implemented at {base_ref} as {old_path} and has changed since",
            "restore the record's text and propose the change in a new RFC",
        )
    ]


def _only_retargeted(
    old: str,
    new: str,
    path: str,
    renamed: dict[str, str],
    renamed_ids: Callable[[], dict[str, str]],
    same: Callable[[str], str],
) -> bool:
    """Whether `new` is `old` with each reference to a doc this change renamed pointed at
    the doc's new name, and differs in nothing else.

    An implemented RFC is sealed, so a change that renames a doc the RFC links would be
    stuck: the link breaks, and mending it edits a sealed record. The references are
    rewritten in `old` and the result compared with `new`, so a retargeted link passes
    and any other word changed, or a link pointed at a doc that was not renamed, does not.

    A reference is the doc's repo path, its path from the RFC's directory, or its id when
    the id is the filename stem, each as a whole token. The ids are tried second, because
    an id such as `checks` is also an ordinary word in prose: rewriting every occurrence
    then no longer matches an RFC that retargeted only its links. Once tried, an id counts
    as a reference wherever it stands, so a prose word equal to a renamed id passes too.
    """
    if not renamed:
        return False
    target = same(new)
    start = posixpath.dirname(path)
    spellings: dict[str, str] = {}
    for source, moved in renamed.items():
        spellings[source] = moved
        spellings[_relative_from(start, source)] = _relative_from(start, moved)
    if same(_retarget(old, spellings)) == target:
        return True
    ids = renamed_ids()
    return bool(ids) and same(_retarget(old, spellings | ids)) == target


def _retarget(text: str, spellings: dict[str, str]) -> str:
    alternatives = "|".join(
        re.escape(spelling) for spelling in sorted(spellings, key=len, reverse=True)
    )
    pattern = re.compile(rf"(?<![\w./-])(\./)?({alternatives})(?![\w/-])(?!\.\w)")
    return pattern.sub(lambda match: (match.group(1) or "") + spellings[match.group(2)], text)


def _relative_from(directory: str, target: str) -> str:
    start = PurePosixPath(directory).parts
    goal = PurePosixPath(target).parts
    shared = 0
    while shared < min(len(start), len(goal) - 1) and start[shared] == goal[shared]:
        shared += 1
    return "/".join([*[".."] * (len(start) - shared), *goal[shared:]])


def _stem(path: str) -> str:
    return posixpath.basename(path).removesuffix(".md")


_Weaker = Literal[
    "raised",
    "false",
    "true",
    "narrowed",
    "added",
    "emptied",
    "any-change",
    "removal-by-identity",
    "set-or-narrowed",
    "inert",
]


@dataclass(frozen=True)
class _Disk:
    """The files a change leaves on disk, as each of its two configurations reads them."""

    old: IrminsulConfig
    new: IrminsulConfig
    graph: DocGraph
    """The tree as the change's own configuration reads it."""
    sides: Sides

    def dropped(self, setting: str, entry: object) -> list[str]:
        """The files that removing `entry` from `setting`, or emptying it, leaves on
        disk with nothing the change keeps covering them; none for a setting that names
        no files."""
        reads = _SEALS[setting].reads
        return reads(self, entry) if reads is not None else []

    def _walked(self, **roots: list[str]) -> SourceTree:
        """The walk of `roots` under the base's source policy."""
        paths = self.old.paths.model_copy(update=roots)
        return SourceTree(self.sides.repo_root, self.old.model_copy(update={"paths": paths}))

    def under_source_root(self, root: object) -> list[str]:
        """Files under a source root that no root of the change reaches. A root replaced
        by one that holds it, a test root among them, drops nothing."""
        reached = {
            path for path, _ in (*self.graph.source.files, *self.graph.source.test_walk.files)
        }
        was = self._walked(source_roots=[str(root)])
        return sorted(display for path, display in was.files if path not in reached)

    def under_test_root(self, root: object) -> list[str]:
        """Test files under a test root that no test root of the change reaches, so the
        rule that each has an owner is no longer closed over them."""
        reached = {
            path
            for path, display in self.graph.source.test_walk.files
            if governed_as_test(display, self.new, in_test_root=True)
        }
        was = self._walked(test_roots=[str(root)])
        return sorted(
            display
            for path, display in was.test_walk.files
            if path not in reached and governed_as_test(display, self.old, in_test_root=True)
        )

    def named_by_test_patterns(self, _: object) -> list[str]:
        """Files the base's patterns named as tests that the change, with its patterns
        emptied, governs as source. One the enabled languages' conventions or a test
        root still makes a test is not dropped."""
        closed = self.graph.source.test_displays
        return sorted(
            display
            for display in {display for _, display in self.graph.source.files}
            if is_test_path(display, self.old)
            and not governed_as_test(display, self.new, in_test_root=display in closed)
        )

    def extra_doc(self, entry: object) -> list[str]:
        path = repo_path(str(entry))
        return [path] if self.sides.holds(path) else []

    def history_doc(self, entry: object) -> list[str]:
        """A history file still read as a doc or a guidance file keeps the check of its
        links, which is all the list gave it."""
        named = self.sides.repo_root / repo_path(str(entry))
        if named.resolve() in self.graph.judged_files():
            return []
        return self.extra_doc(entry)


@dataclass(frozen=True)
class _Seal:
    """Which change to a setting makes a check ask less, and the finding that says so.

    `weaker` is that change: a number `raised`; a flag turned `false` or `true`; a list
    `narrowed` by losing an entry, `added` to (which for an exclude narrows what is read), or
    `emptied`; `any-change` at all; a list of tables losing the entry its `identity` fields
    name (`removal-by-identity`); or `set-or-narrowed`, a list that unset stands for a
    default, so setting it, or dropping an entry from it, is taken to narrow. An
    `inert` setting gates nothing, so no change to it is reported and it needs no code.

    `reads` is for a setting that names files: it gives the files a weakening of it
    leaves on disk and uncovered, and a weakening that leaves any is `files-dropped` in
    place of the seal's own code.

    `identity` also lets each entry kept on both sides have its own fields compared. A
    finding's subject is the setting's dotted name, or with `cites_entry` the entry it lost,
    which is what a trailer names to answer it. `normalize` reads a value, or each
    entry of a list, the way the setting's users do, so a respelling is no change.
    """

    weaker: _Weaker
    code: str = ""
    identity: tuple[str, ...] = ()
    cites_entry: bool = False
    normalize: Callable[[Any], object] | None = None
    reads: Callable[[_Disk, object], list[str]] | None = None


#: Every setting whose weaker direction is known, by its dotted name in the schema. Any
#: other setting is `unreviewed-setting-change` whenever it changes.
_SEALS: Final[dict[str, _Seal]] = {
    "project_name": _Seal("inert"),
    "paths.docs_root": _Seal("any-change", CODE_CHECK_DISABLED, normalize=repo_path),
    "paths.source_roots": _Seal(
        "narrowed", CODE_SOURCE_EXCLUDED, normalize=repo_path, reads=_Disk.under_source_root
    ),
    "paths.source_includes": _Seal("added", CODE_SOURCE_EXCLUDED),
    "paths.source_excludes": _Seal("added", CODE_SOURCE_EXCLUDED),
    "paths.honor_gitignore": _Seal("true", CODE_SOURCE_EXCLUDED),
    "paths.test_patterns": _Seal(
        "emptied", CODE_SOURCE_EXCLUDED, reads=_Disk.named_by_test_patterns
    ),
    "paths.test_roots": _Seal(
        "narrowed", CODE_SOURCE_EXCLUDED, normalize=repo_path, reads=_Disk.under_test_root
    ),
    "paths.extra_docs": _Seal(
        "narrowed", CODE_EXTRA_DOC_REMOVED, normalize=repo_path, reads=_Disk.extra_doc
    ),
    "paths.history_docs": _Seal(
        "narrowed", CODE_EXTRA_DOC_REMOVED, normalize=repo_path, reads=_Disk.history_doc
    ),
    "paths.sources": _Seal("removal-by-identity", CODE_SETTING_WEAKENED, identity=("name",)),
    "paths.sources.path": _Seal("any-change", CODE_SETTING_WEAKENED),
    "paths.sources.ref": _Seal("any-change", CODE_SETTING_WEAKENED),
    # A trailer names the check it turns off.
    "checks.enabled": _Seal("narrowed", CODE_CHECK_DISABLED, cites_entry=True),
    "checks.external_links.enabled": _Seal("false", CODE_SETTING_WEAKENED),
    "checks.external_links.timeout_seconds": _Seal("raised", CODE_SETTING_WEAKENED),
    "checks.external_links.cache_path": _Seal(
        "any-change", CODE_SETTING_WEAKENED, normalize=repo_path
    ),
    "checks.external_links.ttl_hours": _Seal("raised", CODE_SETTING_WEAKENED),
    "checks.stale_reaper.deprecated_threshold_days": _Seal("raised", CODE_SETTING_WEAKENED),
    "checks.rfc_follow_through.accepted_threshold_days": _Seal("raised", CODE_SETTING_WEAKENED),
    "checks.glossary_discipline.glossary_path": _Seal("any-change", CODE_SETTING_WEAKENED),
    "checks.parent_child.length_warning_lines": _Seal("raised", CODE_SETTING_WEAKENED),
    "surface.rules": _Seal("removal-by-identity", CODE_RULES_NARROWED, identity=("kind", "globs")),
    "languages.enabled": _Seal("narrowed", CODE_SOURCE_EXCLUDED),
    "frameworks.enabled": _Seal("set-or-narrowed", CODE_RULES_NARROWED),
    **{
        f"layers.{layer}.path": _Seal(
            "any-change", CODE_LAYER_RULE_DISABLED, normalize=normalize_layer_path
        )
        for layer in LAYER_NAMES
    },
    **{
        f"layers.{layer}.{rule}": _Seal("false", CODE_LAYER_RULE_DISABLED)
        for layer in LAYER_NAMES
        for rule in ("require_tests", "require_scope_section")
    },
}


@dataclass(frozen=True)
class _Change:
    """A setting that differs between two configs: `name` is its dotted name in the schema,
    and `shown` the same with the entry selected in each list of tables it sits in."""

    name: str
    shown: str
    was: Any
    now: Any


def _config_weakening(
    old: IrminsulConfig,
    new: IrminsulConfig,
    base_ref: str,
    dropped: Callable[[str, object], Sequence[str]],
) -> list[Finding]:
    """Settings this change moved the way that makes a check ask less, and settings no seal
    judges that changed at all.

    The schema is walked rather than listed, so a field added to it is compared from the
    day it exists: unsealed, it is a hint until somebody gives it a direction. Each finding
    names the setting it is about as its subject, which a trailer names to answer it.
    `dropped` gives the files a narrowing of a setting leaves on disk and uncovered.
    """
    out: list[Finding] = []
    for change in _changes(old, new):
        seal = _SEALS.get(change.name)
        if seal is None:
            out.append(
                finding(
                    CODE_UNREVIEWED_SETTING_CHANGE,
                    Severity.warning,
                    CONFIG_FILENAME,
                    f"{change.shown} changed since {base_ref}, and nothing here judges "
                    "whether that weakens the gate",
                    None,
                    subject=change.name,
                )
            )
            continue
        for what, entry in _weakenings(seal, change):
            cited = str(entry) if seal.cites_entry else change.name
            left = dropped(change.name, entry)
            code = CODE_FILES_DROPPED if left else seal.code
            certain = DiffIntegrityPass.classes[code] is FindingClass.certain
            out.append(
                finding(
                    code,
                    Severity.error if certain else Severity.warning,
                    CONFIG_FILENAME,
                    f"{what} since {base_ref}" + _still_on_disk(left),
                    "restore it, or remove the files in the same change" if left else "restore it",
                    subject=cited,
                )
            )
    return out


_FILES_SHOWN: Final = 3


def _still_on_disk(files: Sequence[str]) -> str:
    if not files:
        return ""
    shown = ", ".join(files[:_FILES_SHOWN])
    more = len(files) - _FILES_SHOWN
    rest = f" and {more} more" if more > 0 else ""
    return f", leaving {shown}{rest} on disk"


def _changes(old: BaseModel, new: BaseModel, name: str = "", shown: str = "") -> Iterator[_Change]:
    """Every setting that differs between `old` and `new`, walked through the schema.

    A table is walked into, and so is each entry a list of tables keeps on both sides when
    its seal names the fields that identify one.
    """
    for field in type(old).model_fields:
        dotted, label = f"{name}{field}", f"{shown}{field}"
        was, now = getattr(old, field), getattr(new, field)
        if isinstance(was, BaseModel) and isinstance(now, BaseModel):
            yield from _changes(was, now, f"{dotted}.", f"{label}.")
            continue
        if was == now:
            continue
        yield _Change(dotted, label, was, now)
        seal = _SEALS.get(dotted)
        if seal is None or not seal.identity:
            continue
        before, after = _by_identity(was, seal.identity), _by_identity(now, seal.identity)
        for key in sorted(before.keys() & after.keys()):
            selected = f"{label}[{_selector(seal.identity, key)}]."
            yield from _changes(before[key], after[key], f"{dotted}.", selected)


def _weakenings(seal: _Seal, change: _Change) -> list[tuple[str, object]]:
    """What `change` did in the direction `seal` calls weaker, each with the entry it
    concerns, or nothing when it went the other way."""
    shown, was, now = change.shown, change.was, change.now
    match seal.weaker:
        case "raised":
            if now > was:
                return [(f"{shown} was widened from {was} to {now}", None)]
        case "false":
            if was and not now:
                return [(f"{shown} was turned off", None)]
        case "true":
            if now and not was:
                return [(f"{shown} was turned on", None)]
        case "emptied":
            if was and not now:
                return [(f"{shown} was emptied", None)]
        case "any-change":
            if seal.normalize is None or seal.normalize(was) != seal.normalize(now):
                return [(f"{shown} changed from {was!r} to {now!r}", None)]
        case "added":
            added = _only_in(now, was, seal.normalize)
            return [(f"{item!r} was added to {shown}", item) for item in added]
        case "narrowed":
            removed = _only_in(was, now, seal.normalize)
            return [(f"{item!r} was removed from {shown}", item) for item in removed]
        case "set-or-narrowed":
            if was is None:
                return [(f"{shown} was set to {now!r} where it was unset", None)]
            if now is not None:
                return [(f"{item!r} was removed from {shown}", item) for item in _only_in(was, now)]
        case "removal-by-identity":
            kept = _by_identity(now, seal.identity)
            return [
                (f"{shown}[{_selector(seal.identity, key)}] was removed", key)
                for key in _by_identity(was, seal.identity)
                if key not in kept
            ]
    return []


def _only_in(
    entries: list[Any], other: list[Any], read: Callable[[Any], object] | None = None
) -> list[Any]:
    """The entries the other list does not hold, each once, with an entry read by
    `read` where the setting has a spelling to see through."""
    if read is None:
        return [item for item in dict.fromkeys(entries) if item not in other]
    held = [read(item) for item in other]
    return [item for item in dict.fromkeys(entries) if read(item) not in held]


def _by_identity(
    entries: list[BaseModel], fields: tuple[str, ...]
) -> dict[tuple[Any, ...], BaseModel]:
    return {tuple(getattr(entry, field) for field in fields): entry for entry in entries}


def _selector(fields: tuple[str, ...], key: tuple[Any, ...]) -> str:
    return ", ".join(f"{field}={value!r}" for field, value in zip(fields, key, strict=True))


def _owner_changes(
    graph: DocGraph,
    changed: frozenset[str],
    base: str,
    base_ref: str,
    read: Callable[[str, str], str | None],
    after: Callable[[str], str | None],
) -> list[Finding]:
    """One finding for each file a doc no longer claims and still names, on that doc, quoting
    the first sentence that does. `read` gives a file at a commit and `after` as the change
    leaves it."""
    from irminsul.ownership_moves import leftovers, owner_moves

    moves = owner_moves(graph, changed, base, read)
    owners_now = {move.file: move.after for move in moves}
    first = {(left.doc, left.file): left for left in reversed(leftovers(moves, after))}
    return [
        finding(
            CODE_OWNER_CHANGED,
            Severity.warning,
            left.doc,
            f"{left.file} is claimed by {', '.join(owners_now[left.file])} and no longer by "
            f"this doc, as it was at {base_ref}, and this doc still names it: "
            f'"{excerpt(left.sentence.split(), left.word)}"',
            "take the file's name out of what this doc no longer has to say about it",
            subject=left.file,
            line=left.line,
        )
        for left in sorted(first.values(), key=lambda left: (left.doc, left.line, left.file))
    ]


def _implemented(meta: dict[str, object]) -> bool:
    return meta.get("rfc_state") == "implemented"


def _accepted(meta: dict[str, object]) -> bool:
    return meta.get("status") == "stable"


@dataclass(frozen=True)
class _SealedKind:
    """One layer of sealed records, and what its seal says when one is gone."""

    layer: LayerName
    removed: str
    sealed: Callable[[dict[str, object]], bool]
    noun: str


_SEALED_KINDS: Final = (
    _SealedKind(
        "rfcs",
        CODE_IMPLEMENTED_RFC_REMOVED,
        _implemented,
        "implemented RFC",
    ),
    _SealedKind(
        "decisions",
        CODE_ACCEPTED_DECISION_REMOVED,
        _accepted,
        "accepted decision record",
    ),
)


def _is_record(path: str) -> bool:
    """Whether a path in a layer of records is a record rather than the layer's INDEX."""
    return path.endswith(".md") and not path.endswith("/INDEX.md")


def _normalized(text: str) -> str:
    return text.replace("\r\n", "\n")


def _without_id(text: str) -> str:
    return _ID_LINE_RE.sub("", _normalized(text), count=1)


def _sealed_reading(new: str, same: Callable[[str], str]) -> Callable[[str], str]:
    """`same`, the reading that compares a record, of a text once its claims hold the pins of
    `new`, and then without the comments of its body. An implemented RFC is read this way, so
    a re-pin, and an anchor or an ignore comment mended, is no change to it."""
    return lambda text: _without_comments(same(with_claim_pins_of(text, new)))


def _without_comments(text: str) -> str:
    """A doc's text with the comments of its body taken out, and with what taking one out can
    leave: outside a code block, blank lines, and more than one space between two words or
    any after the last. The frontmatter, a code block and a line's indentation stay as
    written."""
    body = file_body(text)
    layout = body.layout
    lines: list[str] = []
    for number in range(1, len(layout.lines) + 1):
        line = layout.without_comments(number)
        if not layout.is_code(number):
            line = _GAP_RE.sub(" ", line).rstrip(" \t")
            if not line:
                continue
        lines.append(line)
    return "\n".join([text[: body.offset].rstrip(), *lines])


def _entries(text: str | None) -> set[tuple[str, str, str]]:
    if text is None:
        return set()
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return set()
    findings = payload.get("findings") if isinstance(payload, dict) else None
    if not isinstance(findings, list):
        return set()
    return {
        (str(entry.get("check")), str(entry.get("path")), str(entry.get("message")))
        for entry in findings
        if isinstance(entry, dict)
    }


def _decision_text(text: str) -> str | None:
    """The `## Decision` section of a record's text as written, from the heading to the next
    heading of level 1 or 2, or None when it has none."""
    layout = file_body(_normalized(text)).layout
    named = layout.sections_named(_DECISION_SLUG)
    if not named:
        return None
    return "\n".join(layout.lines[named[0].first - 1 : named[0].last])


def _decision(text: str) -> str | None:
    """The words of the `## Decision` section of a record's text, or None when it has none."""
    section = _decision_text(text)
    return None if section is None else " ".join(section.split())


def _decision_wording(text: str | None) -> str | None:
    """The `## Decision` section, cut from the record as written and then with each inline
    link reduced to its text, without code-span backticks, and with each anchor's pin left
    out; unpinning after the cut keeps the words it writes from changing how the record reads.

    Linking a phrase to the record that now governs it is how a later record qualifies
    an accepted one without rewriting it, and it changes no word of the decision; linking
    one flag inside a longer code span splits that span. Only the words are compared, so
    a word changed inside the new link still counts. A pin is written by `anchors --re-pin`
    to say which version of the code was re-read, so moving one rewrites nothing, while
    what the anchor names still counts.
    """
    section = _decision_text(text) if text is not None else None
    if section is None:
        return None
    return _unpinned_wording(section)


def _unpinned_wording(markdown: str) -> str:
    """The words of `markdown`, with each anchor's pin left out."""
    return _wording(without_anchor_pins(markdown))


def _body_wording(text: str) -> str:
    """The body of a doc's text, without its frontmatter and its comments, which is where
    a marker and its pin are written, read as `_wording` reads it."""
    layout = file_body(text).layout
    lines = range(1, len(layout.lines) + 1)
    return _wording("\n".join(layout.without_comments(number) for number in lines))


def _wording(markdown: str) -> str:
    """The words of `markdown`, with white space collapsed, each inline link reduced to
    its text and no code-span backticks."""
    words = " ".join(markdown.split())
    return _INLINE_LINK_RE.sub(r"\1", words).replace("`", "")


def _changes_items(text: str) -> list[ChangesItem]:
    """The items of the `## Changes` of a record's text."""
    return changes_items(file_body(_normalized(text)).layout)


def _decision_rewritten_message(old: str, new: str | None, since: str) -> str:
    """The finding's message, quoting where the `## Decision` first reads differently.

    The comparison spans the whole change, so the edit may be an earlier commit's while the
    last one touched only another section of the record; quoting the words that differ says
    which edit it is, where "rewritten" alone sends a reader to look for one in what they
    just changed.
    """
    before = (_decision_wording(old) or "").split()
    after_wording = _decision_wording(new)
    head = f"the `## Decision` section of this accepted record was rewritten since {since}"
    if after_wording is None:
        return f"{head}: the record no longer has that section"
    after = after_wording.split()
    first = next(
        (i for i, (a, b) in enumerate(zip(before, after, strict=False)) if a != b),
        min(len(before), len(after)),
    )
    now, was = excerpt(after, first), excerpt(before, first)
    return f'{head}: it now reads "{now}" where it read "{was}"'
