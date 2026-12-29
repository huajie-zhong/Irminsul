---
id: code-is-named-in-code-spans-and-bound-by-anchors
title: Code is named in code spans and bound by anchors
status: stable
describes: []
summary: A code span is a literal mention checked against the tree, a bare `.md` name in plain text must be a link, and an anchor binds a paragraph to the definition it describes, pinned by a hash of its syntax tree; unbound names are queued for review.
governs:
  - src/irminsul/anchors.py
  - src/irminsul/binding.py
  - src/irminsul/languages/python_reader.py#_canonical
  - src/irminsul/languages/python_reader.py#_find_symbol
  - src/irminsul/languages/python_reader.py#PythonReading.canonical
  - src/irminsul/code_references.py
  - src/irminsul/checks/code_references.py
  - src/irminsul/checks/code_spans.py
  - src/irminsul/checks/file_paths.py
  - src/irminsul/checks/prose_file_reference.py
  - src/irminsul/checks/claim_anchor.py
  - src/irminsul/cli.py#anchors_command
  - src/irminsul/cli.py#_repin_scope_problem
  - src/irminsul/cli.py#_re_pin
  - src/irminsul/cli.py#_suggest_anchors
  - src/irminsul/cli.py#_list_stale
retires:
  - id: prose-file-reference-own-markers
    kind: concept
    matches:
      - ignore-end-without-start
      - ignore-start-without-end
      - stale-suppression
    guidance: The check has no markers of its own; put a literal mention in a code span, and answer `code-references/unknown-path` with `<!-- irminsul:ignore code-references reason="..." -->`.
---

# Code is named in code spans and bound by anchors

## Status

Accepted, 2026-10-28. Its sentence on what a file no reader reads resolves is qualified by
[Claim evidence names a part](../rfcs/claim-evidence-names-a-part.md):
a part there is found by a finder or a pair of markers, never by a search of the text.

## Context

A doc that names `fetchUserSession()` goes stale when the function is renamed, and a tool that
cannot tell which function the doc meant cannot report it. Deciding which file a name refers to
is judgment made once; checking that the file still defines it is mechanical, forever. A `.md`
name in plain text outside a link is provably a link nobody wrote, but in a code span it is
usually an example never meant to resolve, and a suppression grammar kept for those examples
disagreed with the shared ignore comment.

A pin is written on one machine and compared on another, often a CI leg on a different
Python. The hash was taken over `ast.unparse`, and how `ast.unparse` prints one tree changes
between patch releases: 3.12.3, the system Python of GitHub's Ubuntu runner, prints an
f-string with nested quotes differently from 3.12.10 and later. CI reported
`claim-anchor/pinned-drift` on two anchors no local run reported, and fifteen claim pins of
this repository quietly fell back to the commit-time comparison. Two smaller dependences sat
under the printer: the 3.12.3 parser closes a format spec such as `{x:{w}}` with an empty
literal, and `repr` escapes a character or not by the interpreter's Unicode version.

A claim's pin covers a whole file, so an edit anywhere in it re-asks the claim: one claim
citing `docs/components/checks.md` was re-asked 31 times in a week for edits to unrelated
paragraphs, which trains a reader to re-pin without reading.

## Decision

- **A code span is a literal mention.** `prose-file-reference/unlinked-reference`, certain,
  reports a `.md` name in plain text outside a link; it does not read code spans or fenced
  blocks, and keeps no markers.
- **A backticked path is checked against the tree.** `code-references/unknown-path`, a hint,
  reports an inline code span in a stable doc outside the decisions and rfcs layers, or in a
  `paths.extra_docs` file, that is written like a path and names no file. Written like a path:
  no whitespace, `*` or `://`, and a `/` before a last segment with an extension of letters and
  digits, or a bare name ending `.md`, `.toml`, `.yml`, `.yaml`, `.json` or an enabled
  language's suffix. Named: a file git lists or the source walk holds, whose path in the
  project, or the one a walk of the source or test roots gives it, equals the span or ends
  with `/` and the span; or what exists where the span leads from its doc's directory. An example takes
  `<!-- irminsul:ignore code-references reason="..." -->`. A span that invokes a command or
  option the CLI does not declare is certain; one naming a function or environment variable no
  source defines or reads is a hint.
