# Backlog

What we intend to fix next. Every entry below was re-checked against this tree on
2026-10-28 before being written down, because the longer list this replaces had entries
that the v0.3.0 work closed without the list noticing.

This file sits outside `docs_root` on purpose: a backlog names things that do not exist
yet, which the docs tree is checked against. A longer historical list, including the
doc-versus-code mismatches, is kept outside this repository.

**Name an issue by its slug, never by a bare number.** Verify an entry against the code
before working it.

## Enforcement and correctness

### `two-checks-leave-a-draft-out-by-reading-live-docs-only`

The requirement `gate-fails-on-hints` of `every-warning-hint-has-an-answer` says the
draft exemption is the only place a draft changes which findings are reported. Its
design names four places where draft leniency was built. Since 2026-12-09 three are
gone (`certain_severity`, the code `layer-under-construction`, and the draft skip of
`code-references`), and so is a fifth the design did not name, the draft skip of
`claim-provenance/evidence-drift`: each is now a code in `drafts_exempt`. Two checks
still leave a draft doc out by another road: each reads `is_live_doc`
(`src/irminsul/checks/code_spans.py`), which is stable guidance only.
`duplicate-block/copied-block`, a hint, compares the blocks of live docs (`_copies` in
`src/irminsul/checks/duplicate_block.py`), so a block copied into or out of a draft is
not reported. An inventory entry explained in any doc is searched in live docs
(`_explained_findings` in `src/irminsul/checks/inventory_drift.py`), so a draft that
writes a flag our program does not have gets no `inventory-drift/unknown-mention`,
which is certain, and a draft's explanation of an identity does not count. The draft
is not let off the wrong flag: the same span is `code-references/unknown-option`
there, certain and not excused. It loses the second code.

Each is the check's scope, current guidance, which leaves out a deprecated doc and a
record as well. Reading drafts there and applying `drafts_exempt` would also report a
stable doc that copies a draft, which nothing reports today. Whether the requirement's
sentence means these two is the owner's call before the RFC is finalized, and the
bullet "Draft leniency lives in `drafts_exempt` alone" of
`docs/decisions/finding-classes-decide-what-blocks.md` keeps its "(accepted, not yet
implemented)" mark until then.

### `a-finding-a-draft-is-excused-hides-when-the-doc-turns-stable`

A baseline records a certain finding whatever its severity, and `--delta` and
`context --after-edit` match a finding by its check, path and message
(`src/irminsul/baseline.py`, `src/irminsul/delta.py`). A finding a draft is excused
is a warning that fails no run, with the message the error will have. So it is
recorded while it fails nothing, and hidden when the doc turns stable and it becomes
an error. Reproduced on 2026-12-09: `irminsul init --fresh`, `irminsul baseline init`
(4 findings recorded, two `phantom-layer/hollow-layer` and two
`foundation-readiness/scaffold-placeholder`), then `status: stable` on
`docs/components/INDEX.md` with nothing added. `irminsul check` exits 0 with the
error hidden, where `--no-baseline` shows it; without a baseline, `check --delta`
reports "0 new finding(s)" and exits 0.

This held for every code in `drafts_exempt` before; a draft layer joined them on
2026-12-09, when `phantom-layer/layer-under-construction`, a separate code at info,
was retired. A repair would have a baseline record, and delta mode count as already
there, only a finding that fails, which changes what
`docs/decisions/a-baseline-holds-certain-findings-and-grows-only-by-decision.md`
decides. The owner's call.

### `a-stable-doc-turned-draft-clears-its-excused-findings-from-the-gate`

Setting `status: draft` on a stable doc turns each of its certain findings whose code
is in `drafts_exempt` from an error into a warning that fails no run, since
2026-12-09 under `--fail-on hint` too, and drops its hints whose code is there, as
before. Nothing reports the flip, which
`docs/decisions/finding-classes-decide-what-blocks.md` lists among its consequences
("Nothing reports a stable doc becoming a draft"). A `diff-integrity` finding for a
doc that was stable at the merge base and is a draft now would be the seal; it is a
new code, so it takes the owner's word.

### `a-flag-found-inside-a-programs-name-is-judged-as-no-programs`

`_explained_findings` in `src/irminsul/checks/inventory_drift.py` leaves a flag of
another program's span unjudged unless the flag is the span's head token, and tests
that with `flag not in program`, which on two strings asks whether the flag is a part
of the program's name. So `foo--gone --gone` is reported as
`inventory-drift/unattributed-mention`, "in a span attributed to no program", though
`_invoker` attributed the span to `foo--gone`, and `python -m --gone` is reported the
same way with the program `--gone`. Probed on 2026-12-09; both spans are contrived.
Comparing the flag with the program for equality would leave the first unjudged, as
another program's, and still report the second, where the program is the flag. It
changes what the check reports, so it takes the owner's word.

### `three-task-lists-are-not-read-as-written`

`parse_tasks` in `src/irminsul/docgraph_index.py` reads two task lists as holding
fewer tasks than they show, and lets a third count as finished though an id repeats
in it. Probed on 2026-12-09:

- A `## Tasks` heading with an HTML comment after it on its line is no tasks section,
  so the count, `requirement-grammar` on its items and
  `rfc-follow-through/all-tasks-done` read nothing.
- An item indented by one to three spaces, which Markdown still reads as an item of
  the list, is skipped. A list with such an item unticked and every other item ticked
  is `all-tasks-done`.
- Two items with one id are two tasks, so a list with a repeated id and every box
  ticked raises `all-tasks-done` beside `requirement-grammar/task-duplicate-id`.

The first two are older than checkboxes, and since them they decide a certain
finding. Each repair changes what a check reports, so it takes the owner's word.

### `a-task-reference-of-another-kind-is-read-as-text`

`_TASK_REF_RE` in `src/irminsul/docgraph_index.py` reads `(req: <id>)` and
`(component: <id>)` at the end of a task, and every other parenthesis is the task's text.
Probed on 2026-12-10 on a repository made with `irminsul init --fresh`, with an RFC from
`irminsul new rfc "Example" --small` that declares the requirement `widget-is-round`, lists
`widget` in `affects` and has nine tasks. `change status example --format json` lists a
task ending `(checks)`, `(requirement: widget-is-round)`, `(req widget-is-round)` or
`(Req: widget-is-round)` with `"req": null, "component": null` and the parenthesis inside
its `text`, and neither `irminsul check` nor `change status` says anything about them. So
an author who writes `(requirement: widget-is-round)` believes the task is tied to the
requirement, and nothing tells them it is not. A task with no parenthesis at all is accepted
too, though the scaffold's comment asks each task to name one requirement or component.
Of the nine, two are reported: `(req: no-such-id)` is
`requirement-grammar/task-unresolved-req` and `(component: no-such-doc)` is
`requirement-grammar/task-unresolved-component`, warnings on this draft RFC, on `check`
and as blockers of `change status`. The check also reports a reference with text after
it, two references in one task and an empty one (`task-misplaced-reference`,
`task-multiple-references`, `task-empty-reference`). Reading another kind or a missing colon as a reference, or reporting a
task that carries none, changes what `requirement-grammar` accepts, so it is the owner's
call.

### `the-rewritten-copy-item-lists-copies-of-docs-sentences-in-some-files-only`

`list review --changed` lists a place that holds six consecutive words of a sentence the
change rewrote or deleted (`REWRITTEN_COPY_WORDS` in `src/irminsul/listing/review.py`).
The gone sentences are read from the files the queue reads, and the places are looked for
in those files and in the files of the source roots. Each case below was run. A test in
`tests/test_review_rewritten_copy.py` holds each, except where the case says otherwise.

These list nothing:
- A string or a comment corrected in source, whose copy stands in a doc: a changed source
  file has no gone sentence, so the doc is not asked about
  (`test_a_string_corrected_in_source_lists_no_doc_that_still_has_its_words`).
- A clause appended to the end of a sentence: the old sentence's runs are all still in its
  file, so none counts (`test_a_clause_appended_to_a_sentence_lists_nothing`).
- An escape inside a Python string literal: `\n` in `"change\nis judged"` is read as the
  word `nis`, which ends the run (`test_an_escape_inside_a_string_literal_breaks_a_run`).
- A hyphenated word written apart in the copy: `gate-keeper` is one word and `gate keeper`
  two (`test_a_hyphenated_word_written_apart_in_the_copy_breaks_a_run`).
- A copy in an RFC, in `CHANGELOG.md`, in `BACKLOG.md` or in a test file, unless a setting
  adds the file, such as a source root that covers it or `paths.extra_docs` naming
  `CHANGELOG.md` (`test_records_and_tests_are_not_searched_but_other_docs_and_guidance_are`
  holds the case with no such setting).
- A copy in another doc's frontmatter `summary:`: the queue blanks frontmatter
  (`test_words_the_queue_does_not_read_in_a_doc_are_not_searched`).
- A copy in a single-line `<!-- -->` comment in a source file: the comment is dropped
  before the words are read, where a comment over several lines is not
  (`test_a_single_line_html_comment_in_a_source_file_is_not_searched`).
- A doc renamed or moved in the change that rewrites it: the base is read at the new
  path, where it holds nothing (`test_a_doc_renamed_in_the_change_that_rewrites_it_lists_nothing`).
- A doc deleted outright (`test_a_doc_deleted_outright_lists_nothing`).
- A copy under a directory whose name starts with a dot, such as `.github/workflows`:
  the walk skips it below a source root of `.`, so it is not listed; a source root that names
  the directory lists it
  (`test_the_walk_skips_a_dot_directory_below_a_source_root_and_not_one_a_root_names`).

These read text that `HEAD` does not hold, under `--committed-only`:
- A file with an uncommitted change that does not decode as UTF-8, or one of that kind
  deleted from disk: it is read at `HEAD` through `SourceAtCommit`, which decodes with the
  bytes it cannot decode replaced, so it is searched, where the same file in the working
  tree is skipped
  (`test_a_source_file_that_is_not_utf_8_is_not_searched_with_an_uncommitted_change`, a
  strict expected failure). A fix is a strict read in `SourceAtCommit`, which changes how it
  reads each file it reads at a commit, for `names-changed-code` too.
- A file `git update-index --assume-unchanged` hides: `git status` does not list it, so it
  is read from the working tree. A copy that only the working tree holds is listed, and a
  copy that only `HEAD` holds is not. No test holds this.

A doc under a source root is searched once, as the queue reads it, and not again as
source: `_searched_texts` skips a path that is one of the queue's files. No test holds
this.

A place has no size cap. A 2,000-line doc rewritten whole, whose old text stands whole in
another doc, gives one item of 176,009 characters. No test holds this.

A fix changes what the queue lists, so it takes the owner's word.

### `a-change-outside-a-components-source-reminds-of-no-rfc`

`list review --changed` and `context --after-edit` remind of an accepted RFC's open
tasks when the change touched a source file of a component the RFC declares:
`open_rfc_tasks` in `src/irminsul/change/footprint.py` reads the `touched` of
`touched_components`, which holds the source files a component owns.
A change that only edits the component's doc, or only a test file outside the source
roots, lists no RFC, though a task such as "refresh the auth component doc" or "add
expired-assertion coverage" is done by exactly that change
(`test_a_change_that_is_not_an_open_rfcs_work_lists_none`, the cases
`only-the-components-doc` and `only-a-test-outside-the-source-roots`). A test file
kept among the component's source files does count
(`test_a_test_file_among_a_components_source_files_is_a_change_to_it`). The accepted
RFC asks for the footprint "as `change verify` computes it", so this is the RFC as
written. Reading the change's declared tests too, which `change verify` lists as
`changed-test`, and the docs of the declared components would remind there. It changes
what the review queue reports, so it takes the owner's word. Recorded 2026-12-09.

### `a-re-pinned-claim-leaves-its-marked-sentences-unlisted`

`irminsul list review --changed` lists the sentence of a claim whose evidence a change
touched, read from the frontmatter, unless the claim follows its evidence. For a claim
that follows its evidence the one question is the drift finding, and its answer is a
re-pin after re-reading "the claim against the evidence it names". The sentences of
the body that carry a claim's marker are listed for no claim. On 2026-12-09 a change to `src/irminsul/checks/pipeline.py` made
three sentences of `docs/foundation/enforcement.md` imprecise. Two carry the marker
of `certain-findings-block`, which follows its evidence: its own text was still
right, the pin was re-pinned, and the queue listed nothing. The third carries the
marker of `checks-are-deterministic`, which governs its evidence: the queue listed
that claim's sentence from the frontmatter, which was still right, and not the
marked sentence of the body. A reviewer found all three by reading the doc. Listing
the marked sentences of every claim whose evidence the change touched would have
shown them. It changes what the review queue reports,
so it takes the owner's word.

### `protected-paths-unset-is-not-the-widest-reading`

The requirement `setting-directions` of `every-warning-hint-has-an-answer` seals
`checks.schema_leak.protected_paths` as weaker "when set or narrowed", on the reasoning
that unset means every doc in the components layer, so a list can only read less. The
first half is so and the second is not: `SchemaLeakCheck.run`
(`src/irminsul/checks/schema_leak.py`) reads an unset list as the components layer
alone, and a list replaces that, so `["docs/**/*.md"]` reads more. Since 2026-12-09,
when the direction was built as decided, setting that wider list where none was set is
the certain `diff-integrity/setting-weakened`, and taking it away again, which narrows
the check back to the components layer, is reported by nothing, where every change to
the setting used to be `unreviewed-setting-change`. Two repairs: `any-change`, which
asks for a trailer either way, or comparing the globs each side stands for, with the
default written out. Either changes what the requirement decides. The owner's call.

### `a-layers-path-may-be-dot-or-leave-the-docs-root`

`Layers._distinct_paths` in `src/irminsul/config.py` refuses an empty layer path and one
two layers share, and `normalize_layer_path` only turns backslashes into slashes and strips
outer slashes, so `[layers.guides] path = "."` and `path = "../out"` load. `layer_prefix`
then makes the folders `docs/.` and `docs/../out`, and `in_layer` asks whether a path
starts with `docs/./` or `docs/../out/`, which no repository-relative doc path does, so no
doc is in that layer. When the configuration loads, `Paths._inside_the_repository` refuses
a `paths.docs_root` that holds `..`; nothing of the kind reads a layer path.

Probed on 2026-12-10 on repositories made with `irminsul init --fresh`. No finding of a
plain `irminsul check` names either value, and for `[layers.guides]` neither `check` nor
`irminsul orient` prints anything that differs from the default path. `check --diff` on a
change that sets `[layers.foundation] path = "."` reports
`diff-integrity/layer-rule-disabled`, which a trailer answers, so the gap is a
configuration that holds such a path from the start, or one a trailer let through. With
`path = "."` the docs under `docs/guides/` and those at the top of `docs/` are in no layer,
and a doc there with no frontmatter is told to move into a layer folder, the list of which
ends in `docs/./`. With `path = "../out"` that list ends in `docs/../out/`, and a doc under
`out/` is never loaded, since the walk covers `docs_root` alone.

What it costs depends on the layer. On a fresh repository, either value for `components`,
`decisions`, `rfcs` or `guides` leaves the output of `check` byte for byte the same; for
`foundation` or `architecture` the `foundation-readiness/scaffold-placeholder` warning on
the scaffolded `principles.md` or `overview.md` disappears, and nothing replaces it. A new
doc shows more: with `[layers.components] path = "."`, `irminsul new component widget`
writes `docs/widget.md`, which has no layer, so the `boundary/unfilled-scope-section`
warning it gets under `docs/components/` is gone, the new doc is an `orphans/orphan-doc`
error, and `docs/components/` is a `phantom-layer/hollow-layer`; with `path = "../out"` it
writes `out/widget.md`, says `created: docs/../out/widget.md`, and `check` never loads the
file. Not run: what `irminsul init` or the generated manifest do with such a path. Refusing
a layer path that normalizes to `.` or holds `..` changes what the configuration accepts,
so it is the owner's call.

### `files-dropped-reads-the-working-tree-under-committed-only`

`diff-integrity/files-dropped` finds the files a removed source root or test root
leaves behind by walking the working tree (`_Disk` in
`src/irminsul/checks/diff_integrity.py` reads `graph.source`), also under
`--committed-only`, whose range ends at `HEAD`. So an untracked file under a root the
commits removed makes the finding certain in a run that judges the commits alone,
where `paths.extra_docs` is read at `HEAD` through `Sides.holds`. Seen in review on
2026-12-09. In the `siblings` layout the finding names such a file by its display
path, which does not say which root it is under. And on Windows an extra doc respelled
in another case, `notes.md` for `NOTES.md`, is `files-dropped` though the same file is
read; on a file system that tells the two apart the finding is right.

### `a-source-root-made-a-test-root-is-only-a-hint`

`diff-integrity/files-dropped` counts a test root of the change as reaching the files of
a removed source root (`_Disk.under_source_root` in
`src/irminsul/checks/diff_integrity.py`), so that moving tests under `paths.test_roots`
is the hint `source-excluded`. The same is so for a directory of real source put under
`paths.test_roots`: its files are still walked, as tests, and the surface is extracted
from the source walk alone (`SourceTree.surface`), so their commands and options stop
being read for one warning. Not reproduced; read in the code in review on 2026-12-09.
Telling the two apart needs the file's kind, as `governed_as_test` gives it for the base.

### `a-claim-declared-in-two-docs-is-judged-by-its-first-holder`

