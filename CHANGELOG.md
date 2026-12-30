# Changelog

## v0.5.0

A breaking upgrade from 0.4.1. After a code change it is now clearer what to read and what to
do: a source file has one owning doc, a decision record says what it decides about, each
finding says how it is answered, and TypeScript, JavaScript, Go and Rust are read through a
parser, as Python is. An `irminsul.toml` that 0.4.1 wrote does not load until two entries are
deleted. *Upgrading from 0.4.1* starts with the steps that took such a project back to a
passing gate. No command or flag is removed.

### Highlights

- **A source file has one owning doc.** Two docs whose `describes:` match the same file are an
  error, `uniqueness/duplicate-claim`, where the more specific glob used to win. An entry such as
  `"!src/a.py"` takes a file out of a wider glob.
- **A decision record says what it governs.** `governs:` lists files, parts of files,
  components and settings, and `irminsul context <path>` names the record to read before an edit
  and the latest `Irminsul-Reviewed` trailers that accepted a finding on that path. A changed
  decision is edited in its own record, with a dated item under `## Changes`, where it took a
  second record that supersedes the first.
- **Each finding says how it is answered.** `irminsul explain <code>` prints one of four answers:
  a fix, an ignore comment on the line, a re-pin, or a commit trailer. A gate loosened on purpose
  is signed off with `Irminsul-Reviewed: <code> <path> reason="..."`; adding a decision record no
  longer excuses it.
- **TypeScript, JavaScript, Go and Rust are read through a parser.** A sentence can name a
  function or type there and be asked about when it changes, an anchor pins its syntax and not
  its layout, and `irminsul context` finds the tests that import a file once `paths.test_roots`
  names their folder.
- **An anchor or a claim can name a part of a file.** `path#part` is a definition, a Markdown
  section, a key in a TOML, YAML or JSON file, or lines marked in any text file, so a claim about
  one function is not asked again when another one changes. `irminsul anchors --stale` lists the
  pins that no longer match.
- **The reading list asks about what you did not write.** `irminsul list review --changed` lists
  the sentences that name a function or class you changed, the claims whose evidence you touched
  and the places that still hold words of a sentence you rewrote. The sentences you wrote are in
  `irminsul list review --written`, for whoever reviews the change.
- **A path exists when git lists it.** A code span or a claim's evidence that names a
  file only your disk holds is reported on your machine too, where only CI reported it.
  Markdown is read through one CommonMark parse, so the checks agree on what is code, a comment
  or a heading.
- **Three more things are asked about.** Broken links in `CHANGELOG.md` and an accepted RFC whose
  tasks are all ticked are errors, and a change to the prose of a foundation doc is a hint that
  asks for the owner's sign-off. `mtime-drift`, which asked about a doc by its age, is gone.

### Upgrading from 0.4.1

**The short path.** These steps were run on a project as 0.4.1's `init` writes it. A project
with more docs, decisions or languages also meets the sections after them. Move the CLI and the
workflow pin in the same change, and do not repair with `irminsul init --force`, which also
overwrites `irminsul.toml` and the foundation and architecture docs.

1. Still on 0.4.1, run `irminsul check` and answer each `claim-anchor/pinned-drift`; section 3
   says why. Then install 0.5.0.
2. In `irminsul.toml`, delete `"mtime-drift"` from `checks.enabled` and the `[overrides]` table,
   and add `"agents-manifest"` to `checks.enabled`, as 0.5.0's `init` does.
3. In `docs/decisions/adopt-irminsul.md`, add `governs: [irminsul.toml]` to the frontmatter.
4. In the workflows `init` wrote, change `@v0.4.1` to `@v0.5.0`.
5. Refresh the agent guidance, whose old text describes 0.4.1. In an empty folder run
   `irminsul init --fresh --no-interactive --language python`, or `typescript`, `go` or `rust`.
   Copy the text between `irminsul:agents-start` and `irminsul:agents-end` of its `AGENTS.md`
   over yours, and its `docs/guides/agent-protocol.md` and `docs/decisions/INDEX.md` over yours
   where you have not edited them. Then run `irminsul fix`, which rewrites the table of
   `docs/AGENTS.md`.
6. Commit with one trailer for each gate the change touches:

   ```text
   Irminsul-Reviewed: diff-integrity/check-disabled irminsul.toml mtime-drift reason="0.5.0 removed the check"
   Irminsul-Reviewed: diff-integrity/gate-file-changed .github/workflows/docs-pr.yml reason="moved to v0.5.0"
   Irminsul-Reviewed: diff-integrity/gate-file-changed .github/workflows/docs-nightly.yml reason="moved to v0.5.0"
   ```

7. Run `irminsul check --diff origin/main`. It prints a trailer for each finding one can answer;
   the sections below cover the rest.

**1. The config does not load (exit 2) until it is edited.**
- Delete `mtime-drift` from `checks.enabled` and the `[overrides]` table from `irminsul.toml`:
  a config that keeps either does not load, and the error says the check is gone. `init` wrote
  both. The change that deletes them reports `diff-integrity/check-disabled` under `--diff`;
  answer it with the trailer the finding prints, which names `mtime-drift`.
- A config whose `paths.extra_docs` names `CHANGELOG.md` no longer loads, exit 2, because
  `paths.history_docs` names it too when it is not set. Take it out of `paths.extra_docs` to have
  its links checked and nothing else, or set `history_docs = []` to keep it as guidance. Under
  `--diff` either edit is a finding that prints the trailer to answer it with.
- A layer's `path` drops its `.` segments and doubled slashes, so `./components` is the folder
  `components`, where it used to name a folder no doc is in and drop the layer's rules. A path
  left with no folder (`.`, `./`), holding `..` (`../out`, `guides/..`) or opening with a drive
  letter no longer loads: the config is refused with exit 2, as a `paths.docs_root` holding
  `..` is, whose message now says `` must not hold a `..` segment `` where it said `must stay
  inside the repository`, since `docs/../notes` stays inside. A repository that
  holds such a path deletes it or names the folder; `diff-integrity` reads `./components` and
  `components` as one folder, so a respelling reports nothing.

**2. What most projects meet in `irminsul check`.**
- Give every stable decision record a `governs:`, or `adr-structure/missing-governs` fails the
  run. An entry is a path or a glob, `path#part`, `component:<doc id>`, or a setting such as
  `checks.enabled`. A record that decides about no code names the file that shows its decision,
  such as a workflow, `pyproject.toml` or a guide. No two stable records may govern the same
  item, a file and the component that holds it included: `uniqueness/duplicate-governance`
  prints the edit that leaves it to either one.
- A repository whose docs overlap fails `irminsul check` after the upgrade, with one
  `uniqueness/duplicate-claim` per file. For each, decide which doc keeps the file and narrow
  every other claim on it: name the files that doc keeps, or add after its glob the entry the
  suggestion prints, or one for a whole folder, such as `"!src/routing/**"`. A doc that gave a
  file up and still names it is then warned about by `check --diff`, as
  `diff-integrity/owner-changed`, and `irminsul list review --changed` lists each such
  sentence. Where the exclusions leave a doc no file, such as a parent whose children own
  everything, write `describes: []`, or it is `globs/empty-describes-pattern`. An overlap a
  baseline held is reported again, since its message changed; section 4 says how to make the
  baseline again.
- A layer that holds only the `INDEX.md` 0.4.1 scaffolded, as the RFC and component layers do
  before their first doc, is the warning `phantom-layer/hollow-layer`, where it was an info. It
  fails no run while the INDEX is a draft, and goes with the first doc, or with the INDEX and
  the links to it.
- A changelog with a broken local link fails `irminsul check`: repair the link, or set
  `history_docs = []` under `[paths]` to check no history file. Under `--diff`, that setting is
  `diff-integrity/files-dropped` while `CHANGELOG.md` is there, also in a project that never set
  `history_docs`, so give the commit the trailer the finding prints. A relative link that climbs
  out of the repository, such as `../../compare/v1...v2`, is broken too: write its full URL.
- A `CHANGELOG.md` that is not UTF-8 fails `irminsul check`, with `--delta` too when the change left
  it alone, and no baseline holds the finding: save it as UTF-8, or set `history_docs = []` as above.
- An ignore comment on a hint or time code that does not declare `line` used to waive the
  finding and is now `ignore-comment/wrong-answer`, an error, with the finding back in the
  report. `irminsul explain <code>` prints the answer each code takes: remove the comment and
  give that one. A comment that names a whole check whose hints it used to waive and that has
  no `line` code, such as `claim-anchor`, or one that names a pass, such as `co-change`, is now
  `ignore-comment/unused`, an error: remove it. An implemented RFC is no exception: its
  comments can now be edited.
- A command in backticks that wraps over a line is now read as one command, so an option in it
  that does not exist is reported for the first time, as `code-references/unknown-option` or
  `inventory-drift/unknown-mention`.
- A stable doc outside the foundation and architecture layers can report
  `claim-provenance/evidence-drift` for the first time, a hint: for each claim whose evidence
  was committed after the doc and, where the claim pins it, no longer has the pinned hash.
  `irminsul anchors --stale` lists the pins that no longer match. Re-read each claim against
  its evidence, then re-pin it with the command the finding prints; a claim about one
  function is asked less often once its entry names that function, `path#part`.

**3. What a project meets if it uses the feature.**
- Every pin into a TypeScript, JavaScript, Go or Rust file moves once, because it now hashes
  the syntax tree and not the text. Each such anchor reports `claim-anchor/pinned-drift`, and a
  claim pin on such a file stops matching; `irminsul anchors --stale` lists them all. Answer
  each `claim-anchor/pinned-drift` 0.4.1 reports before you upgrade: afterwards a pin that was
  already stale looks like one whose format moved. Before `irminsul anchors --re-pin --all`
  moves them, answer each `claim-provenance/evidence-drift` and re-read each `--stale` row for
  another kind of file: `--all` accepts those too, and they are code that changed, not a
  changed format.
- An anchor into one of those files whose symbol is not a definition, such as a key of an
  object literal, a local variable, or a name the file only mentions, resolved by a search of
  the text and is now `claim-anchor/missing-symbol`, a certain finding. Point it at the
  definition the paragraph is about, or at the whole file. A method or a field needs its type:
  `store.go#Store.Open`, where `store.go#Open` used to resolve.
- An anchor with a `#symbol` into a file no reader reads, such as a Ruby, shell or template
  file, resolved by a search of the text and is now `claim-anchor/part-unsupported`, a
  certain finding. Mark the lines with `irminsul:part <name>` and `irminsul:end <name>`, or
  anchor the whole file. One into a Markdown, TOML, YAML or JSON file now names a heading's
  slug or a key path: its pin moves once where the name is one, and it is
  `claim-anchor/missing-symbol` where it is not.
- A Go project can see `import-deps/hallucinated-dependency` for the first time, on a
  `depends_on` between two Go components that no import backs.
- A `depends_on` between two components that each own a file of the same one of those
  languages beside their Python, a JavaScript file each or a Rust file each, is no longer
  judged by `import-deps`: one of those files could carry the dependency through an import
  the reader does not follow. It was judged through the Python alone before.
- A code span that names a function or class of those languages used to be `unbound-name` in
  `list review --written` and listed by `anchors --suggest`; it now resolves, and only a
  constant or a name no reader finds is still unbound.
- A claim that cites a doc as evidence is now judged on that doc's words, with its pins left out,
  so re-pinning an anchor in the doc no longer re-asks the claim. Once after upgrading, a claim
  that cites a doc holding a pin can report `claim-provenance/evidence-drift`, because the doc's
  hash changed; re-read the claim and re-pin it with `irminsul anchors --re-pin --doc <doc>
  --claim <id>`.
- The hash of a Markdown file that a file-level anchor or a claim's evidence names, and a
  heading's section of one, now keeps an anchor marker it shows in a code span, a code block or
  its frontmatter, pin included, where it read as the words that spell it, so a pin on such a
  file asks once, and a claim that cites one is asked again once; `irminsul anchors --stale`
  lists each, and a re-pin answers it.
- A decision record that already closes with a `## Changes` of another shape fails `irminsul
  check` on `adr-structure/malformed-changes`. Make it the record's last `##` section, open each
  item with its day and a colon, `- YYYY-MM-DD: ...`, say what changed in one that holds a date
  alone, and order the items by date. Leave the
  words of an item already merged as they are, a day in another form included, and put the date
  before them: `diff-integrity/changes-rewritten` reports a word that is gone.
- A change that rewrites the `## Decision` of a stable decision record fails `irminsul check
  --diff`, where it warned, until the record gains a dated item in `## Changes`. The
  `docs/decisions/INDEX.md` that an earlier version scaffolded says to supersede a past
  decision and never edit it, which step 5 of the short path replaces.
- `governs:` is now a field of the frontmatter schema, so a value that is not a list, such as
  `governs: the payments team` on any doc, is `frontmatter/parse-error`, a list on a doc that is
  no decision record is `adr-structure/misplaced-governs`, and a key spelled close
  to it, such as `govern`, is `frontmatter/misspelled-field`. Rename such a key of your own.
- A doc that names a generated file git ignores can report `code-references/unknown-path`, a
  hint, or `claim-provenance/evidence-path-missing`, an error, on the machine that holds the
  file, as it did in a fresh clone. Name what generates the file or the committed file it is
  generated from; a code span can also keep the name with
  `<!-- irminsul:ignore code-references/unknown-path reason="..." -->` on its line, which no
  longer turns into an unused comment where the file is on disk.
- An inventory entry's `foreign` list is retired and reported as
  `frontmatter/retired-field`, an error. Delete it, and answer a flag of another tool
  that a doc names alone with an ignore comment naming
  `inventory-drift/unattributed-mention` on its line. A flag the list hid after one of
  this project's own programs is `inventory-drift/unknown-mention` again, and a draft RFC
  that names a listed flag is no longer queued as `review-shipped` by
  `list lifecycle --queue`, since the flag is not one the code declares.
- `schema-leak/pattern-match`, and an undeclared flag in a code span attributed to no program,
  were errors and are now warnings: a run fails on them only under `--fail-on hint`. A baseline
  holds no warning, so where the gate fails on hints, a leaked type a baseline held needs an
  ignore comment above its block.
- Once an accepted RFC's tasks carry checkboxes and the last is ticked, `irminsul check`
  fails on `rfc-follow-through/all-tasks-done` until `irminsul change finalize` has run.
  A task list with no box reports nothing new.
- With code and docs in two repositories, merge the docs repository's upgrade first and the
  code repository's after it: 0.5.0 does not load the old config, while 0.4.1 reads the new
  docs until one uses something new, such as a `describes:` entry that starts with `!`, or an
  anchor or a claim's evidence that names a part of a file (`path#part`) 0.4.1 cannot find. A
  pull request in the code repository is now also asked about each doc that claims a file it
  changed, `co-change/unreflected-change`, a hint.

**4. What the upgrade's pull request is asked under `--diff`.**
- A baseline made under 0.4.1 still holds the findings whose message did not change. To record
  others, fix what you can, delete the file, run `irminsul baseline init`, and add the trailer
  `Irminsul-Reviewed: diff-integrity/baseline-grew <baseline path> reason="..."`. `irminsul
  baseline update` refuses while a certain finding is not in the file, the warning
  `phantom-layer/hollow-layer` included. A decision record about the baseline governs
  `paths.baseline`, not the file, which is gone while you make it again.
- A `co-change` trailer names a doc by its path, so `co-change alpha` is now
  `acknowledgement/unused`, and `co-change docs/components/alpha.md` still acknowledges it.
- A change to code whose owning doc is only re-pinned now reports
  `co-change/unreflected-change`, where the re-pin used to count as updating the doc. Add
  the trailer the warning prints once the doc is re-read and still right.