- **An anchor binds a paragraph to code.** `<!-- anchor: path#symbol -->` names the file and
  symbol a paragraph describes; `claim-anchor/missing-file` and `missing-symbol` are certain,
  `pinned-drift` and `unpinned` hints. A file its language's reader reads, in Python,
  TypeScript, JavaScript, Go or Rust, resolves a symbol to a definition that reader finds, at
  the top level or under the types that hold it, as `Class.member` or `Type::member`, and no
  search of the text stands in for one. A symbol not found there is `missing-symbol`, or
  `unreadable` where the file holds syntax its grammar could not read, since the symbol may be
  in that part. A file no reader reads has a part only where a finder names one: a
  heading's section in Markdown, a dotted key in TOML, YAML or JSON, and in any file the
  lines between `irminsul:part <name>` and `irminsul:end <name>`, which win over a
  definition, a heading or a key of the same name. A part of a file with neither a finder
  nor a marker is `claim-anchor/part-unsupported`, certain. A file anchor
  pins the whole file. A span resolves with or without a trailing `()`.
- **A Python pin hashes `_canonical` of the tree**, the canonical text Python's reader gives
  in `src/irminsul/languages/python_reader.py`: each node's
  type name and its fields from `ast.iter_fields`, nodes and lists recursively, leaves through
  `ascii`. Positions are never written, a field that is `None` or `[]` is left out, and an
  empty literal inside an f-string is dropped. The pin is the first 12 hex digits of the
  sha256 of that text, for a symbol anchor, a file anchor and a claim evidence pin alike.
- **A pin into TypeScript, JavaScript, Go or Rust hashes the tree its grammar gives**: each
  node's type, the field it fills, its children, and the text no child covers. Comments are
  left out, but for one the compiler reads, such as `//go:embed`, and so is the layout a
  formatter chooses: line breaks, a trailing comma, and what the language's query file marks,
  such as a statement's semicolon, a string's quote and the parentheses around a wrapped
  expression. A rewrite that changes a token, such as parentheses added around an arrow
  function's parameter, still moves the pin. Code the grammar could not read is hashed with
  its text. A decorator, an
  attribute and the signatures of an overload are part of the definition under them. A symbol
  that several definitions share hashes them all.
- **What a pin covers does not change.** A docstring edit drifts a Python pin; a comment or a
  reformat does not. In the other languages a reader reads, a comment or a change of layout
  does not. A whole file no reader reads keeps the whitespace-normalized text, and a marked
  region is hashed the way a whole file of its type is.
- **A re-pin records a re-read.** `irminsul anchors --re-pin --doc <doc>`, narrowed by
  `--claim`, `--evidence` or `--anchor`, writes a claim's `pinned` map of evidence path to
  normalized hash. A pin on a path the claim no longer cites is dropped by the next re-pin.
  `irminsul fix` never re-pins.
- **A stale pin is listed, and nothing fails.** `irminsul anchors --stale`, in every doc or the
  one `--doc` names, lists each anchor whose target resolves and hashes differently from its
  pin, and each claim evidence pin whose file does, read as a re-pin reads it. Each row names
  the finding of `claim-anchor` or `claim-provenance` that already asks about that pin, or
  none, and the `--re-pin` command narrowed to that pin. It writes nothing and exits 0, so the
  checks stay the gate, and with `--re-pin` or `--suggest` it exits 2: one action per run.
- **Unbound names are queued, not failed.** Under `list review --written`, a span in an edited
  sentence that names code distinctively, as `name()` or a dotted, snake_case or camelCase
  identifier, which nothing resolves and no anchor in the doc binds, is marked `unbound-name`.
