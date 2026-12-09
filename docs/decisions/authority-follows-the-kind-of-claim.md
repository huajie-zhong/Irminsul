---
id: authority-follows-the-kind-of-claim
title: "Authority follows the kind of claim"
status: stable
describes: []
summary: Code is authoritative for mechanically reconstructable state, not intent; a claim's relation decides who wins a disagreement, protection is read from the base, and a declaration about surviving code is not removed silently.
governs:
  - src/irminsul/checks/claim_provenance.py
  - src/irminsul/frontmatter.py#Claim
  - src/irminsul/frontmatter.py#ClaimRelationEnum
  - src/irminsul/frontmatter.py#ClaimStateEnum
  - src/irminsul/checks/diff_integrity.py#_removed_governance
  - src/irminsul/checks/diff_integrity.py#_rewritten_governing_claims
  - src/irminsul/checks/diff_integrity.py#_inventory_weakening
  - src/irminsul/checks/diff_integrity.py#_declared_now
  - src/irminsul/evidence.py#EvidenceReader
  - src/irminsul/checks/diff_integrity.py#_glob_matches_anything
  - src/irminsul/listing/review.py#_governing_claims_over_changed_code
  - src/irminsul/listing/review.py#_removed_sentences
---

# Authority follows the kind of claim

## Status

Accepted, 2026-10-28. Scopes principle 4 in [Principles](../foundation/principles.md).

## Context

"Code wins" licenses an implementation to overwrite a stated constraint: an agent that made
`change transition` skip human approval would be correcting the foundation, not violating it.
"Docs win" licenses prose to contradict shipped behaviour. A doc's layer does not settle it:
`enforcement.md` claims this repository runs its checks in CI, a report living in the normative
layer. And "derive whatever can be derived" is too broad: "`context` is a stateless projection
of the repository" can be inferred from the code but not rebuilt by a tool.

Every check asks whether what a doc says is true, so the cheapest repair is often to delete the
sentence, anchor or claim that raised a finding. Deleting documentation is right when the code
went too; removing a declaration about surviving code, or a contract together with its code, is
not.

A claim in a component doc was never re-asked at all, because evidence drift judged only the
foundation and architecture layers.

## Decision

- **Code is authoritative for mechanically reconstructable implementation state,** such as
  command surfaces, signatures, config keys and exports, which are derived and never
  hand-copied. It is not authoritative for intent, constraint, semantic models or rationale.
- **A claim declares its `relation` to its evidence**, which says who wins a disagreement:
  `follows-evidence`, a report the evidence overrules, changed routinely;
  `review-on-divergence`, a model where neither wins and a reader decides; `governs-evidence`,
  a contract the code must obey, whose change is a change of intent. An omitted `relation`
  means `review-on-divergence`: Irminsul infers no winner. `follows-evidence` is for reports
  that are expensive to derive; cheap state is an `inventory:` entry or a query.
- **Claims carry provenance.** `claim-provenance` requires evidence that exists, is
  repo-relative and fits the claim's `state`, reports a `<!-- claim:<id> -->` marker naming no
  declared claim, and reports evidence that changed after the doc as `evidence-drift`. An
  anchor pins its symbol's hash, and only a person re-pins it.
- **A pin acknowledges evidence drift.** While what an evidence entry names, its file or the
  part of it the entry is written with, keeps its pinned hash `evidence-drift` skips it; once
  the hash differs the commit-time comparison of the file applies, so a pin only ever removes
  drift. An entry with no hash to compare, because its part cannot be found in its file or
  its file could not be read, is reported for that and judged for no drift.
- **Evidence drift is judged in every layer.** `evidence-drift` judges the claims of every
  stable doc, whatever its layer. It landed after part pins, which keep a claim that names
  one function quiet while the rest of its file changes.
- **A divergence goes to a reader.** `list review --changed` queues each claim other than a
  report whose evidence the change touched, asking under `governs-evidence` whether the code
  still obeys it and under `review-on-divergence` which side is wrong. An entry names a file
  by its path, and one that names a part asks only where that part may differ between the
  two ends of the change: it hashes differently, is at one end only, or could not be read.
  A governing claim whose set of entries the change rewrote is queued too, with the entries
  it wrote.
- **Protection is read from the base.** A claim that governed its evidence at the base and
  changed its sentence, state or kind, lost an evidence entry whose target is still there, or
  stopped governing, is `diff-integrity/governing-claim-changed`, certain. A change to its
  evidence alone that takes out only entries that are gone, or none, is a repair and is not
  reported: a renamed function leaves an entry that names nothing, and a claim that cites
  more is asked about more. Gone is a missing file, a part of a file whose type has no
  finder and that no marker names, or a name its file's finder read the file for and did
  not find; a name the file still holds without resolving is not gone, nor is a part of a
  file that could not be read, nor anything else that fails to resolve. Deleting it, renaming its id or deleting
  its doc is `diff-integrity/governing-claim-removed`, certain, even when its evidence is gone
  too, since that is the change a contract exists to stop. Any other claim whose sentence
  changed, a report apart, is `diff-integrity/claim-reworded`, a hint.
- **Other declarations about surviving code are not removed silently.** Certain:
  `diff-integrity/anchor-removed` while what the anchor names is not gone, as gone is
  read above;
  `diff-integrity/claim-removed` while none of the claim's evidence is gone, as gone is
  read above;
  `diff-integrity/inventory-removed` while the entry's source still matches files; and
  `diff-integrity/inventory-weakened` for an entry that keeps its kind and source but stops
  asking for explanation or completeness, or gains an `omit`. When the code went too, or the
  removed claim was a report, nothing is reported.
- **Moving is not removing.** A declaration is kept while any doc declares it, a claim by its id
  and sentence, so splitting a doc reports nothing.
