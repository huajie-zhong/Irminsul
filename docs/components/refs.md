---
id: refs
title: Refs backlink query
status: stable
describes:
  - src/irminsul/refs.py
depends_on:
  - checks
  - docgraph
  - frontmatter
  - user-errors
owns_tests:
  - tests/test_cli_refs.py
  - tests/test_refs_unit.py
summary: Every doc, guidance file and history file that names or links to a doc or a Markdown file, from the current DocGraph.
implements:
  - a-history-file-is-checked-for-its-links
---

# Refs backlink query

`irminsul refs <doc-id|path>` lists every place to edit before a doc is renamed or removed, from the current [DocGraph](docgraph.md). **Strong** references are the docs whose frontmatter names the target in `depends_on`, `implements` or `resolved_by` (via `inbound_strong`), each at the line of that entry, or of the `resolved_by` key; an [RFC](../GLOSSARY.md#rfc) that names a decision record in `resolved_by` is therefore listed under the record. **Weak** ones are the Markdown links that resolve to the target's path, whether they sit in a doc, in a guidance file such as the root `AGENTS.md` or `docs/AGENTS.md`, or in a history file of [`paths.history_docs`](config.md) such as `CHANGELOG.md`; neither of the last two has an id, so its hit carries a null `doc_id`. A guidance file, or any other Markdown file in the repository, can be the target as well, by its repo-relative path: it has no frontmatter, so it has no strong references, and the report's `target` is its path rather than an id. Its weak hits come from the same scan by path, so a brownfield page with no frontmatter can be asked what links to it before it is moved or given a frontmatter block. A target that names none of those exits 2.
<!-- anchor: src/irminsul/docgraph.py#DocGraph.inbound_strong @sha256:5adf99e9515e -->
<!-- anchor: src/irminsul/refs.py#RefHit.doc_id @sha256:867a78b4f4aa -->
<!-- anchor: src/irminsul/refs.py#DocRefsReport.target @sha256:17a246bd40b9 -->
<!-- anchor: tests/test_refs_unit.py#test_a_link_in_a_history_file_is_a_weak_hit_without_a_doc_id @sha256:2bedee38f69c -->

It answers for docs, guidance files and other Markdown files. A code name has no backlink command of its own, so the docs that name code in a file are named, with that file's owning doc and governing claims, by `irminsul context <path>`, and a name no file in hand defines is found by searching the tree ([Agents get stateless read-only queries and one written loop](../decisions/agents-get-stateless-read-only-queries-and-one-written-loop.md)).

## Scope & Limitations

A rename blast-radius result is only as complete as the frontmatter and links it reads: a doc named only in prose returns nothing. It reads the docs, the guidance files and the history files, so a link in Markdown outside all three, such as this repository's `BACKLOG.md`, is not found.

## Implemented requirements

- **a-history-file-is-checked-for-its-links#refs-lists-history-file-links** — `irminsul refs <doc>` SHALL list each link to that doc from a file `paths.history_docs` names among its weak hits. (provenance: code; [RFC](../rfcs/a-history-file-is-checked-for-its-links.md))
  <!-- anchor: src/irminsul/refs.py#_weak_refs_to @sha256:3d7b7bb8505d -->
  <!-- anchor: tests/test_refs_unit.py#test_a_link_in_a_history_file_is_a_weak_hit_without_a_doc_id @sha256:2bedee38f69c -->
