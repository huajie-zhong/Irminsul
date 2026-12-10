---
id: a-layers-folder-places-the-docs-directly-in-it
title: "A layer's folder places the docs directly in it"
status: stable
describes: []
rfc_state: accepted
affects:
  - checks
  - init
resolved_by: docs/decisions/docs-are-atoms-in-six-layers-and-code-has-one-owner.md
summary: A doc directly in a layer's folder would need no index file beside it, so the scaffold would write an index only where it says something of its own and a seeded project would start with no hollow-layer warning.
required_updates: []
weight: large
---

# A layer's folder places the docs directly in it

## Summary

A new project would start with no hollow-layer warning, and the tool would never write an index file
whose only job is to exist. Today `irminsul init` writes an `INDEX.md` into each of the six
layer folders. In the components and [RFC](../GLOSSARY.md#rfc) layers it writes nothing else, and an index with no
doc under it is the warning `phantom-layer/hollow-layer`, so a scaffolded and seeded project
starts with two warnings. The owner asked on 2026-12-09 for them to go.

A doc is *placed* when something says where it belongs; today that is an index in its
folder or a link from another doc. The proposal: a doc whose file sits directly in a
layer's folder is placed by that folder, with or without an index beside it. The scaffold then writes no index into a layer it leaves
empty, and no command writes one later, at one doc or at twenty.

The owner asked on 2026-12-10 whether an index should be created "when there are more
docs". Under this proposal a layer's own folder never needs one. An index is still what
places the docs of a sub-folder, such as `docs/components/payments/`.

Three decisions, answered: what places such a doc, which index files the scaffold still
writes, and what the `orphans` check keeps.

## Problem

Today a doc is placed by an index file in its folder, or by another doc that links to it or
names it in one of three frontmatter fields: `depends_on`, `implements` or `resolved_by`.
The orphans check reports a doc that nothing places, as an error. A decision record is
never reported.

So the scaffold writes an index into every layer, and two of them stand alone. On a throwaway
project made by `irminsul init` and `irminsul seed`, with one source file and a first
commit, read by `irminsul check --fail-on hint,time`:

| State | Exit | Errors and warnings |
| --- | --- | --- |
| As scaffolded and seeded | 0 | two `hollow-layer` warnings, on the components and RFC layers |
| The two index files deleted, the README's two links to them unlinked, the map regenerated | 0 | none |
| Then a first doc written by `irminsul new component` | 1 | two errors, an orphan and a map that is out of date, and three warnings of a draft |
| The same, the map regenerated | 1 | the orphan, one error, and the three warnings |
| The same doc with the scaffolded index back beside it, the map regenerated | 0 | the three warnings of a draft |

The repair the backlog entry `a-seeded-scaffold-starts-with-two-hollow-layer-warnings`
proposed has `irminsul new` write the index with a layer's first doc. The tool would then
write a file whose one effect is to keep that doc from being an orphan, and a first doc
written by hand would still be an error.

## How it works

1. `irminsul init` and `irminsul seed` on an empty project: `irminsul check` reports no
   hollow-layer warning, where today it reports two. It still reports that there is no git
   history until the project's first commit, which has nothing to do with the layers
   (measured: a fresh project with no commit reported that and the two hollow-layer
   warnings, and nothing else).
2. `irminsul new component "Widget" --describes src/widget.py` writes
   `docs/components/widget.md`, the layer's first doc. Nothing links to it, and `orphans`
   reports nothing: the folder of the components layer places it. Today, with no index
   there, it is an error.
3. A writer adds `docs/components/payments/refunds.md` and links it from nowhere. It is
   `orphans/orphan-doc`, as today. An index in `payments/`, or a link from another doc,
   places it.

The scaffold writes an index only where the index says something of its own (decision 2).
The generated map of the docs, `docs/AGENTS.md`, and `irminsul orient` list a layer's docs
whether or not it has an index: measured with three index files deleted and a component
written, each listed every layer that held a doc.

## Cost and risk

- A doc dropped directly into a layer's folder and linked from nowhere is no longer
  reported. Today it is reported only in a layer that has no index, and each layer of this
  repository has one: `orphans` reports nothing here, before or after. Of the 39 fixture
  repositories of the tests, 13 that enable the check report 15 docs, each directly in a
  layer's folder, so after the change they report none (the reviewer's run, with the rule
  patched in and each fixture's own configuration).
- What `orphans` still reports: a doc in a sub-folder with nothing placing it, a doc in a
  folder no layer names, such as `docs/api/`, and a doc at the top of the docs tree that
  only `docs/README.md` links to, since the README's links do not count.
- Until a layer holds a doc, `irminsul orient` and the generated map do not list it.
  `docs/README.md` names all six layers.
- A project scaffolded earlier keeps its two index files and their warnings until it writes
  a doc into the layer, or deletes the index and the README's link to it; there are no
  users yet, so this and the next are not weighed.
- Under 3 A, a decision record in a sub-folder that nothing places fails the run.
- A bullet of the decision record `docs-are-atoms-in-six-layers-and-code-has-one-owner`
  changes, which is why this RFC is large.

## Decisions

The owner accepted the proposal on 2026-12-10, with each decision as it was recommended:

1. **The folder itself places a doc directly in a layer's folder.** No index is needed
   there. The two lone index files do one thing in the checks: keep the docs beside them
   from being orphans, and no check asks an index to list its folder. An index that
   `irminsul new` writes with the layer's first doc would be a file written for that effect
   alone, and would leave a first doc written by hand an error until someone adds the index.
   An index from the second doc on needs a count of a folder's docs that no check has.
   What this gives up: a stray doc directly in a layer's folder is not reported.
2. **`irminsul init` writes the decisions index alone.** The README names the other five
   folders without a link. The index templates of five layers restate that layer's row of
   the scaffolded `docs/README.md`, which its own first rule calls duplication-by-paraphrase,
   and the components one also its line on what a component doc declares. The decisions
   index states a convention no other scaffolded file states: a decided record is
   superseded, not edited. This repository follows the same answer: it deletes its
   foundation, architecture and guides index files, one line each, and keeps the other
   three, which say more.
3. **`orphans` drops its skip of a decision record and its clause on a doc's own
   `resolved_by`.** One rule remains: outside a layer's own folder, a doc is placed by an
   index beside it or a doc that links to it or names it. The owner first weighed keeping
   the two clauses, then chose to drop them. The commands that write a record or an RFC put
   it in the layer's folder, which places it anyway, and no doc of this repository or of the
   fixtures sits in a sub-folder, by a search of the default folder names. A record in a
   sub-folder that nothing places becomes an error. A project that upgrades from an older
   version is not weighed: there are no users yet.

## Design detail

### What exists

- `OrphansCheck.run` in `src/irminsul/checks/orphans.py` reports `orphans/orphan-doc`,
  certain, for a doc when all of these hold: no doc names it in `depends_on`, `implements`
  or `resolved_by`; no doc of the graph links to it; its own `resolved_by` names no doc; no
  index that loaded into the graph sits in its folder. An index and a decision record are
  not reported. A link counts only from a doc of the graph, so links from the top-level
  `docs/README.md`, `GLOSSARY.md` and `CONTRIBUTING.md`, the generated `docs/AGENTS.md`
  and the files `paths.extra_docs` names do not count.
- `PhantomLayerCheck.run` in `src/irminsul/checks/phantom_layer.py` reports
  `phantom-layer/hollow-layer` for an index with no doc beside it or beneath it: a warning
  that fails no run while the index is a draft, an error otherwise. An index directly in
  the docs root is not reported. The module's docstring says a draft index is the state
  every freshly scaffolded layer starts in.
- Other checks read an index: `parent-child`, for an index's wildcard claim beside docs in
  its folder and for an index that is too long; `frontmatter`, which asks an index's id to
  be its folder's name; and `diff-integrity`, which leaves an index out of the sealed
  records. An index follows none of its layer's rules (`layer_rules` in
  `src/irminsul/docgraph.py`), and it is neither a decision record nor an RFC. None of these
  needs a layer to have an index.
