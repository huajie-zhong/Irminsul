---
id: config
title: Config
status: stable
describes:
  - src/irminsul/config.py
depends_on:
  - checks
  - surface
  - user-errors
owns_tests:
  - tests/test_config.py
  - tests/test_extra_docs.py
  - tests/test_layer_rules.py
summary: "`irminsul.toml` schema."
implements:
  - a-history-file-is-checked-for-its-links
inventory:
  - kind: config-keys
    source: src/irminsul/config.py
    explained_in: self
    omit:
      - parts
---

# Config

`irminsul.toml` lives at the root of every codebase that adopts Irminsul: a Pydantic-validated TOML declaring where docs and source live, which checks run and which language profiles apply. Every section has defaults, so a minimal file works. The schema is closed, so an unknown key is rejected rather than ignored and a stale or misspelled table fails fast instead of silently doing nothing.

A new check registers once, in `REGISTRY` in `src/irminsul/checks/__init__.py`, and the schema knows it from there; it is enabled by default unless its class declares the `opt_in` flag. Framework pack names come from the pack registry the same way.
<!-- anchor: src/irminsul/checks/base.py#CheckFlag.opt_in @sha256:905c9f146ced -->

`diff-integrity` reads the config at the merge base through `parse_snapshot`, which keeps the check, pack and language names this version no longer registers, so a change that deletes a check's code is still seen removing it from `checks.enabled`. It also loads a config that names one file as guidance and as history, which `load` refuses, so the change that repairs such a config is compared with it.
<!-- anchor: tests/test_extra_docs.py#test_an_earlier_commits_config_that_names_a_file_in_both_lists_loads @sha256:b69b24c75f37 -->

## Keys