- `diff-integrity/owner-changed` now stands on the doc that owned the moved file, and only
  while that doc still names the file. Take the file's name out of what the doc no longer
  has to say, and answer a sentence that rightly still names it with the trailer the
  warning prints, which names the file.

**5. JSON and MCP.**
- The change report and the context report are version 2 in their JSON (`version`). A consumer
  that read version 1 should check the shapes listed under *What changed* before it relies on a
  field.
- The review queue's JSON is version 2 too, from `list review` and the MCP tool `list_docs`
  alike. A script that read the `edited` and `removed-sentence` items of `list review --changed`
  reads them from `list review --written`.
- `co-change/acknowledged`, `co-change/invalid-acknowledgement` and
  `co-change/unused-acknowledgement` are gone. An accepted warning keeps
  `co-change/unreflected-change`, at info.
- A reader of `--format json` that looked for the finding
  `external-links/cached-results` reads `summary.cached_links` instead, an object with
  `count`, a number, and `oldest_observed_at`; the key is absent when the run read
  nothing from the cache.
- A reader of `--format json` that took `effective_class: "hint"` on a certain finding
  to mean a draft's unfinished section now reads `null` there; `class` and `severity`
  are unchanged.
- In the JSON of `change status` and `change verify`, each item of `tasks.items` gains
  `done`, and `tasks.summary` gains `done` and `tracked` beside `total`. The JSON of
  `context --after-edit` gains `rfc_tasks`.
- A script that reads `check` or `severity` from the rows of
  `irminsul list undocumented --all --format json` finds neither key now; `recorded_debt`
  says which rows are recorded debt.

**6. The agent guidance.**
- Apart from the table of `docs/AGENTS.md`, which `agents-manifest` holds to the docs, nothing
  makes you refresh the text 0.4.1 wrote, but some of its rules are out of date. The root
  `AGENTS.md` says a baseline needs a decision record that names it, where a trailer does, and
  that `list review --changed` re-reads the sentences you added, which `list review --written`
  does now. `docs/decisions/INDEX.md` says to supersede a decision and never edit it, and the
  table of `docs/AGENTS.md` repeats that. Step 5 of the short path replaces them.

**7. Installing.**
- Irminsul requires `markdown-it-py` 4.0 or later, up from 3.0, and sets no upper bound: 3.0
  reads a mid-line comment that holds `--`, such as `Text <!-- the --diff flag --> more`, as
  text, so whether a marker in it is read would depend on the installed version. Irminsul cannot be
  installed beside a package that holds the parser below 4.0, such as `myst-parser` before 5;
  install it in an environment of its own, as `pipx` and `uv tool` do.
- `tree-sitter` and its TypeScript, Go and Rust grammars are new dependencies, each pinned to
  one version, because a pin hashes the tree they give. That is a second reason for an
  environment of its own.

### What changed

**Adopting and scaffolding.**
- The scaffolded `AGENTS.md`, `CONTRIBUTING.md`, decisions index and agent protocol send an agent to
  the decision record that governs a path, which `irminsul context <path>` names, and say to
  resolve an accepted RFC in that record and to write a new one only where none governs the path.
  The index, the protocol and the template of `irminsul new adr` say that a new record is a draft
  and governs nothing until its `status:` is `stable`, and the skill pointer names the
  `--resolved-by` an acceptance needs.
- The agent guidance `irminsul init` writes into the root `AGENTS.md` now asks an agent to check
  the rule and the inputs a command used before it reports a tool bug, an empty result included.
  A root `AGENTS.md` written earlier keeps its old section. `irminsul init --force` refreshes it
  and rewrites other scaffold files too, so copying the paragraph in by hand is the narrower change.
- `irminsul init` writes `docs/decisions/INDEX.md` and no other `INDEX.md`, since a doc directly
  in a layer's folder needs none to be placed. The scaffolded `docs/README.md` names the
  foundation, architecture, components, RFC and guides folders in code spans instead of
  linking an index. A seeded scaffold reports no `phantom-layer/hollow-layer` warning, where it
  reported two, on the components and RFC layers. A project scaffolded earlier keeps its index
  files.
- A step `irminsul init --topology siblings` prints and the comment of the scaffolded
  `code-pr.yml` said that without that workflow a code change "is judged by nothing"
  until a docs pull request, and the comment of the scaffolded `docs-nightly.yml` that
  the nightly run "fails only on time findings" and adds hints a pull request's run
  leaves out. They now say what the missing workflow costs: no gate runs on the code
  change, the rules that read the change itself, as `co-change` does, are not asked
  about it, and what it leaves broken in the tree shows only after it merges, in the
  nightly run or the next docs pull request. The nightly comment says the run adds the
  time findings and fails on a certain finding as a pull request's run does. The step
  on requiring that workflow said a code change that removes a doc's owner is caught
  "not when it is made"; with the workflow installed and not required it is reported on
  its own pull request and can merge all the same, and the step says so. The
  private-docs guide says the same in both places.
- `irminsul init` enables `agents-manifest` in the `irminsul.toml` it writes, in all three
  layouts. It scaffolds `docs/AGENTS.md`, whose table `irminsul fix` rewrites only through that
  check, so `fix` used to answer "no automatic fixes available" while the table missed every doc
  added later. The check stays out of the defaults, so a config that lists no `checks.enabled`
  and has no manifest does not start failing.
- `irminsul init --name <name>` names the project instead of the directory, in `irminsul.toml`
  and every doc that carries it, and answers the prompt for it. An empty `--name` exits 2 before
  anything is written.
- `irminsul seed` writes the idea and the first user into the architecture overview after the
  labels `**Built first:**` and `**First user:**`, with nothing after the answer, so an answer
  keeps its capital and a trailing period is not doubled.
- `irminsul new component` writes a guiding comment under the title: what a component doc says,
  and the three ways to tie a sentence to code, a code span (`Class.method` binds a method), an
  anchor marker that `irminsul anchors --suggest` prints, or a claim. `--from-surface` names every
  file with no surface in one note that says what a surface is.
- `irminsul change transition <rfc> accepted` adds a dated item that links the RFC to the
  `## Changes` of the decision record `resolved_by` names, and notes a record that governs no
  file of the affected components. It refuses a `resolved_by` that is no decision record. The
  record is written before the RFC, so running the command again completes an acceptance that a
  failed write stopped.
- `irminsul change finalize` writes a link to a path that holds a space or a parenthesis in angle
  brackets, so the link is read whole.
- The `--help` of `irminsul change finalize` no longer calls its writes atomic: it writes one file
  after another.
- `irminsul new adr` takes `--governs <entry>`, repeatable, and refuses an entry a stable
  decision record already covers, naming it. `--split-from <record-id>` writes the new record
  and prints the edit that takes the entry out of the named one. The template has a `governs:`
  list.
- `irminsul new component --describes` takes an entry that starts with `!`, which leaves the files
  it matches out of the new doc's claim and out of its `## Surface`. After `--split-from`, the line
  that says which files to remove from the old owner names the entry to add when a glob there
  matches them.
- `irminsul new adr`, `component` and `rfc` rewrite the generated section of `docs/AGENTS.md`
  after writing the doc, with the fix `irminsul fix` applies to it, and print
  `updated: docs/AGENTS.md`. They used to leave `agents-manifest/generated-section-drift`,
  an error, until `fix` ran. The whole section is rewritten, as `fix` does, so a hand edit
  inside the markers is replaced. They create no manifest, and leave one alone whose
  markers do not parse, or while `agents-manifest` is not in `checks.enabled`. When the
  write fails, a read-only `docs/AGENTS.md` for one, they exit 1 and say that the doc was
  written, why the map was not, and that `irminsul fix` repairs it. Each says in its `--help`
  that it rewrites the section.
- `frontmatter/missing-frontmatter` carries a suggestion: add a block on line 1 with the `id` the
  filename implies, a `title`, a `status` and a `summary`, and, for a file outside every layer
  folder, move it into its layer after `irminsul refs` shows what links to it.
- The agent protocol `irminsul init` scaffolds lists the four answers a finding code can declare,
  and says to take the one `irminsul explain` names, in place of its two steps for an ignore
  comment and for a finding with no line.
- The loop `irminsul init` writes into the root `AGENTS.md` advises, in step 3, anchoring a
  sentence that says what the code does to the test that asserts it: the sentence is then asked
  about when that test changes, and the test fails when the code stops doing it. The comment
  `irminsul new component` writes gives the same advice, and the scaffolded agent protocol
  gains the procedure, "Tying a sentence to a test": find the test, with the commands that
  list it once `irminsul.toml` declares the test directories under `[paths]` as `test_roots`,
  or else by searching the test files for the function's name; change the code so the
  sentence is false and see the test fail once, then paste the marker and pin it. A newly
  scaffolded `docs/AGENTS.md` names the procedure beside the other two. A root `AGENTS.md`
  and a protocol already scaffolded keep their text until `init --force`.
- The root `AGENTS.md` that `irminsul init` writes lists narrowing a `describes:` glob among the
  edits that clear a finding and make the tree less true, now with its exception: another doc
  claims the files the glob lets go, which is how `uniqueness/duplicate-claim` is answered.
- Step 4 of that loop says that `list review --changed` lists the sentences a change may have
  made stale and did not write, and the scaffolded agent protocol gains "Reviewing a change": a
  reviewer reads `list review --written`, and a change with no second reader has its author
  read that list once, before the pull request. A newly scaffolded `docs/AGENTS.md` names the
  procedure. A root `AGENTS.md` and a protocol already scaffolded keep their text until
  `init --force`; until then their step 4 says `--changed` re-reads the sentences you added,
  which is now `--written`'s, so edit that step by hand.

**Findings and messages.**
- A Markdown file that starts with a byte order mark is read as one without it when it is no doc of
  the graph. A link to a heading on its first line was reported as `links/unknown-anchor`, and a
  required heading there in the agents manifest as `agents-manifest/missing-required-heading`. A
  glossary entry, an ignore comment or a code fence that starts there is read now too, so a
  finding it hid can appear.
- A `checks.glossary_discipline.glossary_path` written with backslashes names the glossary on Linux
  and macOS too. `glossary-discipline` found no file there and reported nothing, so its findings,
  the error `glossary-discipline/forbidden-synonym` among them, can now appear.
- A glossary that is not UTF-8 no longer ends `irminsul check` in a traceback. Its entries are not
  read, and `retired-references/guidance-unreadable` names the file.
- `irminsul change finalize` tells who runs it on a rejected RFC to propose the change in a new RFC. It
  said to accept the rejected one, which `change transition` refuses.
- `retired-references/retirement-still-live` says to take the entry out of the record's
  `retires:`, and to correct its decision, when a command was restored on purpose. It said to retire the tombstone in a new
  decision record, which left the finding standing.
- A decision record's `## Changes` is checked. `adr-structure/malformed-changes`, an error,
  reports one that is not the record's last `##` section, holds anything but list items that
  each open with a `YYYY-MM-DD:` date and say something after it, or lists its dates out of
  order. Under `--diff`,
  `diff-integrity/changes-rewritten`, an error, reports an item that was removed or reworded
  since the base from a record the change keeps. An item that opened with no such date there may
  gain one, and one that said nothing may gain its words.
- Under `--diff`, an accepted decision record that is no longer `stable`, such as one set to
  `deprecated`, is `diff-integrity/accepted-decision-removed`, as a deleted one is, and a trailer
  naming the path the record had at the base answers both. That includes a record `irminsul fix`
  deprecates because another doc supersedes it.
- `diff-integrity/decision-rewritten` is an error where it was a hint. Its suggestion asks for
  the edit in place and a dated item in `## Changes`, where it asked for a superseding record.
  It is reported while the record's `## Changes` gained no item, and no trailer answers it. The
  scaffolded decisions index and agent protocol say so. A decisions `INDEX.md` is no record, so
  its `## Decision` is no longer asked about.
- Under `--diff`, a doc in the foundation layer whose body prose changed, or that was added,
  deleted or moved into or out of the layer, is `diff-integrity/foundation-changed`, a hint. A
  commit trailer naming the doc answers it, once the owner agreed to the change. A change to
  frontmatter or comments alone, such as a re-pin or a new anchor, is not reported, nor is a doc
  added to the layer, or moved into it, by the change that adopts Irminsul.
- A decision record lists what it decides about under `governs:`: a path or glob, `path#part`,
  `component:<id>`, `check:<name>` or a setting's dotted name, with `!` to take files or a part
  out. `adr-structure/missing-governs` fails the run on a stable record whose list is absent, empty or
  emptied by its own `!` entries, `adr-structure/unresolved-governs` on an entry that names nothing,
  and `adr-structure/misplaced-governs` on a list in a doc that is not a decision record.
- `uniqueness/duplicate-governance` fails the run when two stable decision records govern one
  file, part of a file or setting, and prints the edit that leaves it to either record.
- `uniqueness/duplicate-claim` is reported for every source file that the `describes:` of two or
  more docs match, where it was reported only when their patterns were equally specific. A parent
  that claims `src/**` over a child that claims `src/a.py` is an error now. The message names each
  doc with its patterns that match, and a suggestion prints the entry that leaves the file out.
- A `describes:` entry that starts with `!` leaves the files it matches out of its own doc's
  claim. It goes after the glob it narrows, as `"!src/a.py"` after `src/*.py`, and needs its
  quotes. `globs/empty-describes-pattern` does not report such an entry, and says when a glob
  matches nothing because the doc's own exclusions leave out what it would. An `inventory:`
  entry with no `source`, on a doc whose `describes` holds only such entries, is
  `inventory-drift/no-source-glob`.
- No ranking decides who owns a file: `check --diff`, `context`, `change`, the import checks and
  `irminsul new component` are each given every doc that claims it. While two do,
  `irminsul context <path>` gives a result for both and exits 0, where it named the more specific
  one alone, or neither when they tied, with "ambiguous ownership" and exit 1.
- `uniqueness/unlinked-overlap` is retired: a link no longer answers an overlap.
- The message of `diff-integrity/owner-changed` says the file is claimed by the other doc and no
  longer by this one, where it said the file had moved: narrowing an overlap moves nothing.
- `parent-child/wildcard-with-children` is retired: an `INDEX.md` with docs beside it may claim a
  wildcard, and one that matches a child's file is `uniqueness/duplicate-claim`.
- A file that one doc matches with two equally specific patterns, or that two overlapping
  `source_roots` both walk, is not reported as claimed twice by that doc.
- A code span is read as CommonMark reads it, by `code-references`, `inventory-drift`,
  `rfc-structure`, `irminsul anchors --suggest`, the evidence a draft needs to be queued as
  shipped, the glossary's mask, the ignore-comment scan and the linking of a retired name by
  `change finalize`, where a line pattern read it before. A command in backticks written across
  a line break is one span, judged
  on the line it opens on, so a flag it names that does not exist is now a finding, and the text
  between two stray backticks is no span. A span fenced by two backticks around a single one is
  one span for the glossary, which no longer reports or links a term inside it. A comment in a
  code span that wraps is no ignore comment. A code name inside an HTML comment is still read
  by `code-references` and `inventory-drift`: each line of the comment is cut from its first
  non-space character and the lines are then parsed as Markdown, so a span on an indented line
  is found and the lines of a fenced block in a comment are read one by one. A line of a fenced
  block in a block quote, in a comment or not, is read without the quote's marker.
- A placeholder marker is an HTML comment the parse finds, so one in an indented code block or in
  a code span that wraps now covers nothing, where `foundation-readiness` and `seed` took it for
  a marker; one at the end of a line, or alone on its line above a block, covers what it did.