A claim moved to another doc is the same claim by its id and sentence, and
`diff-integrity` judges its relation where it is declared now (`_claims_then_and_now`
in `src/irminsul/checks/diff_integrity.py`). Where two docs declare the same id and
sentence, three things follow, each seen in review on 2026-12-09. The copy compared is
the first by path, so lowering the second copy is reported only by the change that
removes the last copy that still asks for review or governs. Removing one copy and
lowering the other gives two `claim-downgraded` findings on the doc that keeps it, one
saying the claim moved there. And removing a governing copy beside a copy that never
governed is `governing-claim-changed` on the doc that was not touched, where
`governing-claim-removed` on the doc that lost it would say what happened. After a
`git mv` the message names the doc's new path as where the claim came from.

### `an-unused-trailer-does-not-say-its-subject-is-missing`

A trailer that names the right code and path and leaves out the subject the finding
has, as `diff-integrity/claim-downgraded docs/a.md` with no claim id, matches nothing
and is `acknowledgement/unused`. Its message names the code to use when the code is the
wrong one (`_codes_on` in `src/irminsul/checks/acknowledgement.py`) and says nothing
when the subject is what is missing, though a finding on that path and code is open.
Seen in review on 2026-12-09.

### `explain-offers-a-lookalike-for-a-retired-code`

`irminsul explain mtime-drift` answers "did you mean 'inventory-drift'?", and
`irminsul explain co-change/acknowledged` offers `co-change/unreflected-change`: a code
or check that a decision record retires is unknown to `explain`, which then suggests
the nearest live name. The record's `retires:` entry holds what to say. A config that
names the deleted check is told so since 2026-12-09 (`DELETED_CHECKS` in
`src/irminsul/checks/pipeline.py`); `explain` is not. Seen in review that day. It
changes what a command prints, so it takes the owner's word.

### `retired-references-reports-one-mention-in-a-doc`

Three live mentions of a retired name in one doc are one
`retired-references/retired-reference`, on the first line that holds one, so repairing
it shows the next. Seen in review on 2026-12-09, with `mtime-drift` written three
times into a component doc.

### `a-re-pin-queues-the-docs-summary`

`irminsul list review --changed` lists a doc's `summary:` when the change edited its
body and not the summary. A change that only moves a pin in the doc counts as an
edit there, where `co-change` reads the same doc as unchanged (`cosmetic_docs`). In
review on 2026-12-09, 3 of 28 items were such summaries, those of `cli.md`,
`context.md` and `init.md`. A glossary link written into a body does the same, though
it changes no word: the change that linked the terms queued 25 summaries.

### `the-glossary-fix-waits-in-six-places`

Task T11 of `every-warning-hint-has-an-answer` says to link the remaining glossary terms
with `irminsul fix --confirm`. On 2026-12-09 that was done in 25 docs, and six findings
of `glossary-discipline/unlinked-term` were left, each at info. One is in
`docs/rfcs/an-rfc-has-an-owners-part-and-an-agents-part.md`, an implemented RFC: the link
would be `diff-integrity/implemented-rfc-changed`, certain, which no trailer answers, so
the fix cannot be applied there. Three are in `docs/foundation/anti-patterns.md` and
`docs/foundation/principles.md`, whose prose an agent changes only with the owner's word.
Two are uses of "specificity", in `docs/rfcs/a-source-file-has-one-claim.md` and in the
Decision of `docs/decisions/docs-are-atoms-in-six-layers-and-code-has-one-owner.md`: that
accepted RFC deletes the glossary entry, so a link written now breaks when it lands.
For the sealed RFC the choices are that the detector and the fixer both pass over an
implemented RFC, as `_needs_summary` in `src/irminsul/checks/frontmatter.py` already does
for a missing summary, or that the seal reads a link as its text, as the seal on a
decision does. The owner's call; until then the fix stays held for these six.

### `the-glossary-mask-misses-some-markdown`

`_masked_for_link` in `src/irminsul/checks/glossary.py`, which the detector and the fixer
of `glossary-discipline/unlinked-term` both read, is a set of regular expressions and not
a Markdown parse. A term in any of these reads as prose to both, so it is reported and
the fix writes its link there: an indented code block; a code span that runs over a line
break or is fenced by two backticks around a single one; a setext heading; a heading
inside a blockquote or a list item; a link whose text holds brackets or runs over a line
break; a shortcut reference `[RFC]` whose definition is elsewhere in the doc; a
reference definition whose destination or title is on the next line, or that stands
in a blockquote; a footnote's label, `[^RFC]`; an email autolink with no dot,
`<RFC@localhost>`; an address that opens `_www.`; an HTML block or attribute. In a
definition, a footnote label or an autolink the link the fix writes breaks the
construct. Seen in two reviews on 2026-12-09, each with a doc built for
it; a scan of this repository's docs found no setext heading, indented heading or HTML
attribute that holds a glossary term. Whether reading a term's uses from the parsed
tokens the graph holds for links would close the list is not checked: the reviewer's
reading is that those tokens carry no character offsets and that the parser's preset
reads neither footnotes nor bare `www.` addresses.

### `overlapping-glossary-terms-take-each-others-uses`

Where one glossary entry's match string holds another's, as "decision record" and
"record", each term's finding stands on its first use, and the fixes of one run are
applied one after the other. In a doc that says "A decision record is kept." and then
"Every record matters.", the finding for `Record` points at the first line, inside
"decision record", and once the other entry's link is written there its fix links the
second line; with the entries in the other order the `Record` link splits "decision
record" first. A finding still has a fix and a fix a finding. Seen in review on
2026-12-09; this repository's glossary has no overlapping match strings. Matching the
longest term at a position first would give each use to one entry.

### `unused-term-never-fires-for-a-glossary-that-is-a-doc`

`glossary-discipline/unused-term` reports a glossary entry no doc uses or links. Where
the glossary is itself a doc of the graph, as at `docs/components/GLOSSARY.md` with
frontmatter, the entry's own `match:` line counts as a use, so the finding never fires;
the same glossary at `docs/GLOSSARY.md`, outside the graph, does report it. Seen in
review on 2026-12-09, older than the change under review. It also leaves the reading
of a glossary's link to its own anchor, in `_link_glossary_anchor` in
`src/irminsul/checks/glossary.py`, with no effect any test can see.

### `explain-says-a-trailer-accepts-a-certain-code-that-takes-none`

`irminsul explain diff-integrity/implemented-rfc-changed` prints, on its class line, that
a certain finding is an error unless "a trailer of the change accepts it", and on the next
line `answer: fix`. A trailer naming that code is `acknowledgement/invalid`. The class
line is one sentence for every certain code, where only the codes declared `trailer`
take one. Seen in review on 2026-12-09. It changes what a command prints, so it takes
the owner's word.

### `another-tools-identity-that-is-no-flag-has-no-answer`

`inventory-drift` reports a flag in a code span attributed to no program as the hint
`inventory-drift/unattributed-mention`, which an ignore comment answers, and an
identity of another shape in such a span as
`inventory-drift/unknown-mention`, certain (`_explained_findings` in
`src/irminsul/checks/inventory_drift.py`). A kind whose
`surface.rules.mention_pattern` finds names that are no flags, as this repository's
`config-keys` does in `docs/components/config.md`, so leaves a sentence that rightly
names another tool's identity of that shape one answer, to write it after that
tool's name in the same code span, which a dotted key or a task name seldom reads
well with. The inventory `foreign` list was the other answer, and task T20 of
`every-warning-hint-has-an-answer` retired it (2026-12-09). The RFC speaks of flags
only: its requirement `meaning-codes-are-hints` says "a flag", while its table says
`unknown-mention` is narrowed to a span that invokes this project's program, which is
not so for such an identity. No doc of this repository is in that position today.

Making a bare identity of any shape the hint closes the dead end and changes a
finding's class beyond what the requirement says, so it is the owner's call: in this
repository a config key that `config.md` misspells would become a hint an ignore
comment can waive, where it is an error.

### `the-span-reader-reads-shell-shallowly`

`_invoker` in `src/irminsul/checks/inventory_drift.py` says which program a code span
invokes, reading only the spellings this project's docs use. Three shapes it reads
wrongly, all older than the hint for a flag written alone (seen in the review of the
pull request for tasks T5, T19 and T20 of `every-warning-hint-has-an-answer`,
2026-12-09): `sudo -u root tool --gone` takes `root`, the value of sudo's flag, for the
program, and `"tool" --gone` takes the quoted name for another program, so neither
wrong flag of ours is judged; and in `tool check | grep --count` the flag after the
pipe is judged as ours, a certain finding on grep's flag. Each is a guess about shell
the reader does not make today; a doc that needs one of them reworded has that fix.
A fourth is the new rule's own limit: a span that opens with a label, a variable or a
key is searched for this project's program only, so the flag of
`FOO=1 git log --no-walk` or `Note: pip install --upgrade thing` is the hint though
another program's name precedes it. An ignore comment answers it, and taking the
word after a label for a program would leave the flag of
`Error: No such option: --gone` unjudged.

### `the-foundation-names-two-of-the-four-ways-a-certain-finding-fails-no-run`

`docs/foundation/enforcement.md` says certain findings "fail CI unless a commit trailer of
the change accepts them, or the finding is one of a draft doc's own unfinished-doc codes".
`_CLASS_BLURB` in `src/irminsul/cli.py`, which `irminsul explain` prints, names two more:
"an error unless a baseline or --delta filters it out". This repository keeps no baseline,
so the sentence holds for its own CI and not for an adopter's that has one. Found on
2026-12-09, when the same two were left out of a sentence in `README.md`. The sentence is
foundation prose, so adding the clause is the owner's.

### `the-foundation-says-schema-leak-prevents-schema-sprawl`

`docs/foundation/anti-patterns.md` says Schema Sprawl is "Prevented by" the
`schema-leak` check. Since task T19 of `every-warning-hint-has-an-answer`
(2026-12-09) `schema-leak/pattern-match` is a hint: this repository's gate still fails
on it, because it runs with `--fail-on hint`, and the gate `irminsul init` scaffolds
only warns. The sentence is foundation prose, so rewording it is the owner's.

### `a-draft-that-names-another-tools-flag-is-never-review-shipped`

`shipped_draft_evidence` (`src/irminsul/listing/review.py`) returns nothing for a draft RFC
one of whose code spans holds a flag the code does not declare, and it reads every span
alike: `git status --porcelain` in a draft keeps it out of the `review-shipped` items of
`list lifecycle --queue`, though the flag is git's. The inventory `foreign` list used to
exempt the flags it named; it was retired with task T20 of
`every-warning-hint-has-an-answer` (2026-12-09), since it also hid a wrong flag of this
project's own program. `inventory-drift` already tells whose program a span invokes,
through `_invoker` in `src/irminsul/checks/inventory_drift.py`, and skips another
program's flags; `CodeResolver.strip_program` (`src/irminsul/code_references.py`), which
this function reads, is a second reader of the same question that sees through no
launcher. One reader for both would let the queue skip another program's flags as the
check does.

### `a-name-that-waives-nothing-hides-beside-one-that-waived`

`apply_ignore_comments` (`src/irminsul/checks/ignore_comments.py`) calls a comment unused
as a whole, so a whole-check name that can waive nothing is reported only where the
comment waived nothing. One with no `line` code, such as `claim-anchor` or the pass
`co-change`, beside a name that did waive a finding is reported by nothing:
`code-references/unknown-symbol, claim-anchor` on a line whose unknown symbol it waives
stays silent (seen in the review of the pull request for task T9 of
`every-warning-hint-has-an-answer`, 2026-12-08). A certain code or an all-certain check in
that position is reported by name, as `ignore-comment/certain-finding`, and a hint or time
code that takes another answer as `ignore-comment/wrong-answer`; a whole check is neither,
because the RFC says a comment that names one applies code by code and is no wrong answer.

Reporting such a name on its own is a new report, so it is the owner's call: either a
whole-check name with no `line` code is refused by name like the other two, or the gap
stays. The same choice settles whether a comment whose every name was refused should
also be `ignore-comment/unused`, which it is today in every run.

### `claim-move-and-reword-across-docs`

Within one document a surviving claim id is matched on its own
(`src/irminsul/checks/diff_integrity.py:810`) and a reworded claim reports
`claim-reworded`. Across documents `kept_claims` (`:802`, built from `_declared_now` at
`:738`) still keys on `(id, text)` and the test at `:831` asks for that pair, so a claim
moved to another document *and* reworded in the same change reads as removed — certain
`governing-claim-removed` for a claim that exists one file over.

### `connected-doc-hides-unconnected-sections`

A doc is re-asked about code only through its connections to it: the files it owns through
`describes`, its claims, its anchors, and the code its sentences name. One connection makes
the whole doc look tied to code while its other sections rot unseen. Example: `store.md`
owns `src/store.py` and anchors one paragraph to `Store.open`; a change to `Store.close`
is satisfied for `co-change` by an edit to any line of `store.md`, and the section that
explains closing is never queued, because it names no code. A sentence that explains code
it neither names nor anchors is likewise never re-asked when that code changes. Finer
rules, per section and per changed definition, were considered and deferred by
`docs/decisions/derive-facts-and-leave-meaning-to-the-reader.md`; until then the root
`AGENTS.md` asks the writer to name, anchor, or claim the code a sentence explains.

### `governed-code-does-not-re-ask-its-record`

A decision record's `governs:` names the code it decides, and nothing reads that list yet. The
accepted RFC `decision-records-govern-what-they-decide` makes `irminsul context <path>` name the
governing record before an edit; it does not re-ask the record's Decision when that code
changes. A Decision that names a function or class in a code span is queued by
`list review --changed` when the change touches it, marked `names-changed-code`. One that names
only a command, an option or a file, or states the rule in plain words, is reached by neither,
and the case `decision-governs-the-function` of `tests/test_seeded_rot.py` pins the last. On
2026-11-25 every one of the 14 records named code somewhere in its Decision, and 167 of the 339
Decision sentences named code the queue resolves (a review). Queue a record's Decision when a
change touches what the record governs.

### `defined-means-two-things`

The review queue and `anchors --suggest` ask `CodeResolver.resolve` whether a code span
names a definition, and its symbol index (`_symbol_index`,
`src/irminsul/code_references.py:96`) holds only functions and classes, at the top level
and one class deep. Anchors resolve a name through `_find_symbol`
(`src/irminsul/languages/python_reader.py`), which also accepts an assignment. With `MAX_SIZE = 5` in
`src/m.py`, `<!-- anchor: src/m.py#MAX_SIZE -->` resolves, while a span `MAX_SIZE` resolves
to nothing, is listed as `unbound` by `list review --written`, and is never paired with its
definition; `anchors --suggest` then offers that very anchor (re-run on 2026-10-28). One
rule for "this module defines that name" would let the two agree; which rule is right is a
decision, not a refactor.

### `changed-lines-read-an-added-line-as-a-file-name`

`changed_line_numbers` (`src/irminsul/git/changes.py`) takes any line of git's diff that starts
`+++ ` for the name of the next file, and a line the change added that starts `++ ` prints that
way. With `-- a/one` replaced by `++ b/two` on line 1 of `src/a.sql` and line 3 edited too, it
returns `{"src/a.sql": {1}, "two": {3}}`: the later hunk is filed under a path that does not
exist, so `list review --changed` reads no change on those lines (run on 2026-11-26). A file's
two names come between its `diff --git` line and its first hunk; read them only there.

### `narrowed-surface-is-not-a-filter`

`inventory-drift` extracts a doc's surface from the files its `source` or `describes` globs
match (`SourceTree.surface(kind, globs)`, `src/irminsul/source_tree.py:68`), not by
filtering the whole surface, and the two differ. A Typer command whose group is registered
in a module outside the globs loses its prefix — `serve` instead of `app serve` — and which
file a repeated identity is reported from depends on which files were read. Whether an
`inventory:` entry should name identities as the whole program sees them is undecided, so
both are cached, each under its own key.

### `suggest-splits-lines-unlike-python`

`binding.suggest` parses `"\n".join(lines)` (`src/irminsul/binding.py:173`), where the lines
come from `str.splitlines` (`:151`), which also splits on `\x0c`, `\x1c` and ` `.
Python ends no line at those characters, so a module holding a form feed parses with
shifted line numbers and `anchors --suggest` points a candidate at the wrong line (line 13
for a definition on line 12, re-run on 2026-10-28), while one holding `\x1c` in a string no
longer parses and offers nothing. The tree-sitter readers count lines as Python does, by line feeds, so a TypeScript, Go or Rust file holding one of those characters has the same shift. Reading the module through the source tree's reading of
the file (`SourceReader.reading`, `src/irminsul/inventory/base.py`), as every other feature
now does, would make suggestions agree with them.

### `suggest-matches-the-last-name-part`

`binding.suggest` (`src/irminsul/binding.py:155`) looks a dotted name up by its last part
(`:163`) and keeps the first three candidates by path (`_SUGGESTION_LIMIT`, `:191`). For
`graph.change` it offers `FinalizePlan.change`, `ChangeReport.change` and
`TransitionPlan.change` and misses `DocGraph.change` (`src/irminsul/docgraph.py:178`), so
the marker an agent pastes binds the wrong definition. Rank a candidate whose enclosing
class matches the qualifier first, or say that the name is ambiguous. Found by the PR 12f
lane and reproduced on 2026-10-28.

### `a-stale-pin-behind-a-later-doc-commit-is-unreported`

