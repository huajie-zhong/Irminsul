---
id: init
title: Init scaffolder
status: stable
describes:
  - src/irminsul/init/**
depends_on:
  - languages
  - checks
  - docgraph
  - file-writing
  - user-errors
owns_tests:
  - tests/test_init.py
  - tests/test_init_detector.py
  - tests/test_init_placeholders.py
  - tests/test_init_siblings.py
summary: Scaffolding command and templates.
implements:
  - a-gate-file-is-sealed-not-scored
  - a-layers-folder-places-the-docs-directly-in-it
  - the-review-queue-explains-why-a-name-matched
---

# Init scaffolder

`irminsul init` scaffolds a `/docs` skeleton, an `irminsul.toml`, two GitHub workflows (PR-time `docs-pr.yml` and nightly `docs-nightly.yml`) and the agent-harness wiring into a target codebase. Three paths run through it: `irminsul init` adopts existing code, detecting languages and source roots in place; `--fresh` starts a project with no code, takes `--language` for the profiles detection cannot see yet, and refuses a directory with code signals unless `--allow-existing-code` says that is intended; and `--topology siblings --code-repo <spec>` scaffolds a docs repo beside a separate code repo ([Init adopts in two layouts, and seed fills two docs](../decisions/init-adopts-in-two-layouts-and-seed-fills-two-docs.md), [private docs](../guides/private-docs.md)). The templates are Jinja files under `src/irminsul/init/scaffolds/` and `src/irminsul/init/workflows/<topology>/`, rendered in the one [environment](file-writing.md) every template in the tool uses. <!-- irminsul:ignore code-references reason="a workflow irminsul init writes into the target repository, not one of this repository" -->

The project name that `irminsul.toml` and the docs carry is the answer to a prompt whose default is the directory's name, and under `--no-interactive` it is that default. `--name` gives it instead, in all three paths, and being the answer it replaces the prompt; an empty one exits 2 before anything is written. A script that scaffolds into a temporary or generically named directory can therefore name the project without answering a prompt.

The PR workflow has no `paths:` filter, in either layout. GitHub leaves a required check Pending when a filter skipped its workflow, and a filter would have to list every file the gate reads — docs, config, source and test roots, guidance and history files, gate files, the baseline, the [adoption record](adoption-record.md) — so one omission makes a pull request touching only that file unmergeable. Adding a filter back edits a gate file, which [`diff-integrity`](checks.md) reports until a trailer names it.

The `siblings` layout gets a third file, `.github/for-code-repo/code-pr.yml`, a workflow for the *other* repository: the gate runs in the docs repo, and a pull request in the code repo makes no diff there and fires nothing there. It is written outside `.github/workflows/` so this repo's CI does not run it on docs pull requests against a code checkout nothing is reviewing, and the printed next steps say to copy it across because init runs in the docs repo and cannot commit to the code one. <!-- irminsul:ignore code-references reason="a workflow irminsul init writes into the target repository, not one of this repository" -->

The workflows run the Action at `v<version>`, the version doing the scaffolding, and the Action installs the CLI from that same ref, so CI runs the tool the adopter installed rather than a version hardcoded in a template, which is right for one release and wrong after it. A development build has no release tag, so it writes `@main` instead of a tag the repository does not have.

Agent-harness wiring is written after the templates, from module constants rather than templates: `.mcp.json` registers the read-only [MCP server](mcp-server.md), the skill is a trigger that points at the root [`AGENTS.md`](../../AGENTS.md) and the commands that print their own advice, and `CLAUDE.md` imports the root `AGENTS.md`, which Claude Code does not read on its own. They are constants because `--force` merges them: the `irminsul` entry is set in an existing `mcpServers` map and every other server survives, and a [`CLAUDE.md`](../../CLAUDE.md) that lacks the import gains it at the top, which the skip-or-replace template writer cannot express. None of the three is governed by a check, because none is derived from anything ([Agents get stateless read-only queries and one written loop](../decisions/agents-get-stateless-read-only-queries-and-one-written-loop.md)).

The root `AGENTS.md` is the one template init merges: its section sits between `<!-- irminsul:agents-start -->` and `<!-- irminsul:agents-end -->`, the only part of the file init owns, so init can add it to a file it did not write and `--force` can refresh it alone. A marker is a comment the parse of the file finds, so one inside a code span or a code block is not one, and a file that quotes the pair as an example has no section yet. The section is the one home of the agent loop and posture; this repository's root `AGENTS.md` carries it too, and a test compares the two. Its step on writing docs advises anchoring a sentence that says what the code does to the test that asserts it, so every adopter gets the advice, and the scaffolded [agent protocol](../guides/agent-protocol.md#tying-a-sentence-to-a-test) carries the procedure: a shorter copy of this repository's own, whose three steps a test compares. Its step after an edit names `list review --changed`, for what the change may have made stale, and never the list of what the change wrote: that is the scaffolded protocol's [reviewer's step](../guides/agent-protocol.md#reviewing-a-change), which names `list review --written` and has the author of a change no one else reviews read it once, before the pull request; its steps are this repository's word for word, which a test compares too.

Under its advice on findings, the section asks an agent to check the rule and the inputs a command used before it reports a tool bug, an empty result included: the legend or suggestion first, `irminsul explain` for a finding, then the command's help and Irminsul's documentation, and to say whether the rule or its implementation needs attention and what it could not verify.
<!-- anchor: tests/test_init.py#test_init_asks_agents_to_check_the_rule_before_reporting_a_tool_bug @sha256:485d1b7910ad -->

The `checks.enabled` the scaffold writes is every default check plus `agents-manifest` (`_SCAFFOLD_CHECKS` in `src/irminsul/init/command.py`), which is off unless listed. Init writes the `docs/AGENTS.md` table and `irminsul fix` rewrites it only through a check in `checks.enabled`, so a scaffold without that check would answer `fix` with "no automatic fixes available" while the table missed every doc added later. The check stays out of the defaults, so a repository with no `checks.enabled` and no manifest does not start failing.
<!-- anchor: src/irminsul/init/command.py#_SCAFFOLD_CHECKS @sha256:62b9eb0c4163 -->

The scaffold is born compliant with its own configured checks. It writes one `INDEX.md`, the decisions layer's, because that file states what no template of a record can: a changed decision is edited in its record, with a dated item that says what changed. The `adopt-irminsul` record it writes there lists `irminsul.toml` under `governs:`. A doc directly in a layer's folder is placed by the folder, so no other layer ships an index, and the scaffolded `docs/README.md` names the other five folders in code spans, so it links no file the scaffold does not write. A fresh same-repo scaffold reports zero errors, no `phantom-layer/hollow-layer` warning, and two `foundation-readiness/scaffold-placeholder` warnings on the draft principles and overview until `irminsul seed` fills them. Each prompt there carries `<!-- irminsul:placeholder -->`, so a prompt is found by its marker and never by its wording.
<!-- anchor: tests/test_init.py#test_a_fresh_scaffold_writes_the_decisions_index_alone @sha256:40e7da23da51 -->
<!-- anchor: tests/test_init.py#test_the_scaffolded_readme_links_only_files_the_scaffold_writes @sha256:1ac2b790120d -->
<!-- anchor: tests/test_init.py#test_a_fresh_scaffold_reports_no_hollow_layer @sha256:650b0d77b1ad -->
## Scope & Limitations

Init scaffolds doc, config and CI structure and agent-harness wiring only: it does not scaffold application code or generate implementation stubs, and it does not provision remote services such as GitHub repositories or CI runners. Harness wiring is limited to a project MCP registration, a harness skill and a Claude Code pointer, and nothing outside the target repository: a harness that keeps its server registration in a user-global file is deliberately not wired, because adoption has no business writing outside the repo. In the `siblings` layout the wiring lands in the docs repo, where init runs; a session opened in the code repo has neither file, so the printed next steps give the registration command to run there, pointed back at the docs repo.

Because the harness files are static constants with no drift check, a later change to the server's invocation will not mechanically flag already-adopted repositories.

## Implemented requirements

- **a-gate-file-is-sealed-not-scored#scaffold-without-path-filter** — `irminsul init` SHALL write a `docs-pr.yml` whose `pull_request` trigger has no `paths:` or `paths-ignore:` filter, in both repository layouts. (provenance: code; [RFC](../rfcs/a-gate-file-is-sealed-not-scored.md)) <!-- irminsul:ignore code-references reason="a workflow irminsul init writes into the target repository, not one of this repository" -->
  <!-- anchor: src/irminsul/init/workflows/same-repo/docs-pr.yml.j2 @sha256:80ee55461863 -->
  <!-- anchor: src/irminsul/init/workflows/siblings/docs-pr.yml.j2 @sha256:cc504bcd858d -->
- **a-layers-folder-places-the-docs-directly-in-it#the-scaffold-writes-one-index** — `irminsul init` SHALL write `docs/decisions/INDEX.md` and no other `INDEX.md`, and the `docs/README.md` it writes SHALL link no file it does not write. (provenance: code; [RFC](../rfcs/a-layers-folder-places-the-docs-directly-in-it.md))
  <!-- anchor: src/irminsul/init/scaffolds/docs/README.md.j2 @sha256:a69a97bb259c -->
  <!-- anchor: tests/test_init.py#test_a_fresh_scaffold_writes_the_decisions_index_alone @sha256:40e7da23da51 -->
  <!-- anchor: tests/test_init.py#test_the_scaffolded_readme_links_only_files_the_scaffold_writes @sha256:1ac2b790120d -->
- **the-review-queue-explains-why-a-name-matched#check-the-rule-before-reporting-a-bug** — The root guidance written by `irminsul init` SHALL ask agents to check the rule and inputs before calling a result wrong and to distinguish a disagreement with the rule from a failure to follow it. (provenance: code; [RFC](../rfcs/the-review-queue-explains-why-a-name-matched.md))
  <!-- anchor: tests/test_init.py#test_init_asks_agents_to_check_the_rule_before_reporting_a_tool_bug @sha256:485d1b7910ad -->