- A line is code when CommonMark reads it as a fenced or an indented code block, for the
  glossary's mask, `schema-leak`, `duplicate-block`, `seed`, the review queue's sentences, the
  ignore-comment scan, the cut of `## Requirements` and `## Tasks` and the placeholder marker,
  where a pattern for a fence, or a test for a fenced line only, read it. A line of three
  backticks indented
  four spaces that opens no block, as after a paragraph, no longer hides what follows it from
  them, nor ends a paragraph; the lines of an indented block are no sentence, no repeated block
  and no use of a glossary term to link, and a fence inside a block quote is code to the
  glossary's mask and to the sentences too. `schema-leak` reads an indented block as it reads
  an unlabelled fence, so its lines are still scanned. A standalone ignore comment directly
  above an indented code block covers every line of it, where it covered the first line only,
  and a placeholder marker alone above one covers the whole block, a blank line inside it
  included, as it covers a fenced block. The agent protocol `irminsul init` scaffolds
  says so for a new project. The sentences, blocks and paragraphs read of this repository's
  docs, `README.md`, `AGENTS.md` and `CHANGELOG.md` are the same as before.
- The text of a section that `extract_section` cuts leaves out an indented code block as it
  leaves out a fenced one. So a required section that holds only one is empty to the two codes
  that judge a required section by that text: a decision record's `## Decision` is
  `adr-structure/empty-decision`, and an RFC's owner's section is
  `rfc-structure/missing-section`, worded "has an empty or placeholder-only". The requirements
  and tasks read under `## Requirements` and `## Tasks` leave an indented block out, and the
  review queue's Decision does too, so a line of one is no sentence there. Two readers of a
  section's lines still count a code block as content, as before:
  `rfc-follow-through/retained-questions` for an empty `## Unresolved questions`, and
  `boundary`'s judgement of the Scope & Limitations section.
- The review queue and `leftovers` number a sentence's lines as the parse does, in a doc, a
  README or an agent guide, with frontmatter or without: a line ends at a line feed or a
  carriage return, and at no other
  character. A line that holds U+2028, U+2029, a form feed, a vertical tab, `\x1c`, `\x1d`,
  `\x1e` or NEL (U+0085) used to count as two, so every sentence after it was numbered one
  higher for each such character; the same text is no longer split there into two lines of a
  paragraph of `seed`, which keeps the character inside its line, though `seed`'s own split of
  a doc's frontmatter still makes it a line break in a doc that has frontmatter.
- A marker is an HTML comment the parse of a Markdown file finds, by every reader of one: an
  anchor, a claim marker, an ignore comment, a part marker and the start and end of a generated
  region. One shown in a code span, in a fenced or an indented code block, or in the
  frontmatter is an example, so a claim marker or an anchor in an indented block no longer
  raises `claim-provenance/unknown-claim-ref` or reads as an anchor, and `claim:<id>` written
  in prose outside a comment is no reference to `claim-provenance`, `context` or the stale
  list. `irminsul:part` written bare in the prose of a Markdown file is no part marker.
- `irminsul anchors --re-pin` writes each anchor marker where the parse finds it and leaves
  every character outside the markers it rewrites where it was, so a marker in the frontmatter
  is no longer pinned, which in a plain value broke the file, a fence opened in the
  frontmatter no longer hides the body's markers from it, a marker written after a code span
  that opens one is rewritten, and a line separator in a value stays. The file is then written
  with the line ending most of its lines had, as every fix writes one: a CRLF file with one
  LF line gains a carriage return there, an LF file with one CRLF line loses it, and a
  carriage return beside line feeds stays a character of the text.
- An anchor or a claim marker written over several lines is read, and the re-pin writes an
  anchor marker of that kind back on one line. An ignore comment written over two lines is
  read as well, and a standalone one covers the line after its last. One beside a code span is
  trailing and covers its own line only, where it stood alone before; one beside another
  comment stands alone, where it did not.
- A comment in a paragraph or a heading that opens with a line holding only a no-break space, a
  form feed, U+3000 or U+2028 is left out of the layout, since the parse places it a line
  early: no marker in it is read and the re-pin writes nothing there. A code span or a link of
  such a block is still placed a line early, as BACKLOG.md records.
- A comment is cut out by the parse where a line pattern did it: `boundary`, the section checks,
  the excerpt `context` prints, the glossary's mask and `retired-references` ignore the text a
  comment covers, wrapped over lines or not. A `<!--` that never closes in a paragraph is text,
  and no longer hides the rest of a file from `retired-references`; a line that opens with a
  comment and goes on in prose is read as prose, not dropped from a requirement or a task list.
- A section is cut at the headings CommonMark reads, by the layout's sections, where hand-written
  line patterns read some headings otherwise. A heading underlined with `===` or `---`, or
  indented one to three spaces, now begins a section for the readers of `## Requirements` and
  `## Tasks`, the `## Decision` of an `adr-structure` or `diff-integrity/decision-rewritten`
  reading, the `## Scope & Limitations` of `boundary`, the entries of the glossary, the required
  headings of `agents-manifest`, the section `change finalize` promotes into and the excerpt
  `context` prints; `## Title ##` is named `Title`, not `Title ##`. An RFC whose `## Tasks`
  heading has an HTML comment after it on its line has its items read as tasks, where it had
  none. A heading line inside a fenced block no longer ends a `## Decision` for
  `diff-integrity/decision-rewritten`, and a `## Scope & Limitations` written inside a fence is
  no longer taken for the section.
- `boundary`, the judgement of an unfilled section and the excerpt `context` serves read one
  `Scope & Limitations` section: the last heading, of any level, whose text holds the phrase,
  down to the next heading of its level or a higher one. A section ended at the next level 2
  heading before, so prose under a following `#` heading no longer counts as its answer, and
  `context` served the first heading whose text was exactly the phrase.
- A heading inside a block quote or a list item is no heading of a section: it begins none
  and ends none, for every reader that asks whether a doc has a section or reads one. It is
  still a link anchor. The readers whose findings or output change for a quoted heading are
  `boundary` and `context`'s scope excerpt, `adr-structure`, `rfc-structure`,
  `rfc-follow-through` and the same blocker of `irminsul change`, and
  `irminsul change finalize`, which no longer writes a promoted claim under a quoted
  `## Implemented requirements` but appends a section of that name. Three things follow, each
  with the changes it makes for a quoted heading:
  - A section whose heading is only quoted is missing: `boundary/missing-scope-limitations`,
    where nothing was reported; `adr-structure/missing-section`, where a quoted `## Decision`
    was `adr-structure/empty-decision` and another quoted required section was not reported;
    `rfc-structure/missing-section` with the message "is missing a", where it said "has an
    empty or placeholder-only"; `rfc-follow-through/missing-section` for a quoted
    `## Resolution`, where nothing was reported; and
    `agents-manifest/missing-required-heading`, as before.
  - A quoted heading is no second copy of a section and has no place in their order, and the
    agent's part of an RFC begins at no quoted heading: a quoted copy of a required heading no
    longer raises `adr-structure/duplicate-section`; a quoted owner's heading below
    `## Design detail`, or a quoted `## Requirements` with no `## Design detail` above it, no
    longer raises `rfc-structure/section-out-of-order`; a quoted `## Design detail` is none, so
    an owner's section below it no longer raises that code and a real `## Requirements` with
    only a quoted one above it now does; and a quoted `## Design detail`, `## Requirements`,
    `## Tasks` or `## Resolution` no longer starts the agent's part, so a dense paragraph after
    it can be `rfc-structure/dense-paragraph`.
  - A quoted heading inside a section is part of that section: a quoted heading inside
    `## Unresolved questions` no longer ends it, so a section holding only a quoted heading and
    quoted text is not empty and raises no `rfc-follow-through/retained-questions`, where it
    did; a quoted `## Unresolved questions` raises none either. Of the `Scope & Limitations`
    headings, the last one outside a quote is judged, so an empty one followed by a quoted,
    filled one is `boundary/unfilled-scope-section`, where the quoted one was judged.
  The readers of an RFC's requirements and tasks already read a quoted heading as no heading.
  Link anchors, the line `parent-child/index-too-long` names, the topic search of `context` and
  the part finder read every heading, as before.
- `schema-leak` and `duplicate-block` read a body's lines as the parse numbers them, so a line
  ends at a line feed or a carriage return and not at U+2028, U+2029 or U+0085. A finding of
  either is on the line the parse gives it, so an ignore comment answers it in a doc that holds
  such a character, and `duplicate-block` no longer splits a block at one: a paragraph with the
  character before a list marker or a `#` is one block, not two.
- `agents-manifest/missing-required-heading` names a heading by its rendered text,
  so a required heading's case no longer matters.
- `glossary-discipline/unlinked-term` no longer reports or links a term that stands in an
  underlined heading, or in a heading inside a blockquote or a list item.
- A GitHub table is read as a table, so each cell is prose of its own and the row of dashes
  under the header is none. The topic search of `context` matches a doc's body by that prose,
  so a phrase written across two cells of a row is no exact phrase of the doc, though each of
  its terms is still found there. On this repository `paths.test_roots test directories`, which
  the config doc's table holds across two cells, ranks that doc third, where it ranked it
  first; no top five changed in 35 other queries (20 headings, 12 words of cells and 3
  phrases of two cells), and the findings, the review queue, the sentences and the glossary's
  mask of this repository's docs are the same as before. A code span or a comment in a cell is
  located by the cell's number in its row, not by searching the row for its text, so two equal
  ones in one row are two places for the readers of code names, the glossary's mask, the
  readers of markers and the re-pin. A code span in a cell that holds `\|` reads it as `|`, as
  GitHub does, and a comment in a cell that holds one is left out of the layout, so no marker
  in it is read and the re-pin writes nothing there. A pipe inside backticks that is not
  escaped ends the cell, so it ends the span: write `\|`.
- `irminsul anchors --re-pin` leaves as written a marker whose place an earlier edit of the
  same run already covers, so two edits never write at one place; it counts only the
  markers it wrote, and names each one it left.
- A line of only dashes under a row with pipes, such as `| Usage |` above `---`, is a
  setext heading, as on GitHub, and not a one-column table: the heading and its section
  are read, as before the table rule.
- A table is no paragraph, so `rfc-structure/dense-paragraph` no longer counts the code
  spans of a table in an RFC's owner part together: a table of four or more spans, which
  warned, is silent. A code span in a table cell is still a code name to the checks that read
  them.
- Only an `owns_tests:` entry owns a test file, and `test-ownership`, the adoption record, the
  adoption seal, the test ranker `context` orders tests with and the note `context` prints
  before an edit read one answer to which entries own which files. The seal used to count a
  `describes:` claim that covers a test-shaped file, such as `parser_test.go` beside
  `parser.go` under `describes: pkg/parser/*.go`, as owning it. Three outcomes change for such
  a recorded test: a change that edits it now gets `diff-integrity/adoption-debt-touched`; a
  change that removes the claim no longer gets `adoption-exception-revived` for a test nothing
  owned; and the change `adoption init` writes no longer gets
  `diff-integrity/adoption-debt-already-owned` for it. `context <test>` lists such a recorded
  test as unmatched, with what editing it costs, beside the doc it names to read, and the
  RFC change footprint counts a test an `owns_tests:` entry names as a change to the doc that
  lists it, where it was `unowned-change` when no `describes:` claimed it. The ranker no
  longer says a test is "owned by" a doc whose `owns_tests:` entry is not a test or names no
  file. The suggestions of `adoption-debt-touched`, `adoption-record/debt-not-at-source-revision`
  and the note of `context` name `owns_tests:` for a test and `describes:` for source, and
  that of `test-ownership/ungoverned-test-file` no longer says to claim the file with
  `describes:`. `co-change`, the import checks and the other readers that ask which doc to
  read still count a `describes:` claim on a test.
- The suggestion and the explanation of `phantom-layer/hollow-layer` say a layer that does not
  need its `INDEX.md` can delete it, where they said only to add docs or remove the directory
  from the nav.
- `orphans` reports a decision record, or an RFC, in a sub-folder of its layer that nothing
  places, as it reports any other doc, and no longer counts a doc's own `resolved_by` as
  placing it; a record that another doc's `resolved_by` names is placed, as before.
- `orphans` no longer reports a doc that sits directly in the folder a layer names, such as a
  first `docs/components/widget.md` that nothing links to, whether or not an `INDEX.md` sits
  beside it; a doc in a sub-folder of a layer is placed as before, by an `INDEX.md` in its
  folder or a doc that links to it or names it.
- A `claim:<id>` marker written in a code span is an example, as one in a fenced block
  already was. `claim-provenance/unknown-claim-ref`, certain, reported
  `<!-- claim:some-id -->` shown in a doc's prose as a reference to a claim the doc does not
  declare. A marker in an indented code block is still read as a reference.
- A base that begins with a dash is not handed to git, which read it as one of its own
  options. `check --diff`, the ref of a `--source-diff`, `--delta-base` and `list review
  --base-ref` exit 2 with a sentence that says why: git would read it as an option, and a ref with such
  a name can be written in full, as `refs/heads/-name`. `context --after-edit`,
  `change status`, `verify` and `finalize`, the environment variables `IRMINSUL_BASE_REF`
  and `GITHUB_BASE_REF`, and the MCP tools `context_after_edit` and `change_verify` treat it
  as they treat an unknown ref and do not print that sentence: the report says the base could
  not be resolved, or the baseline is unknown. Before, `--base-ref=--output=<path>` made
  `list review` have git write a file there and exit 0. `--independent`, `--octopus` and
  `--fork-point` made `check --diff`, `--source-diff` and the `change` commands take
  `HEAD` as the base, so the branch's commits were left out of the change without an
  error; `context --after-edit` handed the value to `git worktree add` and reported its
  change validation as not run, with git's words.
  `check --delta-base` with `--force`, `--quiet` or `--` ran against `HEAD` and exited 0, and
  `--lock` left a locked worktree record in `.git/worktrees`; it exits 2 before a worktree is
  made.
- `glossary-discipline/unlinked-term` reads the text its fixer writes into. A doc that
  names a term in a heading or in a link's text, and nowhere in its prose, was reported
  though `irminsul fix` had nothing to link there; it is not reported now, and neither is
  the glossary itself. The finding stands on the line of the term's first use in that
  text, which its fix links unless the fix of another entry, applied in the same run,
  takes that use first, as where two entries' match strings overlap. The
  mask both read gains patterns for an address written out with a scheme, with `www.`
  or as an email address, for a reference link `[text][ref]` and for a reference
  definition, where the fixer used to write a link into each, and its heading pattern
  takes up to three spaces of indent and needs a space, a tab or the end of the line
  after the hashes, so a line that opens `#12` is prose. The patterns are not a
  Markdown parse: a form they do not recognise is still read as prose, reported and
  linked. An implemented RFC is neither reported nor linked: its record is sealed, a
  link there is `diff-integrity/implemented-rfc-changed`, and no trailer answers that.
- `glossary-discipline/forbidden-synonym` passes over an implemented RFC, as `unlinked-term`
  does. A synonym the glossary forbids after an RFC was finalized failed every run, and the
  edit that answers it is a change to the sealed record, which `diff-integrity` refuses. A draft
  and an accepted RFC are still reported.
- `external-links/cached-results` is retired. It was an info finding on every run that
  read a link result from the cache, and nothing answered it but deleting a valid
  cache. The count and the time of the oldest observation are now a line before the
  counts of `check`, in the plain and GitHub formats, and `cached_links` in the
  `summary` of `--format json`, which the MCP `check` tool returns too. A run given
  `--diff` says it, where the finding, being a time finding, was left out, and under
  `--delta` the count is no longer one of the findings that are new or already there.
  `context --after-edit` does not print it.
