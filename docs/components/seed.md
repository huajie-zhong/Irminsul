---
id: seed
title: Seed command
status: stable
summary: Capture starting intent into the foundation docs.
depends_on:
  - config
  - file-writing
  - frontmatter
  - init
  - user-errors
describes:
  - src/irminsul/seed/**
owns_tests:
  - tests/test_seed.py
---

# Seed command

`irminsul seed` captures a project's PIB statement — its **principle** (what must stay true even if features change), **idea** (what to build first) and **belief** (why the direction is worth pursuing) — and materializes it into the foundation layer so agents expand a stated direction instead of scaffold placeholders.

It writes only two docs, the foundation principles and the architecture overview ([Init adopts in two layouts, and seed fills two docs](../decisions/init-adopts-in-two-layouts-and-seed-fills-two-docs.md)), each rendered from the scaffold `irminsul init` writes it from with the answers in place of the marked prompts, so one template per doc serves both commands.

Input arrives from prompts, or from `--principle`, `--idea`, `--belief`, `--first-user`, `--non-goals` and `--direction-risks` with `--no-interactive`, where a missing required field is an error and never invented intent. `--reseed` overwrites an authored doc and `--merge` appends a dated pass instead.

An answer is inserted as typed. The scaffolds place it on a line of its own or after a label's colon, as in `src/irminsul/init/scaffolds/docs/architecture/overview.md.j2`, and write nothing after it, so a proper noun keeps its capital and an answer that ends in a period does not gain a second. A sentence built around an answer would force one of two wrong results: a capital in mid-sentence, or lowercasing words the author spelled on purpose.

The scaffold writes `<!-- irminsul:placeholder -->` beside each prompt, and `placeholder_lines()` in `src/irminsul/init/placeholders.py` reads which lines a marker covers for both `seed` and the `foundation-readiness` [check](checks.md), from the layout of the body: a marker is an HTML comment the parse finds, so one in a code span, a fenced block or an indented code block is an example and covers nothing, and a marker alone on its line covers the block after it up to the next blank line outside a code block, fenced or indented. No list of the prompts' words exists, so rewording a prompt cannot hide it from either ([Derive facts and leave meaning to the reader](../decisions/derive-facts-and-leave-meaning-to-the-reader.md)).
<!-- anchor: tests/test_checks_foundation_readiness.py#test_a_marker_alone_on_its_line_covers_the_block_after_it @sha256:44f261fed0f6 -->
<!-- anchor: tests/test_checks_foundation_readiness.py#test_a_marker_in_an_indented_code_block_is_an_example @sha256:792341442d93 -->
<!-- anchor: tests/test_a_line_is_code_when_commonmark_reads_it_as_code.py#test_a_placeholder_marker_covers_an_indented_block_as_it_covers_a_fenced_one @sha256:a60add484b85 -->

## Scope & Limitations

Seed structures the user's belief; it cannot judge whether the belief is good — that remains a human judgment. It does not scaffold application code, and it does not run any checks itself.
