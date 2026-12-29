---
id: agent-protocol
title: Agent lifecycle protocol
status: stable
describes: []
summary: How an agent ties a sentence to a test, acts on a finding, reviews a change and changes the project's direction; the edit loop every change follows is in the root AGENTS.md.
inventory:
  - kind: cli
    source: src/irminsul/cli.py
    items:
      - explain
      - anchors
      - refs
      - fix
      - new adr
      - new rfc
      - list lifecycle
      - list review
      - change status
      - change verify
      - change transition
      - change finalize
---

# Agent lifecycle protocol

The root [`AGENTS.md`](../../AGENTS.md) carries the edit loop every change follows and
what a finding does and does not tell you. This guide carries the four procedures that
loop points to: tying a sentence to a test, acting on a finding, reviewing a change, and
changing the project's direction.

## Tying a sentence to a test

A sentence that says what code does is best anchored to the test that asserts it. It is
then asked about when that test changes, and the test fails when the code stops doing
what the sentence says. Anchored to the function instead, it is asked about on every edit
to that function, a reworded docstring included, and not at all when the behaviour moves
into a function it calls.

1. **Find the test.** Once `irminsul.toml` declares the directories that hold the tests,
   such as `test_roots = ["tests"]` under `[paths]`, `irminsul anchors --suggest --doc <doc>`
   lists the tests that name a function or class the doc names, each as a marker ready to
   paste, and for a sentence that names no code, `irminsul context <source file>` lists the
   tests that import the file, if a doc owns it. Declaring a test root also asks that a doc
   list each test file in it under `owns_tests:`. Otherwise, or when neither lists the test,
   search the test files for the function's name.
2. **See it fail once.** Change the code so the sentence is false, run the test and see it
   fail, then restore the code. A test that does not fail is the wrong test, or the
   sentence has none yet. Irminsul runs no code, so nothing verifies that this was done.
3. **Paste the marker and pin it,** as an anchor to code is pinned: put it on the line
   after the paragraph and run the `irminsul anchors --re-pin` command that
   `claim-anchor/unpinned` prints for it.

A test edited for another reason asks about its paragraphs again, which is a reading and
not an error.

## Acting on a finding

Every finding has a class — **certain** (an error; the tree breaks a rule), **hint** (a
warning or info; it needs judgment), **time** (elapsed time caused it, so report rather
than fix it in passing). Its code also declares one of four answers, the one way a
correct doc turns it green, and `irminsul explain <code>` prints both:

- **fix** — the doc or the config is wrong whenever the finding fires; change it.
- **line** — `<!-- irminsul:ignore <code> reason="..." -->` on the finding's line, or
  alone on the line above it; one above a fenced or an indented code block covers the whole block. The reason
  is required and says why the doc is right.
- **pin** — re-read the prose or the claim against its code, then run the
  `irminsul anchors --re-pin` command the finding prints, which moves only that pin. A
  re-pin writes no word, so it does not answer a `co-change` warning on the same doc: that
  takes its trailer, or the edit the re-read called for.
- **trailer** — do what the finding's answer asks (`irminsul explain <code>` names it), then
  add the `Irminsul-Reviewed` commit trailer the suggestion prints, on the commit that carries
  the last change to the files it is about or a later one; an earlier commit's trailer does
  not count. The reason says why the finding is acceptable. `irminsul check` and
  `irminsul context --after-edit` list the trailers their open findings can take, under one
  heading: `check` prints it just before its summary, and `--after-edit` just before
  `Next actions:`. A finding a trailer already accepted is not listed.

Then, in order:

1. **Read the code the finding names.** Do not infer what it does from the doc you are
   about to edit.
2. **The claim is false and the code is right** — rewrite the sentence to say what the
   code does.
3. **The claim is false and the code is wrong** — fix the code, and say so.
4. **The claim is true and the check cannot see why** — take the answer its code
   declares, and no other: an ignore comment on a code that declares `fix`, `pin` or
   `trailer` would hide the next real mismatch too, so it waives nothing and is reported:
   as `ignore-comment/wrong-answer` on a hint or time code, and as
   `ignore-comment/certain-finding` on a certain one.
5. **What it described is genuinely gone** — remove the claim *and* the code in the same
   change. That is the one case where removal costs nothing.

## Reviewing a change

The review queue of the loop asks the author what a change may have made stale, and leaves
out the sentences the change wrote, which the author has just read. Whoever reviews the
change reads those.