- A task item of an RFC may open with a checkbox, `- [x]` for done and `- [ ]` for
  open, and `irminsul new rfc` scaffolds its example with one. `change status` and
  `change verify` print "4 of 7 tasks done" where they printed the declared count, and
  say a list with no box on any item is not tracked. A task with no box is still
  valid and counts as open. The suggestion of `requirement-grammar/task-missing-id`
  shows the id after the checkbox.
- `rfc-follow-through/all-tasks-done`, certain, is new: an accepted RFC whose every
  task is ticked is asked to be finalized. `change finalize`, `change verify` and
  `change status` count it as no blocker, this RFC's or another's.
- `list review --changed` lists, as `open-task`, each accepted RFC that declares a
  component whose source the change touched, a deleted or renamed file included, and
  has an open task, and `context --after-edit` prints that list for the change it
  judges, in a block of its own. It is a reminder to tick the task if the change is
  its work, and no finding. An RFC with no box on any task is not listed.
- `mtime-drift` is deleted, with its two codes and the setting
  `overrides.mtime_drift_days`. It asked about a doc whose source was committed more
  than 30 days after it, and an edit to the doc was its only answer. `co-change` asks about
  such a doc in the change that edits the source, a pin asks where its paragraph is
  anchored or its claim's evidence is pinned, and `irminsul list review --changed` lists
  the sentences to re-read. A doc that still presents the check or the setting as live
  is `retired-references/retired-reference`.
- Under `--source-diff`, `co-change` reads the code repository's range as well. In the
  `siblings` layout a pull request in the code repository now gets
  `co-change/unreflected-change` on each doc that claims a file it changed, where the
  range reached touch-to-own alone. A doc was asked by a pin where it had one on that
  code, and otherwise by comparisons of commit times, which any later commit to the doc
  clears. A trailer on a commit of
  that pull request answers it, and a trailer answers only for the range of the
  repository its commit is in. The finding is a hint, so the scaffolded workflow
  prints it and fails on it only where the gate fails on hints.
- A base `irminsul.toml` that does not load is read as the newest earlier version of
  it that loads, by the config seal and the adoption seal alike. The change that
  repaired the file got `diff-integrity/base-config-unreadable` and, with an adoption
  record, the certain `adoption-base-unreadable`, which no change could clear since
  none alters its own base, and a setting it loosened beside the repair was not
  compared. Now the repair is compared with the config from before it broke.
  `base-config-unreadable` is reported only where no version loads, at info where it
  was a warning, and `diff-integrity/adoption-base-unreadable` is retired.
- `diff-integrity/claim-downgraded`, a hint, is new. A change that sets `relation:
  follows-evidence` on a claim that asked for a review at the merge base, by
  `review-on-divergence` stated or left out, is reported under the claim's id, and a
  trailer naming the id answers it. Before, a claim could stop asking for a review with
  no finding. A claim moved to another doc in the same change is judged in that doc,
  and so is a governing claim, which a move with a lowered relation used to release.
- `diff-integrity/files-dropped`, certain, is new. A change that removes a source root
  or a test root, empties `paths.test_patterns` or drops a file from `paths.extra_docs`
  was the hint `source-excluded` or `extra-doc-removed` whatever it left behind. It is
  `files-dropped` while files the setting covered are still on disk and nothing the
  change keeps does the same for them: a source root's files that no remaining root
  reads, a test root's tests that no remaining test root holds to the rule that every
  test has an owner. The finding names up to three of them, and a trailer naming the
  setting's dotted name answers it. The same narrowing of something already gone, or
  removed in the same change, stays the hint, and so does a source root turned into a
  test root; a test root turned into a source root is `files-dropped`. A root or an
  extra doc that is only respelled, as `./lib/` for `lib`, is no longer reported at all.
- Three settings have a direction, where each was the hint
  `diff-integrity/unreviewed-setting-change` whichever way it moved.
  `checks.external_links.ttl_hours` or `timeout_seconds` raised, and
  `checks.external_links.cache_path` changed are `diff-integrity/setting-weakened`,
  certain; the first two moved the other way report nothing.
  `checks.schema_leak.protected_paths` has none, since unset reads the components layer
  alone and a list can read more than that: a change to it stays
  `unreviewed-setting-change`, answered by a trailer.
- An ignore comment that a draft doc carries for a hint of `code-references` is no
  longer `ignore-comment/unused`. The check asks a draft its hints too, and the run
  drops them after the ignore comments are read: which hints a draft is not asked is
  declared in `drafts_exempt`, beside the certain codes a draft is excused.
- `phantom-layer/layer-under-construction` is retired. A layer with only an INDEX is
  `phantom-layer/hollow-layer` whatever the INDEX's status: an error under a stable
  INDEX as before, and under a draft one a warning that fails no run, where it was an
  info. A fresh scaffold writes no INDEX into a layer it leaves empty, so it reports none.
  A baseline made while the INDEX is a draft records the finding, and `--delta` counts it as already there, so neither shows the error when
  the INDEX turns stable with its layer still empty; `--no-baseline` and a plain
  `check` without a baseline do.
- A certain finding that a draft doc is excused fails no run until the doc is stable.
  It was a warning that `--fail-on hint` failed on, so a draft RFC in flight on the main
  branch failed a gate that fails on hints. Its JSON carries `effective_class: null`
  where it carried `hint`, and `irminsul explain` says so for a certain code.
- `schema-leak/pattern-match` is a hint, where it was certain: a line that matches a
  definition pattern is a leaked type or an example of what a user writes, and only a
  reader can tell which. An example keeps an ignore comment on its line, or directly
  above its fence.
- A code span attributed to no program that names an undeclared flag of an explained
  inventory kind, as `--no-verify` written alone, is the new hint
  `inventory-drift/unattributed-mention`, which an ignore comment on its line answers.
  Its message says the span is attributed to no program, and `irminsul explain` says
  when a span is.
  `inventory-drift/unknown-mention`, still an error, is a flag after one of this
  project's own programs, or an identity that is no flag. A span that opens with a
  label, a variable or a key, as `Usage:`, `FOO=1` or a config example, is this
  project's program's when it names it, so `FOO=1 tool --gone` stays an error, and
  has no program otherwise, so its flags are the hint. A variable that `env` or
  `sudo` sets before this project's program no longer hides it.
- `parent-child/index-too-long` is reported on the line of the INDEX's first heading and
  takes an ignore comment there, for an index that needs its length. It carried no line,
  so nothing answered it but shortening the index.
- `diff-integrity/owner-changed` is reported only while a doc that owned a moved file still
  names it in a sentence. It stands on that doc at the first such sentence, which it
  quotes, one finding for each moved file, and a trailer that names the file answers a
  mention that is still right. It used to stand on the new owner for every move, whatever
  the old owner said, and nothing answered it. The sentences are the `moved-file` items of
  `list review --changed`, read by one function.
- A row of `irminsul list lifecycle`, and of `list undocumented`, carries its finding's
  line where it has one, as `path:line: message`.
- `check --diff` with a base that does not resolve, such as `origin/main` in a repository with no
  remote, still exits 2 and now says to pass a ref that exists there, such as the base commit or
  `HEAD~1`, or to fetch the base (`fetch-depth: 0` in CI).
- A name the enabled languages define themselves, such as Python's `IndexError` or `len()`, is no
  longer reported as unbound by `list review` and `anchors --suggest`, and `code-references`
  reads the same list for a bare `name()` call.
- `code-references` no longer reads the generated table of `docs/AGENTS.md`, which repeats the
  summaries of decision records and RFCs that are exempt in their own docs. It judges a code span
  in a doc's `summary:` at that doc, by that doc's rules.
- `duplicate-block/repeated-block` reads the WHEN and THEN items under a `#### Scenario:` heading
  as one block, so scenarios that share an outcome are no longer reported as a repeat to delete; a
  whole scenario copied still is.
- A string where a list of mappings belongs, such as a bare path under `required_updates:`, fails
  with the keys an entry takes (`path`, optional `reason`, optional `kind` of `create`, `update` or
  `review`), and `change transition <rfc> accepted` prints the same keys beside the empty list it
  writes.
- The `unreconciled-scope` blocker of `change verify` and `change finalize` says the change touches
  components the RFC's `affects` does not declare, to be added if the RFC covers them or moved out
  of the change. It no longer names a removed code or offers a "reviewed exception" nothing reads.
- `change finalize`'s `ambiguous-owner` blocker, when no component in `affects` owns a
  requirement's bindings, names the components that do and lists the declared ones to choose from.
- `change finalize` owns a bound test file by the rule the change footprint uses: the
  `owns_tests:` entry that names it, before any `describes:` claim. A requirement bound only to
  a test that a declared component owns that way no longer needs `--owner` when `affects`
  declares several components; one bound to code one component claims and to a test another
  owns now needs it when `affects` declares both.
- The `irminsul new rfc` template asks for the Problem's worked example in plain words, with exact
  commands, file names and ids under `## Design detail`, so following it no longer draws
  `rfc-structure/dense-paragraph`.
- A closed stdout ends the output: `irminsul anchors --help | head -1` exits 1 without a traceback
  on Windows and on POSIX, and never 0, so a gate cut short cannot pass. An error that names a file
  is still raised.
- Every finding code declares its answer, the one way a correct doc turns it green: `fix`, `line`
  (a reasoned ignore comment on its line), `pin` (a re-pin after re-reading) or `trailer` (an
  `Irminsul-Reviewed` commit trailer). `irminsul explain <code>` prints it, with the comment to
  write for a `line` code, `irminsul explain <check>` labels each code `(class, answer)`, and every
  JSON finding carries `answer` and `subject`, the item a sign-off names.
- The suggestion of a finding answered on its line ends with the ignore comment that waives it,
  naming its code, such as
  `<!-- irminsul:ignore code-references/unknown-path reason="..." -->`.
- An ignore comment standing alone above a fenced block covers every line of the block, and an
  `ignore-start`/`ignore-end` pair covers the fenced lines between them. A comment above a fence
  used to cover the first line after the fence instead, so one that relied on that is now
  reported as unused. A comment inside a fence is still part of the example and is not read.
- An ignore comment waives a finding only where its code declares `line` as its answer. One
  that names a hint or time code answered by a fix, a re-pin or a trailer, such as
  `claim-anchor/pinned-drift`, leaves the finding reported and is itself reported as
  `ignore-comment/wrong-answer`, a certain finding that names the answer the code declares.
  A comment that names a whole check waives that check's `line` codes and no other.
- An ignore comment whose names can waive nothing is `ignore-comment/unused` in every run,
  whichever checks ran: a certain code, a code answered another way, or a check with no
  `line` code, which every pass is. A comment that names `co-change`, `diff-integrity` or
  `new-dependency` used to be reported by no run, and adding such a name to a comment that
  suppressed nothing kept the whole comment out of the report.
- `co-change` reads a doc with its pins left out, as `decision-rewritten` reads a Decision,
  so a doc whose only change is a re-pin did not ship with its code: the re-pin answers
  the drift, and `co-change/unreflected-change` is still reported, saying the doc changed
  only in pins or whitespace. Its trailer, or an edit to the doc's words, answers it.
- `code-references` asks a doc's `summary:` only its certain codes: an unknown function,
  variable or path there is no longer reported, because no ignore comment reaches a
  frontmatter line to answer it.
- `history-depth/no-history` suggests committing the tree, or running `--only` with checks that
  read no history, instead of disabling the checks that do.
- A finding whose code declares `trailer` is signed off by a commit trailer on a commit of the
  change: `Irminsul-Reviewed: <code> <path> [<subject>] reason="..."`. The path is the file the
  finding is about, and the subject, when the finding names one, is the item it is about: a
  setting's dotted name, a claim id, or a record's path. The reason is required. The finding stays
  in the report at info under its own code and quotes the reason. A later commit that touches a file the
  finding is about, or uncommitted work on one, lapses the trailer, and the suggestion says so.
  `irminsul explain <code>` prints the form to write.
- These codes are answered by a trailer: `diff-integrity/baseline-grew`,
  `adoption-record-removed`, `claim-reworded`, `claim-removed`, `governing-claim-removed`,
  `governing-claim-changed`, `inventory-weakened`, `gate-file-changed`, `check-disabled`,
  `layer-rule-disabled`, `setting-weakened`, `source-excluded`, `extra-doc-removed`,
  `rules-narrowed`, `unreviewed-setting-change` and `co-change/unreflected-change`.
- Three removal seals of `diff-integrity` take a trailer too, each naming what was removed as its
  subject: `anchor-removed` the anchor as `path#symbol`, or the bare path of a whole-file anchor;
  `inventory-removed` the entry as `source#kind`; and `implemented-rfc-removed` the RFC's own
  path, which is the trailer's path, so no subject is written. Each is still an error without
  one. So pruning a paragraph whose code is still there, giving up a watched surface, and folding
  an implemented RFC into a decision record each have an answer.
- `diff-integrity/implemented-rfc-changed` passes over the comments of an implemented RFC's body, so
  an anchor there can be re-pinned, or respelled after its function was renamed, and an ignore
  comment added or taken out, with the spacing beside it. A claim's pin is no change either, with
  the frontmatter as `irminsul anchors --re-pin` lays it out again where one changed. Any other
  edit still is, and no trailer answers it: a comment that turns another line into something else
  is one, such as a comment between two rows of a table. Whether an anchor may go is still for
  `diff-integrity/anchor-removed` to judge. Two rare re-pins are still reported, which
  `docs/components/checks.md` names under its limits: a second one that brings a claim's pin back,
  and one that writes a claim's pin in a file of carriage returns that also holds a newline.
- `irminsul fix` and `irminsul anchors --re-pin` read a file that ends its lines with a
  carriage return alone, and holds no newline, as they read any other: the fix is handed
  newlines, and the file is written back with its carriage returns. A re-pin of such a file dropped the ending of its
  last line, or laid its frontmatter out without the indentation it had.
- `diff-integrity/anchor-removed` no longer lets an anchor go because its target stopped
  resolving. A change that added an end marker nothing opens, a second heading with the
  anchored slug or a syntax error beside the anchored code, and deleted the anchor with it,
  was reported as nothing. The seal now asks what the two seals on claims ask, whether the
  target is gone, and the message says whether the code is still there or its target does
  not resolve.
- A decision record no longer excuses anything. A weakened setting, a removed check, a changed
  gate file, a grown baseline, or a removed or reworded claim needs a trailer naming it, and an
  added decision record answers none of them.
- A trailer that cannot acknowledge a finding is reported at info as `acknowledgement/invalid`: one
  that does not parse, names no path or no reason, or names a code not
  declared `trailer`. One that matches no finding in the change is `acknowledgement/unused`. A
  trailer's path and subject cannot contain a space, so a file with a space in its path is
  answered by the fix.
- The co-change trailer codes retire: `co-change/acknowledged`, `co-change/invalid-acknowledgement`
  and `co-change/unused-acknowledgement` are gone from `explain` and from JSON. An accepted
  `co-change` warning keeps its own code, `co-change/unreflected-change`, at info; a misused
  trailer is `acknowledgement/invalid` or `acknowledgement/unused`.
- `irminsul check` and `irminsul context --after-edit` list, under one heading, the trailer each
  open finding can take and the commit it goes on. The JSON records carry the same text as
  `trailer`, which is null once a trailer has accepted the finding or the code takes none.
- A trailer whose reason is still the printed `...` placeholder is `acknowledgement/invalid` and
  accepts nothing, so a trailer pasted unedited leaves its finding standing. An
  `acknowledgement/unused` trailer whose path and subject carry a finding with another
  trailer-answerable code names that code and asks for a trailer naming it, if the finding is
  acceptable, instead of saying nothing is left to do.
