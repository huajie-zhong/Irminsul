---
id: a-layers-folder-owns-the-docs-directly-in-it
title: "A layer's folder owns the docs directly in it"
status: draft
summary: A doc that sits directly in a layer's folder would need no INDEX beside it, so the scaffold would write no INDEX into the two layers it leaves empty and a seeded project would start with no warning.
describes: []
rfc_state: draft
affects:
  - checks
  - init
weight: small
---

# A layer's folder owns the docs directly in it

## Summary

A scaffolded and seeded project would start with no warning, where today it starts with two.
The scaffold writes an index file into the components layer and into the
[RFC](../GLOSSARY.md#rfc) layer and no doc under either, and an index with nothing under it
is a warning. It writes them because a doc is an error, an orphan, unless an index sits in
its folder or another doc links to it.

A doc that sits directly in a layer's folder would be owned by the layer, with or without
an index. The scaffold would then write no index into a layer it leaves empty, and the tool
would create none later, at one doc or at twenty: an index holds no list of its folder, and
the generated map of the docs lists every doc already. One decision waits for the owner.

## Decisions

1. **What owns a doc that sits directly in a layer's folder.**
   - A: the layer. No index is needed. A person writes one when the layer has rules of its
     own to state, as the decisions layer of this repository does. **Recommended.**
   - B: an index, which the tool writes together with the layer's first doc. Today's rule
     stays.
   - C: nothing for one doc, and an index from the second doc on.
   - What decides it:
     - What an index is for. Its one effect in the checks is to own the docs beside it. No
       check compares it with its folder. Under B and C the tool writes a file for that
       effect alone.
     - A doc written by hand. Under B a first doc written without the tool is still an
       error until someone adds the index. Under C the second one is, and the rule needs a
       count of the docs in a folder, which no rule has today, and a finding whose answer is
       to create that file.
     - What A gives up. A doc dropped directly into a layer's folder and linked from nowhere
       is no longer reported. Today it is reported in a layer that has no index and not in
       one that has, and each of the six layers of this repository has one.

## Design detail

### What exists

- `OrphansCheck` in `src/irminsul/checks/orphans.py` reports `orphans/orphan-doc`, a certain
  finding, for a doc when all of these hold: no doc names it in `depends_on`, `implements`
  or `resolved_by`; no doc of the graph links to it; its own `resolved_by` names no doc; and
  its folder holds no `INDEX.md`. An INDEX and a decision record are not reported. The
  top-level `docs/README.md` and the generated `docs/AGENTS.md` are not docs of the graph,
  so a link from either does not count.
- `PhantomLayerCheck` in `src/irminsul/checks/phantom_layer.py` reports
  `phantom-layer/hollow-layer` for an INDEX with no doc beside it or in a folder beneath it:
  a warning that fails no run while the INDEX is a draft, an error otherwise. A folder with
  no INDEX is not reported.
- `irminsul init` renders each template under `src/irminsul/init/scaffolds`, six layer INDEX
  files among them. Four layers also get a doc. `docs/components/INDEX.md` and
  `docs/rfcs/INDEX.md` stand alone, and the scaffolded `docs/README.md` links all six.
- `irminsul new` writes one file into the layer's folder and reads no INDEX.
- The decision record `docs-are-atoms-in-six-layers-and-code-has-one-owner` says "A folder's
  index doc owns every doc beside it". It rejected a list of children in an INDEX, and its
  retired concept `unlisted-sibling` says an INDEX need not link the docs beside it.
- The backlog entry `a-seeded-scaffold-starts-with-two-hollow-layer-warnings` records the two
  warnings and that the owner asked on 2026-12-09 for them to go.

### Measured

A throwaway project made by `irminsul init --fresh --language python --no-interactive` and
`irminsul seed`, read by `irminsul check --fail-on hint,time` at commit `245924b`:

| State | Exit | Errors and warnings |
| --- | --- | --- |
| As scaffolded and seeded | 0 | two warnings, `hollow-layer` on the components layer and on the RFC layer |
| The two INDEX files deleted, their two README links unlinked, the map regenerated | 0 | none |
| Then a first doc written by `irminsul new component` | 1 | `orphan-doc` on it, an error, and three warnings of a draft |
| The same doc with the scaffolded INDEX back beside it | 0 | the three warnings of a draft |

Under decision 1 A the third row reads as the fourth.

### The rule

- A doc is owned by its layer when its file sits directly in the folder the configuration
  gives that layer under `[layers]`. `orphans` does not report it.
- A doc in a folder below a layer's folder is judged as today: an `INDEX.md` in its own
  folder owns it, or an inbound reference places it. A sub-folder of component docs keeps
  its parent doc.
- A doc directly under the docs root, in no layer, is judged as today.
- `hollow-layer` reports what it reports today. Its explanation and its suggestion gain
  the answer that then exists: delete an INDEX the layer does not need.
- The decision record's bullet would read: "A layer's folder owns every doc directly in
  it, and below it a folder's index doc owns every doc beside it, so there is no
  `children:` list, an INDEX need not list its folder, and `orphans` counts a doc in either
  place as owned."

### The scaffold

- `irminsul init` writes no INDEX into the components layer or the RFC layer. The two rows
  of the scaffolded `docs/README.md` name those folders without a link.
- The other four INDEX files stay. Each has a doc beside it, and the decisions INDEX holds
  the conventions a record's template does not state.
- A project scaffolded earlier keeps both files and both warnings until it writes a doc
  into the layer or deletes the INDEX and the README link to it.

### Cost

- On a fresh scaffold `irminsul orient` and the generated map list four layers until the
  other two hold a doc: measured, `orient` lists architecture, decisions, foundation and
  guides. Both list the docs that exist. `docs/README.md` names all six layers.
- The fixture `tests/fixtures/repos/soft-orphans` holds today's rule with
  `docs/components/stranded.md`, a doc directly in a layer's folder, and tests in
  `tests/test_checks_orphans.py`, `tests/test_cli_check.py`, `tests/test_mcp_server.py` and
  `tests/test_cli_context.py` expect its finding. They move to a doc in a sub-folder. This
  list was read from the tests and not run.
- `tests/test_seed.py` holds the two warnings and goes back to holding none.
- `docs/components/init.md` says every layer ships an INDEX so that sibling docs are not
  orphans, and that the components INDEX carries a scope section because its layer asks for
  one. Both go with the file: an INDEX follows no layer rules, so the second was not true.

### Not chosen

- Retiring `orphans`. A doc in a sub-folder that has no parent doc and that no doc links
  to is still placed by nothing.
- A row for an empty layer in `orient`. Every project would get a row with a count of zero
  for each layer it does not use.
- An INDEX the tool keeps as a list of its folder. The decision record rejected it: the
  generated map is that list.

## Requirements

### Requirement: A doc directly in a layer's folder is owned
ID: a-doc-directly-in-a-layers-folder-is-owned
Provenance: code

`orphans` SHALL NOT report a doc whose file sits directly in the folder of a configured
layer, whether or not an `INDEX.md` sits beside it or a doc links to it.

#### Scenario: A first doc with no INDEX
- **WHEN** the folder of the components layer holds one doc and no `INDEX.md`, and no doc links to that doc
- **THEN** `orphans` reports nothing for it

#### Scenario: A doc in a sub-folder
- **WHEN** a doc sits in a folder below a layer's folder, that folder holds no `INDEX.md`, and no doc links to the doc or names it
- **THEN** `orphans` reports it as `orphans/orphan-doc`

### Requirement: A seeded scaffold has no hollow layer
ID: a-seeded-scaffold-has-no-hollow-layer
Provenance: code

`irminsul init` SHALL write no `INDEX.md` into a layer in which it writes no other doc.

#### Scenario: A fresh, seeded scaffold
- **WHEN** `irminsul init` and `irminsul seed` have run on an empty project and `irminsul check` runs
- **THEN** it reports no error and no warning

#### Scenario: The first doc of an empty layer
- **WHEN** `irminsul new component` writes the first doc of the components layer of that scaffold and `irminsul check` runs
- **THEN** it reports no `orphans/orphan-doc`

## Tasks

- [ ] `T1` Own a doc that sits directly in a layer's folder in `orphans`, and move the fixture and the tests that hold today's rule to a doc in a sub-folder. (req: a-doc-directly-in-a-layers-folder-is-owned)
- [ ] `T2` Write no INDEX into the two layers the scaffold leaves empty, unlink their two README rows, and hold a seeded scaffold at no warning. (req: a-seeded-scaffold-has-no-hollow-layer)
- [ ] `T3` Reword the decision record's bullet, the explanations and suggestions of `orphan-doc` and `hollow-layer`, and the docs that describe them, and close the backlog entry. (checks)
