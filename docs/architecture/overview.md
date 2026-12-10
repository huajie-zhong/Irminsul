---
id: overview
title: Architecture overview
status: stable
summary: High-level picture of CLI → DocGraph → Checks → CI.
describes: []
owns_tests:
  - tests/test_import_structure.py
claims:
  - id: checks-consume-the-graph
    state: implemented
    kind: invariant
    relation: governs-evidence
    claim: A check receives the DocGraph built once for the invocation and returns a list of Findings; that signature is the whole interface between the pipeline and a check.
    evidence:
      - src/irminsul/docgraph.py#DocGraph
      - src/irminsul/docgraph.py#build_graph
      - src/irminsul/checks/base.py#Check
      - src/irminsul/checks/base.py#FindingSource
      - src/irminsul/checks/pipeline.py#run_check
      - src/irminsul/checks/pipeline.py#pass_findings
      - src/irminsul/checks/pipeline.py#run_delta
      - src/irminsul/checks/pipeline.py#run_checks
    pinned:
      src/irminsul/docgraph.py#DocGraph: sha256:8bea5223a48a
      src/irminsul/docgraph.py#build_graph: sha256:de64a2904264
      src/irminsul/checks/base.py#Check: sha256:92ac33b98d45
      src/irminsul/checks/base.py#FindingSource: sha256:5627116aaf85
      src/irminsul/checks/pipeline.py#run_check: sha256:e20a9f7ba209
      src/irminsul/checks/pipeline.py#pass_findings: sha256:7aaa65956453
      src/irminsul/checks/pipeline.py#run_delta: sha256:5288f00e3afe
      src/irminsul/checks/pipeline.py#run_checks: sha256:a1e49a4586a9
  - id: action-adds-no-logic
    state: implemented
    kind: invariant
    relation: governs-evidence
    claim: The composite Action installs the CLI and calls it; behaviour belongs in the CLI so that a local run and a CI run cannot diverge.
    evidence:
      - action.yml
      - src/irminsul/cli.py#check
    pinned:
      action.yml: sha256:565555652eab
      src/irminsul/cli.py#check: sha256:a153692c5dd3
---

# Architecture overview

Irminsul is a Python CLI invoked from CI. It reads a target codebase's `/docs` tree and `irminsul.toml`, builds an in-memory `DocGraph`, runs a registered set of checks, and exits 0 or non-zero based on whether any error-severity findings were produced. There are no servers and no hosted services; the only state kept between runs is on-disk files in the repository, such as a baseline and the external-link cache.

```mermaid
flowchart LR
    user[User / CI] -->|invokes| cli[irminsul CLI]
    cli -->|loads| toml[irminsul.toml]
    cli -->|walks| docs[/docs/]
    cli -->|reads| src[/source roots/]
    cli -->|builds| graph[DocGraph]
    graph --> checks[Enabled checks]
    checks -->|findings| cli
    cli -->|exit 0/1| user
```

Every check receives the `DocGraph` built once for the run and returns a list of findings; that signature is the whole interface between the pipeline and a check. <!-- claim:checks-consume-the-graph -->

The composite Action (`action.yml`) installs the CLI and calls it, holding no logic of its own, so a local run and a CI run cannot diverge. <!-- claim:action-adds-no-logic -->

## Structure

[Layers](layers.md) defines where docs are placed and which rules each layer's docs follow; the generated [manifest](../AGENTS.md) lists every doc with its summary.

## Imports

A module of the package imports the package's other modules at its top. An import stays inside a function for one of three reasons. It is on an import cycle: a module it loads leads back to the module it sits in, through the package's imports at the top of a module or inside a function. It loads a module that `import irminsul.cli` does not load, so a command that does not need that module does not pay for it; this holds wherever the import sits, in a module start-up loads or in one it does not. Or a test replaces the imported name on the module that defines it, so the import has to run when the function is called. `test_an_import_of_a_package_module_inside_a_function_has_a_reason` in `tests/test_import_structure.py` holds the rule: `_imports_with_no_reason` finds each function-level import of a package module that the first two reasons do not explain, and the test fails on one unless the list of held imports at the top of that file names it with the test that replaces the name. It reads no import of the standard library or of another library.
<!-- anchor: tests/test_import_structure.py#_imports_with_no_reason @sha256:5f570e02e4c5 -->
<!-- anchor: tests/test_import_structure.py#test_an_import_of_a_package_module_inside_a_function_has_a_reason @sha256:c3af4055b9b6 -->

## What's not here

- No backend service. No webhooks.
- No GitHub App. An App is slicker but requires hosted infrastructure; the CLI runs anywhere CI runs, the composite Action wraps it for GitHub, and a project can call the CLI from its own pre-commit hook.
- No LLM calls anywhere. Every check is deterministic; semantic judgment belongs to the coding agent consuming Irminsul, not to the tool itself.
- No network access unless `checks.external_links.enabled` turns on the external-link check, whose findings are time findings.