- `irminsul fix` no longer lists each held fix in plain output. It prints one line that counts
  them and names `--dry-run --confirm`, which lists them. The `change` commands never hold a fix,
  so `change transition` and `change finalize` print no held list.
- The clue `change verify` and `change finalize` give for a requirement with a single scenario asks
  whether its text names a case, a success or a failure, that no scenario shows. It used to ask
  whether a negative or failure scenario was missing, which a requirement whose one scenario is the
  refusal could only answer by ignoring it.
- `claim-provenance/evidence-drift` names every evidence file of the claim that changed after the
  doc, and its suggestion re-pins only those, with `--evidence` for each. It used to name the
  latest one and suggest `--claim` alone, which also moved a pin of the claim's other evidence
  that no longer matched for a reason the finding never named.
- `irminsul anchors --suggest` lists no code span inside an HTML comment, and `list review` reads
  no sentence on a line inside one, as it already read none on the line that opens it. The
  guiding comment `irminsul new component` writes shows a dotted method name as an example, which
  `--suggest --doc` listed as an unbound name in every new component doc.
- `diff-integrity/decision-rewritten` quotes where the record's `## Decision` first differs from
  the base, as it reads now and as it read there. Its message used to say only "accepted decision
  section rewritten", which after a later commit that only added an alternative read as a
  complaint about the alternative.
- `irminsul context --after-edit` leaves the files `paths.source_excludes` names out of its
  unmatched list, as it leaves out the files Irminsul writes, unless a claim cites one. Adding a
  fixture repository under an excluded directory listed each of its files as having no owning
  doc, an owner the config says none of them should have.
- `rfc-follow-through/stable-doc-links-draft-rfc` is reported on each line of a stable doc
  that links a draft RFC, where it used to be one finding with no line, and declares `line`:
  an ignore comment with a reason on the link's line answers it while the RFC is a draft and
  is `ignore-comment/unused` once the RFC is decided. `list lifecycle --queue` still lists
  such a doc once for each RFC it links.
- `irminsul list review --base-ref <ref>` given a ref the repository holds no object for,
  such as one not fetched, adds the repair `check --diff` names after git's own line:
  pass a ref that exists here, or fetch this one first. It does so where `HEAD` names a
  commit. The exit code stays 2.
- `irminsul anchors --doc`, `irminsul list review --doc` and the four `irminsul change`
  commands, given the path of a doc whose frontmatter does not parse or that has none, say
  that the file is not loaded and why. They said `no doc with id or path`, or `no RFC
  found`, which reads as a mistyped path for a file that exists. `irminsul context` gives
  the same reason for such a path where it said `no owning doc found`. So do
  `rfc-lifecycle/dangling-resolved-by` and `rfc-follow-through/missing-required-update-path`
  for a `resolved_by` or a required update that names such a file, where they said the doc
  was not in the graph and advised checking the path or creating the doc; `irminsul
  explain` says of the two codes that the message gives the reason for such a file.
- `irminsul explain` says, for each code of `requirement-grammar` about a task's reference,
  that only `(req: <id>)` or `(component: <id>)` at the end of a task ties it, and that a
  parenthesis of another kind, such as `(checks)` or `(requirement: x)`, is the task's own
  text. A task written that way is still accepted and reported by nothing.
- A link after a code span, a link's title, an image's title or the label of a reference link
  that wraps over a line is reported on the line it stands on. Its finding read one line
  early for each line break inside one: a broken link on line 5, after a code span that opens
  on line 3 and closes on line 4, was reported on line 4. A link after a wrapped comment,
  inline tag, link text or image description was reported on the right line already.
- A `describes:` entry that does not compile as a gitignore pattern, such as `src/[z-a].py` or one
  that ends in a backslash, is `globs/empty-describes-pattern`, which says so, and it matches no
  file for an `inventory:` entry of its doc. It ended the run in a traceback.
- The refusal of a `--delta-base` that cannot be checked out, which `context --after-edit` also
  prints in a repository with no commit, gives git's own error and no longer the command line,
  whose temporary folder had another name on each run.
- `links` checks the links of a history file, one that records past releases, for a missing file
  and a missing heading. The new setting `paths.history_docs` names them and is
  `["CHANGELOG.md"]` when it is not set, so a changelog that links a removed decision record is
  now `links/broken-link`. A history file names removed commands and code on purpose, so the
  checks that judge prose against today's code and `list review` do not read it
  ([Docs are atoms in six layers, and code has one owner](docs/decisions/docs-are-atoms-in-six-layers-and-code-has-one-owner.md)).
  `check --delta` counts a changed history file as a change to judge.
  One that is not UTF-8, such as a changelog saved as Latin-1, is
  `retired-references/guidance-unreadable`, an error, as a guidance file is.
- `check --delta` and `context --after-edit` judge a change under the docs root, a source root, a
  guidance file or a history file that `irminsul.toml` spells with `./` or backslashes, such as
  `./README.md` in `paths.extra_docs`, where they said the tree was identical to the base.
- A history file that a source root holds is left out of a search for words in the source. A name
  that only the changelog still holds is now `code-references/unknown-symbol` or
  `code-references/unknown-env-var` in a doc that names it, `anchors --suggest` does not offer the
  changelog as the place to bind it, and `list review --changed` lists no `rewritten-copy` there.
- Under `--diff`, taking a file out of `paths.history_docs` while it is still on disk, and read
  neither as a doc nor as a guidance file, is `diff-integrity/files-dropped`, an error answered
  by the trailer it prints, as for `paths.extra_docs`. Once the file is gone, or while it is
  still read so, it is the hint `diff-integrity/extra-doc-removed`. Both name the setting.
- `code-references/unknown-path` reads a path in a code span as existing when git lists it,
  tracked or untracked and not ignored, or when the walk of the source roots holds it, and no
  longer because a file is on your disk. It now reports on every machine: a generated file git
  ignores, which only a fresh clone reported; a file in a clone or worktree that sits in an
  ignored folder; a file deleted from disk that the index still holds; a path in another letter
  case than git's, which Windows and macOS let pass; a path through a symlinked folder, or into
  another repository that a Windows junction leads to, unless the config spells a source or test
  root outside the project through that link; an absolute path to a file on your disk; a
  file outside the repository that no configured root covers and that no sibling repository
  holding a configured root lists; a test file git ignores that only the walk of the test roots
  holds; and the bare name of a file inside a submodule that no configured root covers, whose
  whole path still names it. A span that names a directory holding a listed file, such as
  `docs/v1.2`, is no longer reported. A path into a sibling repository that holds a configured
  root is looked up in what that repository lists, also where it ignores the root. The disk
  answers, now for a directory too, where git finds no repository, or finds only one around the
  project that ignores it.
- `claim-provenance/evidence-path-missing` reads a claim's evidence path by the same rule, so a
  generated file git ignores, or a path in another letter case than git's, is missing evidence on
  every machine, and so is a test file git ignores that only the walk of the test roots holds.
  A directory is evidence when git lists a file under it, so an empty one, or one that holds
  ignored files only, is not. What reads evidence in the working tree follows: the seals of
  `diff-integrity`, `list review --changed`, `context --after-edit`, and
  `irminsul anchors --re-pin` and `--stale`. `globs/ambiguous-source-display` no longer counts a
  file of the docs repository that git ignores among the files one display path names.
- In a git hook, `irminsul check` asks a sibling repository, or one below the project, about its
  own history and files. The `GIT_DIR` and `GIT_INDEX_FILE` git gives a hook made it answer from
  the project's repository, so `claim-provenance/evidence-drift` reported evidence nobody had
  changed, and `--source-diff` said a base the sibling holds did not exist. In a linked worktree, a
  project in a sub-folder is answered as it is outside the hook.
- A code span longer than a file name may be, or one that leads into a folder that cannot be read,
  no longer ends `irminsul check` in a traceback on Python 3.12 and 3.13.

**Queries.**
- `irminsul context <path>` and the MCP tool `context_for_path` name under `governing_records`,
  for each path, the stable decision records that govern it, with the part each covers, and plain
  output says `governing record: (none)` where there is none. A file a record lists by name keeps
  naming it while it is deleted or moved. For `irminsul.toml` they name the record of each setting
  a stable record governs.
- `irminsul context <path>` and the MCP tool `context_for_path` list under `sign_offs`, for each
  path, the newest five `Irminsul-Reviewed` trailers that name it or its owning doc, on the commits
  that changed it, with a count of the rest.
- The meaning `list review` gives for `names-changed-code`, in the plain legend and in the JSON
  `markers`, now says that a bare name can match the only definition of that name in either
  revision and asks the reader to check what the sentence means, so a label that shares a
  deleted method's name reads as a possible match.
- `context --after-edit` counts the findings a change caused by comparing with the merge base
  of `--base-ref` and `HEAD`, where the change starts, and not with the tip of the base. When
  the base branch had moved since the branch was cut, a finding the branch inherited and the
  base then fixed was charged to the edit, and exited 1 with `--base-ref main` where
  `--base-ref <the merge base commit>` exited 0; and a finding the base then gained hid an
  identical one the branch had introduced. This holds for a base named by `--base-ref`, by
  `IRMINSUL_BASE_REF` or by `GITHUB_BASE_REF`, and for the MCP tool `context_after_edit`.
  Which runs end as not run moves both ways: a base ahead of `HEAD` on a clean tree was judged
  against the base's tip, and failed on what that tip had fixed, and is now not run, because the merge base holds the tree the change holds, and a base whose
  tip holds `HEAD`'s tree while its merge base does not was not run and is now judged. The
  reason of a run that ends so names the merge base with the ref it was found from, as "the
  merge base of `main` and HEAD (`dc82b6f`)", or the ref alone when that is its tip. `check --delta-base` still compares with the revision
  it is given.
- Every command that compares a change resolves its base by one rule, `resolve_change_base`,
  and refuses a base it cannot use with one sentence per cause, each with the repair that fits
  it, the same for every command: an empty value, a value that begins with a dash, a range
  such as `HEAD~1..HEAD`, a repository with no commit, a ref or full id the repository holds
  no object for (fetch it), a tree or a blob (name a commit), and a commit that shares no
  history with `HEAD` (fetch the full history, `fetch-depth: 0` in CI). `check --diff` used
  one sentence, "could not compute `git diff X...HEAD`; at least one ref could not be
  resolved", for every cause that git's merge base could not answer, and its sentences for an
  empty value and for no history no longer name `--diff` or `co-change`.
- `irminsul list review` with `--changed`, `--written` or `--base-ref` now reads
  `IRMINSUL_BASE_REF` and then `GITHUB_BASE_REF` when no `--base-ref` is given, as `context
  --after-edit` and the `change` commands do, where it compared with `HEAD`. So in a shallow
  pull-request checkout with `GITHUB_BASE_REF` set, `list review --changed` with no flag now
  exits 2 where it printed a list. It exits 2, as `check --diff` does, for a base that shares
  no history with `HEAD`, which it listed under a header that still named a merge base, for
  an empty value, which it read as `HEAD`, and for a range or a tree, which it listed with
  exit 0. A ref git cannot name, a blob and a missing id,
  which already exited 2, print the sentence of their cause and no longer git's `fatal:` line.
  Its `--committed-only` message without a base now says "without a base", and its `--help`
  names the two variables.
- `context --after-edit`, `change status`, `change verify` and the MCP tools now say why a
  base was not used: the sentence is the reason of the change validation, or follows the
  `unknown-baseline` blocker's words, where each said only that the base could not be
  resolved. A base that begins with a dash gets the sentence about the dash there too. A
  `--source-diff` ref that cannot be read names the source repository and the sentence.
- `irminsul list review --changed` lists, as `rewritten-copy`, a place that still holds six
  consecutive words of a sentence the change rewrote or deleted, so the copy of a corrected
  sentence in a Python string, a `#` comment or a scaffolded template is asked about as a
  copy in another doc is. The place is in a file the queue reads or in a file of the source
  roots, and a single-line HTML comment in a source file is dropped before the words are
  read. The item gives the doc and the line of the sentence that replaced the old one, or
  the line the old one had when the change deleted it, then the old sentence and the new
  one, and is a reminder and no finding. A run its own file still holds is not counted, and
  a place the change touched is not listed. An RFC, `BACKLOG.md` and a test file are not
  searched unless a setting adds the file, such as a source root that covers it, and a
  history file such as `CHANGELOG.md` is not searched even then. `--written` and a queue
  without a change
  do not carry the marker. Every item of the JSON gains `rewritten_from`, `null` for the
  other kinds, and `version` stays 2.
- `irminsul anchors --stale` lists every anchor and claim evidence pin whose file no longer has
  the pinned hash, in every doc or the one `--doc` names, read as `--re-pin` reads it. Each row
  gives the doc and line, the pin and the current hash, `reported_by`, the code of the
  finding of an enabled `claim-anchor` or `claim-provenance` that already asks about that pin
  or null, and `re_pin`, the shell-quoted command that re-pins that pin, and with `--anchor`
  any other anchor of the doc with the same `path#symbol`; `--format json` prints
  `{"version": 1, "stale": [...]}`. It writes nothing and exits 0, and with `--re-pin` or
  `--suggest` exits 2. A stale claim pin in a component doc, or behind a later doc commit,
  which no check reports, is now seen without `--re-pin --all` rewriting it
  ([A pin that no longer matches its file is listed](docs/rfcs/a-pin-that-no-longer-matches-its-file-is-listed.md)).
- `anchors --suggest --doc <doc>` also lists each code span of that doc that resolves to one
  function or class, once for each definition, with where it is defined and up to three
  test functions that name it, each as an anchor marker ready to paste: a function its language's reader calls a test, in Python one whose
  name starts with `test`, in a file under `paths.test_roots` that imports the defining
  module, whose body refers to the definition through an import of that module. A parameter, a
  fixture or a local variable spelled like the definition does not count, and a method counts
  as an attribute of its name in a test whose imports reach its class or its module. A name no
  test names is listed and said to have none, the closing line counts
  these names apart from the unbound ones, and the JSON gains a list `resolved` beside
  `unbound`, each row with the doc's `path` and `line`, the `name`, its `definition` and its
  `tests`. With no test root declared it says that no test file was read. Without `--doc` the
  output is unchanged.
- `context <path>` for a file the adoption record excepts says, before the edit, that a change
  editing it must give it an owning doc in the same change, or `check --diff` fails with
  `diff-integrity/adoption-debt-touched` (`recorded_debt` on the unmatched entry in JSON).
- `context <path>` for a file that does not exist yet answers the other paths, marks it "(does not
  exist)", and names the doc whose `describes:` glob would own it, instead of exiting 2 for the
  whole call. A path outside the repository and every source root is still refused.
- `context --after-edit` with no `--base-ref` judges the uncommitted work as the change, against
  `HEAD`: `co-change`, `diff-integrity` and `new-dependency` run on it as under `check --diff
  HEAD`, so an edit to a file the adoption record excepts fails before the first commit, not at
  the pull request. Findings that elapsed time caused are left out of that run, as under any
  diff. The verdict names the base it used (`baseline` under `validation.change` in JSON). A
  clean tree with no base still judges no change, as does `--committed-only` with no base, and
  `--base-ref <base>` is still what judges the commits a branch already holds.
- When `context --after-edit` judged a change and it introduced errors, the next action names
  `irminsul check --diff <base>` with the base the run used, and `--committed-only` when the run
  had it, in the plain output and the JSON. It named plain `irminsul check`, which runs none of
  the passes that judge a change and so listed nothing for a finding one of them raised. The
  `--after-edit` help and the MCP tool description say which run lists the errors.