A pin that no longer matches its evidence is reported by no check while the doc's last commit
is no older than the evidence's: `_scan_evidence_drift` in
`src/irminsul/checks/claim_provenance.py` reads such a pin as no pin and compares commit
times, so a doc touched in the same commit, or on the other side of a merge, hides it. The
PR 12 lanes met this each time they edited a component's code (four stale pins after 12d, a
`context.py` pin after 12f). On 2026-11-26 it reached main: a merge took main's `cli.py` pins
for three claims, which no longer matched the merged file, and touched both docs, so the
branch's gates passed; squashed onto main, the commit touched `cli.py` and not the docs, and
three `evidence-drift` warnings appeared there. Since 2026-11-27 `irminsul anchors --stale`
lists every pin that no longer matches, each saying whether a check reports it, so an agent
sees them without `--re-pin --all` rewriting them; it fails nothing, so a gate still passes
over each one. Reporting such a pin whatever the two commit times are would change what the
record `authority-follows-the-kind-of-claim` decides, that a pin only ever removes drift, so
it is the owner's call.

Two branches that each re-pin the same claim's evidence conflict on the pin line when merged,
since each writes the hash of its own version of the file, and taking either side leaves a pin
that matches neither version once the code merges; the merge commit touches the doc, so the
fallback above keeps `evidence-drift` silent (a dogfood agent, 2026-11-26). The one right
resolution is a re-pin after re-reading the merged file, and no gate says the pin needs one.
`irminsul anchors --stale` lists the pin, with no check reporting it, only when someone runs it.

This was the second half of `component-claim-drift-unreported`. The first half, that
`evidence-drift` judged the foundation and architecture layers alone, closed on 2026-12-08
with task `T15` of the RFC `claim-evidence-names-a-part`, and
`evidence-drift-misses-component-claims`, the same gap found again on 2026-10-30, closed with
it.

### `a-printed-trailer-that-holds-a-space-cannot-be-written`

A trailer's path and subject each end at whitespace (`_TRAILER_RE` in
`src/irminsul/checks/acknowledgement.py`), so a finding whose path or subject holds a space
has no trailer that names it, and `trailer_for` prints one all the same. `CHANGELOG.md`
states the limit for a file's path. A subject built from a value a doc writes can hold one
too: a claim's `id`, the subject of `diff-integrity/claim-removed`, `claim-reworded` and the
two governing-claim codes, and since 2026-12-08 an inventory entry's `source`, the subject
of `diff-integrity/inventory-removed`. The reviewer of pull request #39 ran both on
2026-12-08: an entry with `source: "src/my dir/b.py"` removed, and a claim with
`id: "my claim"` removed while its evidence stays. Each printed trailer, once committed,
was `acknowledgement/invalid`, and the finding stayed an error. Restoring what was removed
is then the only answer.

### `a-re-pin-deletes-a-comment-after-a-claims-pins`

`set_claim_pins` in `src/irminsul/frontmatter_edit.py` replaces a claim's `pinned` map, and
a YAML comment on the line after the map goes with it: run on 2026-12-08, a `# KEEP THIS`
line after `src/a.py: sha256:aaaa` was gone from what it returned for a moved pin. So
`irminsul anchors --re-pin` deletes such a comment, where `docs/components/frontmatter.md`
says a rewrite of one value shows in a diff as one line. The reviewer of pull request #39
found it. `with_pins_of` writes pins the same way, so `diff-integrity/implemented-rfc-changed`
passes over a comment deleted there beside a moved claim pin, as it must while the re-pin
deletes it.

Two re-pins of an implemented RFC that the seal does report follow from the same writer,
each run on 2026-12-08 and found by the reviewer of pull request #39:

- **The deleted comment held an anchor marker.** With `# see <!-- anchor: src/b.py#go -->`
  after a claim's pins, a bare re-pin pins that marker and then deletes it with the comment.
  The two versions no longer hold the same markers, so `with_pins_of` pairs none, and the
  moved pin of an anchor in the body is reported. Restoring the record leaves the claim's
  pin stale, so nothing answers this one.
- **A second re-pin brings a pin back.** The writer lays the whole frontmatter out again,
  as `title:    X` into `title: X`. When the evidence changes and is changed back, with a
  re-pin after each, the claim holds the pin the base held and the layout differs, which
  is a change where no claim's pin changed. Restoring the record's text answers it.

### `the-re-pin-and-the-checks-read-different-markers`

`parse_anchors` reads markers from a line with its code spans blanked, and the checks that
read anchors hand it a doc's body. `_with_markers` in `src/irminsul/anchors.py`, the walk
`repin_text` rewrites markers with, matches on the line as written and skips a match that
starts in a code span, and `repin_doc` hands it the whole file. The two differ in four
cases, each run on 2026-12-08:

- **A marker written in the frontmatter**, such as inside a `summary`, is an anchor to no
  check, and `irminsul anchors --re-pin` pins it all the same and counts it: the doc of
  `test_what_a_re_pin_writes_is_what_giving_its_pins_to_the_old_text_writes` holds one,
  in quotes. In a plain value the pin breaks the file: `repin_text` turned
  `summary: Uses <!--anchor:src/a.py#run--> as an example.` into a line the YAML reader
  rejects with `ScannerError`, since the form the re-pin writes holds `anchor: `. A bare
  re-pin of such a doc that also writes a claim's pin fails in the YAML writer, exits 2 and
  writes nothing; one with no claim's pin to write exits 0 and leaves
  `frontmatter/parse-error`.
- **A line separator inside a frontmatter value.** A re-pin that rewrites a marker joins
  the lines of the whole file by a newline, so `summary: One`, U+2028, `two` came back as
  the two lines `summary: One` and `two`, which no longer read as one value.
- **A fence opened in the frontmatter.** A block scalar that holds a line of three
  backticks, as `summary: |` over one, opens a fence for the walk over the whole file, which
  then passes every marker of the body. For a doc whose body holds an unpinned
  `src/a.py#run`, `repin_text` names no marker when handed the file and names that one when
  handed the body, so `claim-anchor`, which reads the body, goes on reporting a pin the
  re-pin never writes. The reviewer of pull request #39 found it.
- **A marker after a code span that opens one.** On the line
  `` `<!-- anchor: q`<!--anchor:src/a.py#run @sha256:000000000000--> `` `parse_anchors` reads
  the anchor `src/a.py#run`, and `repin_text` returns the line as written and names no
  marker, because the match that starts in the code span takes the real marker with it. A
  stale pin there has no re-pin that answers it.

One walk over the body that both read through would close the four. `with_pins_of` reads
both texts whole through `_with_markers`, so it follows the re-pin in each case, and what
the re-pin cannot write, as a pin moved by hand on a marker it passes, is a change to an
implemented RFC.

### `a-code-span-that-wraps-over-a-line-is-read-by-no-hand-reader`

`code_spans` in `src/irminsul/checks/code_spans.py` reads a body line by line, so a span
whose backticks sit on two lines of one paragraph is read by none of its callers:
`code-references`, `inventory-drift`, `rfc-structure`, `anchors --suggest` and the
evidence a draft needs to be queued as shipped, `shipped_draft_evidence` in
`src/irminsul/listing/review.py`, which `list lifecycle --queue` asks. A body whose first
line ends in an open backtick after a command and whose second line holds a flag and the
closing backtick gives `code_spans` no span, so the flag is judged by none of them. `list
review` is the exception: it reads spans with its own `_SPAN_RE` over the sentences
`prose_sentences` has already joined, so it reads that span whole, run on 2026-12-10.

`mask_code_spans` in `src/irminsul/fences.py` reads a line too, so a marker inside a span
that wraps is read as a marker. A body whose first line ends in an open backtick after a
word and whose second line holds a word, then `<!-- anchor: src/a.py#run -->` and the
closing backtick, is one code span to markdown-it, and `parse_anchors` still returns
`src/a.py#run`, run on 2026-12-10. A marker at the start of the second line is an HTML
block in CommonMark, so it is a real comment and the reading is right. `_claim_decisions`
in `src/irminsul/context.py` reads `claim:` markers per paragraph through `_CLAIM_REF_RE`
with no masking at all, so it reads one in a code span of one line and one in a fence as
well, run on 2026-12-10.

A reader of the paragraph as a whole was written on 2026-12-10 and withdrawn: pairing
backticks across a paragraph lets a backtick CommonMark reads as plain text hide every
span after it, where the line reader spoiled only the rest of its line. An escaped
backtick, an unclosed double backtick, the two paragraphs of a block quote, a setext
underline, a `***` break, an HTML block and a comment holding one stray backtick each
showed it, and with `skip_comments=True` the comment case dropped every later span of the
doc. More hand-written block rules would be the repair of each, which is what the draft
RFC `a-doc-is-read-through-its-one-parse` is to replace with the parser, so the repair is
to read code spans from that one parse. It changes what the checks report, so it is the
owner's call through that RFC.

### `an-indented-code-block-is-read-as-prose-by-the-marker-readers`

A search of `src/irminsul` for "indented" finds no reader that knows an indented code block
but `prose_file_reference`, and `FenceTracker` in `src/irminsul/fences.py` recognises
fences alone. A claim marker written in
an indented block, as `    <!-- claim:some-id -->`, is therefore `claim-provenance/unknown-claim-ref`,
certain, and an anchor marker in one is a live anchor; a code span in one is read by
`code_spans` as it is in prose. An indented line is also the continuation of a list item,
which a reader of lines cannot tell from a block without the paragraph's own start, and no
reader here has that start. One shared reading of what an indented block is,
added to `FenceTracker` or beside it, would give all of them the fence's answer; each
reader is then asked whether an indented example should be exempt. Found on 2026-12-10 while
masking code spans in `claim-provenance`.

### `a-re-pin-respaces-a-marker-whose-pin-is-current`

`repin_text` in `src/irminsul/anchors.py` writes every marker it resolves in its own form,
`<!-- anchor: path#symbol @sha256:hash -->`, whether or not the pin moved, and names each
one it rewrote among the re-pinned. `test_a_bare_re_pin_of_an_implemented_rfc_trips_no_seal`
in `tests/test_diff_integrity.py` shows it: a marker written `<!--anchor:src/a.py#run   @...`
with a current pin comes back in the re-pin's form. The reviewer of pull request #39 saw the
command print `re-pinned 1 anchor(s)` on 2026-12-08 for a doc where no pin moved. So the
count says a pin moved where none did, and `diff-integrity/implemented-rfc-changed`, which
passes over what the re-pin writes, passes over any marker of an implemented RFC respaced
into that form. Leaving a marker whose pin is current as written would let the seal report
such a respacing again. That changes what the command writes and counts, so it is the
owner's call.

### `a-file-of-carriage-returns-that-holds-a-newline-reaches-a-fix-with-them`

`read_lf` in `src/irminsul/atomic.py` reads a carriage return on its own as a line ending
only in a file that holds no newline at all. A file that ends its lines with carriage
returns and holds one newline, as after its last line, is read as a newline file, so a fix
is handed its carriage returns, as every fix was before `read_lf`. Run on 2026-12-08 on
such an implemented RFC, with 23 carriage returns and one newline: a bare re-pin and one
with `--anchor` rewrote its anchor marker, which wrote every carriage return back as a
newline, and were not reported, and one with `--claim` laid the frontmatter out without
its indentation, kept 8 carriage returns, and was reported by
`diff-integrity/implemented-rfc-changed`. A bare re-pin of the same record without its
marker, which has a claim's pin to write and no marker to rewrite, is reported as the
`--claim` one is. Writing the file's line endings as newlines first is not reported, and
the re-pin after that is not either. The reviewer of pull request #40 found it.

Counting which ending is the most common would read this file right and a newline file
that holds the pasted output of a progress bar wrong, since that holds more carriage
returns than line endings: `test_a_carriage_return_beside_a_newline_is_text` in
`tests/test_atomic.py` holds that case. A rule that tells the two apart has to read where
the carriage returns fall, and which file to favour is the owner's call.

### `the-anchor-seal-reads-the-working-tree-under-committed-only`

`_removed_governance` in `src/irminsul/checks/diff_integrity.py` resolves a removed anchor
with `resolve`, which reads the file on disk, and asks the two seals on claims through
`EvidenceReader.gone`, which reads the end of the change: the commit under
`--committed-only`. Run on 2026-12-08: a commit removes an anchor on `src/w.py#run`, the
file is then deleted and not committed, and `check --diff <base> --committed-only` reports
nothing, where the same steps with a claim report `diff-integrity/claim-removed`. It was
so before the seal asked `Resolution.gone`, and the reviewer of pull request #40 found it.
`EvidenceReader.after` is not a drop-in, in three ways. It reads a directory and a whole file
that does not parse as there, where `resolve` reads the first as missing and the second as
unreadable. It reads a path that climbs out of the repository with `..` as missing, since
`resolve_display_path` in `src/irminsul/checks/globs.py` names nothing for one, where
`resolve` joins the path to the repository root and reads the file, so the seal reports
that removal today and would let it go. One reader for both seals has to settle those
three first.

### `drift-findings-carry-no-subject`

`claim-anchor/pinned-drift` and `claim-provenance/evidence-drift` carry no target, claim or
evidence field: `data` and `subject` are null, and only the message names what drifted. So
`anchors --stale` reads its `reported_by` back from the message (`_PINNED_DRIFT_RE` and
`_EVIDENCE_DRIFT_RE` in `src/irminsul/anchors.py`), where a quoted name ends at the first `'`:
a pin whose path or claim id holds a `'` is listed as reported by nothing although a check
reports it, and a reworded message would do the same to every pin. Give both findings `data`
naming the anchor target, or the claim id and each evidence path, and read that instead. It
adds fields to what two checks report, so it is the owner's call.

### `same-tree-test-answers-two-questions`

`base_is_the_working_tree` (`src/irminsul/delta.py`) decides both whether `check --delta` would
compare a tree with itself and whether `context --after-edit` has a change to judge, from one
list of watched paths: the docs root, the source roots, the guidance files, `irminsul.toml` and
the workflows. The two questions have different answers. With only the adoption record changed
and not committed, `context --after-edit --base-ref HEAD` says the tree is identical to `HEAD`
and judges no change, though `diff-integrity` judges that record (run on 2026-11-25). A new test
file no doc owns fails `irminsul check` with `test-ownership/unowned-test` while `check --delta`
refuses the run as identical to `HEAD`, because `paths.test_roots` is not watched, and deleting
a file a claim cites as evidence outside those roots, such as `action.yml`, is refused the same
way (a review, 2026-11-25). Watching the baseline and the adoption record for both was tried
that day and withdrawn: `--delta` applies no baseline to either side, so a tree that differs
only in the baseline compares equal and the run exits 0 having measured nothing, which the
refusal exists to prevent. The adoption record is different: with one entry removed from it,
`irminsul check` reports `uniqueness/undocumented-file` while `check --delta` refuses the run as
identical (a review, 2026-11-25). Ask the two questions apart: for `--delta`, every path a
check reads, test roots, cited evidence and the adoption record included; for a change, the
baseline as well.

### `rfc-supersedes-unchecked`

`supersession` skips RFCs entirely (`src/irminsul/checks/supersession.py:43`), and no other
check reads an RFC's `supersedes:`, so it can name a doc id that does not exist. Requiring
the old doc to be `deprecated` may rightly wait for the RFC's state, but an unknown id is
wrong in any state. Found by the PR 9 design survey on 2026-10-22.

### `base-config-keys-dropped-unseen`

The seal reads the base branch's `irminsul.toml` through `parse_snapshot`
(`src/irminsul/config.py:568`), which drops every key the current schema no longer has. A
change that removes or renames a setting therefore shows the seal a base without it, and
the weakening is never compared. The one rename so far was mapped by hand
(`_with_surface_rules`, `:582`). Report a base key this schema lacks, so the next rename or
removal is judged rather than vanishing. Found by the PR 9h lane on 2026-10-27.

### `unbound-name-marks-values`

`irminsul list review --written` marks an edited sentence `unbound-name` when a code span
names nothing the resolver binds (`unbound_names`, `src/irminsul/binding.py:140`, called at
`src/irminsul/listing/review.py:347`). A span holding a value or a builtin, such as
`not_run`, `ValueError` or `IRMINSUL_BASE_REF`, is marked though no symbol could ever bind
it. The marker legend now says to reword a name that is not this repository's code or to
leave it when no anchor can reach it, and `anchors --suggest` says "no source file defines
it", so a writer has an answer, but the answer is to leave or reword a correct sentence,
and the marker still lengthens every queue. Bind builtins and known environment variables,
or leave a span that is a literal value unmarked. Found by the PR 10b lane on 2026-10-28
and re-run the same day.

### `unmatched-generated-marker-is-redundant`

Since the marked-region reader (`src/irminsul/marked_region.py`), a manifest whose markers
do not make one region is read whole by `retired-references` and reported, with its marker
counts, by `agents-manifest/missing-generated-markers`. The certain finding
`retired-references/unmatched-generated-marker` still fires for a start marker with no end,
but it no longer protects anything: no prose is hidden. It is a second report of a fact
`agents-manifest` already states, though `agents-manifest` is opt-in, so deleting the code
leaves a project that has not enabled it without the report. Decide whether that report
belongs in `agents-manifest` always or in neither. Found by the marked-region PR on
2026-10-28.

### `home-paths-are-checked-as-repo-paths`