- **Authorization is a trailer, separate from the relation.** An `Irminsul-Reviewed` trailer naming
  the claim id excuses a claim's rewording or removal; one naming the doc's path excuses a
  weakened inventory entry. A removed anchor or inventory entry has the trailer below as its
  excuse; without one, restore it, declare it elsewhere, or remove its code.
- **Deleted prose is queued, not blocked:** `list review --written` lists it as
  `removed-sentence`, for whoever reviews the change.
- **The mechanism is derived, never declared, and protection follows relation, not layer.**
- **A trailer answers a removed anchor and a removed inventory entry.** A removed anchor whose
  target is not gone, named `path#symbol`, and a removed inventory entry whose source still
  matches, named `source#kind`, have a trailer as their answer.
- **A claim downgrade is reported** (accepted, not yet implemented). A claim whose relation
  moves from `review-on-divergence` to `follows-evidence` is `diff-integrity/claim-downgraded`,
  a hint a trailer answers.

## Alternatives Considered

- **Code wins, or docs win.** Rejected: the first makes the foundation advisory, the second
  licenses rot.
- **Authority from the layer.** Rejected: descriptive claims live in `foundation/`, governing
  ones in `components/`.
- **Type the `kind` field instead.** Rejected: what a claim is about is orthogonal to who wins.
- **`authority` and `mechanism` fields.** Rejected: they can contradict `relation`, and the tool
  already knows the mechanism.
- **More than three relations.** Deferred until use shows `review-on-divergence` is too broad.
- **Report everything present at the base and gone at the head.** Rejected: every honest
  cleanup would be an error.
- **Report removals as hints, or compare sentences and block deletions.** Rejected: a hint does
  not stop the cheapest green run, and no rule tells a deleted claim from a rewritten one.
- **Release a governing claim with its evidence, or require the evidence to survive.**
  Rejected: rewording would stay more protected than deleting, or governed code could never be
  rightly deleted.
- **Re-pin anchors during fixes.** Rejected: re-pinning says someone re-read the prose.
- **A pin that drifts whenever its hash differs.** Rejected: updating the doc beside its evidence
  would stop clearing the finding, and a Python that renders a syntax tree differently would
  report drift on unchanged evidence.
- **A trailer for `evidence-drift`.** Rejected: that finding runs without a range, where no
  trailers are read.

## Consequences

- Removing a feature with the contract that governed it takes a trailer naming the claim in the
  same change. Whether its reasoning holds stays a review question.
- A semantic claim can gain a mechanical projection, as `import-deps` checks `depends_on`
  against imports; the rest goes to judgment.
- The removal rules need a diff range; a plain `irminsul check` relies on the ownership floor of
  [Docs are atoms in six layers, and code has one owner](docs-are-atoms-in-six-layers-and-code-has-one-owner.md).
- **Known limit:** a claim is kept by id and sentence alone, so a governing claim moved to
  another doc with its relation dropped or its evidence repointed is not reported.
- Drift is judged in every layer, so component claims are re-asked; their whole-file pins
  re-ask on churn until they are narrowed.

## Changes

- 2026-10-28: Accepted [Claim evidence names a part](../rfcs/claim-evidence-names-a-part.md):
  evidence drift is judged in every layer.
- 2026-10-29: Accepted [Each finding code has one answer](../rfcs/every-warning-hint-has-an-answer.md):
  a trailer answers removing or weakening governance, and a claim downgrade is reported.
- 2026-10-30: Authorization for a reworded or removed claim, a changed or removed governing claim
  and a weakened inventory entry is a commit trailer, not a decision record, as the trailer step
  implements.
- 2026-11-25: Accepted [The change queue asks about what the change did not write](../rfcs/the-change-queue-asks-about-what-the-change-did-not-write.md):
  deleted prose is queued under `list review --written`.
- 2026-11-26: That is implemented and stated in the Decision: a deleted sentence is a
  `removed-sentence` item of `list review --written`, and `list review --changed` no longer
  lists it.
- 2026-11-27: An evidence entry may name a part of its file, tasks T4 to T7 of
  [Claim evidence names a part](../rfcs/claim-evidence-names-a-part.md), so the Decision says
  a pin holds while what its entry names keeps the pinned hash, the file or that part of it.
- 2026-11-28: The owner's fifth answer to that RFC, so the Decision says an entry with no hash
  to compare is reported for that, as a part that is not there or as evidence that could not
  be read, where it said every entry whose hash differs is judged by its file's commit.
- 2026-11-28: Tasks T8 to T10 of [Claim evidence names a part](../rfcs/claim-evidence-names-a-part.md)
  and the owner's answers 6 to 9 to it: the review queue and the two seals read an entry by
  its path and its part, re-pointing an entry that is gone is a repair, and a change that
  takes no entry out is quiet.
- 2026-11-29: The owner's tenth answer to that RFC: both seals ask one question, whether an
  entry is gone, and gone has to be shown, so a claim whose entry only stopped resolving is
  neither re-pointed nor removed unseen.
- 2026-12-08: Task T15 of [Claim evidence names a part](../rfcs/claim-evidence-names-a-part.md):
  `evidence-drift` judges the claims of every stable doc, so the Decision no longer marks
  that bullet as not yet implemented.
- 2026-12-08: Task T14 of [Each finding code has one answer](../rfcs/every-warning-hint-has-an-answer.md):
  a trailer answers a removed anchor and a removed inventory entry, so the Decision says the
  two have that excuse, where it said they had none. The claim downgrade, task T10, keeps its
  mark in a bullet of its own.
- 2026-12-08: `diff-integrity/anchor-removed` reads gone as the two seals on claims do, which
  the owner asked for on 2026-11-29: an anchor whose target only stopped resolving is not
  taken for one whose code went.