- `context --after-edit` no longer fails on a certain finding that a commit trailer answers
  while a file it is about has uncommitted work, such as `diff-integrity/check-disabled` after a
  check is taken out of `checks.enabled`: the trailer belongs in the message of a commit that
  does not exist yet, so the run could not pass before that commit. The finding is listed after
  the others, under its own heading, with the trailer to write. The verdict says how many
  findings wait, and they are not among the new errors: in JSON, `awaiting_trailer` under
  `validation.change` counts them and each carries `awaiting_trailer: true`. `check --diff`
  still fails on such a finding until a commit carries the trailer, and so does `--after-edit`
  given a base, once the work is committed without one.
- `irminsul explain` says a `time` finding is left out of a run that judges a change, which is
  `check --diff` and `context --after-edit` from a base or on uncommitted work. It named `--diff`
  alone.
- `context --topic` also matches words in a doc's body prose: the text and code spans of its
  paragraphs, headings, list items and quotes, and a URL written out, bare or as an autolink.
  Code blocks, comments, the lines of a raw HTML block such as `<details>` and the destination
  of a `[text](destination)` link are not read. A doc that needs its body for any word of the
  query ranks below every doc that matches without it and is marked (`needs_body` on each topic
  result in JSON, `matched: needs body prose` in plain output). The first eight such matches
  are listed and the rest are counted and named by id, in the JSON (`omitted`, `omitted_ids`
  and `retrieve` beside `results`) as in plain output, so the MCP tool's answer is bounded
  too. A search that finds nothing no longer says to search doc bodies directly.
- `context --after-edit` leaves the baseline, the adoption record, the manifest and the guidance
  files out of its unmatched list, since none of them has an owner by design, unless a claim cites
  one as evidence.
- `list review --changed` prints what it compared with, `HEAD` or the merge base of `--base-ref`,
  and without a base, when the branch holds commits the default branch lacks, says that
  `--base-ref` covers them (JSON `base` and `note`).
- `list review` no longer splits the marker of a numbered list item, such as `1.`, into a sentence
  of its own, and without `--changed` it lists every code-naming sentence of a doc no commit holds
  yet, instead of reporting that none changed since the doc was last committed.
- `list review --changed` also queues each sentence whose code span names a function or
  class the change edited, renamed or deleted, marked `names-changed-code`, in any live doc,
  decision record's Decision or guidance file, whether or not the change opened it: a guide that
  names a function is asked about it when the function changes. A function or class is its decorators,
  its definition line and its body, and it is touched when the change leaves it other
  lines than it had at the merge base, so a deletion just below it does not touch it. One the
  change removed or renamed is found in the merge base's text, and so is one whose name a
  second definition took; in a file that no longer parses, each definition a sentence named is
  listed as changed, with no line. A function or class of any language a reader reads is
  paired, in Python, TypeScript, JavaScript, Go or Rust. A command, an
  option, an environment variable and a path are not paired with a change.
  Each item lists the name and the change's file and line, as `changed_code` in the JSON and as
  `changed:` and `removed:` lines in plain output. A sentence the change itself wrote keeps its
  one `edited` item, which carries the marker. `context --after-edit` lists none of these
  sentences, and the help of `list review --changed` names them.
- `context <path...>` names the docs that name code in each path, under `named_by` in the JSON
  and as "Docs that name code in <path>" in plain output: each live doc, decision record, read by
  its Decision alone, and guidance file with a sentence whose code span names anything Irminsul
  resolves to the path, with the number of such sentences: a function or class, a
  command, an option, an environment variable, or any other surface identity the configured
  extractors and rules give the path, such as a TypeScript export or an MCP tool. An
  option counts only when its sentence names the command that declares it, or one command alone
  declares it. An entry is the doc's path, `sentences`, the count, and `names`, the path. A file
  no doc owns has the list too. Plain output shows the eight docs with the most sentences for a
  path and counts the rest; the JSON, and so the MCP tool `context_for_path`, lists every doc.
  The help of `context` and the tool's description say so. The packet pairs every code span in
  the docs, so it takes longer than before.
- `irminsul refs` accepts any Markdown file in the repository as a target, so a brownfield page
  with no frontmatter can be asked what links to it before it is moved.
- `context --after-edit` JSON is reshaped. Each result has `input`, `owner` (only its `id` and
  `path`), and `content` only under `--include`, so owner content no longer comes back by
  default. `missing_inputs` appears only when non-empty, and `hints` is gone. The findings the
  change caused are one top-level `findings` list for the whole report, with a `fix_command` on
  each one that `irminsul fix` remediates; the plain output prints that command as a `fix:` line
  under it.
- `list review --changed` shows an edited sentence's old wording as `was`. A deletion is a sentence
  whose words the file no longer has, so merging two sentences into one is not reported as the
  removal of the second. The old and new sentences pair in order within a rewritten run, so an
  insertion before a rewrite can pair a new sentence with an old one it did not replace; both
  texts are shown. A sentence that is both moved and reworded in one edit is queued as an `edited`
  item and as a `removed-sentence`.
- `list review --changed` no longer queues the ordered list items that adding or removing an item
  only renumbered, in a Markdown file. Deleting step 2 of a list used to queue step 3 as an
  `edited` item whose `was` named the deleted step, and the old step 3 as a `removed-sentence`;
  now only the deleted step is queued. A number that changes while the file keeps as many
  ordered items is still an edit, so one item added and another removed still queues the items
  between them.
- `list review --changed` reads a change's lines whatever the user's `diff.noprefix`,
  `diff.mnemonicPrefix`, `diff.relative` and `diff.interHunkContext` git settings are, and in a
  file whose name holds a space. With one of the first three set, or for such a file, the queue
  of a change used to come back without those sentences and say nothing; with the fourth, the
  lines between two nearby edits read as changed. A rename below the git root is read whatever
  `diff.relative` says.
- `list review --changed` lists only what a change left as it was and may have made stale: the
  sentences that name a function or class it touched, the claims whose evidence it
  touched, an old owner's sentences about a file it moved, and a summary a body edit left
  behind. The sentences the change added, reworded or deleted move to `list review --written`,
  for whoever reviews the change, built as before with their `was`, `unbound-name` and
  `names-changed-code`. `--written` names a change as `--changed` does, `--base-ref` alone still
  means `--changed`, and the two flags together exit 2. The JSON of each holds `list`, `changed`
  or `written`.
- The JSON of `change status` and `change verify` reports the RFC's changed source and tests once,
  not per task. Each task has `id`, `text`, `req` and `component`; the changed files are in
  `evidence`, and one `semantic_review` clue says what to check. `evidence_measured` is a top-level
  boolean. The per-task `source_evidence`, `changed_tests` and `review_clue` fields and the
  summary's `with_source_evidence` and `with_changed_tests` counts are gone.
- The rows of `irminsul list undocumented --all --format json` no longer hold `check` and
  `severity`. A row is a managed source file no doc claims, not a finding: `check` reports
  some rows as errors and not others (recorded debt, a file the baseline holds, a file
  outside a covered directory where the repository has no adoption record, and every row
  when `uniqueness` is off), so `"warning"` was true of no row. A row keeps
  `message`, `path`, `dir`, `doc_id` and `recorded_debt`; `list undocumented --format json`,
  which prints findings, keeps its keys.
- `irminsul refs <doc>` lists the links a history file, such as `CHANGELOG.md`, holds to the doc
  among its weak hits, with a null `doc_id`, so the changelog lines to retarget are listed
  before a decision record is folded into another.
- `context --after-edit` no longer lists a changed history file, such as `CHANGELOG.md`, among
  the files no doc owns, as it lists no guidance file there, because no doc is meant to own one.

**Reading code.**
- In Python a call of `importlib.import_module` on a string literal that names a module in
  full is read as an import, under each name the file's imports give that function. So
  `import-deps/hallucinated-dependency` no longer reports a `depends_on` such a call backs,
  and `new-dependency/undeclared-new-dependency` reports one a change adds; `context` lists
  a test that imports the file it tests that way. The explanation
  of `hallucinated-dependency` now says where a dependency no import shows belongs: in a
  sentence of the body that links the other doc, not in `depends_on`.
- A language's code is read through one interface. A language profile names its reader, and
  every feature that asks what a file defines, on which lines, what it imports, what a function's
  body refers to, which functions are tests or which text a pin hashes asks that reader, where
  each used to parse Python itself: anchor pins, the definitions and tests `anchors --suggest`
  offers, the function a code span is paired with, the tests `context` ranks by their imports,
  `import-deps` and the new-dependency pass. Python's reader is its own parser, so no Python
  output changes and no Python pin moves
  ([Each language reads its code through one interface](docs/rfcs/each-language-reads-its-code-through-one-interface.md)).
- TypeScript, JavaScript, Go and Rust have readers, through tree-sitter, so those features
  reach their files:
  - A code span that names a function, a class or a type is paired with its definition and its
    lines, a method as `Type.method`, or as `Type::method` in Rust. `list review --changed`
    queues each sentence that names one a change touched, and `context <path>` counts the docs
    that name it. A span that names an exported TypeScript function now names the function,
    with all its lines, where it named the export's first line; in JSON its `kind` is `symbol`
    and no longer `exports`.
  - `context <file>` ranks the tests that import the file, and `anchors --suggest --doc`
    offers the tests that name a definition: a Go function named `Test...` that takes a
    `*testing.T`, a Rust function
    under `#[test]`, and for TypeScript, where a test is a call, the named functions a test
    file defines.
  - The `new-dependency` pass reports an import a change added between two documented
    components. `import-deps` reports a `depends_on` no import backs for Go files under a
    `go.mod` as it does for Python, and not for TypeScript or Rust, where a path alias or
    another crate can carry a dependency the reader does not follow; between two components
    of different languages it judges nothing. `irminsul explain
    import-deps/hallucinated-dependency` says so.
  - An anchor into one of these files names a definition the reader finds: a function, a type,
    a member of a type, a name bound outside a function, or in JavaScript a function assigned
    on `exports`, `module.exports` or a prototype. Its pin hashes the definition's syntax
    tree, so a comment, a change of line breaks or indentation, or a trailing comma no longer
    moves it, and a decorator, an attribute or an overload's signature above the definition is
    part of it. A whole file's pin leaves out its final newline as it does other layout, and
    code the grammar could not read is hashed with its text, so a change inside it moves the
    pin.
  - A file that holds syntax the grammar does not know, as some valid TypeScript does, still
    answers each definition and import around it.
  - A function in a block or in an object literal is not something an anchor or a code span can
    name, and `anchors --suggest` lists it as out of reach.
- A file named with a suffix a language profile lists is never read as a code name.
  `ledger.mts` and `types.cts` were, and `anchors --suggest` listed them as unbound names,
  because it kept a list of suffixes of its own that missed them.
- An anchor's `#name` is found by a finder for its file's type, and nothing searches a file's
  text for the name
  ([Claim evidence names a part](docs/rfcs/claim-evidence-names-a-part.md)):
  - In any text file, the lines between `irminsul:part <name>` and `irminsul:end <name>`,
    each in a comment, are the part `name`, and win over a definition, a heading or a key of
    that name. A name is every character up to the next space, so `valid?` and
    `Session#fetch` can be marked, without the `-->`, `*/` or `#}` of a comment that
    touches it. The region is hashed the way a whole file of its type is: through the file's
    reader where one reads it, with whitespace collapsed otherwise.
  - In Markdown, `doc.md#slug` is the section of the one heading with that slug, down to the
    next heading of its level or a higher one.
  - In TOML, YAML and JSON, `pyproject.toml#project.dependencies` is the value at that key
    path as canonical JSON, so reordering or reformatting the file, or editing another key,
    does not move the pin. A file its parser rejects, one whose value holds itself, and a
    JSON object that writes a key twice are `claim-anchor/unreadable`.
  - `claim-anchor/part-unsupported`, a certain finding, reports a part of a file whose type
    has no finder and that holds no marker of that name. `claim-anchor/missing-symbol` names
    the closest name the finder knows and says why a part marked twice, a shared slug or a
    file of several YAML documents does not resolve.
  - `anchors --suggest` offers `path#name` only where it resolves; for a name that only a
    file no reader reads spells, it offers the file.
- A claim's evidence entry may name a part of its file, `path#part`, found as an anchor's
  part is
  ([Claim evidence names a part](docs/rfcs/claim-evidence-names-a-part.md)):
  - Its pin is keyed by the entry as the claim writes it and covers that part alone, so a
    claim that cites `src/irminsul/cli.py#fix` is not asked again when another function of
    that file changes. A part with no pin is still asked about as its whole file is: the
    narrowing takes effect at the re-pin.
  - `claim-provenance/evidence-part-missing`, a certain finding, reports a part its file's
    finder does not know, with the closest names it does know, so a renamed function is
    caught as a renamed file is. `claim-provenance/evidence-part-unsupported`, also certain,
    reports a part of a file whose type has no finder and that holds no marker for it.
    An entry reported for either is not also reported as drifted, and one that ends at its
    `#` is reported as naming no part.
  - `claim-provenance/evidence-unreadable`, a hint, reports an entry whose file could not
    be read: a part of a Python file with a syntax error, of a key file that does not parse
    or of a JSON object that writes a key twice, and a pinned whole file with no hash to
    compare. A pinned whole file like that was reported as `evidence-drift`, where its doc
    is judged for drift, with a suggested re-pin that exited 0 having moved nothing; it is
    now judged for no drift, and the hint, answered by fixing the file, is reported in every
    layer, a draft and a doc newer than the file included.
  - `anchors --re-pin --evidence` takes an entry as the claim spells it, part included, and
    a bare path selects every entry of that file. A re-pin of a claim drops a pin on a
    spelling the claim no longer cites, also when `--evidence` narrowed it to another entry.
  - `claim-anchor/missing-symbol` and `part-unsupported` name the closest names in the same
    way, where they named one only when it was nearly the same.
  - The command an `evidence-drift` or a `claim-anchor` finding prints spells each word
    for a shell where it printed it bare: in double quotes for a path with a space or a
    word with an apostrophe, and in single quotes for a key written `tool."a.b"`. Each of
    the three runs as printed in Git Bash and in PowerShell 7; Windows PowerShell 5.1 and
    `cmd.exe` misread the quoted key.
- The review queue and the seals read a part of a file
  ([Claim evidence names a part](docs/rfcs/claim-evidence-names-a-part.md)):
  - `irminsul context` and `irminsul list review --changed` match an evidence entry to a
    file by its path, so a claim that cites `src/irminsul/cli.py#fix` is listed for
    `src/irminsul/cli.py`, where an entry with a part matched nothing. After a change such a
    claim is asked about only where its part may have changed: another function of the file
    asks nothing, and a part that cannot be read at an end of the change always asks.
  - `diff-integrity/claim-removed` counts a removed claim's `path#part` entry as still there
    unless it is gone, where it took every such entry for gone and reported nothing. A part
    is gone when its file is missing, its file's type has no finder and no marker names it,
    or its file's finder knows no such name; a name the
    file still holds without resolving, as a heading two share, and a part of a file that
    cannot be read are still there. Under `--committed-only` what is there is read at
    `HEAD`, where it was read from the disk.
  - `diff-integrity/governing-claim-changed` is no longer reported for a change to a
    governing claim's evidence that takes out only entries that are gone, such as a
    renamed function or file, or that takes none out: adding an entry or reordering them.
    `list review --changed` and `context --after-edit` list a governing claim whose set of
    entries the change rewrote, naming what it wrote. Taking out or replacing an entry
    whose target is still there is reported as before.
- `claim-provenance/evidence-drift` judges the claims of every stable doc, whatever its layer,
  where it judged the foundation and architecture layers alone, so a claim in a component
  doc, a guide or a decision record raised no drift when its evidence changed
  ([Claim evidence names a part](docs/rfcs/claim-evidence-names-a-part.md)).