| Key | Meaning |
|-----|---------|
| `project_name` | Shown by `orient` and offered to `seed` |
| `paths.docs_root` | Root of the doc tree the graph walks, inside the repository; a `..` segment or a drive letter with a slash (`C:/x`) is refused |
| `paths.source_roots` | Source inventory boundaries, which may sit outside the repository |
| `paths.source_includes`, `paths.source_excludes`, `paths.honor_gitignore` | Which files under the roots count as source |
| `paths.test_patterns` | Which files are tests, replacing the languages' conventions; it alone decides what `test-ownership` governs, since excluding tests from the walk would hide them from every other check too |
| `paths.test_roots` | Test directories outside the source roots; declaring one closes the ownership rule over it, where an undeclared tree is adopted one directory at a time |
| `paths.baseline`, `paths.adoption` | Where `irminsul baseline init` and `irminsul adoption init` write the [baseline](baseline.md) and the [adoption record](adoption-record.md) |
| `paths.extra_docs` | Guidance files outside the [doc graph](../GLOSSARY.md#docgraph) that `list review`, ignore comments and the checks that read guidance also read |
| `paths.history_docs` | History files outside the doc graph, `CHANGELOG.md` by default, read for their links alone |
| `paths.sources` | Other git repositories the roots reach into; declaring one is what lets the adoption record name a file from it |
| `checks.enabled` | Checks to run |
| `checks.schema_leak.protected_paths` | Docs `schema-leak` scans |
| `checks.external_links.enabled` | Whether `external-links` makes network requests; it is in `checks.enabled` but does nothing until this is true |
| `checks.external_links.timeout_seconds`, `checks.external_links.cache_path`, `checks.external_links.ttl_hours` | Per-request timeout, result cache kept between runs, and how long a success stays cached |
| `checks.stale_reaper.deprecated_threshold_days` | Age at which a deprecated doc is reported |
| `checks.rfc_follow_through.accepted_threshold_days` | Days an accepted [RFC](../GLOSSARY.md#rfc) may sit with none of the docs it names committed after it |
| `checks.glossary_discipline.glossary_path` | The canonical [glossary](../GLOSSARY.md) |
| `checks.parent_child.length_warning_lines` | INDEX body length that triggers a warning |
| `languages.enabled` | Language profiles to apply |
| `frameworks.enabled`, `frameworks.command_names` | Framework packs whose surfaces are extracted, and the program names docs use to invoke commands |
| `surface.rules` | Config-declared surface kinds, each a `kind`, `globs`, `pattern`, `identity`, optional `guard` and optional `mention_pattern`, in the shape of a [framework pack](surface.md)'s rules |
| `layers.<layer>.path`, `require_tests`, `require_scope_section` | The layer's folder, and the rules every doc in it follows |

A decision record's `governs:` names a setting by the same dotted name, a table's name standing for every setting under it ([frontmatter](frontmatter.md)); `setting_names` reads those names from the schema.

Under `--diff`, [`diff-integrity`](checks.md) compares every key with its value at the merge base ([A change may not lower its own gates](../decisions/a-change-may-not-lower-its-own-gates.md)). A trailer answers a finding about a key by naming its dotted name as the subject, with `irminsul.toml` as its path, spelled as this table spells it with the layer filled in, as in `layers.components.require_tests`, and a field of a list of tables by its name under the list, as in `paths.sources.ref`.

`paths.baseline` and `paths.adoption` must be committable in-repository file paths, because both files are seals judged against their content at the merge base: one written outside the repository reads as absent at the base on every run, and nothing else reports it.

A **history file** records past releases, as a changelog does, so it names removed commands and code on purpose. `links` checks its links as it checks a guidance file's. `code-references`, `retired-references`, `glossary-discipline`, the ignore-comment pass and [`list review`](new-list-regen.md) judge none of its text, also where a source root holds it, because it describes a past release and not the code. An ignore comment in it therefore covers nothing: repair a broken link, or set `history_docs = []` to name no history file, which `check --diff` reports as `diff-integrity/files-dropped` while the file is still there ([`diff-integrity`](checks.md)). A listed file that does not exist is skipped, as one under `paths.extra_docs` is.
<!-- anchor: tests/test_extra_docs.py#test_a_changelog_is_a_history_file_unless_a_setting_says_otherwise @sha256:bd7204039f22 -->
<!-- anchor: tests/test_extra_docs.py#test_a_history_files_link_to_a_missing_heading_is_reported @sha256:1470a0b57538 -->
<!-- anchor: tests/test_extra_docs.py#test_a_history_file_is_judged_by_no_check_of_prose_and_as_guidance_by_each @sha256:6e77e70563a8 -->
<!-- anchor: tests/test_extra_docs.py#test_a_history_files_sentences_are_not_reviewed @sha256:20d6b4e2243f -->

A file that `paths.extra_docs` and `paths.history_docs` both name is refused at load with exit 2, because the two are judged differently. A doc of the graph stays a doc when `paths.history_docs` names it, and a guidance file read without a setting, such as `docs/CONTRIBUTING.md`, stays guidance, so naming either there exempts it from no check. A guidance file or a history file that is not UTF-8 is read by no check, and `retired-references/guidance-unreadable`, an error no baseline can hold, says so where that check runs.
<!-- anchor: tests/test_checks_retired_references.py#test_a_history_file_that_does_not_decode_is_an_error_until_it_is_saved_or_dropped @sha256:f7338d4981b5 -->
<!-- anchor: tests/test_extra_docs.py#test_a_file_in_both_lists_is_refused_at_load @sha256:95d4f95d5181 -->
<!-- anchor: tests/test_extra_docs.py#test_a_doc_or_a_guidance_file_named_as_history_is_still_judged_as_one @sha256:e8823030371c -->
<!-- anchor: tests/test_checks_code_references.py#test_a_doc_or_a_guidance_file_named_as_history_is_still_searched @sha256:37f23a114631 -->
<!-- anchor: tests/test_review_rewritten_copy.py#test_a_doc_or_a_guidance_file_named_as_history_is_still_searched @sha256:3c203621c4a7 -->

## Layers

Irminsul gives meaning to six layers, `foundation`, `architecture`, `components`, `decisions`, `rfcs` and `guides`. Every check, command and scaffold finds a layer through `[layers]` rather than a fixed folder name, so a project can rename one, and the table overrides only the keys it sets:

```toml
[layers.components]
path = "modules"
```

A layer's `path` is read as the folder it names: `.` segments and doubled slashes are dropped, so `./components/` is `components` and `components/./api` is `components/api`, and `sys/parts` nests. A path left with no folder (`.` or `./`), one with a `..` segment (`../out`, `guides/..`, `a/../b`) and one that opens with a drive letter and a slash (`C:/x`) are refused at load with exit 2. A `..` segment and a drive letter with a slash are refused for `paths.docs_root` too, since neither names a folder under its root; a layer path left with no folder is refused because a layer must name a folder under `docs_root`, while a `docs_root` of `.` is accepted and means the repository root.
<!-- anchor: tests/test_config.py#test_a_layer_path_is_read_as_the_folder_it_names @sha256:e79a35d4fc09 -->
<!-- anchor: tests/test_config.py#test_a_layer_path_that_names_no_folder_is_refused @sha256:0f811f61bbb2 -->
<!-- anchor: tests/test_config.py#test_a_layer_path_that_holds_a_dot_dot_segment_is_refused @sha256:0f2fb0eb17f6 -->
<!-- anchor: tests/test_config.py#test_a_layer_path_with_a_drive_letter_is_refused @sha256:6f0a1cdab125 -->

Two layers cannot share a folder. Other folders under `docs_root` are allowed and carry no layer rules.

## Declared sources

```toml
[paths]
source_roots = ["../code/src", "../code/tests"]

[[paths.sources]]
name = "engine"
path = "../code"
ref = "origin/main"
```

Each field is refused rather than repaired when it cannot mean one thing, and `SourceSpec` says why for each. A `ref` names the history a pin must be part of, not a protection: whether the branch is protected and reviewed is a repository setting outside this tool ([private docs](../guides/private-docs.md) has the two columns).

## Scope & Limitations

Config declares where files live and which checks are active — it does not validate source file contents. `find_config()` walks upward from the invocation directory but does not scan sibling directories or auto-discover projects; a command whose `--path` sits below the directory holding `irminsul.toml` exits 2 and names that directory, because the doc tree it would read is the wrong one. Explicit source roots may resolve outside the config repository; discovered symlink entries are still contained to the root that selected them.

## Implemented requirements

- **a-history-file-is-checked-for-its-links#guidance-or-history-not-both** — Loading a config whose `paths.extra_docs` and `paths.history_docs` name one file SHALL fail with an error naming it. (provenance: code; [RFC](../rfcs/a-history-file-is-checked-for-its-links.md))
  <!-- anchor: src/irminsul/config.py#Paths._guidance_or_history @sha256:0d5f73ccfc3e -->
  <!-- anchor: tests/test_extra_docs.py#test_a_file_in_both_lists_is_refused_at_load @sha256:95d4f95d5181 -->
