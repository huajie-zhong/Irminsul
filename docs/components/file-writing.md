---
id: file-writing
title: "File writing"
status: stable
summary: Writing files whole or not at all, in their own line endings, from templates in one strict environment.
describes:
  - "src/irminsul/atomic.py"
  - "src/irminsul/templating.py"
owns_tests:
  - "tests/test_atomic.py"
  - "tests/test_templating.py"
---

# File writing

The files Irminsul rewrites in place — a doc that `fix` repairs or `seed` fills, the baseline, the adoption record — go through `write_atomic`, and `init`, `seed` and `new` render their templates in the one strict environment `templating.environment` builds. What each guarantees is in its docstring, and `yaml_scalar` and `toml_string` say why neither writes a value with `tojson`.

Atomicity matters most where the file cannot be rebuilt: `irminsul adoption init` refuses to overwrite the [adoption record](adoption-record.md), so a half-written one would leave nothing it could recreate from. The [baseline](baseline.md) and the adoption record pin LF; [`fix`](new-list-regen.md) and [`seed`](seed.md) keep the endings a file had.

A fix is handed its file through `read_lf`, with the file's own line ending read as LF, and `write_atomic` writes that ending back. A carriage return on its own is an ending only in a file that holds no newline at all, and beside a newline stays a character of the text, as in the pasted output of a progress bar. `irminsul anchors --re-pin` writes through the same pair, so it writes for such a file what it writes for any other, which the seal on an implemented [RFC](../GLOSSARY.md#rfc), reading every line ending as a newline, then passes over ([checks](checks.md)).
<!-- anchor: src/irminsul/atomic.py#read_lf @sha256:df8efcea55e8 -->
<!-- anchor: tests/test_atomic.py#test_a_file_that_ends_its_lines_with_a_carriage_return_is_read_and_written_as_one @sha256:a195bbf42d05 -->
<!-- anchor: tests/test_atomic.py#test_a_carriage_return_beside_a_newline_is_text @sha256:d369ffadc82c -->
<!-- anchor: tests/test_cli_fix.py#test_apply_fixes_writes_each_file_with_the_line_endings_it_had @sha256:31aaa22f652f -->
<!-- anchor: tests/test_diff_integrity.py#test_a_re_pin_of_an_implemented_rfc_trips_no_seal_in_any_line_ending @sha256:9daad493ce46 -->

## Scope & Limitations

Not every writer goes through here: [`init`](init.md) writes its scaffold files and `new` its doc with LF on every platform on purpose, and the `external-links` cache is regenerable. `write_atomic` makes the replacement whole, not durable: it does not flush to disk, so a crash right after the rename can still lose it, and it takes no lock, so two runs writing one file each leave a whole file and the last one wins.