- **Suggestions name only what an anchor can reach.** `irminsul anchors --suggest` lists each
  unbound name with up to three places and the marker to paste. A definition in a file a
  reader reads comes from that reader under the dotted path an anchor accepts; one inside a function or block is
  listed as out of reach rather than dropped; a file that only mentions the name is offered
  only when nothing defines it, and a file no reader reads is offered whole unless a marker,
  a heading or a key in it has the name. A part two markers name is offered where it
  resolves. The agent chooses and writes the anchor.
  <!-- anchor: src/irminsul/binding.py#suggest @sha256:4f51656c281c -->
- **A sentence about behaviour is best anchored to the test that asserts it.** A test
  function is a symbol, so an anchor names it, pins it and drifts with it like any other. The
  paragraph is then asked about when that test changes, and the test fails when the code stops
  doing what the sentence says. Whoever adds such an anchor first changes the code so the
  sentence is false and sees the test fail, then restores the code: a written step, since
  Irminsul runs no code, and a test that still passes does not guard the sentence.
- **Asked about one doc, the suggestion offers tests.** `irminsul anchors --suggest --doc <doc>`
  also lists each code span of that doc that resolves to one function or class, with
  up to three test functions that name it, ordered by path and line, each as a marker to
  paste. A test function is what its language's reader says is one: in Python a function whose
  name starts with `test`, in Go one named `Test` and then no lower-case letter that takes
  a `*testing.T` alone, in Rust one
  under `#[test]`, and in TypeScript, where a test is a call with a string for its name, any
  named function defined in a file that holds such a call. It is in a file under
  `paths.test_roots` that imports the defining module, whose body names the definition through
  the file's imports: a name imported from that module, under an alias too, or an attribute of
  a name bound to it. A name the test binds itself, as a parameter, a local or a fixture, does
  not count. A method is matched by its name as an attribute, in a test whose file imports its
  class or module, since the syntax tree does not say what class an object has. With no test
  root declared, the listing says that no test file was read. A name no test names is listed
  and said to have none, the closing line counts these names apart
  from the unbound ones, and the JSON keeps `unbound` and gains a list `resolved`. A test file
  that does not parse is skipped. Without `--doc` the listing is the unbound names alone.
  <!-- anchor: tests/test_binding.py#test_suggest_offers_the_test_that_calls_a_function_the_doc_names @sha256:94b5c37f7a7b -->
- **Framework extractors stay** as precision for the kinds they know, such as an option checked
  against its own command.
- **Claim evidence names a part of a file**, as an anchor does, and the review queue and the
  seals read it as
  [authority follows the kind of claim](authority-follows-the-kind-of-claim.md) says:
  - An evidence entry may name a part as `path#part`, split at its first `#`, one part per
    entry, and its pin, keyed by the entry as written, covers only that part. Whatever reads
    only where the entry leads reads the path.
  - A finder chosen by the file's type locates the part without guessing: a definition in a
    file its language's reader reads, a heading's section in Markdown, a dotted key in TOML,
    YAML and JSON, and the lines between `irminsul:part <name>` and `irminsul:end <name>`
    markers in any text file. A marker wins over a same-named symbol, heading or key. A name
    that is ambiguous, unclosed or absent does not resolve, and an entry that does not
    resolve is certain.
  - An entry whose file could not be read, so that its part can be neither found nor ruled
    out or its whole-file pin has no hash to compare, is `claim-provenance/evidence-unreadable`,
    a hint, as an anchor to such a file is `claim-anchor/unreadable`: it is not reported
    missing and is judged for no drift, and the answer is to fix the file, or to mark the
    lines where the file is right as it is, as a JSON file with comments is.
  - A marked region is hashed the way a whole file of its type is, so in a language a reader
    reads a comment edit does not re-ask it; a marked Python region that does not parse on its
    own does not resolve.
