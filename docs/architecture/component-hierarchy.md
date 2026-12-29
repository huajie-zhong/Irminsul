---
id: component-hierarchy
title: Component Hierarchy and Doctrine
status: stable
summary: How components nest.
describes: []
claims:
  - id: parent-child-check-available
    state: available
    kind: advisory_check
    relation: follows-evidence
    claim: The parent-child check reports an INDEX body over its length threshold.
    evidence:
      - src/irminsul/checks/parent_child.py
      - docs/components/checks.md#the-checks-by-what-they-govern
    pinned:
      src/irminsul/checks/parent_child.py: sha256:89b577334511
      docs/components/checks.md#the-checks-by-what-they-govern: sha256:f8eed465376d
  - id: schema-leak-enabled
    state: enabled
    kind: ci_gate
    relation: follows-evidence
    claim: "Schema-leak detection is enabled in this repository; its findings are hints, and CI fails on them because the gate runs with `--fail-on hint`."
    evidence:
      - src/irminsul/checks/schema_leak.py
      - .github/workflows/ci.yml
    pinned:
      src/irminsul/checks/schema_leak.py: sha256:f0d2c34a3d04
      .github/workflows/ci.yml: sha256:18ef8c6bad1a
---

# Component Hierarchy and Doctrine

A component is a single Markdown file by default. **The hierarchical structure (folder with an index doc plus children) is the exception, not the rule.** It applies only when one file becomes unreadable — rule of thumb: >~500 lines, or covering multiple subsystems each with their own design narrative.

Most components in most codebases stay single-file forever. For those, none of the folder machinery below applies at all. The single file owns its `describes` claim, runs through normal staleness checks, and that's it.

The system never forces the split; the only length warning is for an index doc whose body runs over `length_warning_lines`, because an index is navigation. <!-- anchor: src/irminsul/config.py#ParentChildSettings.length_warning_lines @sha256:3e6ded1bf66c --> <!-- claim:parent-child-check-available --> Promotion to a folder is a human judgment call:

```
components/
├── composer.md                # Simple: single file
├── interpreter.md
└── planner/                   # Complex: folder
    ├── INDEX.md               # folder index doc, its own files
    ├── routing.md             # Subsystem doc, its own slice
    ├── caching.md
    └── error-handling.md
```

The folder index doc appears in the components index, claims the component's entry files, and gives the architectural overview. Children describe slices that warrant their own narrative.

## One claim per file

A component folder changes nothing about ownership: **exactly one doc claims each source file.** No ranking decides between two docs whose `describes` match one file. `uniqueness` reports the file as an error until one of them gives it up.

A doc gives up one file of its glob with an entry that starts with `!`. Here one file inside the child's subfolder is the parent's:

```yaml
# planner/INDEX.md
describes: [app/planner/plan.py, app/planner/routing/entry.py]
# planner/routing.md
describes: [app/planner/routing/*.py, "!app/planner/routing/entry.py"]
```

`entry.py` is the parent's, and the child's own list says so. The child owns every other `.py` file directly in `app/planner/routing/`, and one added there later is the child's with no edit to either doc. <!-- irminsul:ignore code-references reason="files of the example layout" -->

Write an exclusion after the glob it narrows, and end one that names a folder in `/**`; [frontmatter](../components/frontmatter.md) shows what each mistake does. In a repository with no adoption record, `uniqueness` reports a file left without an owner only in [documented territory](../decisions/docs-are-atoms-in-six-layers-and-code-has-one-owner.md), and `irminsul list undocumented --all` lists it wherever it sits. <!-- anchor: tests/test_checks_uniqueness.py#test_an_excluded_folder_outside_documented_territory_is_listed_and_not_reported @sha256:3d0d51624e53 --> With a record, `uniqueness` reports the file unless the record excepts it. The files ownership passes over, such as `__init__.py` and tests, are neither reported nor listed that way.

A ranking in which the parent's exact path beats the child's glob would save that entry, and mislead the reader of the child: its glob covers `entry.py`, and nothing in the doc says that another one owns it. <!-- irminsul:ignore code-references reason="files of the example layout" -->

## Parent-Child Consistency in Component Folders

One claim per file solves source-file coverage. It does not solve *fact* consistency: a parent index doc and its children can both be currently aligned with their source paths while saying contradictory things about overlapping concerns. Nothing that compares a doc with its sources catches this.

### The Doctrine (Primary Principle)

Parents and children must never document the same *kind* of fact. The folder index doc owns *architecture, integration, intent, contracts* — what the component is, what it exposes, how it fits into the larger system. Children own *implementation* — algorithms, data structures, edge cases.

Same principle as good code design: parent modules expose interfaces, children implement specifics. `planner/INDEX.md` should say "the planner orchestrates routing, caching, and error handling to produce a Plan from a request, with contract `(Request) → Plan | PlanError`." It should NOT say "uses Gemini 2.5 Flash with a 30s timeout" — that's a routing concern, owned by `routing.md`. If a fact could legitimately go in either, it goes in the child by default.

Without doctrine, no mechanical check rescues this — every parent accumulates child-level facts that drift, and contradiction becomes inevitable. With doctrine, contradiction becomes structurally rare.

### Mechanical Enforcement of the Doctrine

One check makes the highest-frequency doctrine violation costly and visible, **schema and code leaks**: `schema-leak` flags type and schema definitions in any components doc, parent or child, and it is enabled here. Its findings are hints, since only a reader can tell a leaked definition from an example of what a user writes, and CI fails on one because this repository's gate runs with `--fail-on hint`. An unlabelled fence is read rather than skipped, because that is exactly where a leaked schema would hide. <!-- claim:schema-leak-enabled -->

### The Honest Limit

The semantic boundary between "architectural" and "implementational" cannot be fully mechanized. Two reviewers can legitimately disagree about which side a paragraph falls on. No regex catches "this is too detailed for a parent doc."

The deterministic checks reduce the surface area where doctrine can be violated. The residual semantic cases belong to review — by the humans and coding agents reading the docs — so every PR touching a folder index doc should be reviewed by someone who understands the doctrine.