- A language profile lists what the checks leave out or look past for its language: the
  files no doc is asked to claim, the directories and compiled files its tools write, the
  directories of installed code and the file that marks an installed environment, and its
  launchers and interpreter. `uniqueness`, the source walk, the file index and
  `inventory-drift` read them there, where the source walk kept a list of Python's names
  and the other three lists of Python's and Node's, and report what they reported.
- A language profile holds the pattern that reads an environment variable in its language,
  `env_var_pattern`, where the `env-vars` extractor held one per language. `irminsul surface
  env-vars` prints what it printed.
- A Python file saved with a UTF-8 byte order mark is parsed as the file without it. It did
  not parse, so it defined nothing, an anchor into it was `claim-anchor/unreadable`, and no
  code span named its functions, though Python runs such a file. A surface rule, a
  framework pack and the exports extractor read any file without the mark too: a guard or a
  pattern anchored at the start of a line missed line 1, so a Flask app whose import is its
  first line put no route on the surface, and an `export` on the first line of a TypeScript
  file was not on the exports surface.
- `import-deps` no longer reports a `depends_on` of a doc that owns a Python file with a
  syntax error, or a Python or Go file that is not UTF-8. None of that file's imports is
  read, so a missing one proves nothing: with `from billing import invoice` above a broken
  line, the true `depends_on: billing` was reported as hallucinated.
- tree-sitter is a required dependency: `tree-sitter` 0.26.0 with the TypeScript, Go and Rust
  grammars, each pinned to one version because a pin hashes the tree it gives. They ship
  wheels for CPython on Linux, macOS and Windows; on musl ARM64, PyPy or a free-threaded
  build, installing Irminsul compiles C code. An exact pin conflicts with another tool in the
  same environment that needs another version, so install Irminsul in an environment of its
  own, as `pipx` and `uv tool` do. Reading these languages costs about a millisecond or two a
  file on each `check` and `context` run.
- `claim-anchor/unreadable` names a second way to answer it: where the code is valid and the
  reader cannot parse it, anchor a definition the reader does find, or the whole file.

### Known limitations

These are the gaps a reviewer still has to cover. Most are places where a green run proves
less than it looks.

- **The scaffolded gate does not fail on hints.** `co-change/unreflected-change`,
  `claim-anchor/pinned-drift` and `claim-provenance/evidence-drift` say that code moved and its
  doc may not have. The workflow prints them and passes unless you set `fail-on: hint`.
- **One edit makes a whole doc look current.** `co-change` accepts any change to the words of
  the owning doc, so a section the code change made false can sit beside the edited line.
- **Sentences are re-asked through the functions, classes and types they name.**
  `irminsul list review --changed` does not pair a changed command, option, environment
  variable, constant or file with the sentences that name it. Tie such a sentence, or one that
  names no code, to the code with an anchor or a claim.
- **A stale claim pin can hide behind a doc commit.** `evidence-drift` falls back to commit
  times, so a doc committed with its evidence or after it reports nothing. `irminsul anchors
  --stale` lists such pins and fails no run; `irminsul anchors --re-pin --doc` moves all of a
  doc's pins, re-read or not.
- **`governs:` does not re-ask a decision record.** `irminsul context` names the record before
  an edit. After it, a Decision that neither names the changed function or class nor anchors the
  code is not asked about.
- **The text of an implemented RFC cannot be edited.** Its comments can, so an anchor or an ignore
  comment there can be mended, and so can a link to a doc the same change renames. When a doc it
  links is deleted, or a source file it links is moved or deleted, record the broken link in the
  baseline as section 4 above says, or fold the RFC into its decision record and sign off the
  removal.
- **A link to a file git ignores passes on your machine.** `links` asks the disk, so such a link
  fails first in CI. A code span that names the file is a warning in both places.
- **A folder with no doc can pass.** Without an adoption record, an unclaimed file is reported
  when it sits near documented ones. `irminsul list undocumented --all` shows the rest.
- **Tests outside the source roots are not read until you declare them.** `irminsul init` writes
  no `paths.test_roots`, so such a test with no owning doc is not reported. Declare the roots
  before `irminsul adoption init`, which then records existing tests; declared later, each
  unlisted test is an error.
- **Setting a doc to `draft` quiets it.** Errors that mark an unfinished doc, such as a missing
  section, become warnings that fail no run, and no finding says the doc was stable before.
- **The gate seal is textual, and a sign-off is a sentence.** The seal covers files under
  `.github/workflows/` and action files that mention irminsul, not a script they run, a reusable
  workflow in another repository or branch protection. An `Irminsul-Reviewed` trailer needs a
  reason; Irminsul does not check who wrote it or whether it is true.
- **An adoption boundary is checkable, not approved.** A file merged the day before adoption
  counts as old debt, and a record pushed straight to the default branch skips the checks on a
  first record. Review the adopting commit.
- **With code and docs in two repositories, less of a change is read.** `--source-diff` brings
  `co-change` to a code pull request, but `list review --changed` and `context --after-edit` do
  not judge the code repository's change. Renaming a file that `describes:` names by exact path
  fails the pull request on each side, which a glob avoids. Treat this layout as unsettled.
- **Smaller gaps.** An unpinned anchor is an info hint that fails no run, and an RFC's
  `supersedes:` is not checked. Deleting a whole doc lists none of its sentences for re-reading,
  and a setting the installed version no longer has is not compared with the base.

## v0.4.1

The 0.4 release on Irminsul's restarted history, and the one to install. 0.4.0 was published
from a history that `main` no longer holds, so it is withdrawn: its tag and release page are
removed, and its PyPI files stay, so an install that pins 0.4.0 still works. 0.4.1 holds
everything in 0.4.0 and the changes below.
From 0.4.0, the one edit an upgrade can need is a link written for a heading's old slug, which
`links/unknown-anchor` now reports. The known limitations listed under 0.4.0 still hold.

### What changed

- `check --diff` no longer compares a change with the accepted RFCs' `affects`:
  `change-binding/touched-but-undeclared` and `change-binding/declared-but-untouched` are
  removed, because a pull request is for one RFC and the union of all of them is not that RFC.
  `change verify <rfc>` and `change finalize <rfc>` compare it with the RFC they are given, as
  before. `change-binding` keeps `missing-affects` and `unknown-component`, and no longer counts
  as a check that reads commit history.
- `code-references/option-not-on-command` reads a Typer command's options the way the
  `cli-options` surface does, so an option declared through a module-level alias or by a
  default value is found on its command, and a docstring that mentions an option no longer
  counts as declaring it.
- `rfc-follow-through/missing-required-update-path` no longer reports a `required_updates`
  entry of `kind: create` before its RFC is implemented, since the doc is what the
  implementation writes. Finalizing the RFC still requires it to exist.
- `supersession/status-not-deprecated` accepts `status: removed` on a superseded doc as well
  as `deprecated`, so the step `stale-reaper` recommends for an aged deprecated doc no longer
  fails the check; `irminsul fix` leaves a removed doc as it is.
- `phantom-layer/hollow-layer` and `layer-under-construction` count a doc in any folder
  beneath the INDEX's folder as content, so a layer whose docs all live in subfolders is no
  longer reported as hollow.
- `links/unknown-anchor` anchors a heading as GitHub does: `## Scope & Limitations` is
  `#scope--limitations` (no hyphen collapses), a repeated heading is `-1`, `-2`, and a
  percent-encoded fragment is decoded. A link written for the old slug, such as
  `#scope-limitations`, is now reported; it never worked on GitHub.
- An RFC is written in two parts: an owner's part first (Summary, Problem, How it works, Cost
  and risk, Decisions) and an agent's part from `## Design detail` on (Requirements and Tasks
  as before). Every RFC declares `weight: small` (a sign-off: Summary and Decisions only) or
  `weight: large`. `irminsul new rfc` writes the large shape and `irminsul new rfc --small` the
  small one ([RFCs have four states, and git history seals decided records](docs/decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)).
- New check `rfc-structure`, for draft and accepted RFCs: a missing weight, a missing or empty
  owner's section, and an owner's section after `## Design detail` are errors, and an owner's
  paragraph with four or more code spans is a hint. An existing config lists its checks, so it
  runs only once added to `checks.enabled`; `irminsul init` enables it.
- `irminsul refs` lists everything that names a doc: an RFC whose `resolved_by` names a
  decision record is listed under that record, at the key's line, and no longer the record
  under the RFC, and `context`'s `depended_on_by` follows. Links in guidance files, such as the
  root `AGENTS.md` and `docs/AGENTS.md`, count as weak hits with a `doc_id` of `null`, and a
  guidance file can itself be the target.
- A frontmatter value that starts with `!`, which YAML reads as a tag, gets a parse error that
  says to quote it.

## v0.4.0

A breaking upgrade from 0.3.0. It removes the commands, flags, checks and finding codes that
answered a question another one already answers, merges what remained into one command per
question, and makes the everyday runs faster. A removed spelling stops with exit 2, and six
of them name their replacement. A repository that adopted 0.3.0 needs a few targeted
edits, listed under *Upgrading from 0.3.0*, and one decision record in its upgrade change.

### What changed

**Commands** ([One command per question, and one rule per flag](docs/decisions/one-command-per-question-and-one-rule-per-flag.md)).
- The baseline and the adoption record have commands of their own: `irminsul baseline init`
  and `baseline update`, `irminsul adoption init` and `adoption update`.
- `context <path...>` and `context --topic <query>` run no checks. `context --after-edit` does,
  and with a base (`--base-ref`, `IRMINSUL_BASE_REF` or `GITHUB_BASE_REF`) it judges the change
  `check --diff` judges, so `co-change` and `diff-integrity` speak before you commit.
- `check --only <check>` runs any registered check and takes a comma list, as `fix --only`
  does. `--committed-only` leaves uncommitted work out of a change. `anchors --re-pin --doc`
  takes `--claim`, `--evidence` or `--anchor` to re-pin only what you re-read.

**Checks and findings.**
- New certain codes: `frontmatter/missing-summary`, since every doc carries a one-sentence
  `summary:` that the agent manifest lists
  ([Docs are atoms in six layers, and code has one owner](docs/decisions/docs-are-atoms-in-six-layers-and-code-has-one-owner.md));
  `frontmatter/retired-field`; and `diff-integrity/gate-file-changed`. New hint:
  `code-references/unknown-path`, a code span written like a file path that names no file.
- Under `--diff`, every config setting and every workflow or `action.yml` that mentions
  irminsul is compared with the merge base, and gate strength is no longer scored: an edit is
  answered by a stable decision record the change adds, naming it in its `## Decision`
  ([A change may not lower its own gates](docs/decisions/a-change-may-not-lower-its-own-gates.md)).
- `check --diff <base>` judges from the merge base to the working tree, uncommitted work
  included, and `--diff HEAD` means that work alone
  ([A change is judged from its merge base to the working tree](docs/decisions/a-change-is-judged-from-its-merge-base-to-the-working-tree.md)).
- The checks that judged what prose means from word lists are gone: `liar`, `reality`,
  `section-reference`, `terminology-overload`, the `claim-provenance` hints that asked prose
  for a claim, and `glossary-discipline/redefined-term`; `list review` selects by facts too
  ([Derive facts and leave meaning to the reader](docs/decisions/derive-facts-and-leave-meaning-to-the-reader.md)).
- A code span is a literal mention, so `prose-file-reference` judges plain text only
  ([Code is named in code spans and bound by anchors](docs/decisions/code-is-named-in-code-spans-and-bound-by-anchors.md)).
  Links resolve as GitHub resolves them, `<a href>` included. Frontmatter is read as YAML 1.2.
  A baseline records certain findings only
  ([A baseline holds certain findings and grows only by decision](docs/decisions/a-baseline-holds-certain-findings-and-grows-only-by-decision.md)),
  and the `change` commands judge an RFC by one gate
  ([RFCs have four states, and git history seals decided records](docs/decisions/rfcs-have-four-states-and-git-history-seals-decided-records.md)).
- A Python anchor or claim pin hashes the syntax tree, not `ast.unparse`, whose output changes
  between Python patch releases, so a pin written on one interpreter matches on every other
  ([Code is named in code spans and bound by anchors](docs/decisions/code-is-named-in-code-spans-and-bound-by-anchors.md)).
- Surface rules are `[[surface.rules]]`, and a language profile's `suffixes` is the one list
  of its files: TypeScript's include the JavaScript suffixes, and Ruby is no longer read for
  environment variables
  ([Surface rules and language profiles are data](docs/decisions/surface-rules-and-language-profiles-are-data.md)).

**The agent guidance `init` writes** ([Agents get stateless read-only queries and one written loop](docs/decisions/agents-get-stateless-read-only-queries-and-one-written-loop.md)).
The loop and the posture live once, in the root `AGENTS.md` between
`<!-- irminsul:agents-start -->` and `<!-- irminsul:agents-end -->`; an `AGENTS.md` you
already have gains that section at its end, and `init --force` replaces only the section.
`.claude/skills/irminsul/SKILL.md` is a pointer of under 200 words, where 0.3.0 wrote a
1,200-word copy. `init` detects Go and Rust, and `seed` writes only the principles doc and the
overview ([Init adopts in two layouts, and seed fills two docs](docs/decisions/init-adopts-in-two-layouts-and-seed-fills-two-docs.md)).
The MCP server refuses every call once irminsul's own code changes on disk under it.

**The Action** ([CI runs each gate once, and the Action takes typed inputs](docs/decisions/ci-runs-each-gate-once-and-the-action-takes-typed-inputs.md)).
New inputs `path`, passed as `--path`, and `source-diff`, passed as `--source-diff`, are empty
by default; `profile` and `strict` are gone. The `docs-pr.yml` that `init` writes has no
`paths:` filter, and the `siblings` workflows call the Action with `path` naming the docs
checkout instead of installing the CLI.

**Speed.** On this repository's own v0.3.0 tree with the same checks, `irminsul check` takes
2.8 s where 0.3.0 takes 6.7 s (9.2 s with its default set), on one Windows machine.
`context <path>` answers in about a second, where 0.3.0 ran every check unless given
`--before-edit`, and `change finalize` runs the checks once instead of twice.

### Upgrading from 0.3.0

Move the CLI and the workflow pin in the same change: 0.4.0 refuses a config that names the
removed checks, and 0.3.0 refuses one with `[[surface.rules]]`. Python 3.12 or newer, as
before. Do not repair with `irminsul init --force`, which replaces every scaffold file.

**1. The config does not load (exit 2) until it is edited.**
- Delete `"liar"`, `"reality"`, `"requires-env"`, `"terminology-overload"` and
  `"section-reference"` from `checks.enabled`; every config 0.3.0's `init` wrote names all
  five. Delete any `forbid_speculation` layer key, `[checks.terminology_overload]` table and
  `prose_named` key.
- Rename each `[[checks.inventory_drift.generic]]` to `[[surface.rules]]` and write
  `glob = "x"` as `globs = ["x"]`, as the error says; `--diff` does not report the rename.
  Ruby's environment variables need a `[[surface.rules]]` rule of kind `env-vars`.

**2. Removed commands and options exit 2.** The first four rows print what replaced them, such
as `` `--strict` is now `--fail-on hint,time` ``; the rest get the CLI framework's
`No such option` or `No such command`.