`code-references/unknown-path` reports `~/.ledger.json` in every doc that gives a
home-directory default: the rule's "written like a path"
(`code-is-named-in-code-spans-and-bound-by-anchors`, Decision: "no whitespace, `*` or `://`,
and a `/` before a last segment with an extension") admits it, and a path under `~` never names
a repository file. Three docs of the dogfood adoption needed an ignore comment or a rewrite
(2026-10-29). Add "and does not start with `~`" to that sentence; a Decision edit, so it lands
once a decision can be edited in place.

### `frontmatter-writer-reorders-keys`

`frontmatter_edit` re-emits keys in canonical order, so the first tool write to a doc authored
in another order moves keys it did not change: `change finalize` moved `summary:` below
`describes:` in `docs/components/new-list-regen.md`, and `change transition` did the same in a
dogfood RFC (2026-10-29). Keep the author's order, or bring every doc into the canonical order
once so later writes change only what they mean to.

## Agent workflow

Found by an agent working in this repository, as the root `AGENTS.md` asks.

### `finalize-has-no-end-commit`

`irminsul change finalize --base-ref <ref>` and `change verify` measure an RFC's work as
everything changed since `<ref>`, up to the working tree. Once other pull requests land
after the implementation, their components read as the RFC's undeclared scope
(`touched_undeclared`, `src/irminsul/change/report.py:366`) and finalize refuses. Seen on 2026-10-21 finalizing `a-gate-file-is-sealed-not-scored` after
three later pull requests: the only way through was a branch cut at the implementation's own
landing commit, finalized there and cherry-picked forward. Let verify and finalize name
where the implementation ends as well as where it starts, for the scope and evidence
reports only. Seen again on 2026-11-26: `an-edit-with-no-base-is-judged-against-head` was
finalized at `62d5eab`, where its work landed, after `a-topic-search-reads-doc-bodies` had
landed on top of it. Implementing and finalizing an RFC in one pull request, the rule of the
root `AGENTS.md` since that day, avoids it for an RFC not yet built.

### `an-unpinned-file-that-cannot-be-read-is-asked-to-re-pin`

A claim cites a whole file with no pin, such as `src/cli.py`, and a commit after the doc
leaves a syntax error in it. `claim-provenance/evidence-drift` reports the entry, since an
unpinned whole file is judged by its commit and needs no reading, and suggests
`irminsul anchors --re-pin ... --evidence src/cli.py`, which exits 0 having written no pin,
because a file Python cannot parse has no hash. The finding stays until the file parses or
the doc is committed again. A pinned whole file and a part in such a file are
`claim-provenance/evidence-unreadable` instead, by the fifth decision of the RFC
`claim-evidence-names-a-part`, whose reason, that the re-pin a drift finding asks for could
move nothing, holds for this case too; `test_a_whole_file_that_does_not_parse_is_unreadable_only_where_a_pin_needs_its_hash`
asserts today's behaviour. Whether the unpinned case becomes the hint, or its drift finding
stops suggesting a re-pin that cannot move anything, is the owner's call.

### `a-part-that-does-not-resolve-has-one-status-for-two-facts`

`find_part` in `src/irminsul/parts.py` answers `missing` both for a name the file does not
have and for a name the file has and cannot resolve, as a slug two headings share or a
marker that does not pair. A flag beside it, `Part.absent`, carried into
`Resolution.absent` in `src/irminsul/anchors.py`, says which: it is true only where the
finder read the file and found no such name, so a branch that forgets it reads as still
there. Two statuses would say it without a flag. `missing_symbol` is read by `run` in
`src/irminsul/checks/claim_anchor.py`, `_part_finding` in
`src/irminsul/checks/claim_provenance.py`, `UNRESOLVED` in `src/irminsul/evidence.py` and
`Resolution.gone` in `src/irminsul/anchors.py`, each of which would name both.

### `a-name-spelled-with-colons-is-compared-as-written`

`_defined` in `src/irminsul/parts.py` decides whether a file still holds a name by
comparing the entry's name, as written, with each `Definition.symbol`, which is dotted. A
Rust entry spelled `T::fee` is therefore absent where the reader lists `T.fee` and cannot
reach it, as an `impl` inside a `const _: () = { ... };` block: run on 2026-11-29,
`resolve_revision` gave `absent` for `T::fee` and not for `T.fee`. Re-pointing such an entry
of a governing claim passes as a repair; the review queue still lists the claim. Comparing
`dotted(name)` instead is right for the readers built on tree-sitter, whose `canonical`
reads a name through `dotted`, and wrong for Python, whose `_find_symbol` in
`src/irminsul/languages/python_reader.py` splits on `.` alone: `seal.py#Seal::check` would
be held while it never resolves, and correcting it would be reported. Either Python reads
`::` as the other readers do, which changes what resolves and is the owner's call, or a
reading says how it spells a name, which adds to the language interface.

### `an-evidence-entry-is-split-and-compared-in-more-than-one-place`

`src/irminsul/evidence.py` is where the claim check, the review queue and the seals ask
what an evidence entry names. Two readers of pins do not ask there: `repin_claims` and
`_stale_evidence` in `src/irminsul/anchors.py` each split an entry, locate its file and
hash it through `split_part` and `file_pin`, because `Entry` holds no hash for a whole
file, which the check avoids computing for a file with no pin. And the evidence of a claim
at the two ends of a change is read twice: by `_rewritten_governing_claims` in
`src/irminsul/checks/diff_integrity.py` from raw frontmatter, for the seal, and by
`EvidenceReader.rewritten` for the review queue. One reader of each would be one place to
change the grammar of an entry.

### `context-after-edit-below-a-git-root-cannot-resolve-a-base`

Reported by the reviewer of pull request #31 on 2026-11-28 and not rerun: in a project
that sits below its git root, `irminsul context --after-edit --base-ref <commit>` says the
base ref could not be resolved and asks about nothing, while `irminsul list review
--changed --base-ref <commit>` works there. Main behaves the same.

### `list-review-changed-misses-a-claim-on-a-deleted-or-renamed-file`

`irminsul list review --changed` reaches a claim through the files with a changed line
(`changed_line_numbers` in `src/irminsul/git/changes.py`), and a file the change deleted
or only renamed has none. `irminsul context --after-edit` takes its paths from
`changed_since`, which lists a deleted file under its old path. So a `governs-evidence`
claim citing `src/other.py`, which the change deletes, is asked about by `context
--after-edit` and not queued by `list review --changed`, though one function selects the
claims for both (`claim_reviews_for_paths` in `src/irminsul/context.py`). Run on
2026-11-28 in a scratch repository. A governing claim whose evidence list the change edits
is queued either way, so a re-pointed claim is read; the claim left citing a deleted file is
what is missed, and `claim-provenance/evidence-path-missing` reports that one.

### `a-printed-command-is-quoted-by-two-rules`

Three commands are printed to be run as they stand, and two rules spell their words. The
`--re-pin` that `claim-provenance/evidence-drift` and `claim-anchor` suggest is built by
`shell_word` (`src/irminsul/anchors.py`): a word is bare where it is plain, `path#part`
included, in double quotes otherwise, and spelled by `shlex.quote` where double quotes
would expand something or end early, which is single quotes, or the POSIX spelling of an
apostrophe where the word holds one. The one `anchors --stale` prints (`StalePin.re_pin`,
same file) spells every word with `shlex.quote`.

On 2026-11-28, 33 words were printed by `shell_word` and read back by a script that prints
its arguments, through Git Bash, PowerShell 7.6, Windows PowerShell 5.1 and, for the 30
words that are ASCII, a `cmd.exe` batch file:

- Git Bash read all 33.
- PowerShell 7.6 read 30. The two words that hold an apostrophe beside a `$` or a double
  quote, which get the POSIX spelling, arrived as three arguments each, and it dropped
  `"--%"`, its stop-parsing token, in whose place it passes one empty argument where the
  word is unquoted.
- Windows PowerShell 5.1 read 27. Beyond those three it passed
  `'src/conf.toml#tool."a.b"'` on without its double quotes, ended the single-quoted `a b\`
  with a double quote in place of the backslash, and dropped the empty word `""`.
- `cmd.exe` read 19 of 30: every bare and double-quoted word but the three that hold a `%`
  (`"100%"` arrived as `100`, `"%x"` as `x`, `"--%"` as `--`), and none of the eight spelled
  by `shlex.quote`, whose single quotes it passes on.

What that leaves:

- `shlex.quote`, the rule of `--stale`, writes `it's` as `'it'"'"'s'`, three arguments in
  both PowerShells, and single-quotes every `path#symbol`, which `cmd.exe` passes on with
  its quotes. So a `--stale` row for an anchor does not run in `cmd.exe`, nor one for a doc
  or a claim id with an apostrophe in PowerShell.
- For a word with an apostrophe beside what double quotes expand, `shell_word` builds no
  spelling PowerShell reads, and with a curly apostrophe its spelling, `'it’s $x'`, is a
  parse error in both PowerShells, run the same day. One exists where the word starts with
  a plain character: the plain start bare, each apostrophe in double quotes, and the rest in
  single quotes, as in `it"'"'s $x'`. The reviewer of pull request #30 read six such words,
  four with a straight apostrophe and two with a curly one, back whole through Git Bash and
  both PowerShells.
- No spelling of a key with a quoted segment was found that Windows PowerShell 5.1 and the
  others all read; the same reviewer tried five.
- Git Bash rewrites a word that starts with `/` as a Windows path, quoted or not: `/x`
  arrived as `X:/` in that reviewer's run. An evidence entry that starts with one is a
  finding of its own, `evidence-not-repo-relative` or, on Windows, `evidence-path-missing`.

Not run: zsh, and `cmd.exe` with the three words that are not ASCII. By zsh's documentation
it expands no pattern inside double quotes, and with `EXTENDED_GLOB`, off by default, it
reads a bare `path#part` as a pattern.

One rule for the three commands is the owner's call, since it changes what `anchors --stale`
prints for every anchor: `shell_word` as it is, with the misreadings above; or double quotes
for every word they can hold, the plain ones included, which by its documentation also
serves zsh with `EXTENDED_GLOB` and changes every suggestion printed today.

### `two-contract-sentences-say-more-than-their-code`

Found on 2026-11-29 by re-reading each claim the migration of `claim-evidence-names-a-part`
names. Both claims govern their evidence, so a reader decides which side is wrong.

- `cross-repo-debt-is-pinned` in `docs/components/adoption-record.md` says every entry from
  another repository is checked against its pinned revision "on every run".
  `AdoptionRecordPass.run` in `src/irminsul/checks/adoption_record.py` returns nothing when
  no selected check declares `CheckFlag.consults_adoption_record`, as under `--only links`,
  and its docstring says so: "or none when no ownership rule consults it". Either the
  sentence says every run that makes an ownership check, or the pass verifies whatever is
  selected.
- `checks-are-deterministic` in `docs/foundation/enforcement.md` says every check reaches
  its verdict "by deterministic computation over the graph, the filesystem, and git".
  `external-links` reads the network through `httpx` in
  `src/irminsul/checks/external_links.py` where a project turns it on, and declares
  `CheckFlag.uses_network`; its codes are of class `time`. This repository lists it and
  sets `[checks.external_links] enabled = false`, so it reads no network here. The sentence
  says every check and names no network.

### `a-narrowed-claim-can-leave-out-code-and-nothing-says-so`

Found on 2026-11-29 by the same migration. An evidence entry that names one function is
asked about when that function changes and at no other time, so a list of functions that
leaves out one the sentence rests on asks about less, and no check, command or doc says
so. Two reviews each changed code a governing claim's sentence rests on and saw no claim
asked: for `adoption-is-not-a-mode`, which says no check is disabled while a record exists,
`TestOwnershipCheck.run` in `src/irminsul/checks/owned_tests.py` was made to return nothing
when one exists, and the claim cited `TestOwnershipCheck._unowned` beside it. The RFC names
the risk under Cost and risk in detail; nothing a reader meets while choosing a part does.
`docs/components/frontmatter.md` gives the grammar of `path#part` and
`docs/guides/agent-protocol.md` does not speak of evidence. Proposed: a sentence where the
grammar is given, to name a part where the sentence is about one named thing, a command, a
key or a section, and to cite the file where what keeps the sentence is spread through it;
and, a larger step for an RFC, a listing of the functions in the same file that a cited
function calls and no entry names. A part is hashed over its own text, so a change to a
function it calls asks nothing: `check` in `src/irminsul/cli.py` calls `_load_repo`, and a
change there asks no claim that cites `cli.py#check`.

The same hole exists between files and is older than parts. `fix-remediation-available`
in `docs/foundation/enforcement.md` says an edit that rewrites load-bearing content waits
for `--confirm`, which rests on `requires_confirm=True` where a check builds such a fix, in
`supersession.py`, `glossary.py`, `inventory_drift.py` and `rfc_follow_through.py` under
`src/irminsul/checks/`, and none of them is its evidence. `adoption-is-not-a-mode` says no
check is enabled when a record empties, which rests on how `DocGraph` in
`src/irminsul/docgraph.py` loads a record, and that file is not its evidence either.
`hints-advise` says a run fails on a hint only when the invocation opts in, and
`context_report_should_fail` in `src/irminsul/context.py`, which decides the exit of
`irminsul context`, was not its evidence until 2026-12-09. `adoption-record-only-shrinks` in
`docs/components/adoption-record.md` says a record never gains an entry, which rests also
on `pass_findings` in `src/irminsul/checks/pipeline.py`, which runs the pass whatever
`checks.enabled` lists, and on the trailer step in
`src/irminsul/checks/acknowledgement.py`, which accepts only a code that declares
`trailer`; neither is its evidence, before or after the seal got modules of its own.

Since 2026-12-08 the three adoption-record claims cite
`src/irminsul/checks/diff_integrity.py#DiffIntegrityPass`, and the class reaches the seal
through three names its module imports: `adoption_seal`, `joined` and `read_change`. A line
of that module that bound one of them to something else would ask none of the claims,
since the class's own text would not change: the review of that move planted one, and
only `baseline-only-shrinks` was asked.
`test_the_pass_reaches_the_seal_through_the_modules_own_names` in
`tests/test_adoption_validation_contract.py` fails on it since. What neither a test nor a
claim holds: `_base_config_and_baseline` in that module runs before the seal on the same
`JudgedChange`, whose `sides.renames` is a `dict` and whose `config` is a model that can be
assigned to, so a line there that changed either would change what the seal reads.

Since 2026-12-09 `baseline-only-shrinks` is such a case, left open by choice. It cites six parts of
`src/irminsul/checks/diff_integrity.py` and not the tables `_CLASSES` and `_ANSWERS`, which
hold one row each for `diff-integrity/baseline-grew` among the rows of the pass's other
codes. A table can be cited whole and a row cannot. Run that day in a scratch worktree:
with the code made a hint in `_CLASSES`, and again with its row of `_ANSWERS` changed from
a trailer to a fix, `irminsul check` reported nothing and `irminsul list review --changed`
listed no item, though the claim's sentence says a baseline that grew fails unless a
trailer names the baseline file. The review of that change ran both edits under `--diff`,
which reported `co-change/unreflected-change` on `docs/components/checks.md`, the doc that
owns the file: a question about that doc, not about the claim. The price of citing the
tables, over the 9 of the last 80 non-merge commits of `main` at `53b9e0a` that changed the file: the
whole file asked the claim 9 times, the six parts 2 times, and the six parts with the two
tables 6 times.

### `context-after-edit-reads-one-change-through-two-sides`

`context --after-edit` builds a `Sides` of its own for the claim reviews (`_sides` in
`src/irminsul/context.py`), with the merge base and head of the change the graph judges.
`read_change` in `src/irminsul/checks/judged_change.py`, which `diff-integrity` calls, builds
another with the same two ends. `Sides.renames` is cached on each one, so the two do not
share it. A review on 2026-12-09 counted the calls of `renamed_paths` for a change that
touched a doc holding a `governs-evidence` claim: two under `context --after-edit`, which
were two runs of git for uncommitted work and one with `--committed-only`, where
`GitReader` caches the answer, and one under `check --diff`. One `Sides` held with the
change range would serve both.

### `new-dependency-reads-a-moved-import-as-new`

Found on 2026-12-08 while moving the adoption record's seal into
`src/irminsul/checks/adoption_seal.py`. `run_new_dependency` in
`src/irminsul/checks/new_dependency.py` compares each changed file's imports with that
file's own at the merge base, so a new file has no earlier imports and every edge it holds
is new, one its doc already had among them. `from irminsul import source_map` moved with
the functions that use it, from a file of `docs/components/checks.md` to a new file of the
same doc, and the pass reported a new import of `cli`, the owner of
`src/irminsul/__init__.py`. The code declares `fix`, and here the import could be written
as names from `irminsul.source_map`; a moved import with one spelling would have had no
true answer, since `checks` does not depend on `cli` and nothing was added. Comparing per
doc would close it: an edge one of the doc's changed files held at the merge base is not
new. Whether a renamed file is read as new the same way has not been checked.

### `a-pass-may-declare-a-code-of-another-source`

Found the same day by the review of the seal's move. `_classes` and `_answers` in
`src/irminsul/checks/pipeline.py` merge every finding source's table with `update`, so a
source that declared another's code would replace its class or its answer in silence.
`test_every_code_has_an_explanation` in `tests/test_finding_codes.py` holds a code to its
own check's prefix for the checks in `REGISTRY` and not for the passes. Within
`diff-integrity`, `joined` in `src/irminsul/checks/judged_change.py` refuses a code two of
its seals declare. Holding every finding source to its prefix would close the rest.

### `which-tests-have-an-owner-is-worked-out-in-four-places`

Found on 2026-11-29 while measuring the adoption record's functions. Whether an
`owns_tests:` entry gives a test file an owner is decided by three conditions, an exact
path, `governed_as_test`, and a file that is walked or exists, in `TestOwnershipCheck.run`
in `src/irminsul/checks/owned_tests.py` and again in `_owned_now` in
`src/irminsul/checks/adoption_seal.py`, whose comment says why it repeats them.
`_owned_at_ref` in the same file applies the first two to the docs of another commit and
says it is "Validated exactly as `_owned_now` validates it", without the third.
`unowned_managed_files` in `src/irminsul/adoption.py` applies the first alone and asks
`governed_as_test` of each walked file. `_owned_at_ref`'s result is used once, in
`_adoption_seal`, intersected with the files present now, which puts the third condition
back for every file but one missing at the base and present now. Whether the difference in
`unowned_managed_files` is meant has not been checked. One function that takes the entries
and returns the owned files would serve the four.

A research agent ran the four over a fixture of test-shaped files on 2026-12-09, and its
output was read. Two differences showed. The one about a test beside the code is
researched again below the list; the other:

- **An entry written `./tests/test_x.py`, or with a backslash.** Run on Windows, the test
  was reported as `test-ownership/unowned-test` and no finding named the entry, where a
  pattern or a directory in its place is reported as `test-ownership/inexact-ownership`. A
  review read in the code that a backslash entry is `test-ownership/not-a-test` on Linux
  and macOS, which names it; that was not run.

**A test file beside the code that a doc claims with `describes:`.** Researched on
2026-12-10 and re-run on a repository with `src/*.py` claimed by one doc, and
`src/test_widget.py` and `tests/test_root.py` held by the adoption record with no
`owns_tests:` entry. The check, the record, the ranker and the seal answer differently
for `src/test_widget.py`. `TestOwnershipCheck.run` builds its
owners from `owns_tests:` alone (`src/irminsul/checks/owned_tests.py:124`), so the file is
unowned: the warning `test-ownership/ungoverned-test-file` (`owned_tests.py:242`), or, with no
adoption record holding it, `unowned-test` where a sibling test is already owned. `unowned_managed_files` holds a test
by `owns_tests:` alone (`src/irminsul/adoption.py:1133`), so `adoption update` keeps it in
the record. `Ranker._maintainer` reads `owns_tests:` alone
(`src/irminsul/ranked_tests.py:247`). The adoption seal starts from every claim,
`owned = set(graph.claims)` in `_owned_now` (`src/irminsul/checks/adoption_seal.py:668`),
and `_owned_at_ref` adds `owners(describes, displays)` to the exact entries
(`adoption_seal.py:754`), so for the seal the file is owned: `check --diff` on a change that
edits both recorded files is `diff-integrity/adoption-debt-touched` for `tests/test_root.py`
and not for `src/test_widget.py`. `co-change` counts the `describes:` claim too: an edit
to `src/test_widget.py` raises `co-change/unreflected-change` on the doc that claims
`src/*.py`.

No doc decides it. The decision record
`docs/decisions/docs-are-atoms-in-six-layers-and-code-has-one-owner.md` (line 134), says
every managed file it does not name is reportable "apart from the skip list and files
governed as tests"; `docs/components/frontmatter.md` (line 39) calls `owns_tests:`
"maintenance ownership of a test implementation file ... enforced by `test-ownership`"; the
suggestion of `adoption-debt-touched` says `describes:` "(or `owns_tests:` for a test)"
(`adoption_seal.py:106`). In the code, the docstring of `unowned_managed_files` says "a
test answers to `owns_tests:` and ordinary source to `describes:`" (`adoption.py:1104`),
and the `ungoverned-test-file` message the run printed says the file "is exempt from
describes ownership because its name reads as a test" (`owned_tests.py:266`). Those
point to `owns_tests:` alone, and the suggestion at
`adoption_seal.py:653` to add the file to a doc's `describes:` would then send a test's
author wrong. `docs/components/adoption-record.md` (line 122), "every managed file with no
owning document today", reads either way. Neither this repository nor any fixture under
`tests/fixtures/repos` holds such a file (swept 2026-12-10: 38 loaded repositories, none
with a test-shaped file that `describes:` claims and no `owns_tests:` entry names), so
either answer changes nothing here.

Two answers. A `describes:` claim owns a test everywhere: the check, the record and the
ranker change. Or only `owns_tests:` owns a test everywhere: the seal changes. Either
decides what `test-ownership`, the adoption record and the seal report, so it is the
owner's call.

Two more places read the same entries. `Ranker._maintainer` in
`src/irminsul/ranked_tests.py` names, for a test, the first doc by path whose entry is that
string, and asks neither whether the file is governed as a test nor whether it exists.
`_declared_test_routes` in `src/irminsul/context.py` answers another question, which docs
to read when a test changes, and matches a pattern or a directory on purpose. Which doc is
answerable for a test file is the question the four share, and `_maintainer` asks it too.

### `a-docs-frontmatter-is-read-from-text-by-three-functions`

Found the same day. `read_frontmatter` in `src/irminsul/frontmatter.py` reads a doc's
frontmatter from its text and raises on a block it cannot use. `frontmatter_of` in
`src/irminsul/checks/judged_change.py` and `_frontmatter` in
`src/irminsul/ownership_moves.py` each read it again for a doc at another commit, with
`split_frontmatter` and a `YAML(typ="safe")` loader of their own where `read_frontmatter`
uses `safe_yaml()`, and return nothing on any error. So the frontmatter of a doc at the
base of a change is read by another loader than the one that reads it at the head. Where
`ruamel.yaml.clib` is not installed, as in the environment `uv.lock` builds, the two are
one loader, and `no`, `yes`, `0123`, `0o17`, `1:30`, `1e3`, a date, `~` and a duplicate key
load alike through both; with it installed, not checked. A form of `read_frontmatter` that
returns nothing where it would raise would serve both.

What the silence costs was run on 2026-12-09 by a research agent, and its output was read.
A doc at the head of a change whose block did not parse was reported as
`frontmatter/parse-error` in each shape run, so the silence showed at the base. An accepted
decision record whose block did not parse at the base, repaired in the commit that also
rewrote its `## Decision`, got no `diff-integrity/decision-rewritten`. Four shapes were
run: bad YAML, a byte order mark, a blank first line and a block that never closes. The
control, a block that parses, got the finding. The base of each of the four failed
`frontmatter/parse-error` in a plain run, so the case arises where that finding was merged
anyway, for example under a baseline that holds it or a gate that does not run the check.

### `list-undocumented-json-writes-warning-for-each-file`

`irminsul list undocumented --all --format json` writes `"check": "uniqueness"` and
`"severity": "warning"` on each file, a literal in `src/irminsul/listing/command.py`;
without `--all` the command prints the check's own findings. The code `check` reports such
a file under, `uniqueness/undocumented-file`, is certain, so where `check` reports the file
it is an error: it reports none the adoption record holds and, with no record, none outside
a covered directory. Reading the level from the code, or dropping the key, changes a
command's JSON, so it waits for the owner.

### `declared-dependencies-form-a-cycle-and-nothing-says-whether-that-matters`

A research agent counted on 2026-12-09, at commit `7542927`, 21 component docs with 105
declared `depends_on` edges, eleven of the components in one cycle, and no cycle among
module-level imports of the source files. A review counted the docs, the edges and the
cycle again at that commit and got the same three numbers; the imports were not checked
again. A search of
`src/irminsul` that day found the field, and the inbound index built from it, read by
`import-deps`, `new-dependency`, `doc-refs`, `orphans`, `uniqueness`, the `context` packet
and `refs`, each one edge at a time. The decision record
`finding-classes-decide-what-blocks` says what the two readers of imports report: a
`depends_on` entry no import backs, and an import edge a change adds. The module docstring
of `src/irminsul/checks/new_dependency.py` says why no check declares a forbidden edge: a
prohibition written before its first exception invites a hidden dependency in place of an
honest one. A search of `docs/` outside the RFCs for "forbid" and "prohibit" that day found
that reason in no doc. A rule against a cycle would be such a prohibition. Whether a cycle
among declared dependencies is worth showing anywhere is the owner's call.

### `the-base-of-a-change-is-resolved-by-three-rules`

Three functions decide where a change starts, and they answer the same input differently.
`resolve_base` in `src/irminsul/change/report.py` serves `irminsul change status`, `change
verify` and `context --after-edit`; `resolve_change_range` in
`src/irminsul/checks/change_range.py` serves `check --diff`; the body of `list_review` in
`src/irminsul/cli.py` serves `list review`. Found on 2026-12-10 by runs on throwaway
repositories, each difference read in the code afterwards:

- **A base named by the environment.** With no `--base-ref`, `resolve_base` reads
  `IRMINSUL_BASE_REF`, then `GITHUB_BASE_REF`. `list review` reads neither and compares
  with `HEAD`, so in CI `context --after-edit` and `list review --changed` run without a
  flag judge different changes. `AGENTS.md` tells an agent to give both `--base-ref`.
- **A base that has no merge base with `HEAD`.** `list_review` computes `merge_base(...)
  or base_ref`, so it hands git the value as written and lists the difference from it with
  exit 0, under a header that still says "the merge base of". That is so for a commit that
  shares no history with `HEAD`, as in a shallow clone whose fetched base holds none of the
  branch's commits, for a tree, and for a range such as `HEAD~1..HEAD`, which git refuses
  only under `--committed-only`. For each of the three `resolve_base` answers `unknown`
  and `check --diff` exits with an error. A value that begins with a dash
  is not among these cases: `changed_line_numbers` refuses it before git runs.
  `docs/components/new-list-regen.md` says the list compares with the merge base and does
  not name the fallback.
- **An empty value.** `check --diff ""` exits 2 with "--diff was given an empty value";
  `list review --base-ref ""` compares with `HEAD` and exits 0.
- **A repository with no commit.** `resolve_base` lists the working tree's files; `list
  review --changed` lists nothing.

A base the repository holds no object for was a fifth: `list review` printed git's `fatal:`
line alone, and now adds the repair `check --diff` names. One function for the three would change
what `list review` reports or its exit code in the cases above, so it waits for the owner.

### `an-import-on-a-cycle-through-function-level-imports-may-stay-in-a-function`

`tests/test_import_structure.py` lets an import stay inside a function when a module it
loads leads back to its own module, through imports at the top or inside functions. 18 of
the 70 imports it keeps for that reason (counted at `ed4f3b3`) are on a cycle only through
other function-level imports and load nothing that start-up or their own module does not
load already, so each could move to the top alone without closing a cycle, for example
`checks/change_range.py:58` and `code_references.py:169`; two of them,
`checks/adoption_record.py:84` and `checks/pipeline.py:401`, are kept in place by tests
that replace a name. Which of the 70 can move together depends on the order: 45 is the
smallest set found that must stay inside functions, the best of 40,000 random orders at
`2e40c48` and of 2,000 at `b05e2af`, and no proven minimum. The three moves of code between modules
measured with it, which would shorten that set, were not built, by the owner's choice on
2026-12-10. Tightening the rule changes what the test holds, so it is the owner's call.

### `the-abort-of-change-finalize-is-held-by-no-test`

`change_finalize` in `src/irminsul/cli.py` applies the fixes to an RFC's component docs
before the fixes to the RFC itself, and when one of the first fails it prints `aborted
before the lifecycle transition; rfc_state unchanged` and exits 1, so that an RFC is not
marked implemented over docs the run could not write. The message is in no file under
`tests/` on 2026-12-10, so no test asserts that branch. A test needs a component fix that
fails to apply.

### `a-doc-that-does-not-load-is-still-treated-as-absent-elsewhere`

A file named by path that the graph could not load is said to be not loaded, with the
reason, by the places `docs/components/docgraph.md` lists. A review found the places below,
which still treat a doc the graph could not load as absent. The first three were run on
2026-12-10 on a fixture and the fourth was read in the code. Each change would alter what a
check or a command reports, so they wait for the owner.

- **A reference by id.** A doc whose frontmatter is valid YAML and fails the schema, such
  as a claim with a `pinned:` key and no value, declares an id that `parse_doc` in
  `src/irminsul/frontmatter.py` reads and then drops with the rest of the block. A
  `depends_on` that names it is `doc-refs/unknown-dependency`, and `irminsul anchors --doc
  <id>` says `no doc with id or path <id>`. Keeping the declared id on the parse failure
  would let both give the reason.
- **`orphans` and a folder's `INDEX.md`.** The check collects the folders that hold an
  `INDEX.md` from the loaded docs, so a folder whose `INDEX.md` does not parse counts as
  having none, and a doc beside it that nothing links is `orphans/orphan-doc` with the
  advice to put it in a folder that has one. `phantom-layer` counts a file that failed to
  parse as present. Where `frontmatter` is in `checks.enabled`, the parse error of the
  `INDEX.md` is reported in the same run.
- **The lifecycle queue's kind.** `irminsul list lifecycle --queue` labels a
  `rfc-follow-through/missing-required-update-path` item `create`, from `_KIND_MAP` in
  `src/irminsul/listing/command.py`, also where its reason says the required update is
  not loaded and the work is to repair it.
- **`parent-child` and an `INDEX.md`'s siblings.** The check counts the docs beside an
  `INDEX.md` from the loaded docs, so an `INDEX.md` with a wildcard `describes:` whose
  siblings all fail to load is not `parent-child/wildcard-with-children`.

### `doc-evidence-pins-the-whole-file`

A claim's evidence pin covers a whole file. A claim in state `available` must cite a
user-facing doc, and when that doc is long every edit anywhere in it re-asks the claim:
`component-hierarchy`'s `parent-child-check-available` cites `docs/components/checks.md`
and was re-asked six times on 2026-10-21 and 2026-10-22, and re-pinned four more times on
2026-10-27, for edits to unrelated paragraphs. Code evidence does the same: a one-line
`--help` edit in `src/irminsul/cli.py` re-asked three foundation and architecture claims in
the PR 12a and 12b lanes on 2026-10-28. Re-asking that often trains a reader to re-pin
without reading. Let evidence name a section or a definition and pin only that part; the
accepted RFC `claim-evidence-names-a-part`, resolved into
`code-is-named-in-code-spans-and-bound-by-anchors`, does it: an entry can be written
`path#part` since 2026-11-27, and four of the twelve claims its migration names were
narrowed on 2026-11-29, those whose sentence is about one named thing. The three
adoption-record claims that cited `src/irminsul/checks/diff_integrity.py` cite, since the
RFC's task T13 on 2026-12-08, the seal's own modules, `adoption_seal.py` and
`judged_change.py` in that folder, and `diff_integrity.py#DiffIntegrityPass`.
`baseline-only-shrinks` in `docs/components/baseline.md`, which the migration does not name,
cited that whole file until 2026-12-09, and its pin on it was rewritten by three of the four commits of
pull request #33, on 2026-11-28 and 2026-11-29, for edits to the seals on claims. The
second reset hit it again on 2026-10-29: retargeting one link in `checks.md` re-asked that
claim, and a help-string edit in the `refs` fix re-asked three claims citing `cli.py`. The
dogfood fix lanes the same night re-pinned the three `cli.py` claims once per lane and again at
each rebase, about eight re-reads of three unchanged claims.

On 2026-12-09 seven claims were narrowed. Five cited all of
`src/irminsul/checks/pipeline.py` and cite named parts of it. Of those, `hints-advise` also
cites parts of `cli.py` and `context.py`, `checks-consume-the-graph` parts of `docgraph.py`,
and `record-validity-is-asked-on-every-path` parts of `context.py`. The other two are
`baseline-only-shrinks` and `transition-applies-human-decisions`. The tree went from 38
whole-file entries and 12 on a part to 28 and 78.

Ten whole-file entries on a file of 300 lines or more are left, nine of them on purpose. Four claims say
what no code in a module does or that a list is complete, so a new function is what would
break them and a list of today's functions would not ask about one:

- `context-is-stateless` on `context.py`;
- `adoption-is-not-a-mode` on `adoption.py`, `checks/uniqueness.py` and
  `checks/owned_tests.py`;
- `adoption-record-only-shrinks` on `adoption.py` and `checks/adoption_seal.py`;
- `adopting-obligations-are-complete` on `checks/adoption_seal.py`.

Two more claims were left whole after a cheaper model proposed parts for them:
`cross-repo-debt-is-pinned`, for which it proposed 600 of the 1,419 lines of `adoption.py`
and 74 of the 332 of `checks/uniqueness.py`, and `adoption-exception-does-not-return`, 467
of the 756 of `checks/adoption_seal.py`. The lists for `adoption.py` and
`checks/adoption_seal.py` are 42% and 62% of the file, which was judged too much to be
worth a list that has to be kept complete. The entry on `checks/uniqueness.py` was left
whole with the claim's other entry, for no reason of its own, and narrowing it is open. The
proposed lists were not checked against the code.

`record-validity-is-asked-on-every-path` keeps `mcp_server.py` whole. Its sentence is about
every path that reaches a verdict, an MCP tool can be one, and a tool is registered as a
nested function of `create_server`. None of the last 80 commits of `main` had changed that
file, so a list of parts spared no re-read. Its entries for
`pipeline.py` and `context.py` cite parts, so a new function in either that reached a
verdict need not ask it: it does when a cited part or `mcp_server.py` calls it, and not
when only uncited code does, such as `check` in `cli.py`. Of the two tests its paragraph is anchored to, one drives four
entry points through the passes, and the other names a module that reads the check registry
or calls a check's `run` itself.

A review of the narrowing on 2026-12-09 edited code that the lists of four claims had left
out, and each time the claim went unasked:

- `certain-findings-block` had left out `_answers`, `_FIX` and `answer_of`, which decide
  what an ignore comment or a trailer may answer. They are cited. A script that follows
  calls inside one file had printed them as reached through `_with_answer`, which adds a
  clause to a suggestion, and they were set aside with it. What ties them to the sentence
  is their use in `checks/ignore_comments.py` and `checks/acknowledgement.py`, and the
  script does not follow a call into another file. `_with_answer` itself stays uncited,
  though `finish` returns what it returns: the review made it lower every finding with no
  answer clause to an info, and no claim was asked.
- `checks-are-deterministic` had left out `finding_sources`, `_classes` and `class_of`,
  which read a code's class. They are cited.
- `record-validity-is-asked-on-every-path` had cited four functions of `mcp_server.py` and
  left out the `check` tool its paragraph names. That file is whole again.
- `baseline-only-shrinks` leaves out two tables of `checks/diff_integrity.py`, and still
  does: `a-narrowed-claim-can-leave-out-code-and-nothing-says-so` gives the cost.

### `confirm-applies-every-held-fix`

`irminsul fix --confirm` applies every held fix at once. An agent confirming the one fix its
change needed also wrote 60 glossary links into 40 files, stable decision records among them,
and had to restore `docs` and redo its edits (PR 10c lane, 2026-10-28). On 2026-11-25 a clean
tree holds 33 such fixes, every one a glossary link for an info finding; since 2026-12-09,
when the terms were linked, it holds the six of `the-glossary-fix-waits-in-six-places`.
Let `--confirm` leave info-level fixes alone unless `--only` names their check, or apply
only the fixes in the files the change touched. The other half of this entry, the held fixes printed one line each, was
closed on 2026-10-31: `fix` prints one summary line and `--dry-run --confirm` lists them.

### `review-binds-common-words`

`irminsul list review --changed` binds a code span that holds an ordinary word to the one
definition that shares it: `main` binds to `cli.main` (`src/irminsul/cli.py:169`), and
`path` and `status` to frontmatter fields (`CodeResolver.resolve`,
`src/irminsul/code_references.py:171`). Plain prose binds too, wherever a word is a
distinctive identity (`_DISTINCTIVE_RE`, `:27`; `resolve_prose`, `:87`): a flag mentioned
in another program's command binds to ours, so `pipx install --force irminsul` in a sentence
bound to `init`'s own `--force` (`src/irminsul/cli.py:295`; PR 12b lane, 2026-10-28). A
change to CI and its docs queued 87 items, most of them for such words (PR 11 lane,
2026-10-28). A queue that long is skimmed, not read. Bind prose only to names that are
unambiguous in the repository, and not to a flag that follows another program's name;
leave plain words to code spans that name them.

A name with two definitions binds to one without saying so: in a component doc about the
store, `add` bound to the CLI command `add`, not `Ledger.add`, so the queue sent a reader to the
wrong function for four sentences, and a dotted span resolves by its last segment
(`UnmatchedPath.recorded_debt` bound to `adoption.recorded_debt`) with no `unbound-name` raised
(dogfood, 2026-10-29). Show every candidate a name could bind to, or bind none.

### `a-name-two-files-define-pairs-with-nothing`

`CodeResolver.resolve` (`src/irminsul/code_references.py`) pairs a span with a function or class
only when one definition in the source has that name, so a bare name that two definitions share
pairs with neither, in the queue with a change and without one. `parse` is a function of
`src/irminsul/checks/acknowledgement.py` and a method of `PythonModule` in
`src/irminsul/inventory/base.py`. The sentence of `docs/components/checks.md:125` that says what
`parse` reads was therefore not asked about for `parse` when the pull request `dde68e0..ffa39b4`
changed what `parse` takes for a reason; `list review --changed` queued it only because the same
sentence names `acknowledge`, which the pull request also touched (measured on 2026-11-26). A
span in a doc that owns one of the defining files could pair with that file's definition; which
definition a name means elsewhere is `review-binds-common-words`.

### `first-review-after-init-queues-the-scaffold`

The first review after `irminsul init` in a brownfield repository listed 113 sentences, most of
them the managed `AGENTS.md` block and the scaffolded guides, which equal their templates; the
one wrong sentence in the existing docs sat at the bottom (dogfood adoption, 2026-10-29). Those
were `list review --changed` then; since 2026-11-26 they are `edited` items of
`list review --written`, which the `derive-facts` Decision has list each sentence the change
added, so the list keeps them. The plain output could fold text equal to an `init` template into
one line per file, with JSON unchanged.

### `a-seeded-scaffold-starts-with-two-hollow-layer-warnings`

`irminsul init` writes a draft `INDEX.md` for the components layer and for the RFC layer and
no doc under either (`src/irminsul/init/scaffolds/docs/components/INDEX.md.j2` and
`src/irminsul/init/scaffolds/docs/rfcs/INDEX.md.j2`), so a seeded scaffold prints two
`phantom-layer/hollow-layer` warnings, which `tests/test_seed.py` holds. They fail no run. The
RFC layer's stays on every pull request until the adopter's first RFC, and its suggestion is
"add content docs or remove the directory from the nav", for a layer the scaffold itself
made. Before 2026-12-09 these were two info lines of the retired
`phantom-layer/layer-under-construction`.

A repair in the scaffold, not built: `init` writes no INDEX for a layer it leaves empty, and
`irminsul new` writes it with the layer's first doc. Its known cost, measured on a fresh
scaffold on 2026-12-09: a first component written by hand that no doc links to is
`orphans/orphan-doc`, an error, once `docs/components/INDEX.md` is gone, and is not with the
scaffolded INDEX beside it; and the two rows of the scaffolded `docs/README.md` that link
those INDEX files (`src/irminsul/init/scaffolds/docs/README.md.j2`) are `links/broken-link`
until the template stops linking them. The owner asked on 2026-12-09 for this as the next
work after the change that retired the old code.

### `review-items-carry-no-excerpt`

A review item names the code it binds by `path:line` only, so every item is a file to open: the
dogfood adoption agent opened `cli.py` to judge the usage guide's "groups by week" (2026-10-29).
A few lines of the bound definition, under a flag or in JSON, would let a reader judge most items
in place.

### `stdlib-names-read-as-unbound`

A language's builtins are bound to the language since 2026-10-29, but a standard-library or
third-party name in a code span, such as `date.fromisoformat` or `monkeypatch.setenv`, is still
`unbound-name` with "bind it with an anchor", though nothing in the repository can define it
(dogfood feature lane). Treat a dotted name whose head is importable from the standard library or
a declared dependency as bound outside the repository.

### `a-mention-pattern-hides-its-kinds-bare-identities`

`CodeResolver.resolve` (`src/irminsul/code_references.py`) matches a configured surface kind by
exactly its identity only when the kind has no mention pattern: a kind with one is matched by
its pattern alone (`if kind in self.mentions: continue`), though the method's docstring says
any other configured kind is found by exactly its identity. This repository's
`[[surface.rules]]` entry for `config-keys` gives a `mention_pattern` that reads the last
segments of a dotted key, so `paths.docs_root` resolves while a bare `mention_pattern` or
`require_tests`, which `irminsul surface config-keys` lists, resolves to nothing:
`list review --written` marks a sentence naming one `unbound-name`, and `anchors --suggest`
lists it with the field of that name as a candidate (both run on 2026-11-26, after a dogfood
agent reported the first). Matching the bare identity as well changes what `code-references`,
the review queue and `context`'s `named_by` resolve, which the Decision of
`surface-rules-and-language-profiles-are-data` decides ("A kind resolves to its mention
pattern"), so it is the owner's call; a mention pattern that matched every bare key would read
every lowercase word of a doc as one. `defined-means-two-things` is the same symptom for a
module-level assignment.

### `co-change-asks-a-doc-that-states-no-rule-for-the-change`

`co-change/unreflected-change` warns on a component doc whenever source it describes changes and
the doc does not (`run_co_change`, `src/irminsul/checks/co_change.py`), whatever the change
was. Adding one option to a command in `src/irminsul/cli.py` warns on `docs/components/cli.md`,
which states no rule per option and sends a reader to `--help` for what a command takes, so the
only honest answer is a trailer that says so (a dogfood agent, 2026-11-26). On main that day, 14
commits carry a `co-change` trailer for `docs/components/cli.md` and 9 for
`docs/components/mcp-server.md`, most of them saying that the doc states nothing about what the
change touched, often a help string; a reader who writes that a fourteenth time is learning to
sign without reading. Asking only a doc that names, anchors or
claims what changed would change what the check reports and what the Decision of
`a-change-is-judged-from-its-merge-base-to-the-working-tree` says it asks for; the owner
deferred tightening `co-change` on 2026-11-26 until another change is measured.
`connected-doc-hides-unconnected-sections` is the opposite gap: one edit anywhere in the doc
answers the warning.

### `queue-is-unranked`

A feature that adds docs queues every sentence of them: 85 items for the dogfood budget feature,
about 70 of them the agent's own new sentences, with the claims whose evidence changed under a
doc nobody edited mixed in (2026-10-29). Group the plain output by marker, the items the change
did not write first.

### `change-queue-asks-through-functions-and-classes-alone`

Since 2026-11-26 `list review --changed` queues each sentence whose code span names a
function or class the change touched, marked `names-changed-code` (`_sentences_naming_changed_code`,
`src/irminsul/listing/review.py`), and pairs nothing else with a change (`ChangePairing`,
`src/irminsul/listing/changed_code.py`). That is the owner's decision of that day in the RFC
`a-change-re-asks-the-sentences-that-name-its-code`, taken after a first build that paired every
kind of name took the queue of the pull request `dde68e0..ffa39b4` from 48 items to 214. Run
that day with the rule as it stands over the same four ranges, the queue went from 0 to 0 items
for commit `460c44c`, from 26 to 27 for commit `9759e15`, from 48 to 51 for the pull request and
from 108 to 109 for `ffa39b4..55ab870`; 0, 6, 4 and 12 of them carry the marker, 17 of those 22
on a sentence the change itself wrote. Five items are about a sentence the change did not
write. One was worth the re-read: the sentence of `docs/components/checks.md` that names
`trailer_for`, queued by the pull request, which had also put that trailer in the JSON the
sentence leaves out; the one beside it, naming `acknowledge`, was still true. The other three are one sentence,
`docs/components/mcp-server.md:46`, which says what `create_server` records when it runs and was
queued by three of the four changes, each time because the change reworded the description of
a tool: every MCP tool is a function nested in `create_server` (`src/irminsul/mcp_server.py`),
so an edit to any of them changes that function's own lines, which is how the Decision of
`derive-facts-and-leave-meaning-to-the-reader` judges touched. Counting a function as touched
only by its lines outside the functions nested in it would drop those three; it changes what a
function's own lines are in that Decision, so it is the owner's call.

What the rule leaves out on purpose: a sentence that names only a command, an option, an
environment variable or a file is not asked about when the behaviour behind the name changes,
unless its doc owns the code or anchors the test that asserts it. The RFC leaves open pairing a
sentence with the part of a file it names, once `claim-evidence-names-a-part` gives the finders.
`460c44c` still prints "0 items", because no sentence names the functions it changed in a code
span, which is `connected-doc-hides-unconnected-sections`.

The measurement of 2026-11-25 that the entries beside this one cite: run with that day's code
over the three pull requests merged on 2026-10-30 and 2026-10-31 (heads `89772e4`, `dde68e0`,
`ffa39b4`) and two single commits, the queue held 189 items: 99 sentences the change itself
wrote, 29 summaries of docs whose body changed, 20 claims whose evidence file changed in a part
they do not rest on, 19 removed sentences, 8 with a wrong reference, and 14 worth the re-read. A
few of the 19 were list items a deletion had only renumbered, which are no longer queued. Eight
sentences those pull requests made false and did not edit were in no queue; four of the eight
name no code, which is `connected-doc-hides-unconnected-sections`. The owner's direction on
2026-11-25 is that this queue asks only about what the change did not write and may have made
stale, and leaves the sentences the change wrote to its reviewer; the accepted RFC
`the-change-queue-asks-about-what-the-change-did-not-write` carries it out. These counts replace
the ones in `queue-is-unranked`, measured before the fixes of 2026-10-31.

### `stale-summary-asks-after-any-body-edit`

`_stale_summaries` (`src/irminsul/listing/review.py:386`) queues a doc's `summary:` whenever a
body line changed and the summary line did not. In the measurement above, 29 of 30 such items
were summaries the edit could not have affected: "CLI entry point." for
`docs/components/cli.md` was queued by each of three consecutive pull requests. The decision
record says "a rewritten body", and one changed line is not that. Print them as one group that
closes the plain output, or decide what "rewritten" means; the second is a decision.

### `path-packet-pairs-every-code-span`

Since 2026-11-26 `irminsul context <path>` names the docs that name code in the path
(`_named_by`, `src/irminsul/context.py`). To count their sentences, `docs_naming`
(`src/irminsul/listing/review.py`) builds a `CodeResolver`, which extracts every surface and
indexes every function and class of the source, and pairs every code span in the docs, whatever
the path. `irminsul context src/irminsul/cli.py --format json` went from 1.5 to 2.6 seconds that
day, the median of fifteen runs on one machine, and an MCP caller of `context_for_path` waits as
long; building the resolver is 0.9 of the added 1.1 seconds. The JSON went from 26 to 32 KB,
with 50 docs under `named_by`, where a first build that listed each sentence gave 112 KB.
`list review --changed` on the pull request `dde68e0..ffa39b4` went from 2.3 to 3.0 seconds on
the same machine, because it builds a second resolver for the merge base. Not measured: which
surfaces a packet could leave unextracted without changing what a span names. Counting every
name Irminsul resolves to the path, as the owner decided later that day, left the packet for
`cli.py` at 50 docs and took `mcp_server.py` from 1 doc to 27 and `frontmatter.py` from 1 to 27,
through the MCP tools and the frontmatter fields their sentences name.

### `http-route-resolves-from-no-code-span`

`CodeResolver.resolve` (`src/irminsul/code_references.py`) finds an identity of a kind with no
mention pattern only when the span is identifier-shaped, and an HTTP route's identity, such as
`GET /items` from the `fastapi` pack, has a space and a slash. So a sentence that names
`` `GET /items` `` resolves to nothing: `irminsul context` does not count it under `named_by`
for the file that declares the route. With a `[[surface.rules]]` entry for kind `http` that gives a `mention_pattern`, the
same sentence counts (both run on 2026-11-26 in a scratch FastAPI project). A built-in mention
pattern for `http` would make it count everywhere, and would also make `code-references` and
the review queue read routes; that changes what a code span names, so it is a decision.

### `environment-variable-counts-for-one-file`

`EnvVarsExtractor.extract` (`src/irminsul/inventory/env_vars.py:45`) keeps one item for each
variable, from the first file that reads it, so a variable two files read is reported from one
of them. `irminsul context <path>` counts a sentence that names the variable under `named_by`
for that file alone (`docs_naming`, `src/irminsul/listing/review.py`): with `LEDGER_DATE_FORMAT`
read in `dates.py` and in `fees.py` of the `names-changed-code` fixture, the packet for `fees.py`
does not count the usage guide's sentence about it (run on 2026-11-26). `irminsul surface
env-vars` names one file for the same reason. Keep every file that reads a variable, which
changes what the surface prints.

### `lifecycle-queue-shows-no-progress`

`irminsul list lifecycle --queue` prints one line per accepted RFC, each ending "accepted RFC
is not yet implemented": ten lines alike but for the RFC they name on 2026-11-25, for RFCs of 2
tasks and of 27, five of whose tasks had landed. Which tasks are done is readable only from pull request titles, and
the order the RFCs depend on each other in only from their prose. Since 2026-12-09 a
task may carry a checkbox and `change status` prints "N of M tasks done"; the queue
still prints one line per accepted RFC with no count, and
`rfc-follow-through/all-tasks-done` is not among the findings it lists. None of this
repository's accepted RFCs has a box yet, so each reads as not tracked.

### `no-measure-of-recall`

Nothing measures whether a code change that makes a sentence false leads a reader to that
sentence. A pilot on 2026-11-25 seeded 14 such changes into a clone of this tree, the sentence
chosen before the change and the doc left untouched, and ran `check --diff HEAD`,
`list review --changed` and `context --after-edit`. Three were pointed at by sentence, all
through an anchor or a claim. Six were pointed at by doc only, through `co-change`, which a
one-word edit elsewhere in that doc cleared in the two cases tried. Five were not pointed at:
the root `README.md` and `AGENTS.md`, a guide, a decision record whose `governs:` names the
changed function, and a code span in a doc that does not own the file. Every new finding was a
hint, so the gate an adopter is scaffolded with exited 0 in the three cases tried. Fourteen
cases chosen by someone who knew the rules give counts per kind of connection, not a rate. Keep
it as a fixture under `tests/fixtures/repos/` with one case per kind of connection and its
outcome asserted, so recall cannot fall unseen and the code-span cases change when the re-ask
RFC lands; a sampled run on this tree, with each case stored as a sentence and a patch, gives
the number. The owner decided on 2026-11-25 that `init` should scaffold a gate that fails on
hints as well, once every hint has an answer. That reverses the Scope of
`every-warning-hint-has-an-answer`, which keeps the scaffolded default at certain findings
alone, so it needs its own RFC.

### `no-command-lists-the-changes-a-test-misses`

A paragraph anchored to a test is guarded only as far as that test fails when its sentence
becomes false. Seeing it fail once is a written step of the agent protocol
(`docs/guides/agent-protocol.md`, "Tying a sentence to a test") that nothing verifies, and one
failure shows one way of breaking the code. The command the RFC
`a-sentence-about-behaviour-is-anchored-to-the-test-that-asserts` left out (decision 2 of
2026-11-26) would change a function in several small ways, run the tests its paragraphs are
anchored to, and list the changes no test noticed. It runs code, so it is no check, and each
language runs tests its own way. Recorded on 2026-11-26, when that RFC was implemented.

### `init-declares-no-test-roots`

`irminsul init` writes no `paths.test_roots`, and `SourceTree.test_walk`
(`src/irminsul/source_tree.py`) walks nothing without it, so in a freshly initialized
repository `anchors --suggest --doc <doc>` says "no test names it" and "no test file was read"
for a function its test calls, and `context <source file>` prints `tests: -` (both run on
2026-11-26). The agent protocol's step on finding a test now says so and sends the reader to
search the test files. Declaring the roots is the adopter's fix, and it raises
`test-ownership/unowned-test`, an error, for every test file no doc lists in `owns_tests`
(`src/irminsul/checks/owned_tests.py`), so the first declaration turns a passing repository
red. Decide whether `init` detects a test tree and declares it, and how the files in it that
predate adoption are excepted, as the adoption record excepts source files. Found by a review
of the RFC `a-sentence-about-behaviour-is-anchored-to-the-test-that-asserts` on 2026-11-26.

### `context-lists-no-tests-for-an-unowned-source-file`

`irminsul context <source file>` for a file no doc owns answers "no owning doc found", exits 1
and lists no test, even when a file under the declared test roots imports it (run on
2026-11-26): `Ranker.rank` (`src/irminsul/ranked_tests.py`) ranks the tests for an owning doc
(`src/irminsul/context.py`, where it is called once per owner), and an unowned file has none.
The agent protocol sends a sentence that names no code to this packet for its test, and an
undocumented file is where such a sentence is most likely. List the importing tests of an
unowned source file in the packet as well, with the reason each is listed. Found by a review of
the RFC `a-sentence-about-behaviour-is-anchored-to-the-test-that-asserts` on 2026-11-26.

### `suggest-hides-how-many-tests-name-a-definition`

`anchors --suggest --doc <doc>` offers at most three tests for a definition, the first by path
and line (`naming_tests` in `src/irminsul/binding.py`), and neither its plain output nor its
JSON says how many more name it. In this repository 23 tests name `acknowledge` and 14 name
`Finding` (counted on 2026-11-26), so three by path order says little about which assert the
sentence, and a reader cannot tell three from three hundred. Print the count beside the three,
and keep it in each row's JSON. Found by a review of the RFC
`a-sentence-about-behaviour-is-anchored-to-the-test-that-asserts` on 2026-11-26.

### `suggest-json-hides-that-no-test-was-read`

With no `paths.test_roots` declared, `anchors --suggest --doc <doc>` prints "no test file was
read" in its plain output alone (`_suggest_anchors` in `src/irminsul/cli.py`); in the JSON each
row's `tests` is `[]`, the same as for a function no test names, so an agent reading the JSON
cannot tell the two apart. The plain output also prints "no
test names it" under each name when it read no test at all. Found by a review on 2026-11-26.

### `a-file-level-rebinding-still-names-the-definition`

`anchors --suggest --doc` counts a test as naming a function when its body uses a name the
file imported from the defining module and the test does not bind itself. A test file that
imports `late_fee` and then rebinds it at file level, by `def late_fee`, an assignment or a
later import of another `late_fee`, still has its tests offered for the function
(`src/irminsul/binding.py`). Found by a review on 2026-11-26; no test of this repository does
it.

Two imports from the defining module itself are read the wrong way round too.
`_TestReader.file_imports` reads a file's imports from the last line to the first, so after
`from pkg.m import a as x` and `from pkg.m import b as x` a test that calls `x()` is offered
for `a`, where Python has bound `x` to `b` (run on 2026-11-27, on two lines, on one line with
`;`, and across the branches of an `if`, a `try` and a `match`). The order was an accident of
a stack walk and was kept on purpose when the module moved onto the language reader, a change
that was to alter no output. Reading the imports from the first line to the last fixes it; a
strict `xfail` in `tests/test_binding.py` holds the gap until then.

### `python-reader-lists-a-trys-else-before-its-handlers`

Python's reader says its definitions and imports are in source order, and for a `try`
statement they are not: `_statement_bodies` (`src/irminsul/languages/python_reader.py`) yields
the body, the `else`, the `finally` and then the handlers, so with an import on lines 2, 5, 8
and 11 of a `try` with an `except` and an `else`, `imports()` returns lines 2, 8, 11, 5 (run on
2026-11-27). The walk came unchanged from the code in `src/irminsul/anchors.py` that the
reader replaced.
What depends on it today is small: the order in which `anchors --suggest` lists the
definitions no anchor reaches, and which three it keeps, when one name is defined in both a
handler and the `else` of one `try`. Yielding the handlers second makes the docstrings of
`PythonReading.definitions` and `imports` true as the interface states them, and
`docs/components/languages.md` then loses its sentence about it. A strict `xfail` in
`tests/test_languages_python_reader.py` holds the gap until then.

### `a-redefined-class-is-reachable-and-does-not-resolve`

Python's reader answers two questions about a member of a class its file defines twice,
and the answers disagree. With `class A: pass` and then a second `class A:` holding
`def f`, `definitions()` gives `A.f` as `reachable`, while `canonical("A.f")` is None,
because `_find_symbol` descends into the first `A` and `_Walk` into each
(`src/irminsul/languages/python_reader.py`, run on 2026-11-27). So `anchors --suggest`
offers the marker `#A.f`, and pasting it reports `claim-anchor/missing-symbol`. The two
functions disagreed the same way while they lived in `src/irminsul/anchors.py`. One walk
should answer both; Python itself keeps the last `A`.

### `context-parses-every-file-a-reader-reads`

`context <path>` builds a `CodeResolver` to name the docs that name the path's code
(`docs_naming`, `src/irminsul/listing/review.py`), and the resolver's symbol index reads the
definitions of every source file a reader reads (`_symbol_index`,
`src/irminsul/code_references.py`), as `check` does. Measured on 2026-11-27: Python's `ast`
costs about 0.7 s per MB of source and a tree-sitter reader about 0.4 s, so a TypeScript
project of 2,100 files and 19 MB adds about 7 s to every `context` call, the command step 2 of
the loop runs before each edit. An index built for the names a call asks about, reading only
the files whose text holds the name, would cost what the call uses; it changes how a bare name
is found to be unique, so it wants its own measurement of how many names one call asks.

### `two-readers-of-what-typescript-exports`

`TypeScriptExportsExtractor` (`src/irminsul/inventory/exports_ts.py`) finds exports with
regular expressions, and the TypeScript reader finds the same declarations in the syntax tree
(`src/irminsul/languages/queries/typescript.scm`). They disagree: for
`export const a = 1, b = () => 2;` and `export default async function* walk() {}` the
extractor gives `a` and `default`, missing `b` and the name `walk`, while the reader gives
`a`, `b` and `walk` (run on 2026-11-27). The `exports` surface could be derived from the
reader's definitions under an `export`, which the reader does not say today; the record
`surface-rules-and-language-profiles-are-data` keeps surfaces as rules, so merging them is the
owner's call.

Until then a span that names an export is taken for the one definition of that name in
TypeScript or JavaScript (`CodeResolver.resolve`, `src/irminsul/code_references.py`), and
nothing checks that the definition is what the export exports: with
`export { handler as config } from "./impl"` in one file and an unrelated `function config`
in another, the span `config` names the function (by reading, 2026-11-27). The reader reads a
re-export as an import that binds nothing, so the name it exports under is not known to it.

### `a-tree-sitter-pin-hashes-some-layout-and-misses-three-changes`

The canonical text of a TypeScript, Go or Rust definition
(`TreeSitterReading._written`, `src/irminsul/languages/tree_sitter_reader.py`) leaves out
comments, a trailing comma and the tokens a query file marks as layout. A review on
2026-11-27 found both kinds of error by running each case. A formatter's rewrite that
changes a token moves the pin with no change of meaning: prettier's `x => x` to
`(x) => x`, `{'a': 1}` to `{a: 1}`, `'it\'s'` to `"it's"`, `0xAB` to `0xab`, gofmt's
`for ;; {}` to `for {}` and `for ; c; {}` to `for c {}`, and for a pin
on a whole file gofmt's sorting of an import block. And three pairs that differ in meaning
hash alike: in TypeScript `(a?.b).c` and `a?.b.c`, because a parenthesized expression is
written as what it holds (`typescript.scm`) and the parentheses end the optional chain; in
Rust `(a,)` and `(a)`, and `m!(a,)` and `m!(a)`, because `_trailing` drops the comma that
makes a one-element tuple. A parenthesized expression kept where it is the object of a
member, a call or a subscript would close the first, at the cost of a pin that moves when a
formatter removes needless parentheses there; the tuple needs the grammar's node kinds, which
the engine does not know.

### `a-byte-order-mark-stays-in-the-text-a-file-is-read-as`

`unmarked` (`src/irminsul/languages/reader.py`) drops a leading UTF-8 byte order mark for
Python's parser, the surface rules and packs, the exports extractor, Go's `package` clause
and the part finders (`src/irminsul/parts.py`). `SourceReader.text` (`src/irminsul/inventory/base.py`) still returns the mark, so
two things keep it (read on 2026-11-27): the whitespace-collapsed text a pin hashes for a
whole file no reader reads; and the lines the review queue compares, where adding or
removing a mark shows as a change to line 1. Dropping the mark in one helper that
`SourceReader.text` and `SourceAtCommit.text` (`src/irminsul/listing/changed_code.py`),
which reads a git revision, both read through would close those two.
It moves the pin of every marked file no reader reads once, which changes what a pin hashes,
so it is a rule.

Two more keep it and are read on their own. A manifest saved with a mark is misread: a
marked `go.mod` whose first line is `module` gives no module path
(`src/irminsul/languages/manifests.py`), and a marked `package.json`, `pyproject.toml` or
`Cargo.toml` no program names (`src/irminsul/inventory/programs.py`), the first two in a
reviewer's run on 2026-11-27 and the TOML files because `tomllib` rejects the mark; whether
`go`, `npm` or `cargo` accept such a file was not checked. And a reader
added later can read the disk itself, as Go's `mentioned_as` does, and must call `unmarked`.

### `a-python-source-root-that-is-its-own-package`

Python's reader places an absolute import under each source root
(`PythonReading.files`, `src/irminsul/languages/python_reader.py`). With the source root
`app`, which the init detector picks when a project's package is `app/`, the import
`from app.models import User` in `app/views.py` is looked for at `app/app/models.py`, so the
file `app/models.py` it does load is not found (run on 2026-11-27) and a true `depends_on`
between two docs under `app/` is reported by `import-deps`. Python's reader says it places
every import, which this breaks. Trying the root's parent when the root holds an
`__init__.py` would place it; it changes which imports back a dependency, so it is a rule.

### `typescript-go-and-rust-list-no-builtins`

Only Python's profile lists `builtins` (`src/irminsul/languages/python.py`). Since the other
three have readers, `CodeResolver.defines_symbol` answers for a project of theirs, so a doc
that writes `panic()` or `make()` where no source file spells the name gets
`code-references/unknown-symbol`, a hint with an ignore comment for its answer. Go's
predeclared names are a closed list in its specification; Rust's prelude and JavaScript's
globals are longer and move.

### `a-rust-unit-test-is-not-offered`

`anchors --suggest --doc` reads the test files under `paths.test_roots` that import a
definition's file (`Ranker.importers`, `src/irminsul/ranked_tests.py`), and a Rust unit test
sits in the file it tests, in `mod tests`, under no test root. The reader reads it as a test
(`tests.caps`), an anchor can name it, and the suggestion does not offer it (2026-11-27).
Offering it means reading a source file as its own test file and the `use super::*` of its
`mod tests` as the file's import of itself.

### `a-revision-places-imports-with-the-working-tree`

A reader places a Go or Rust import through a `go.mod`, a `go.work` or a `Cargo.toml`, and a
TypeScript or Go one through a directory's listing, each read from disk
(`src/irminsul/languages/manifests.py`). The merge base's files are read from git
(`SourceAtCommit`, `src/irminsul/listing/changed_code.py`), so the `new-dependency` pass reads
a changed file's old imports against the manifests and directories of the working tree: an
import of a file the change renamed is not found on the old side and is reported as new
(2026-11-27, by reading; Python has the same blind spot through `owner_of`, which asks the
disk whether a candidate exists).

### `python-standard-library-and-program-manifests-are-listed-outside-a-profile`

A language's reader, its files' suffixes, its environment variable pattern and what each
check leaves out or looks past for it are its profile's, so no check names a language. Two
lists outside `src/irminsul/languages/` still do (read on 2026-11-27), and neither is a
check's:

- `_NOT_OURS` (`src/irminsul/binding.py`): Python's standard-library modules, so `os.path` is
  no code name while Go's `fmt.Println` and Rust's `std::fs` are, and each is listed as an
  unbound name (`code_name` run on 2026-11-27).
- `program_names` (`src/irminsul/inventory/programs.py`) reads a project's program names from
  `pyproject.toml`, `package.json` and `Cargo.toml`, and from nothing for Go.

`ledger.pyi` is still a code name to `code_name`, since Python's profile lists `.py` alone
among its suffixes and `*.pyi` among its `unclaimed_files`. And the profile's `launchers` and
`interpreter` list what the checks knew before the move: Go and Rust have none, so
`inventory-drift` does not look past `cargo run` or `go run`. Moving either list changes no
output. Adding what Go and Rust lack changes what `anchors --suggest`, `list review
--written`, `code-references` and `inventory-drift` report for them, so each is a rule.

### `prose-beside-a-comment-marker-is-misread`

The review queue reads no sentence on the lines of a multi-line HTML comment
(`src/irminsul/checks/code_spans.py`), and two edges of that reading are wrong both ways: prose
after `-->` on the line that closes a comment is dropped with the comment, though
`anchors --suggest` still reads a code span in it; and a comment opened after prose on a line
is read with that line, its words in the sentence. A review probe found both on 2026-11-26;
this repository's own `list review --all` is the same before and after the fix that skips
comment lines, 699 items each.

### `decision-edit-is-confirmed-twice`

The accepted RFC `decision-records-govern-what-they-decide` answers an edit of a record's
Decision twice: a dated item under `## Changes`, which `diff-integrity/change-unrecorded` asks
for, and a trailer, which answers `diff-integrity/decision-rewritten`. Both say that the
decision was changed on purpose and why. The owner asked on 2026-11-25 whether they can merge.
One finding answered by adding the dated item would do it: the item is in the tree, so it
survives a squash merge or a history reset, which a trailer does not, and the trailer stays
the answer of every other seal. Amend the RFC before its tasks T6 to T8 are built; accepting
the amendment is the owner's.

### `after-edit-names-plain-check-when-it-could-not-compare`

When `context --after-edit` judged a range and could not compare it, as in the two-repository
layout, its next action is the literal `irminsul check` (`src/irminsul/context.py:1782`) with
"The repository has errors to resolve". A finding raised by a pass that judges a change is not
in that plain run: with a check removed and committed without a trailer, the run exits 1, sends
the reader to `irminsul check`, which prints 0 errors, while `check --diff <base>` exits 1 (a
review, 2026-11-25). `_change_check_command` in the same file already builds the right command
for the compared case.

### `a-failed-diff-always-blames-a-ref`

`resolve_change_range` (`src/irminsul/checks/change_range.py`) raises `ChangeRangeError`
whenever `changed_since` returns None, and `_diff_failure_reason` then says "at least one ref could
not be resolved in this repository" for every repository that has a commit, whatever made git
fail (read on 2026-11-27). A reviewer's full test run on a loaded machine failed once that day
with this message, in
`tests/test_acknowledgement.py::test_a_reviewed_typo_fix_in_a_decision_is_info_under_its_own_code`,
whose base is the commit the test itself made a moment before. The test passed five times
alone and in the next full run, and the failure was not reproduced, so what failed is not
known; the message sent its reader to a ref that existed. Carrying git's own error text in the
message would say what failed, and finding why git failed there comes first.

### `after-edit-in-a-pre-commit-hook-reads-the-commits-index`

Run from a pre-commit hook, `context --after-edit` builds its scratch checkout
(`pristine_checkout`, `src/irminsul/delta.py:250`) with git's `GIT_INDEX_FILE` still set to the
index of the commit being made. Under `git commit -a` the commit came out empty, and under a
plain `git commit` the checkout failed, so inherited debt failed every commit (a review on
2026-11-25, run on main). Clear the hook's git environment before that git call.

### `change-status-says-ready-before-any-work`

`irminsul change status` prints "mechanically ready for: implemented" for an RFC accepted the
evening before, with "0 changed path(s)" and none of its five tasks built (run on 2026-11-26 for
`the-change-queue-asks-about-what-the-change-did-not-write`). With no base given it finds no
blocker because it measured nothing. Say that nothing was measured, as `context --after-edit`
says of a change it did not compare.

### `body-matches-are-listed-in-path-order`

Among the topic matches that needed body prose, `_pending_for_topic`
(`src/irminsul/context.py`) orders by path once the other keys tie, so a doc under
`docs/foundation` sorts after the architecture, component and decision docs. When eight such
matches sort ahead of it, the case `a-topic-search-reads-doc-bodies` was written for, a non-goal
named only in the foundation's prose, is among the ids left out: `context --topic "will not"`
leaves `principles` out (a review, 2026-11-26). Which order serves a reader is a decision.

### `a-doc-that-restates-a-linked-doc-is-not-asked-about`

A sentence that links to another doc and says in its own words what that doc says is not
queued when the linked doc changes: `docs/guides/bootstrap.md` says what the baseline keeps
from blocking, links `docs/components/baseline.md`, and would not be asked about if that rule
changed. `irminsul refs` lists such sentences on request: 9 prose links to `baseline`, 10 to
`checks` on 2026-11-25. Queuing every link would bring back the length the change queue is
losing, since most links only point, and a link that only points cannot be made false by its
target. Add a seeded-rot case for it first, so the gap has a number.

### `a-retargeted-pull-request-keeps-its-old-gate-run`

`.github/workflows/ci.yml` runs on the default `pull_request` events, which do not include a
change of base. A pull request retargeted from a stacked branch to `main` on 2026-11-25 kept
the `dogfood` run made against its old base: `check --diff` then judged every commit `main`
had gained as later than the branch's trailers, and reported two findings the same command
with `main` as base did not. Only a new commit starts a run against the new base. Running the
job when a pull request's base changes is an edit to a gate file, which a trailer answers.

### `init-writes-no-gitattributes`

This repository's `.gitattributes` sets `* text=auto eol=lf`, but `init` scaffolds none
(`src/irminsul/init/` has no `.gitattributes` template), so an adopter on Windows with
`core.autocrlf=true` gets CRLF checkouts while `init`, `fix` and an agent's scripts write LF,
and meets both in one tree. Decide whether `init` should scaffold one. Found by the v0.4.0
reset on 2026-10-28.

### `acknowledgement-needs-its-own-commit`

A `co-change` acknowledgement is a trailer on a commit made after the last change to the
files the warning lists or, for work not yet committed, on the commit that carries it (the
warning's suggestion says which, `src/irminsul/checks/co_change.py:229`). An agent that
re-reads the doc after committing the code must still make an empty commit only to carry
the trailer, and a later commit touching those files silently voids an earlier trailer.
Seen three times on 2026-10-22. Let the acknowledgement name the source revision it re-read
against, so it survives being written before or after the code and is voided only by a
change to that code. A merge shows it too: after one branch was merged into another on
2026-11-25, each branch's trailer for `docs/components/mcp-server.md` counted the other's commit
as later, so the warning both had answered came back until a trailer on the merge commit, or on
one after it, answered it again.

### `renamed-doc-has-no-review-base`

`irminsul list review --written` compares a doc's sentences with the same path at the
base (`_prose_at_ref`, `src/irminsul/listing/review.py`). A doc the change renamed has
no base under its new path, so every sentence on a changed line is queued as `edited`: after
a `git mv`, an unchanged sentence sharing a line with a reworded one is queued too
(re-run on 2026-10-28). Read the base through the rename, as `renamed_paths`
(`src/irminsul/git/changes.py:362`) already finds it.

### `removed-sentences-queue-one-by-one`

`irminsul list review --written --base-ref` queues one `removed-sentence` item per deleted
sentence (`_removed_sentences`, `src/irminsul/listing/review.py`). A deliberate cut queues every
sentence of it: four items for a four-sentence paragraph, about 25 for one paragraph and
213 for the trim of `checks.md` in the PR 12 lanes. The reader has no way to say where a
cut sentence now lives, so the same cut is re-read at every run. Group removed sentences by
paragraph, pair a reworded sentence with its replacement, and let a reader name the home
once. Found by the PR 12a, 12c and 12d lanes on 2026-10-28.

The pairing has since landed, by position: within a run the change rewrote, the first new
sentence pairs with the first old one the file no longer has, and
`docs/components/new-list-regen.md` accepts that a sentence inserted before a rewrite takes the
`was` of the sentence the rewrite replaced, because a similarity threshold would guess. A
dogfood agent met it on 2026-11-26, and a scratch repository shows it: with "A lock is taken
first." inserted before "The store writes rows in order." was reworded, `--written` gave the
inserted sentence that `was` and the reworded one none. Pairing by similarity is the rejected
alternative that doc records, so changing it is the owner's call.

### `deleted-doc-queues-nothing`

A doc the change deleted whole queues nothing in `list review --written --base-ref`: its path
is not in `changed`, which `_removed_sentences` (`src/irminsul/listing/review.py`) walks, and
its docstring records that as the rule (0 items for a `git rm` of a doc, 2026-10-28). So
deleting a whole doc, which removes more prose than any cut, raises no "where does this
live now" prompt. Queue a deleted doc's sentences like any other removal, grouped by doc.
Found by the PR 12c lane on 2026-10-28.

### `context-names-no-owner-for-directories-and-guidance-files`

`irminsul context src/irminsul/change` answers "no owning doc found" and exits 1
(`src/irminsul/context.py:613`), although `docs/components/change.md` describes
`src/irminsul/change/**`; a directory is what an agent has before editing several files.
`irminsul context AGENTS.md` gives the same answer for a file `paths.extra_docs` names,
without saying that it is one. Resolve a directory to the docs whose `describes` globs
match files under it, and say "extra doc" for a guidance file. Found by the PR 12e lane and
the PR 12 design survey, reproduced on 2026-10-28.

### `no-command-lists-declarations`

No command lists a doc's anchors, its claim markers, or which doc is the only code-span
home of an inventory identity. `anchors --format json` carries findings only, and
`context --include claims <doc>` lists one doc's frontmatter claims, without pins and
without body markers. Trimming docs in PR 12 needed a script to count anchors and markers
before and after each cut, and nothing warns before a cut that a doc holds the last
code-span mention of an inventory item: only the full `irminsul check`'s
`inventory-drift/unexplained-live-item` shows it, after the fact. Add one read-only view of
anchors, claim markers and inventory homes per doc. Found by the PR 12 design survey and
lane 12f on 2026-10-28.

### `surface-gives-names-only`

`irminsul surface config-keys` and `surface frontmatter-fields` print an identity, its file
and its line, and nothing else: no dotted name (`name`, `path` and `ref` come out bare), no
type, no default, no description. A key table in a doc therefore cannot be derived and is
kept by hand. Carry the dotted name, default and description in the surface items
(`SurfaceItem`, `src/irminsul/inventory/base.py:26`). Found by the PR 12 design survey on
2026-10-28.

### `docstrings-and-changelog-links-unchecked`

PR 12 moved the reasons the docs dropped onto docstrings, and no check reads a docstring: a
docstring that goes stale is found only by reading, and the survey found about a dozen that
had. Two other hand-kept statements are unchecked too: the links in `CHANGELOG.md`, which
`paths.extra_docs` does not name, and the status-check names that
`docs/foundation/enforcement.md:89` lists as required, which nothing compares with the job
names in `.github/workflows/ci.yml`. For the check names, derive the line from the
workflow or compare it with it. Found by the PR 12 design survey on 2026-10-28.

The changelog is not guidance: naming it in `paths.extra_docs` raised 39 findings on
2026-10-29, every one a removed name a changelog records on purpose. The draft RFC
`a-history-file-is-checked-for-its-links` (branch `rfc/history-files`) checks its links
alone.

The owner's direction, given on 2026-11-29 with the principle "A doc sentence replaces the
comment" in `docs/foundation/principles.md`: the docs are to replace docstrings too, and
not yet. That principle speaks of comments, so a docstring stays where it is until this is
taken up. Two docs send a reader to docstrings for reasons today:
`docs/components/checks.md` says each check's module docstring holds why the check is shaped
as it is, and `docs/components/file-writing.md` that the docstrings of `yaml_scalar` and
`toml_string` say why neither writes a value with `tojson`. A reason moved into a doc
sentence that points at its function gets the re-check a docstring lacks. A docstring a tool
prints, as Typer prints a command's for `--help`, is one a tool reads and stays.

### `manifest-table-is-the-working-tree`

`irminsul fix --only agents-manifest` renders the `docs/AGENTS.md` table from the whole
working tree (`render_generated_section`, `src/irminsul/regen/agents_md.py:44`), so a change
split into several commits that each pass `irminsul check` needs the table edited by hand
for every intermediate commit: the generated table lists docs the commit does not yet
contain. Found by the PR 12c lane on 2026-10-28. Decide whether an intermediate commit must
pass `agents-manifest`; if so, let `fix` render from the index, and if not, say so in the
loop.

### `suggest-prints-an-unpinned-anchor`

`irminsul anchors --suggest` prints `<!-- anchor: path#symbol -->` without a hash and does
not say that `anchors --re-pin --doc <doc> --anchor <path#symbol>` pins it. The only prompt
is the next run's `claim-anchor/unpinned`, an info hint that never fails a run, even under
`--fail-on hint,time` (re-run on 2026-10-28), so an anchor can stay unpinned for good and
cannot notice the code changing. Print the re-pin command with each marker, and let
`--re-pin` take the suggestion directly. Found by the PR 12c lane on 2026-10-28.

### `new-has-no-summary`

`irminsul new component` (and `adr`, `rfc`) writes `status: draft` and a commented-out
`# summary:` line, so the doc it creates raises `frontmatter/missing-summary` until the
writer edits the frontmatter by hand (re-run on 2026-10-28). Take `--summary` on `new`, so
a scaffold can be born with the one field the manifest needs. Found by the PR 10b lane on
2026-10-28.

### `new-slug-drops-dots`

`irminsul new adr "The loop lives in AGENTS.md once"` writes
`the-loop-lives-in-agentsmd-once.md`: `_slugify` (`src/irminsul/new/command.py:32`) deletes
every character outside `[a-z0-9\s_-]`, so a `.` joins its neighbours. A dot between
letters should separate words (`agents-md`). Found by the PR 12b lane on 2026-10-28, which
renamed the record by hand.

### `missing-config-uses-defaults`

With no `irminsul.toml` in the directory or above it, `load` returns the default config
(`src/irminsul/config.py:630`), so `irminsul new adr` run in the wrong directory writes a
doc there and reports success (re-run on 2026-10-28). Only a `--path` below an existing
config is refused. A command that writes should refuse when no config is found; a read-only
command could say it used defaults. Found by the PR 10b lane on 2026-10-28.

### `shared-module-asks-every-importer`

A new module that many components import, such as `errors.py` in PR 10b, makes
`new-dependency` ask each importing doc for its own `depends_on`: 13 one-line edits, each
answering the same question (one finding per doc, `src/irminsul/checks/new_dependency.py:132`).
The edges are real, but the warning repeats one fact per importer. Report a new shared
module once, naming its importers, with one fix that writes every `depends_on`. Found by the
PR 10b lane on 2026-10-28.

## Two repositories

Found by a trial of the `siblings` layout on 2026-11-25: a code repository and a docs
repository side by side, each with its own history, and a single-repository control. Checks
that read the tree, and pins, which hash content, behaved as in one repository. The layout stays
supported; these are what is left before a change in the code repository is judged as one in
the docs repository is.

### `siblings-change-views-read-the-docs-repository-only`

Most views of a change read the docs repository's range alone: `new-dependency`
(`run_new_dependency` in `src/irminsul/checks/new_dependency.py`), `list review --changed`,
`change verify` and `context --after-edit`. Since 2026-12-09 `--source-diff` reaches
`co-change` and the trailers that answer it (`reviewed_trailers` in
`src/irminsul/checks/acknowledgement.py`) beside `diff-integrity/adoption-debt-touched`, as the
Scope of `docs/guides/private-docs.md` says. In the trial, made before that, a commit in the
code repository made three
sentences and two claims false: `list review --changed` printed "0 items", `check --diff` with
`--source-diff` reported no `co-change`, and `change verify` read the RFC that commit
implemented as not started. Only a pinned architecture claim and one anchor reported. The
single-repository control reported `co-change/unreflected-change` and
`new-dependency/undeclared-new-dependency` for the same edit. `list review --changed` and
`change verify` do not say that a declared source was left out. Say so in both first; then give
the remaining views of a change the source range.

One gap stays in what was built. In the code repository's pull request the doc cannot be
edited, and the gate there reads the docs repository's `HEAD` with an empty range, so a doc
the change made wrong, corrected in a docs pull request, still leaves the warning standing:
the trailer is its one answer, with the correction as its reason.

### `two-sibling-repositories-that-share-a-file-name-share-a-trailer`

Under `--source-diff` a trailer answers only for what the range of its own repository
changed, and which repository a finding is about is read from its files' display paths
(`Trailer.elsewhere` in `src/irminsul/checks/acknowledgement.py`). Two sibling
repositories that each hold `src/util.py` both show it as `util.py`, so a trailer in
one accepts the other's `co-change` finding too, and the two findings print alike;
`globs/ambiguous-source-display` already warns about such a layout. Where one doc is
asked from two repositories, the list of trailers prints the same line twice without
saying which repository each goes in, and a trailer of the code repository that is
about something else is reported as unused under its short hash alone. Seen in review
on 2026-12-09. Naming the repository on the finding and on the trailer would be exact.

### `siblings-time-signals-clear-on-any-doc-commit`

Where no pin exists, drift is a comparison of the code repository's commit time with the doc's
last commit: the fallback of `claim-provenance/evidence-drift` and `list review`
without a change. In the trial a one-word edit to the doc cleared `evidence-drift` on a claim
that was still false, though `anchors --re-pin --all` would still have moved its pin, and took
`list review` from three marked sentences to none. It is the fallback that
`a-stale-pin-behind-a-later-doc-commit-is-unreported` describes, and in this layout it is the
only signal unpinned prose has.

### `siblings-gates-deadlock-on-a-rename`

Each generated workflow checks out the other repository's default branch. With an exact path in
`describes`, renaming that file fails the code pull request against the docs' default branch
(`globs/empty-describes-pattern`, `uniqueness/undocumented-file`) and fails the docs pull
request against the code's, while the two heads together pass, a pair no workflow builds. A
glob in `describes` avoids it. Let each workflow check out the other repository's branch of the
same name when one exists, and say so in the guide.

### `shallow-source-clone-reads-as-drift`

`history-depth` asks the docs repository alone (`history_state(git, repo_root)`,
`src/irminsul/checks/history_depth.py:76`). With the code repository cloned at depth 1 and the
docs repository whole, every source file read as changed at the tip, and there was no
`history-depth/shallow-clone`. The trial saw it as two false findings of `mtime-drift`, a
check deleted on 2026-12-09; the fallback of `claim-provenance/evidence-drift` reads the
same commit times and was not re-run. The generated workflows set `fetch-depth: 0`, so
only a hand-written checkout meets it. Ask each declared source too. A code checkout
with no `.git` at all is quieter still since that day: `mtime-drift/no-git-history` was
its one certain finding in a run with no adoption record, and every reader of commit
times left (`last_commit_time_any_repo` in `src/irminsul/git/mtime.py`) skips it.

### `siblings-paths-have-two-spellings`

An anchor resolves only as `../code/src/ledger/store.py#open_store`, the spelling from the docs
root; `ledger/store.py#open_store`, the spelling `describes` takes, is
`claim-anchor/missing-file`, and `change finalize` refuses it as an unresolvable binding.
`recommended_tests: [test_store.py]` is `coverage/tests-path-missing` while `owns_tests` accepts
the same path. One spelling for a file in a declared source, in every field that names one.

### `adoption-says-no-commit-of-a-repository-git-refuses-to-read`

`head_revision` in `src/irminsul/git/changes.py` returns None whenever `git rev-parse HEAD`
fails, and its caller in `src/irminsul/adoption.py` then says the source root's repository
"has no commit to adopt at" and to "commit the source repository first". A review on
2026-12-09 reproduced a failure where that is untrue: with
`GIT_TEST_ASSUME_DIFFERENT_OWNER=1` git exits 128 with "detected dubious ownership" in a
repository that has a commit, as it does for a checkout another user owns. The message
should carry what git said.

## Release pipeline

v0.3.0 was tagged and published on 2026-09-25: PyPI carries the wheel and sdist with
provenance attestations, and `ghcr.io/huajie-zhong/irminsul` carries `0.3.0` and `latest`
(both re-checked on 2026-10-28). The tag and the PyPI trusted publisher are in place.

- The workflow creates no GitHub Release object for a tag; the v0.3.0 release was made
  outside it.

## Review debt

Cross-repository adoption (the `siblings` layout, declared sources, and the adoption
record's `{path, source}` bindings) shipped in v0.3.0 without a clean external review
round. Eleven findings were raised against it across two rounds and all eleven were valid,
four of them in code written the same day. Treat that surface as unsettled. The entries under
"Two repositories" are what a trial of it found on 2026-11-25.
