---
id: frontmatter
title: Frontmatter
status: stable
describes:
  - src/irminsul/frontmatter.py
  - src/irminsul/frontmatter_edit.py
  - src/irminsul/declared_tests.py
  - src/irminsul/governs.py
depends_on: [anchors, checks, config, docgraph]
owns_tests:
  - tests/test_declared_tests.py
  - tests/test_frontmatter.py
  - tests/test_frontmatter_edit.py
  - tests/test_governs.py
  - tests/test_test_ownership_readers.py


summary: Per-doc YAML frontmatter parser/validator.
implements:
  - every-warning-hint-has-an-answer
inventory:
  - kind: frontmatter-fields
    source: src/irminsul/frontmatter.py
    explained_in: any
    omit:
      - body
      - body_offset
      - data
      - error
      - frontmatter
      - parts
---

# Frontmatter

Every [doc atom](../GLOSSARY.md#doc-atom) carries a YAML frontmatter block, whose canonical field surface is defined by `DocFrontmatter` in `src/irminsul/frontmatter.py`. `parse_doc()` returns a `ParsedDoc` or a `ParseFailure`; the [DocGraph](docgraph.md) collects the failures and the [frontmatter check](checks.md) translates them to findings.

`extra="allow"` is intentional — projects extend the schema with their own fields — so strictness comes from validating the canonical ones. Two kinds of unknown key are errors anyway, because a key that does nothing reads as if it works: one that reads as a misspelled canonical field the doc does not set, such as `desribes` for `describes`, which leaves the field it meant to set empty so every check that reads it goes quiet; and one Irminsul once read, reported as `frontmatter/retired-field` with what replaced it. A project's own key needs a name that cannot be mistaken for a field.

Every doc carries a one-sentence `summary:`, which a draft may omit with a warning. YAML is read as 1.2, so `id: no` and `tags: [on]` hold the strings `no` and `on`, and `0123` is the number 123, not an octal. A value that starts with `!`, such as `!src/foo/**`, is read as a YAML tag, so it must be quoted, and its parse error says so. In `describes:` such an entry leaves the files it matches out of its own doc's claim: `"!src/foo/**"` after `src/**` claims everything under `src/` but that folder. The entries of a doc are matched together as one list of gitignore patterns, so an exclusion goes after the glob it narrows, and a folder ends in `/**`: written before `src/**`, or after it as `"!src/foo/"`, the entry leaves out nothing. <!-- anchor: tests/test_checks_uniqueness.py#test_an_exclusion_that_comes_first_or_names_a_bare_folder_leaves_out_nothing @sha256:dcfa6053d1fe --> `read_frontmatter()` is the one reader of the block and `entry_line()` the one finder of an entry's file line, which [refs](refs.md) and the `doc-refs` check point at; their docstrings say what each refuses.

A string where a list of mappings belongs, such as a bare path under `required_updates:`, fails with the keys an entry takes, which `entry_shape()` reads from the model so the message cannot drift from the schema.

Two fields name test paths and mean different things. `recommended_tests:` is what an agent editing this component should run — a recommendation, not an inventory of what covers it or evidence that anything ran, so several docs may recommend one shared test; unset, it defaults to the tests the doc owns. `owns_tests:` is maintenance ownership of a test implementation file, singular per file and written as exact paths, enforced by `test-ownership`.

Only an `owns_tests:` entry owns a test file, and one function says which files the entries own: `resolve_owns_tests` in `src/irminsul/declared_tests.py`. An entry owns a file when it is the file's exact path, the file is governed as a test, and the file exists. `test-ownership`, the [adoption record](adoption-record.md) and its seal, the ranker `irminsul context` orders tests with, and the note `context` prints before an edit to a recorded test all read that answer, through `graph.test_owners` or, for the seal's merge base, a direct call on that ref's entries. So a `describes:` claim that covers a test-shaped file, such as Go's `parser_test.go` beside `parser.go`, does not own it, and a test no entry names is unowned for all of them. Other readers still count such a claim, because each asks a routing question and none asks who maintains the test: `co-change` (which doc to re-read when a file changes), the doc `context` names as the owner to read for a path, the import checks in `checks/dependency_check.py` (which doc a file's imports are attributed to), `owner-changed` and the review queue's old owner in `ownership_moves.py` (which doc a file moved from), the change footprint, the owner RFC finalization gives a requirement and the docs whose sign-offs `context` lists, each when no entry names the test (which component a change touched, which owns a file a requirement is bound to, or whose trailers are about a file), and the claim guards of `irminsul new component` and the `uniqueness` check (which docs a file's claims reach).
<!-- anchor: src/irminsul/declared_tests.py#resolve_owns_tests @sha256:0e9e5bf9fbb3 -->
<!-- anchor: tests/test_test_ownership_readers.py#test_a_describes_claim_owns_a_test_for_no_reader @sha256:a75b05d9a514 -->

A decision record's `governs:` lists what it decides about, and `resolve_governs` in `src/irminsul/governs.py` reads an entry. An entry is a path or a glob, `path#part` for one [part of a file](anchors.md#parts-of-a-file), `component:<id>` for the files that doc's `describes:` matches, `check:<name>` for the file that defines the check, or the dotted name of a setting. The config schema has to declare that name, and `irminsul.toml` need not set it. A bare word is a setting when the schema declares it and a path otherwise. A path matches as a `describes:` pattern does, over the files git lists, or those on disk where git lists none, and the ones the source and test walks hold that are there. An entry that starts with `!` takes files, or one part of a file, out: a file that a later entry names again is back in, and a part stays out wherever the entry stands. A folder is left out as `"!src/foo/**"`, as in `describes:`. An entry that takes out a file leaves in a part of it that the list names by itself. On a doc that is no decision record the list has no effect, and [`adr-structure`](checks.md) reports it.
<!-- anchor: src/irminsul/governs.py#resolve_governs @sha256:72fffb5570ec -->
<!-- anchor: tests/test_governs.py#test_a_setting_resolves_where_the_config_does_not_set_it @sha256:7b09e8148fd1 -->
<!-- anchor: tests/test_governs.py#test_a_bare_word_the_schema_declares_is_a_setting_and_any_other_a_path @sha256:80b99d8b8888 -->
<!-- anchor: tests/test_governs.py#test_an_exclusion_takes_files_and_parts_out_in_the_order_written @sha256:c05a4f75ae2d -->

An `inventory:` entry names a surface `kind` and optional `source` glob, lists the `items` the doc calls out, and may opt into watching: `complete` compares the live surface against `items` plus `omit`, and `explained_in` (`self` or `any`) requires every live identity outside `omit` to be named in a code span of this doc or of any stable live doc. For a `cli-options` entry, a flag-shaped code span naming no live option is reported — but only in a span this project's inventory is entitled to judge: one that opens by invoking another program names that program's options, not ours. A span that invokes this project's program is an error, and a flag no program precedes is a hint that an ignore comment on its line answers, as [checks](checks.md) says. An entry's `foreign` key, a list of other tools' flags that no finding was raised for, is retired and reported as `frontmatter/retired-field`: the list also hid a wrong flag of this project's own program, and nothing reported a flag added to it.
<!-- anchor: tests/test_checks_frontmatter.py#test_a_foreign_list_is_a_retired_key_that_names_the_ignore_comment @sha256:c3d412f176da -->
<!-- anchor: tests/test_checks_inventory_drift.py#test_a_retired_foreign_list_does_not_hide_an_unknown_flag_mention @sha256:80ecf112cdec -->

A `claims:` entry pairs an assertion with the `evidence` it rests on and a `relation` saying who wins when the two disagree ([authority follows the kind of claim](../decisions/authority-follows-the-kind-of-claim.md)). An omitted relation means `review-on-divergence`, because nothing should infer an authority nobody declared, and a `planned` claim cannot be `follows-evidence`. An evidence entry is a path, or `path#part` for one [part of a file](anchors.md#parts-of-a-file), split at its first `#`: the path is what must exist and what a claim's state is read from, and the part is found in the file as an anchor's part is. A claim's `pinned` maps each evidence entry, as the claim writes it, to the hash of what it names, the part or the whole file, when someone last re-read the claim against it; [`anchors --re-pin`](anchors.md) writes it, never a hand.

The [RFC](../GLOSSARY.md#rfc) lifecycle fields live here too ([RFCs have four states, and git history seals decided records](../decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)): `rfc_state` has four values, `RFC_STATE_TRANSITIONS` is the single table of legal next states, and the named sets beside it are what a reader asks instead of listing states inline. `affects` declares the component ids a proposal intends to change (`[]` means intentionally none), `direction` marks foundation impact as `extends` or `revises`, and `target_decision_date` (`YYYY-MM-DD`) on a draft RFC makes `rfc-follow-through` warn once it has passed. `weight` is `small` or `large` and says how much of an RFC's owner's part its owner reads ([RFCs have four states, and git history seals decided records](../decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)); `rfc-structure` is its only reader, and the field is a plain string so that a value other than those two is reported on the RFC instead of failing the parse and taking the RFC out of the graph.

Stable [ADRs](../GLOSSARY.md#adr) own retirement tombstones through `retires` ([RFCs have four states, and git history seals decided records](../decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)): each entry has an `id`, a `kind` of `cli-command` or `concept`, exact `matches` and `guidance`, and a `cli-command` also names `surface_identity`, the identity `irminsul surface cli` prints without the executable name.

The write side lives in `src/irminsul/frontmatter_edit.py`: round-trip helpers (`set_value`, `add_to_list`, `remove_inventory_item`, and the `setter` and `list_adder` fix factories) that the deterministic [fix](new-list-regen.md) actions share so every rewrite re-emits keys in canonical order, leaves the body untouched, and is idempotent. A rewrite keeps the doc's own list layout, so a one-value edit shows in a diff as one line, but the writer applies one layout to a whole block, so a doc that mixes them comes back indented.

## Scope & Limitations

Frontmatter parsing enforces structural field correctness only — it does not evaluate prose style or content quality. It does not validate `describes:` glob patterns (that is the `globs` check). Unknown top-level fields are accepted (`extra="allow"`) and not validated, apart from the misspelled-field and retired-field errors above; entries under `claims`, `inventory`, `retires`, and `required_updates` reject unknown keys other than a retired one.

`governs:` compares two parts by their dotted names, or by their lines where each is a marked region or a heading's section. A region marked around a function and that function are therefore two parts to it, and so are one TOML key written with two quotings. A path is a gitignore pattern, so `[`, `]`, `*` and `?` in a file's name take a backslash before them. The path of a `path#part` entry is read as written, so it takes none. A `component:` entry covers the files that exist, so a file not written yet is covered by a path or a glob alone. An entry that holds `#` is read as `path#part`, so a file whose name holds one is named with `?` in its place. A `!` entry that matches a file and takes nothing out of the list is not reported.

## Implemented requirements

- **every-warning-hint-has-an-answer#foreign-list-retired** — An inventory entry's `foreign` field SHALL be reported as `frontmatter/retired-field`, whose suggestion names an ignore comment on the line, and no check or listing SHALL read it. (provenance: code; [RFC](../rfcs/every-warning-hint-has-an-answer.md))
  <!-- anchor: src/irminsul/frontmatter.py#RETIRED_INVENTORY_FIELDS @sha256:06eda8f904c0 -->
  <!-- anchor: src/irminsul/checks/frontmatter.py#FrontmatterCheck.run @sha256:7b0cdf28421d -->
  <!-- anchor: tests/test_checks_frontmatter.py#test_a_foreign_list_is_a_retired_key_that_names_the_ignore_comment @sha256:c3d412f176da -->
  <!-- anchor: tests/test_checks_inventory_drift.py#test_a_retired_foreign_list_does_not_hide_an_unknown_flag_mention @sha256:80ecf112cdec -->