| 0.3.0 | 0.4.0 |
|---|---|
| `check --init-baseline`, `--update-baseline` | `irminsul baseline init`, `baseline update` |
| `check --init-adoption`, `--update-adoption` | `irminsul adoption init`, `adoption update` |
| `check --strict` | `check --fail-on hint,time` |
| `context --before-edit <path>` | `context <path...>` |
| `context --changed` | `context --after-edit` |
| `--profile` on `check`, `fix` and `context` | `checks.enabled`, or `--only <check>` |
| `fix --check <check>` | `fix --only <check>` |
| `list review --base <ref>` | `list review --base-ref <ref>` |
| `check --base-ref`, `--head-ref` | `check --diff <base>` |
| `--dry-run` on `change transition`, `finalize` | the same command without `--confirm` |
| `seed --json` | the answer flags with `--no-interactive` |
| `refs --symbol <name>` | a text search of the tree |
| `status` | `orient` for coverage, `check` for findings |
| `regen agents-md` | `irminsul fix` |
| `list orphans`, `list stale` | `check --only orphans`, `check --only stale-reaper` |
| `change graph`, `change impact` | the RFC's `supersedes` and `depends_on`; `context --after-edit` |
| `check --pin-adoption-sources` | nothing: no release wrote an unpinned record |
| `irm` | `irminsul` |

**3. Exit codes.** `refs`, `explain` and `context` exit 2 rather than 1 for an argument that
names nothing (a missing doc, an unknown code, a missing path), and so does a git failure
under `context --after-edit`. `baseline init` and `adoption init` exit 1 when the file already
exists, where `check --init-baseline` exited 2. Exit 1 still means a command ran and refused
what it found, as `change finalize` now does on a tree with uncommitted work.

**4. JSON and MCP.** A finding's `category` key is gone: read `code`. `context` drops
`validation.checks_passed` (read `validation.repository.state`) and `workflow`, and its `mode`
is `path`, `topic` or `after-edit`; `change status` and `verify` rename `test_evidence` to
`changed_tests`. Over MCP, `context_changed` is `context_after_edit(base_ref)`,
`context_for_path` takes a list, `check` takes `only` for `profile`, and `change_impact`,
`binding_readiness` and the `list_docs` kinds `orphans` and `stale` are gone.

**5. The docs.** These are the findings 0.4.0 adds to a 0.3.0 tree.
- `frontmatter/missing-summary`: give every doc a one-sentence `summary:`, each INDEX and the
  `adopt-irminsul` record included; only an accepted record's `## Decision` is sealed. An
  implemented RFC is passed over.
- `frontmatter/retired-field`: rename `tests:` to `recommended_tests:`; delete `superseded_by:`;
  replace `requires_env:` with an `inventory:` entry of kind `env-vars`; delete an inventory
  entry's `fingerprints` and anchor the symbol. A duplicate key, or a block that does not open
  on line 1, is now `frontmatter/parse-error`.
- Delete each ignore comment naming a removed check or code (`ignore-comment/unknown-check`).
  `irminsul:ignore prose-file-reference` is now `ignore-comment/certain-finding`: delete it, or
  name `code-references` where its span is an example path. The same comment answers the
  `code-references/unknown-path` hints on the scaffold's examples, `components/foo.md` in
  `docs/CONTRIBUTING.md` and `@AGENTS.md` in `AGENTS.md`, as 0.4.0's scaffold does.
- A link that climbs out of its repository is now `links/broken-link`: link a file in another
  repository by its full URL, or, where that repository holds a source or test root of the
  project, name it in a code span.
- `foundation-readiness` reads a marker 0.3.0 scaffolds lack, so it no longer reports an
  unedited 0.3.0 principles doc or overview. Re-read them.
- `baseline update` drops entries for removed checks. To hold the new findings instead, delete
  the baseline, run `irminsul baseline init`, and name the file in the record of step 8.
- Every anchor and claim pin 0.3.0 wrote reads as `claim-anchor/pinned-drift` once, though no
  code changed, because 0.4.0 hashes a Python pin over its syntax tree. In a commit of its own,
  before any other edit, run `irminsul anchors --re-pin --all` twice: a claim that cites a doc
  changes when the first pass re-pins that doc's anchors. This is a format migration, the one
  time a whole-tree re-pin is right.

**6. The agent guidance.** Nothing makes you replace the 0.3.0 `AGENTS.md`, skill and
`docs/guides/agent-protocol.md`, but they send an agent to `context --before-edit`,
`context --changed`, `regen agents-md` and `refs --symbol`. Delete
`.claude/skills/irminsul/SKILL.md`, and `AGENTS.md` and `agent-protocol.md` if you never
edited them, and run `irminsul init`: it writes only missing files, and appends its marked
section to an `AGENTS.md` you kept, linking an `#acting-on-a-finding` heading that a kept 0.3.0
`agent-protocol.md` lacks. In what you kept, `docs/AGENTS.md` and `docs/README.md`, replace
those commands as the table says.

**7. CI.** A workflow pinned `huajie-zhong/irminsul@v0.3.0` keeps running 0.3.0, since the
Action installs the CLI from its own ref. When you move it to `@v0.4.0`, replace `strict: true`
with `fail-on: hint,time` and delete `profile:`: GitHub only warns about an input an action
lacks, so the run would quietly ask less. Delete the `paths:` filter in `docs-pr.yml`, which
leaves out test roots, so a required check stays Pending on a pull request touching only
tests. A 0.3.0 `siblings` workflow runs `pip install "irminsul==0.3.0"`: change the version in
`docs-pr.yml`, `docs-nightly.yml` and the code repository's `code-pr.yml`.

**8. One decision record.** 0.4.0 judges the upgrade change, and reports
`diff-integrity/check-disabled` for each check dropped and `diff-integrity/gate-file-changed`
for each workflow edited. Add a record with `irminsul new adr "<title>"` to that change, set
`status: stable` and a `summary:`, and in its `## Decision` name the five checks, each
workflow file by its path, and the baseline file if step 5 re-created it, each in a code span.

### Known limitations

These are the gaps a reviewer still has to cover. Each is a place where a green run proves
less than it looks.

- **Claim evidence in component docs is never re-asked.** `claim-provenance/evidence-drift`
  judges the foundation and architecture layers only, yet `anchors --re-pin --doc` still moves
  a component claim's pins, acknowledging code nobody re-read. In any layer, a pin that no
  longer matches falls back to commit times, so a doc committed after its evidence hides it.
- **One connection makes a whole doc look current.** `co-change` is satisfied by an edit
  anywhere in the owning doc, and a sentence that names, anchors or claims no code is never
  re-asked when that code changes.
- **The gate seal is textual.** It covers `.github/workflows/` files and `action.yml` files
  that mention irminsul. A script a workflow runs, a reusable workflow from another
  repository and branch protection are outside it, and a record naming a file excuses any edit.
- **A removed setting is not compared.** The base config is read through the current schema,
  which drops keys it lacks, so a change that removes or renames a setting is never judged.
- An ignore comment cannot answer a finding without a line: every `co-change`,
  `diff-integrity` and `history-depth` finding, and `claim-provenance/evidence-drift`. A
  comment naming one of those passes is never reported unused, nor are its other names.
- `claim-anchor/unpinned` is an info hint that never fails a run, so an anchor pasted from
  `anchors --suggest` can stay unpinned and never notice its code changing.
- An RFC's `supersedes:` is not checked, a code span naming a module-level constant is not
  paired with its definition by `list review`, and `list review --base-ref` queues nothing for
  a doc deleted whole.
- **An adoption boundary is checkable, not approved.** Git proves that a path existed at the
  pinned revision: a file merged the day before adoption is debt exactly like one there for a
  year, and a record pushed straight to an unprotected default branch skips the only base case
  the inductive validation has. Review the adopting commit.
- **A source-repository gate reports until it is required**, and nothing seals it, since it
  lives in a repository the docs gate cannot read. `--source-diff` reaches only touch-to-own
  over recorded debt, so a source change whose owning doc was not updated goes unreported.
- The adoption record names exact paths, so a moved file is documented at its new path.
  Cross-repository adoption shipped without a clean external review; treat it as unsettled.

### Decision records

Each change above links the record that is its reason; all fifteen are in `docs/decisions/`.
Two hold rules the others build on: [Finding classes decide what blocks](docs/decisions/finding-classes-decide-what-blocks.md)
and [Authority follows the kind of claim](docs/decisions/authority-follows-the-kind-of-claim.md).

## v0.3.0

The first release from this repository, and a breaking upgrade from 0.2.0 on PyPI.

### What Irminsul does

Irminsul is a Python CLI (`irminsul` / `irm`) plus a composite GitHub Action that checks a
repository's `docs/` tree against its code in CI. Every check is deterministic: the tool
makes no model calls, and a run is reproducible from the repository alone.

- **Structure.** Validated frontmatter, `describes` ownership of every source file,
  resolving links and globs, tests declared for component docs, and an RFC lifecycle bound
  to repository evidence.
- **Derived surfaces.** `irminsul surface` rebuilds a code surface on demand — `cli`,
  `cli-options`, `env-vars`, `exports`, `http`, `mcp`, or a kind the project configures —
  from framework packs for Typer, Click, argparse, FastAPI, Flask, MCP tools, cobra, clap,
  commander, and Express. A doc links or derives rather than hand-copying, and `liar`
  reports prose that hand-lists a derivable surface.
- **Curated knowledge stays honest.** `inventory:` watches a named subset of a surface,
  anchored claims pin prose to a symbol's current shape, and `irminsul list review` queues
  the sentences whose code changed after the doc.
- **Agents.** `irminsul orient`, `context`, `refs`, `check` and `explain` are available
  over the CLI and a read-only MCP server, and `irminsul fix` applies the remediations a
  check supplies for its own findings.
- **An existing backlog does not have to be paid off first.** `check --init-adoption`
  records every managed file that has no owning document today, by exact path, so ownership
  can be switched on over a repository that has never had it. Those files are excepted from
  the one finding that says a file has no owner — nothing else. Every check runs on them
  from the first day, and each exception retires the moment its file gains an owner, is
  deleted, or is moved. The record only shrinks: the pull-request gate refuses a change that
  grows it, that edits recorded debt without documenting it, or that hands back an exception
  the merge base had already retired.
- **Documentation and code may live in separate repositories.** In the `siblings` layout a
  declared source names the code repository and the branch whose history an adoption
  boundary has to sit on. Each recorded entry states which repository it came from, and each
  is checked against the pinned revision on every run — a boundary that cannot be read fails
  the run rather than passing quietly.

### Adopting it

```
pipx install irminsul && cd your-repo && irminsul init
```

`init` scaffolds `docs/`, `irminsul.toml`, CI workflows, and the agent-harness wiring, in
either the `same-repo` or `siblings` layout.

**Two starting states, two commands, and they are not interchangeable.**
`check --init-baseline` records the *findings* an existing tree already has.
`check --init-adoption` records the *files nobody has documented yet*. A baseline cannot do
the second job: on the day you adopt, no document claims anything, so no directory is
covered and the ownership findings do not exist yet — by the time they appear they are new
findings, which a baseline is forbidden to absorb. Run the adoption record if `check`
reports unowned source files you are not ready to document. Both only ever shrink.

For a docs repository beside a separate code repository,
`irminsul init --topology siblings --code-repo <spec>` scaffolds the workspace and writes a
second workflow for the code repository to copy in. To *adopt* from that repository, declare
it:

```toml
[[paths.sources]]
name = "engine"
path = "../code"
ref = "origin/main"
```

`ref` is the history the boundary must be part of; a bare branch name is refused, because in
a checkout that is the local branch. Both checkouts need `fetch-depth: 0` so the pinned
revision is present.

Irminsul reports. Whether a finding blocks a merge is branch protection on your repository,
which this tool can neither set nor see — `init` prints the check names to require, in each
repository.

Every finding carries a class that decides whether it blocks — **certain** (the tree
provably breaks a rule), **hint** (needs judgment), or **time** (elapsed time or the
outside world). `irminsul explain <code>` prints the class, what the code means, and how
to fix it.

Python 3.12 or newer.

### Known limitations

These are the gaps a reviewer still has to cover. Each is a place where a green run proves
less than it looks.

- **The gate seal reads two spellings of the gate.** `diff-integrity/gate-weakened` scores
  an `irminsul check` run step and the published Action (`owner/irminsul@ref`). It does not
  see a gate called as a local action (`uses: ./…`), from a fork, or from the Docker image;
  a narrower `--profile`; a narrower `paths:`, `paths-ignore:` or `branches:` filter; or a
  step made non-blocking with `continue-on-error`, `if: false`, or `|| true`. A workflow
  changed in one of those ways needs a reviewer's eye.
- Gate strength is totalled per triggering event, so a flag moved between two workflows
  that run on the same event balances.
- An ignore comment cannot suppress a finding that carries no line, which is every
  `co-change`, `diff-integrity` and `history-depth` finding and
  `claim-provenance/evidence-drift`. A comment naming one of those three passes is never
  reported as unused.
- The MCP `check` tool, `irminsul context` and `irminsul status` run the registered checks
  *and* the passes no run may omit — `history-depth` and the adoption-record validation —
  but not the unused-ignore-comment audit, which needs the set of checks that ran to know
  whether a comment went unused. So they can report fewer errors than `irminsul check` does,
  by that one audit. `irminsul orient` reports only what elapsed time caused, which is what
  it is for.
- Several prose checks read a fenced block by toggling on any line that opens with three
  backticks or tildes, so a four-backtick example quoting a fenced block can be misread: an
  anchor written as an example is reported as `claim-anchor/missing-file`.
- A Python anchor binds a function or a class, not a module-level constant.
- `claim-provenance/evidence-drift` and the hints that ask prose for a claim run only in
  the foundation and architecture layers.
- **An adoption boundary is checkable, not approved.** Every comparison rests on a revision:
  git proves whether a path existed there, and nothing more. For a file in this repository
  that revision is the merge base; for one in a declared source it is the pin, which
  `--init-adoption` takes from the merge base of the source checkout and the declared `ref`,
  so a commit on a branch anybody can push cannot become the boundary. What no comparison
  here can establish is that the adopting *moment* deserved to be it: a file merged to that
  history the day before adoption is recorded as debt exactly like one that had been there
  for a year. That is the deliberate cutoff — the approved snapshot as of adoption — and
  telling the two apart is the review of the adopting commit. Naming a ref is also not a
  claim that the branch is protected.
- **A record written past the gate is history as far as this tool can tell.** Validation is
  inductive: the change that creates a record is checked, and every later change against the
  one before it. A record pushed straight to an unprotected default branch skips the only
  base case that chain has.
- **A source-repository gate reports until it is required.** The workflow `init` writes for
  the code repository runs the check on that repository's pull requests, and nothing here can
  make it block a merge — that is branch protection over there. Nor is it sealed the way
  `diff-integrity` seals the workflows in the docs repository: it lives in the other
  repository, which this gate cannot read. Between two docs pull requests, a source-side
  change that removes an owner is caught only by that repository's own required check.
- `--source-diff` reaches touch-to-own over recorded ownership debt and nothing else. A
  source change whose owning doc was not updated is still not reported; co-change across a
  repository boundary would change what an existing check means in one layout only.
- The adoption record names exact paths, so moving a recorded file means documenting it at
  the new path — the exception does not follow the move. That is deliberate, since an
  exception that followed moves would let a repository rename its way out of documenting
  anything, but it does mean a large mechanical move lands as ownership work. Deleting a
  recorded file in a *source* repository is exempt, because the record lives in the docs
  repository and that pull request cannot change it.

### Upgrading from 0.2.0

**A scaffold written by an earlier version needs one targeted edit.** `irminsul init` and
`irminsul seed` used to write one sentence into `docs/architecture/overview.md` that now
fails while that doc is a draft, as `prose-file-reference/unlinked-reference`:

> Container-level (C4 L2) detail belongs in `containers.md`.

Edit that one sentence. Either drop the file name, as the templates now do ("belongs in a
containers doc of its own"), or create `docs/architecture/containers.md` and link it as
`[containers](containers.md)`.

Do not repair it with `irminsul init --force`: that replaces the whole file, and every
other scaffold file, with the template.