- **A path is named when git lists it.** In a git repository a path a doc names exists when
  `git ls-files --cached --others --exclude-standard` lists it, or lists a file under it for a
  directory, or when the source walk holds it, never because a file is on one machine's disk; a
  file deleted from disk is not listed, though the index still holds it. The walk of the test
  roots is not the source walk, so a code span finds a test file by its path or the end of it
  only where this rule holds the file. Two kinds of repository answer for themselves: the
  project's, and one that holds a configured source or test root outside the project. Any other
  in a folder of one of them counts only where the outer one lists that folder, as it lists a
  submodule, and in a project git holds, a path outside them all and outside every configured
  root names nothing. The disk answers where git does not hold the place: under the project, or
  under a configured root outside it, that git lists no file under, such as a tree without git
  or a folder an enclosing repository ignores. One listing per repository serves
  `code-references` and claim evidence.
- **In a Markdown file a part marker counts only in a comment.** As [A doc's Markdown is read through one CommonMark parse](a-docs-markdown-is-read-through-one-commonmark-parse.md)
  decides for every marker, `irminsul:part <name>` and `irminsul:end <name>` in a Markdown
  file are read only from an HTML comment its parse finds, and a bare one in prose is text.
  This narrows "in any file" in the anchor bullet and "in any text file" in the bullet on
  claim evidence above, for Markdown; in any other file a marker is read where it stands, as
  before.

## Alternatives Considered

- **Index every name and report names that vanished.** Rejected: a match anywhere, a comment
  included, counts as existing.
- **An extractor per language.** Rejected: support would follow whichever stacks get one.
- **Every unbound name a finding.** Rejected: most docs name code without anchors; the lines a
  change touched tie the signal to its writer.
- **Anchors to definitions inside a function.** Rejected for now: such a name is not
  addressable from outside its enclosing body.
- **Offer mentions beside a definition.** Rejected: a mention is the wrong place to bind.
- **A check that asks every sentence about behaviour for a test.** Rejected: no check knows
  which sentences state behaviour.
- **Formal verification of a function against its sentences.** Rejected: writing the
  specification is the cost, and a test is the specification this project has.
- **A command that breaks the code and reports which changes the tests miss, now.** Left to
  the backlog: it runs code, so it is no check, and each language runs tests its own way.
- **Flag a span as certain, or keep a check's own markers.** Rejected: an example names files
  never meant to exist, and two grammars for one syntax drift.
- **Demote `unlinked-reference` to a hint.** Rejected: it is provably an unwritten link.
- **Judge decision records and [RFCs](../GLOSSARY.md#rfc) too.** Rejected: they name files that no longer exist or do
  not yet.
- **`ast.dump` for the pin.** Rejected: its output differs between versions by design; 3.13
  hides empty lists that 3.12 prints.
- **One Python for everyone, or the version recorded in the pin.** Rejected: an adopter's
  developers and CI legs choose their own interpreters, and a pin that is valid on one only
  moves the false drift elsewhere.
- **Hash the source text.** Rejected: a reformat would re-ask every claim.
- **Re-pin more often instead of naming a part:** the noise stays, and re-pinning without
  reading is the failure.
- **Line ranges as parts:** they move with every edit above them.
- **Finders for Python and Markdown only:** every config and template claim would stay
  whole-file.
- **tree-sitter now:** a heavy required dependency before more than one language needs a
  finder; it is the recorded route once several do, and markers serve until then.

## Consequences

- A renamed symbol in any language fails `claim-anchor` wherever a doc bound it, and a renamed
  file named in a code span is reported.
- A whole file no reader reads, and a marked region of one, is hashed as text: an edit
  inside it re-asks the claim even when behaviour did not change.
- Binding is incremental, and a name defined only inside a function stays unbound with the
  suggestion saying why.
- An anchor to a test that does not assert its sentence looks like protection and is none.
  Seeing the test fail is the only guard, and nothing verifies that it was done. A test edited
  for another reason asks about its paragraphs again, which is a reading and not an error.
- A span is accepted while any file ends with it, so a renamed file whose old name another file
  still ends with is not reported. A quoted value is read without its quotes, and a name
  followed by `#anchor` or `:line` is not judged.
- The same code pins the same on every interpreter measured: 3.12.3, 3.12.10, 3.12.11 and
  3.13.5 agree on this repository's 85 pins and on 5,169 files of the standard library, its
  test suite and the installed packages, where `ast.unparse` disagreed on 255. A golden hash
  in `tests/test_checks_claim_anchor.py` holds every CI leg to one value.
- **Pins written by 0.3.x read as drifted once.** After upgrading, every Python anchor reports
  `claim-anchor/pinned-drift` and every claim pin on a Python file falls back to the
  commit-time comparison. `irminsul anchors --re-pin --all` after the upgrade is a format
  migration, not a re-read: it is the one case where a whole-tree re-pin is right.
- A Python release that parses unchanged code to a different tree still moves its hash; the
  empty-field rule absorbs only a new field left unset. Python 3.14 is not measured.
- A claim narrowed to a part is re-asked only when that part changes; a bare path still pins
  the whole file, so narrowing is a choice made per claim.
- A part that leaves out code its claim rests on under-asks it silently, which is why bare
  paths stay the default and each narrowing is re-read.
- An adopter's anchor to a symbol in a file no reader reads, which relied on the guess, is
  `claim-anchor/part-unsupported` until the lines are marked, or resolves through the heading
  or the key finder with another hash.

## Changes

- 2026-10-28: A Python pin hashes a canonical text of the syntax tree, not its `ast.unparse`.
- 2026-10-28: Accepted [Claim evidence names a part](../rfcs/claim-evidence-names-a-part.md):
  claim evidence and anchors name a part of a file through one set of finders.
- 2026-10-29: Accepted [A path is named when git lists it](../rfcs/a-path-is-named-when-git-lists-it.md).
- 2026-11-25: Accepted [The change queue asks about what the change did not write](../rfcs/the-change-queue-asks-about-what-the-change-did-not-write.md):
  an unbound name is marked under `list review --written`.
- 2026-11-26: Accepted [A sentence about behaviour is anchored to the test that asserts it](../rfcs/a-sentence-about-behaviour-is-anchored-to-the-test-that-asserts.md):
  under `--doc`, `anchors --suggest` lists each function or class the doc names with the tests
  that name it, and a sentence about what code does is best anchored to the test that asserts it.
- 2026-11-26: Both are implemented and stated in the Decision: the advice to anchor a sentence
  about behaviour to its test, with the written step of seeing the test fail once, and the
  tests `anchors --suggest --doc` offers, a test naming a definition through its file's
  imports as the RFC's decision 4 has it. A command that changes a function in several ways
  and lists the changes no anchored test noticed is left to the backlog.
- 2026-11-26: The written list is implemented and stated in the Decision: an unbound name is
  marked on the `edited` item of `list review --written`, since `list review --changed` no
  longer lists the sentences a change wrote.
- 2026-11-27: Accepted [Each language reads its code through one interface](../rfcs/each-language-reads-its-code-through-one-interface.md):
  a pin into a TypeScript, Go or Rust definition will hash its syntax tree without comments,
  as a Python pin does, with the tree-sitter runtime and grammars pinned to exact versions.
- 2026-11-27: Accepted [A pin that no longer matches its file is listed](../rfcs/a-pin-that-no-longer-matches-its-file-is-listed.md):
  `irminsul anchors --stale` will list every anchor and claim evidence pin whose file no longer
  has the pinned hash, with the command that re-pins only it, and exit 0.
- 2026-11-27: The stale listing is implemented and stated in the Decision: `anchors --stale`
  lists every anchor and claim evidence pin that no longer matches its file, each with the
  finding that already reports it, if any, and the re-pin of that pin alone, and exits 0.
- 2026-11-27: The language interface is implemented for Python: a pin hashes the canonical
  text the reader of the file's language gives, which for Python is `_canonical` of the tree as
  before, now in `src/irminsul/languages/python_reader.py` with the resolution of a symbol, and
  `anchors --suggest` reads definitions and tests through that reader. No pin of code this
  left unchanged moved.
- 2026-11-27: The readers of TypeScript, JavaScript, Go and Rust are implemented and stated in
  the Decision. A pin into one hashes its syntax tree, so every such pin written before reads
  as drifted once. An anchor there names a definition the reader finds, and one to anything
  else is `missing-symbol` with no fallback to a search of the text, which the owner chose on
  that day over keeping the search until part markers exist; the tests the suggestion offers
  follow each language's convention, the TypeScript one as the RFC words it, and a Go test
  is told by its one `*testing.T` parameter. A pin there leaves out layout, not every
  rewrite a formatter makes.
- 2026-11-27: Anchors resolve a part through the finders of
  [Claim evidence names a part](../rfcs/claim-evidence-names-a-part.md),
  its first three tasks, and the search of a file's text for a symbol is gone. Two answers the
  owner gave that day are in the RFC as decisions 3 and 4: the file with no finder is one no
  reader reads, since TypeScript, JavaScript, Go and Rust have readers, and a marked region
  is hashed the way a whole file of its type is. Claim evidence does not name parts yet.
  The review of the change found that the tree-sitter readers left what a grammar could not
  read out of a pin's text, with the comments, so half a statement hashed to an empty tree
  and no edit moved its pin; that code is hashed now, which the second answer rests on.
- 2026-11-27: Claim evidence names a part, tasks T4 to T7 of
  [Claim evidence names a part](../rfcs/claim-evidence-names-a-part.md):
  an entry `path#part` is found by the same finders, pinned by its own spelling, and re-pinned
  by it or, with its file's bare path, with every entry of that file. A part that is not in
  its file is `claim-provenance/evidence-part-missing` or `evidence-part-unsupported`, both
  certain. `context`, `list review` and the seals of `diff-integrity` still match an entry by
  its whole spelling, which the RFC's next tasks change.
- 2026-11-28: The owner's fifth answer to that RFC: evidence that could not be read is
  `claim-provenance/evidence-unreadable`, a hint, where it was left to `evidence-drift`, whose
  suggested re-pin could move nothing. The Decision's bullet on parts says so.
- 2026-11-28: The review queue and the seals read a part, tasks T8 to T10 of that RFC, so
  the Decision no longer says they do not.
- 2026-12-11: Accepted [A doc is read through its one parse](../rfcs/a-doc-is-read-through-its-one-parse.md)
  for its part here: in a Markdown file a part marker counts only inside an HTML comment. This
  repository's Markdown holds no bare one.
- 2026-12-28: [A path is named when git lists it](../rfcs/a-path-is-named-when-git-lists-it.md)
  is implemented, so the backticked-path rule no longer names a file for being on disk. A code
  span still names a test file by its path or the end of it, as that rule already said; the
  walk of the test roots does not by itself make claim evidence exist. The new bullet also says
  what the RFC leaves to rules already here: a file deleted from disk does not exist, as
  [A change is judged from its merge base to the working tree](a-change-is-judged-from-its-merge-base-to-the-working-tree.md)
  counts a deletion, and a project an enclosing repository ignores is outside git, as the
  `history-depth` pass reads one.
- 2026-12-29: A review found the implementation wider than
  [A path is named when git lists it](../rfcs/a-path-is-named-when-git-lists-it.md) in two
  places, and both are narrowed. A code span no longer names a test file git ignores that only
  the walk of the test roots holds, as claim evidence does not. A repository that holds no
  configured root answers no path outside the project. A configured root outside the project
  that git lists no file under is read from disk, as the project is.