- `irminsul init` renders the templates under `src/irminsul/init/scaffolds`: six layer
  index files, and a doc in four layers. The scaffolded `docs/README.md` links all six
  index files.
- `irminsul new` writes one file into a layer's folder, creating the folder, and reads no
  index.
- The decision record `docs-are-atoms-in-six-layers-and-code-has-one-owner` says "**Folders
  own their docs.** A folder's index doc owns every doc beside it, so there is no
  `children:` list, an INDEX need not list its folder, and `orphans` counts a doc beside an
  INDEX as owned." It rejected a list of children in an index: the generated map is that
  list. `docs/architecture/layers.md` says a folder's INDEX is navigation and follows no
  layer rules, and when `phantom-layer` reports one.

### Measured

The five rows of the table under Problem are a run at `23c7ba8`, the map regenerated with `irminsul fix`; an earlier run at
`245924b` gave the same results and an independent reviewer reproduced it. With rule 1 A
patched in, the row of a first doc after `irminsul fix` gives exit 0 and the three warnings
of a draft, as the last row does (the reviewer's run). One more run at `245924b`:
with the components, RFC and foundation index files deleted and a component written,
`orphans` reports the component and `docs/foundation/principles.md`, which only its index
placed; the generated map lists both under their layers, and `irminsul orient` lists the
five layers that hold a doc.

### The rule

- A doc is directly in a layer's folder when `layer_of` gives its layer and its parent
  folder is that layer's configured folder, compared as POSIX strings the way the
  configuration normalizes a layer's path, not through `Path` equality. The configuration
  accepts `path = "."` for a layer; a `Path` comparison would then place every doc at the
  top of the docs tree, which `layer_of` puts in no layer.
- Under 3 A, the skip of a decision record and the clause on a doc's own `resolved_by` go.
- The explanation and the suggestion of `orphan-doc` name the three ways a doc is placed.
- `hollow-layer` reports what it reports today. Its suggestion adds deleting an index the
  layer does not need, and its docstring's sentence on the scaffold goes. Its allowance for
  a draft is the general rule for drafts and stays.
- The decision record gains a bullet on acceptance, as earlier accepted RFCs did:
  "**A layer's folder places the docs directly in it** (accepted, not yet implemented). A
  doc directly in a layer's configured folder is never an orphan, with an index or without
  one; elsewhere an index places the docs beside it, as above. `orphans` exempts no decision
  record and reads no doc's own `resolved_by`. This adds to 'A folder's index doc owns every
  doc beside it' above." The Changes section gains the item of that day. The change that
  implements it drops the mark and rewords the first sentence of "Folders own their docs"
  to say the same; the bullet's sentences on the generated map and on
  `wildcard-with-children` stay.
- `docs/architecture/layers.md` states the rule where it says what an INDEX is.

### The scaffold and this repository

- Under 2 A, `init` writes `docs/decisions/INDEX.md` and no other index, and the README
  names `foundation/`, `architecture/`, `components/`, `rfcs/` and `guides/` in code spans.
- This repository deletes `docs/foundation/INDEX.md`, `docs/architecture/INDEX.md` and
  `docs/guides/INDEX.md`, and rewords what links them: `docs/README.md`, which links all six,
  and `docs/components/INDEX.md`, which links the architecture index.

### Tests and docs that change

Read from the tests, not run. The full list is known only from a run with the rule in
place.

- The fixture `tests/fixtures/repos/soft-orphans` holds `docs/components/stranded.md` as
  its orphan, a doc directly in a layer's folder. `tests/test_checks_orphans.py`,
  `tests/test_cli_check.py` and `tests/test_mcp_server.py` expect its finding. It moves into
  a sub-folder.
- In `tests/test_checks_orphans.py`, the RFC tests write their docs directly into
  `docs/rfcs`, and `test_layer_doc_with_back_link_not_orphan`, `test_adr_exempt` and
  `test_doc_with_inbound_link_not_orphan` would pass whatever the code does once their docs
  sit in a layer's folder. They move to a sub-folder. Under 3 A, `test_adr_exempt` goes and
  the RFC test turns around: an RFC in a sub-folder placed only by its own `resolved_by` is
  reported.
- `tests/test_cli_context.py` expects `core-note.md`, which `_make_context_repo` builds, to
  be an orphan; its helpers `_link_core` and `_add_active_rfc` and their comments then do
  nothing.
- `tests/test_init.py` lists the index files among what `init` writes and holds the two
  `hollow-layer` warnings, and `docs/components/init.md` is anchored to that test.
  `tests/test_seed.py` holds the two warnings as well.
- `docs/components/init.md` says every layer ships an index so that sibling docs are never
  orphans, that the components index carries a scope section because its layer asks for
  one, and that a fresh scaffold has the warning on two layers. The second was never true,
  since an index follows no layer rules.
- The backlog entry `a-seeded-scaffold-starts-with-two-hollow-layer-warnings` closes. The
  entry `a-finding-a-draft-is-excused-hides-when-the-doc-turns-stable` reproduces its case
  with the scaffolded components index and needs another reproduction.

### Not chosen

- Retiring `orphans` (3 C).
- A row in `irminsul orient` for a layer with no doc: every project would get one for each
  layer it does not use.
- An index the tool keeps as a list of its folder: the decision record rejected it.
- Keeping the two lone index files and no longer reporting a draft index with nothing under
  it: two files that say nothing would stay, and an index forgotten in an emptied layer
  would no longer be reported while it is a draft.
- Writing no index and leaving `orphans` as it is: the first doc `irminsul new component`
  writes would be an error.

## Requirements

The requirements follow the recommended answers: 1 A, 2 A and 3 A.

### Requirement: A doc directly in a layer's folder is placed
ID: a-doc-directly-in-a-layers-folder-is-placed
Provenance: code

`orphans` SHALL NOT report a doc whose file sits directly in the folder a configured layer
names, whether or not an `INDEX.md` sits beside it or a doc links to it.

#### Scenario: A first doc with no index
- **WHEN** the folder of the components layer holds one doc and no `INDEX.md`, and no doc links to that doc or names it
- **THEN** `orphans` reports nothing for it

#### Scenario: A layer at another path
- **WHEN** the configuration sets the components layer's `path` to `parts`, and `docs/parts` holds one doc and no `INDEX.md`, and no doc links to that doc or names it
- **THEN** `orphans` reports nothing for it

#### Scenario: The first doc of a scaffolded layer
- **WHEN** `irminsul new component` writes the first doc of the components layer of a fresh, seeded scaffold, and `irminsul check` runs
- **THEN** it reports no `orphans/orphan-doc`

### Requirement: Elsewhere an index or a link places a doc
ID: elsewhere-an-index-or-a-link-places-a-doc
Provenance: code

`orphans` SHALL report a doc that does not sit directly in a layer's folder when no
`INDEX.md` sits in its folder and no doc links to it or names it in `depends_on`,
`implements` or `resolved_by`, including a decision record and a doc whose own
`resolved_by` names a doc.

#### Scenario: A doc in a sub-folder of a layer
- **WHEN** `docs/components/payments/refunds.md` sits in a folder with no `INDEX.md`, and no doc links to it or names it
- **THEN** `orphans` reports it as `orphans/orphan-doc`

#### Scenario: A decision record in a sub-folder
- **WHEN** `docs/decisions/old/a-record.md` sits in a folder with no `INDEX.md`, and no doc links to it or names it
- **THEN** `orphans` reports it as `orphans/orphan-doc`

#### Scenario: An RFC in a sub-folder placed only by its own resolved_by
- **WHEN** `docs/rfcs/old/an-rfc.md` names a decision record in its `resolved_by`, its folder holds no `INDEX.md`, and no doc links to it or names it
- **THEN** `orphans` reports it as `orphans/orphan-doc`

#### Scenario: A sub-folder with an index
- **WHEN** `docs/components/payments/` holds `refunds.md` and an `INDEX.md`
- **THEN** `orphans` reports nothing for `refunds.md`

### Requirement: The scaffold writes one index
ID: the-scaffold-writes-one-index
Provenance: code

`irminsul init` SHALL write `docs/decisions/INDEX.md` and no other `INDEX.md`, and the
`docs/README.md` it writes SHALL link no file it does not write.

#### Scenario: A fresh, seeded scaffold
- **WHEN** `irminsul init` and `irminsul seed` run on an empty project, and `irminsul check --fail-on hint,time` runs
- **THEN** it reports no `phantom-layer/hollow-layer`

#### Scenario: The files of the scaffold
- **WHEN** `irminsul init` runs on an empty project
- **THEN** the one `INDEX.md` under `docs/` is `docs/decisions/INDEX.md`

## Tasks

- [x] `T1` Place a doc directly in a layer's folder in `orphans`, and move the fixture and the tests that hold today's rule into sub-folders. (req: a-doc-directly-in-a-layers-folder-is-placed)
- [x] `T2` Drop the skip of a decision record and the clause on a doc's own `resolved_by` from `orphans`, with a test for each. (req: elsewhere-an-index-or-a-link-places-a-doc)
- [ ] `T3` After T1, write the decisions index alone in `init`, name the other folders in the scaffolded README without a link, and hold a seeded scaffold at no `hollow-layer` warning. (req: the-scaffold-writes-one-index)
- [ ] `T4` Reword the decision record's bullet, `docs/architecture/layers.md`, `docs/components/init.md`, the explanations, suggestions and docstrings of `orphans` and `phantom-layer`, the two backlog entries, and add the changelog line. (component: checks)
- [ ] `T5` Delete this repository's foundation, architecture and guides index files and reword the docs that link them.

## Resolution

Accepted by the owner on 2026-12-10, with the answers recorded under Decisions, and resolved by [Docs are atoms in six layers, and code has one owner](../decisions/docs-are-atoms-in-six-layers-and-code-has-one-owner.md), whose Changes item of that day records it and whose bullet "A layer's folder places the docs directly in it" states the rule until the implementation joins it to "Folders own their docs".