1. **List what the change wrote.** `irminsul list review --written --base-ref origin/<base>`
   lists each sentence the change added or reworded, beside the sentence it replaced, and
   each sentence it deleted. In a sentence it added or reworded, a name that binds to no
   code is marked `unbound-name`, and one that names a function or class the change touched
   is marked `names-changed-code`; a deleted sentence carries neither.
2. **Read each against the code it names,** not against what the change says it does.
   Correct a sentence that is wrong. A deletion is right when what the sentence described
   is gone, or when it only repeated a query, a file or another doc.
3. **A change with no second reader** has its author read that list once, before opening
   the pull request, and not after every edit.

## Changing direction

A step that opens with a condition applies only when that condition holds.

1. **Update the foundation before the implementation** when the request changes the
   project's direction, or create an [RFC](../GLOSSARY.md#rfc) first.
2. **Create or update an RFC** for a significant behavior, architecture, lifecycle, CLI,
   or check change. `irminsul new rfc "<title>"` writes it in two parts, or `--small`
   for a sign-off: the owner's part first (Summary, Problem, How it works, Cost and
   risk, Decisions), then the agent's part from `## Design detail` on, with
   `## Requirements` and `## Tasks`. Put every list of names, files and ids in the
   agent's part, and write the owner's part by the
   [style guide](style-guide.md#the-owners-part-of-an-rfc); `rfc-structure` keeps the shape.
3. **Resolve an accepted RFC in the [decision record](../GLOSSARY.md#adr) that governs what
   it changes.** `irminsul context <path>` names the one that governs a file, and
   `irminsul context irminsul.toml` the one of each governed setting. Where it names none,
   run `irminsul new adr "<title>" --governs <entry>`: it names the record that covers the
   entry already, and writes a new one when none does;
   [the decisions index](../decisions/INDEX.md) has the rules its template cannot state. An
   entry for a file that does not exist yet is refused, so leave `--governs` out until it
   does. Accepting is the user's decision: run
   `irminsul change transition <id> accepted --resolved-by <record path> --confirm` only
   after they approve. It adds to the record's `## Changes` a dated item that links the RFC,
   and you write what is now decided into the record's `## Decision` in the same change. A
   new record is a draft and governs nothing: set `status: stable` once its Decision is
   written and `governs:` lists what it decides about. Writing the record is not the
   approval, and nothing here can establish that a person agreed.
4. **Work an accepted RFC through the bound-change loop.** Find it with
   `irminsul list lifecycle --queue`, orient with `irminsul change status <id>`,
   implement, then resolve the blockers and review clues `irminsul change verify <id>`
   reports; both judge the change `check --diff` judges, so on a branch give them
   `--base-ref`. Tick a task's box in the RFC, `- [x]`, in the pull request that does
   the task: `irminsul list review --changed` and `irminsul context --after-edit` list
   the open tasks of an accepted RFC that has a box on at least one task and whose
   component's source your change touched, as a reminder. Ticking the last task is
   `rfc-follow-through/all-tasks-done`: `irminsul check` fails on it until the RFC is
   finalized, and it blocks no finalization. Once the user has authorized completion, commit or stash your work,
   because `irminsul change finalize <id> --confirm` refuses a tree with uncommitted
   work, and run it with the reviewed `--anchor` bindings. Finalizing is the only path to
   `rfc_state: implemented`.
5. **Supersede deliberately:** set `supersedes` on the new doc and run `irminsul fix` to
   update the old doc's metadata. A decision record is edited in place instead: rewrite its
   Decision and add a dated item at the end of its `## Changes`, and no commit trailer
   is needed for the edit. Deleting or deprecating an accepted one takes a
   commit trailer.

Before moving or renaming a doc, run `irminsul refs <doc>` and update every hit. It reads
`depends_on` and Markdown links, so a doc named only in prose returns nothing; before
renaming a code name or a directory, search the tree for it.

## Scope & Limitations

- This guide does not enumerate doc-system rules ([`CONTRIBUTING.md`](../CONTRIBUTING.md)
  does) or coding conventions, nor which checks run or block: that is the registry in
  `src/irminsul/checks/__init__.py`, each code's class, and `irminsul.toml`.
- No procedure here is one check; `rfc-lifecycle`, `rfc-follow-through` and
  `change-binding` enforce individual transitions, and no check knows whether a test an
  anchor names was seen to fail.

## Rationale and alternatives

The rationale, the rejected alternatives and where each piece of the agent guidance lives
are in [Agents get stateless read-only queries and one written loop](../decisions/agents-get-stateless-read-only-queries-and-one-written-loop.md).
