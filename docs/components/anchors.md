---
id: anchors
title: Anchored prose claims
status: stable
describes:
  - src/irminsul/anchors.py
  - src/irminsul/binding.py
  - src/irminsul/evidence.py
  - src/irminsul/parts.py
depends_on:
  - checks
  - context
  - docgraph
  - frontmatter
  - git
  - languages
  - surface
owns_tests:
  - tests/test_a_marker_is_a_comment_the_parse_found.py
  - tests/test_binding.py
  - tests/test_claim_part_rules.py
  - tests/test_claim_parts.py
  - tests/test_cli_anchors.py
  - tests/test_parts.py
summary: Anchored prose claims pinned to code.
implements:
  - acknowledge-a-reviewed-co-change-or-evidence-drift
  - a-sentence-about-behaviour-is-anchored-to-the-test-that-asserts
  - a-pin-that-no-longer-matches-its-file-is-listed
  - claim-evidence-names-a-part
  - a-doc-is-read-through-its-one-parse
---

# Anchored prose claims

This component pins a prose claim to the code it describes. Where `co-change` asks
the blunt question "did a file this doc claims change?", an anchor asks the precise
one: "did *this symbol* change since this paragraph was last verified?"

## How it stays precise

A paragraph carries an inline marker naming a file and (optionally) a symbol, plus a
content hash. `resolve` asks the [reader](languages.md#readers) of the file's language for
the canonical text of the symbol's definition and hashes that, which is why this component
depends on `languages`. In a Python file it is the
**syntax tree** of the definition, not its raw text: `_canonical` writes out each node's type and fields, never
its position, so reformatting or editing comments does not trip the claim, while a
docstring edit or any other real change to the code does. That text depends on the tree
alone, not on how an interpreter prints code, so a pin written on one Python version holds
on every version that parses the code to the same tree, as a CI matrix needs
([Code is named in code spans and bound by anchors](../decisions/code-is-named-in-code-spans-and-bound-by-anchors.md)).
A name is bound by a function, a class, or
an assignment, so a threshold or a registry can be anchored as readily as a function,
and a constant's hash covers its whole assignment statement: two names bound by one
`A, B = ...` share a hash, and an edit to either re-asks both claims. In a TypeScript,
JavaScript, Go or Rust file it is the tree the language's grammar gives, written without
its comments and without the layout a formatter chooses, such as a line break or a trailing comma
([languages](languages.md#typescript-javascript-go-and-rust)). In each of these a symbol
is a definition the reader finds, and no search of the text for its name stands in for
one: a symbol the reader does not find is missing, or unreadable when the file holds
syntax its grammar could not read, since the symbol may be in that part. A file no
reader reads is hashed whole as its text with whitespace collapsed, and has a part only
where a finder names one ([Parts of a file](#parts-of-a-file)). A marker written
inside a code span or a code block, or in the frontmatter, is an example and is not read, so this syntax can
be documented without the example becoming a live anchor.
<!-- anchor: src/irminsul/anchors.py#resolve @sha256:9521704f1527 -->
<!-- anchor: src/irminsul/languages/python_reader.py#_find_symbol @sha256:95c45a01a21c -->
<!-- anchor: tests/test_languages_typescript_reader.py#test_a_pinned_function_is_clean_after_an_edit_to_its_comment @sha256:cf966b0ec2fb -->
<!-- anchor: tests/test_languages_typescript_reader.py#test_an_anchor_to_a_local_variable_is_a_missing_symbol @sha256:a6f75928ea67 -->
<!-- anchor: tests/test_languages_typescript_reader.py#test_an_absent_name_is_unreadable_in_a_file_that_did_not_parse @sha256:e36c635aa9d0 -->
<!-- anchor: src/irminsul/languages/python_reader.py#_canonical @sha256:1c9d471d4bfc -->

## Parts of a file

An anchor's `#name` is one part of its file, found by a finder for the file's type and by
nothing else: no search of the text for the name stands in for one ([Claim evidence names a part](../rfcs/claim-evidence-names-a-part.md)).
`find_part` in `src/irminsul/parts.py` is given the file's text and returns the text a pin
hashes, so a revision read from git is found the same way.

- **A pair of markers, in any text file.** The lines between `irminsul:part <name>` and
  `irminsul:end <name>`, each written in a comment of the file, are the part `name`. A
  marker's name is every character up to the next space, without the end of a comment
  that touches it, `-->`, `*/` or `#}`. Markers
  win over a definition, a heading or a key of the same name, because they are the author
  saying where the part is. The region is dedented and hashed the way a whole file of its
  type is: through the file's reader where one reads it, so a comment or a change of layout
  does not move the pin, and as text with whitespace collapsed otherwise. A Python region
  that does not parse on its own does not resolve; a TypeScript, JavaScript, Go or Rust
  region always hashes, as a whole file of theirs does, with the code its grammar could not
  read in the hash, so that half a statement still follows a change to its code.
- **A definition**, in a file its language's reader reads, as above.
- **A heading's section, in Markdown.** The name is the slug of the heading's text, as a
  link to the first heading of that text spells it, and the part is the heading line and the
  lines down to the next heading of its level or a higher one, hashed without its pins and
  with whitespace collapsed. The numbered fragment a second heading of one text gets names
  nothing: it moves when a heading is added above.
- **A key, in TOML, YAML or JSON.** The name is a dotted key path through mappings, a
  segment that holds a dot written in double quotes, and the part is the value as canonical
  JSON, so reordering the keys of a table, reformatting it or editing another key does not
  move the pin. A list is hashed whole. A YAML key that is `true` or `null` is spelled so.
  A file the finder cannot answer for is `claim-anchor/unreadable`: one its parser rejects,
  one whose value holds itself, and a JSON object that writes a key twice. Two keys of one
  table that are written alike, as the number `1` and the text `"1"` are, name nothing.

A name that is absent or ambiguous does not resolve: a part marked twice or never closed, a
slug two headings share, a key in a file of several YAML documents. That is
`claim-anchor/missing-symbol`, whose message says why and names the closest names the finder
knows. The resolution of a missing part also records whether the finder read the file and
found no such name in it (`Resolution.absent`), which is the one way a part is known to be
gone. A shared slug, a marker that does not pair, a definition the reader lists and cannot
reach, as one under an `if` or one another binding of its name hides, and
whatever else fails to resolve are not absent, so the seals of `diff-integrity`, which read
it, speak up wherever nothing shows the part gone. No finding prints it. A part of a file whose type has no finder, with no marker of that name, is
`claim-anchor/part-unsupported`: the name may stand in the file, and the answer is to mark
the lines or to anchor the whole file. `anchors --suggest` offers `path#name` only where it
resolves, and otherwise the file, as a mention; for a dotted name, only a file that spells
each of its parts. Markers that name no part, because they do not pair or their lines do
not parse, still take their name from a definition of that name anywhere in the file, so
neither is offered.
<!-- anchor: tests/test_binding.py#test_suggest_offers_no_part_that_would_not_resolve @sha256:59c58e9a9af8 -->
<!-- anchor: tests/test_binding.py#test_a_file_that_holds_only_the_last_word_of_a_dotted_name_is_no_mention @sha256:c374b15fa838 -->
<!-- anchor: src/irminsul/parts.py#find_part @sha256:2ed10c0db144 -->
<!-- anchor: tests/test_binding.py#test_a_symbol_in_a_file_no_reader_reads_is_unsupported_without_markers @sha256:837deb964faf -->
<!-- anchor: tests/test_binding.py#test_a_marked_region_of_a_file_no_reader_reads_is_the_part @sha256:f5fca8bcd203 -->
<!-- anchor: tests/test_binding.py#test_a_file_level_anchor_on_a_file_no_reader_reads_keeps_its_hash @sha256:18dd96d25f8a -->
<!-- anchor: tests/test_binding.py#test_suggest_offers_the_file_where_no_finder_reads_the_name @sha256:89b218eef49d -->
<!-- anchor: tests/test_parts.py#test_marker_wins_over_a_same_named_python_function @sha256:e7b19ae2859d -->
<!-- anchor: tests/test_parts.py#test_region_is_hashed_through_its_language_reader @sha256:94956285b4e1 -->
<!-- anchor: tests/test_parts.py#test_python_region_of_half_a_statement_does_not_resolve @sha256:87635a3cb834 -->
<!-- anchor: tests/test_parts.py#test_section_stops_at_a_later_heading_of_the_same_level @sha256:0121122e6b8a -->
<!-- anchor: tests/test_parts.py#test_two_headings_with_one_slug_do_not_resolve @sha256:11ee9eca0590 -->
<!-- anchor: tests/test_parts.py#test_pyproject_dependencies_ignores_another_table_and_follows_a_new_dependency @sha256:edf77adc59ab -->
<!-- anchor: tests/test_parts.py#test_key_hash_ignores_the_order_of_keys_in_a_table @sha256:78681f137ff0 -->
<!-- anchor: tests/test_parts.py#test_yaml_file_with_several_documents_does_not_resolve @sha256:93780bc31a71 -->
<!-- anchor: tests/test_parts.py#test_region_of_half_a_statement_hashes_and_follows_its_code_outside_python @sha256:efac540a3c6b -->
<!-- anchor: tests/test_parts.py#test_a_marker_names_what_an_anchor_can_write_and_nothing_shorter @sha256:2a338dabfd2b -->
<!-- anchor: tests/test_parts.py#test_a_key_file_a_finder_cannot_write_is_unreadable_and_stops_no_run @sha256:1983c4943653 -->
<!-- anchor: tests/test_binding.py#test_suggest_offers_a_marked_part_of_a_file_a_reader_reads @sha256:ee02aa4b3210 -->
<!-- anchor: tests/test_parts.py#test_missing_symbol_offers_the_closest_known_name @sha256:1dcbfd8a1440 -->

## Binding the code a doc names

A code span such as `fetchUserSession()` names code, but which file defines it is a
judgment ([Code is named in code spans and bound by anchors](../decisions/code-is-named-in-code-spans-and-bound-by-anchors.md)).
A code name that no surface, symbol index, or repository path resolves, and no anchor in
the doc binds, is unbound, unless an enabled language defines it itself, as Python does
`IndexError` (the profile's `builtins`): that name is the language's, not this repository's,
and is never listed. `irminsul list review --written` shows a written sentence's
unbound names, and `irminsul anchors --suggest` lists every one in live docs, or in one
doc with `--doc`, with the places an anchor could point and the marker to paste. It
writes nothing: the agent picks the file. A definition inside a function or a
block, which no anchor can name, is listed as such rather than dropped, so a name the
code defines is never answered with "no source file contains it".

A dotted span that ends in a file's suffix names a file, not code, so it is never a code
name: `ledger.mts` ends in a suffix a [language profile](languages.md) lists, whichever
language is enabled, and `setup.cfg` in one of the suffixes of files no profile reads that
`code_name` keeps itself.
<!-- anchor: tests/test_binding.py#test_a_file_name_of_any_registered_language_is_not_a_code_name @sha256:49c8c1874620 -->

## Offering the test that asserts a sentence

A sentence that says what code does is best anchored to the test that asserts it: it is
asked about when that test changes, and the test fails when the code stops doing what the
sentence says, where an anchor to the function is asked about on every edit to it
([Code is named in code spans and bound by anchors](../decisions/code-is-named-in-code-spans-and-bound-by-anchors.md)).
A test function is a definition in a file, so an anchor names it, pins it and drifts with
it like any other. To find one, `irminsul anchors --suggest --doc <doc>` also lists each
code span of that doc that resolves to one function or class, once for each
definition, so two methods of one name in one file are two rows, with where it is
defined and up to three test functions that name it, ordered by path and line, each as a
marker to paste. `naming_tests` asks each test file's [reader](languages.md#readers) which
of its functions are tests, for Python one whose name starts with
`test`, at the top level of a file or in a class there, however deep the classes
nest, and for the other languages as [their reader](languages.md#typescript-javascript-go-and-rust)
says, in a file under
`paths.test_roots` that imports the defining module, which is the reading
`Ranker.importers` makes for the [context packet](context.md#which-tests-a-source-file-gets).
It names the definition when its body refers to it through an import of that module, in
the file or in the test's own body, each import resolved to files by that reader as the
[import checks](checks.md) resolve it (`_names`): a function or class at the top level of its
module by a name imported from it, under an alias too, that the test does not bind itself
as a parameter, a fixture or a local variable, or as an attribute of a name bound to the
module itself; a method by an attribute of its name, in a test whose imports reach its
class or its module. A name no test names is listed and said to have none, the closing
line counts these names apart from the unbound ones, and the JSON gains a list `resolved`
beside `unbound`. Without `--doc` the command lists the unbound names alone.
<!-- anchor: tests/test_binding.py#test_suggest_offers_the_test_that_calls_a_function_the_doc_names @sha256:94b5c37f7a7b -->
<!-- anchor: tests/test_binding.py#test_suggest_offers_at_most_three_tests_by_path_and_line @sha256:5b74b5ae3195 -->
<!-- anchor: tests/test_binding.py#test_suggest_says_so_when_no_test_names_the_definition @sha256:a96352d4b56f -->
<!-- anchor: tests/test_binding.py#test_suggest_without_a_doc_lists_unbound_names_and_no_test @sha256:f8eaafd82094 -->
<!-- anchor: tests/test_binding.py#test_suggest_lists_two_methods_of_one_name_in_one_file @sha256:80050085aed1 -->
<!-- anchor: tests/test_binding.py#test_a_test_names_a_definition_through_an_import_of_its_module @sha256:a6e3bf78495a -->
<!-- anchor: tests/test_binding.py#test_a_name_the_test_binds_itself_does_not_name_the_definition @sha256:ad1bee32b830 -->
<!-- anchor: tests/test_binding.py#test_a_method_is_named_by_a_test_whose_file_imports_its_class @sha256:3b01720c19d0 -->

The command runs nothing, so an offered test is one that names the function, not one
known to assert the sentence. Whoever pastes its marker first changes the code so the
sentence is false and sees that test fail, the second step of
[tying a sentence to a test](../guides/agent-protocol.md#tying-a-sentence-to-a-test).

## Re-pinning is an acknowledgement

The pin is a deliberate acknowledgement, not an automatic one: refreshing it with
`irminsul anchors --re-pin` is how an author says "I re-read this and it is still
true." Nothing rewrites a pin silently, because that would rubber-stamp the very
staleness the anchor exists to catch. The same command pins each evidence entry of every
claim in the doc under the claim's `pinned`, keyed by the entry as the claim writes it,
with the hash an anchor of that spelling would take: a file-level one for a bare path, and
for `path#part` the hash of that part, found by the [finders](#parts-of-a-file) above. So
`claim-provenance/evidence-drift` does not re-ask a re-read claim over a formatting-only
commit, nor one that names a part over a change elsewhere in its file; a pin only ever
removes drift. A doc cited as evidence is hashed with
its own pins left out (`file_pin`, through `without_pins`), so re-pinning an anchor in that
doc does not re-ask the claims citing it, while a change to its words still does.
<!-- anchor: tests/test_claim_parts.py#test_a_change_to_another_part_of_the_file_does_not_ask_a_pinned_part_again @sha256:86581bdd3cdf -->

`without_pins` compares words, and passes over more than a pin: under it an anchor marker
reads as the words that spell it. Where a pin, and the form a re-pin writes one in, are all
that may differ, `with_pins_of` gives one text the pins of another as the re-pin would have
written them, in the order it writes them. Each marker the other holds in the re-pin's own
form is written that way, because `repin_text` gives every marker it resolves that form
whether or not its pin moved, and every character of the text outside the markers stays where it was. Each claim then takes the other's `pinned` map through the same YAML
writer, which writes the whole frontmatter back where a map changed. The markers of both texts are read
through `_with_markers`, the walk `repin_text` rewrites markers with, which finds a marker where the parse of the body finds it and replaces it there, leaving as written a marker whose place an earlier edit already covers, so two edits do not write at one place; `irminsul anchors --re-pin` counts only the markers it wrote and names each one it left, by its line in the file. Two equal markers in the cells of one table row are two places, since the layout places a cell's items by the cell's number in its row ([DocGraph](docgraph.md)). A marker the parse places on the wrong line, as in a block that opens with a line of only a no-break space, is not read, so the re-pin never writes at a place that holds something else. The re-pin hands the text through `read_lf` and writes it back through `write_atomic`, which gives the file the line ending most of its lines had: a file whose line feeds are mostly part of a CRLF comes back with CRLF at every line feed, one that holds only the odd CRLF comes back with LF at each, and a carriage return beside line feeds is a character of the text and stays. A test runs the re-pin itself, once where pins move and
once where it only gives a marker spaced by hand its form back, and holds the comparison to
the text it wrote. The seal on an implemented [RFC](../GLOSSARY.md#rfc) compares with it ([checks](checks.md)).
<!-- anchor: src/irminsul/anchors.py#with_pins_of @sha256:54a321bb749f -->
<!-- anchor: src/irminsul/anchors.py#_with_markers @sha256:dd3d64039d85 -->
<!-- anchor: tests/test_a_table_is_read_as_github_reads_it.py#test_a_re_pin_writes_each_of_two_identical_anchors_of_one_row_in_its_own_cell @sha256:e203d1489655 -->
<!-- anchor: tests/test_a_table_is_read_as_github_reads_it.py#test_a_re_pin_leaves_a_marker_whose_place_another_edit_already_covers @sha256:9e9982aafa46 -->
<!-- anchor: tests/test_a_table_is_read_as_github_reads_it.py#test_a_re_pin_counts_and_names_only_what_it_wrote @sha256:3bd4e6deb3c8 -->
<!-- anchor: tests/test_cli_anchors.py#test_what_a_re_pin_writes_is_what_giving_its_pins_to_the_old_text_writes @sha256:b3a38f633292 -->
<!-- anchor: tests/test_checks_claim_anchor.py#test_pins_are_given_in_the_order_the_re_pin_writes_them @sha256:8e185fdf8316 -->
<!-- anchor: tests/test_checks_claim_anchor.py#test_a_marker_takes_the_form_a_re_pin_writes_and_no_other @sha256:b5c82fd5a824 -->
<!-- anchor: tests/test_checks_claim_anchor.py#test_a_text_that_differs_by_more_than_a_pin_is_not_made_the_other @sha256:eaa2018b8aa3 -->
<!-- anchor: tests/test_a_marker_is_a_comment_the_parse_found.py#test_a_re_pin_with_one_line_ending_changes_only_the_pins_it_writes @sha256:ea4ca2045c35 -->
<!-- anchor: tests/test_a_marker_is_a_comment_the_parse_found.py#test_a_re_pin_writes_a_file_with_the_line_ending_most_of_its_lines_had @sha256:b1439ba15b7c -->
<!-- anchor: tests/test_a_marker_is_a_comment_the_parse_found.py#test_a_marker_in_a_block_the_parse_places_wrongly_is_not_read_or_written @sha256:4674a205a668 -->
<!-- anchor: tests/test_a_marker_is_a_comment_the_parse_found.py#test_the_checks_and_the_re_pin_read_the_same_markers @sha256:7fd986e7ce1f -->

The acknowledgement is per document, so `--re-pin` requires `--doc <id|path>`: nobody
re-reads a whole repository at once, and `--all` is for the rare case that is really what
happened, such as a formatting-only sweep or a move to a new pin format. A re-read is rarely of a whole doc either, so
`--claim` and `--anchor` narrow a re-pin to what was re-read, `--evidence` narrows a claim
to one of its evidence entries, by the entry's spelling, or to every entry of one file by
the file's bare path, and the `evidence-drift` and `claim-anchor` suggestions print
that narrow form, each word spelled by `shell_word`: as it is where it is a plain word,
a `path#part` included, in double quotes otherwise, and as `shlex.quote` spells it where it
holds something double quotes expand or end at. So a path with a space, a word with an
apostrophe and a key written `tool."a.b"` run as printed in Git Bash and in PowerShell 7,
where the three were run. Not every word has a spelling here that every shell reads. An
`evidence-drift` finding names every evidence entry of its claim that
changed after the doc, and its suggestion gives each one `--evidence`, so a pin of the claim's
other evidence that no longer matches, which the finding did not ask about, is left for its
own re-read. A `--doc` or a selector that names
nothing exits 2 and writes nothing, because re-pinning nothing would read as success. An
entry whose part does not resolve, or whose file cannot be read, keeps the pin it had, and a
pin on a spelling the claim no longer cites is dropped by any re-pin of the claim, since
nothing reads it.
<!-- anchor: src/irminsul/anchors.py#repin_doc @sha256:70a21e5458e6 -->
<!-- anchor: tests/test_cli_anchors.py#test_the_evidence_drift_suggestion_re_pins_only_the_evidence_it_names @sha256:4de675f9c06d -->
<!-- anchor: tests/test_claim_parts.py#test_a_word_a_shell_would_misread_is_put_in_double_quotes @sha256:280f71cb4450 -->
<!-- anchor: tests/test_claim_parts.py#test_a_word_double_quotes_would_change_is_put_in_single_quotes @sha256:a507686dbf11 -->
<!-- anchor: tests/test_claim_parts.py#test_the_drift_command_for_a_key_with_a_quoted_segment_runs_as_printed @sha256:fc434aed7b4a -->
<!-- anchor: tests/test_claim_parts.py#test_a_bare_path_selects_every_part_of_that_file_and_no_other @sha256:edc7f7ffdd7c -->
<!-- anchor: tests/test_claim_parts.py#test_a_re_pin_follows_a_renamed_part_and_drops_the_pin_of_the_old_spelling @sha256:11899126ba21 -->

The check, the review queue and the seals ask what an entry names in one place,
`src/irminsul/evidence.py`: `resolve_entry` splits it and finds its file for the check, by
the rule [the checks](checks.md) share for whether a path a doc names exists, and
`EvidenceReader` reads it at the two ends of a change for the review queue and the seals of
`diff-integrity`, in the working tree by that same rule, finding a part in a file's text at a
commit through `resolve_revision`, which hashes it as `resolve` hashes the file on disk. The
two seals on claims ask it one question, `gone`, and the seal on a removed anchor asks the
same of what the anchor resolves to, `Resolution.gone`. The re-pin and the stale listing hash
an entry themselves, through `split_part` and `file_pin`. A decision record's `governs:` is
read apart ([Frontmatter](frontmatter.md)) and finds a part through `resolve_evidence`, as
`resolve_entry` does.
<!-- anchor: tests/test_parts.py#test_a_part_that_does_not_resolve_says_whether_its_file_still_holds_the_name @sha256:a3e81a4ee37a -->
<!-- anchor: tests/test_part_review.py#test_removing_a_claim_whose_entry_is_not_gone_is_reported @sha256:48e575c51871 -->

An entry that names a part which is not in its file is a certain finding of its own and is
judged for no drift: `claim-provenance/evidence-part-missing` where the file's finder knows
no such name, with the closest names it does know and the reason when the name is ambiguous,
and `claim-provenance/evidence-part-unsupported` where the file's type has no finder and no
marker names the part. A part of a file that could not be read whole is neither, since the
part may be in what was not read: it is `claim-provenance/evidence-unreadable`, a hint that
names the entry and is answered by fixing the file, as `claim-anchor/unreadable` is for an
anchor, or in a JSON file with comments by a marker pair, which is found without parsing
the file. A pinned whole file that could not be read is the same hint, since its pin has no
hash to be compared with, and an unpinned one is judged by its commit, which needs no
reading. An entry reported unreadable is judged for no drift, because the re-pin a drift
finding asks for could move nothing (`_unread`). An entry that ends at its `#` names no
part, whatever its file holds: it is unsupported for a directory and for a file whose type
has no finder and whose text was read, as any part of one is, and missing in any other, one
that could not be read included.
<!-- anchor: tests/test_claim_parts.py#test_an_entry_with_no_part_says_so_whatever_its_file_is @sha256:9c20b044eff0 -->
<!-- anchor: tests/test_claim_parts.py#test_a_renamed_function_is_a_missing_part_that_names_the_closest_and_asks_no_drift @sha256:61af15666047 -->
<!-- anchor: tests/test_claim_parts.py#test_a_part_of_a_file_no_finder_reads_is_unsupported_and_fails_the_run @sha256:8d8c5e4ece56 -->
<!-- anchor: tests/test_claim_parts.py#test_a_part_of_a_file_that_does_not_parse_is_unreadable_and_keeps_its_pin @sha256:12c26182d0b7 -->
<!-- anchor: tests/test_claim_parts.py#test_a_whole_file_that_does_not_parse_is_unreadable_only_where_a_pin_needs_its_hash @sha256:9f7688d44eb4 -->

## Listing the pins that no longer match

`irminsul anchors --stale` lists every pin that no longer matches what it pins, in every doc
or the one `--doc` names: each anchor whose target resolves and hashes differently from its
pin, and each pin of a claim's evidence entry whose file, or whose part of it, does. `stale_pins` reads each through
`resolve` and `file_pin`, as `--re-pin` reads it, so nothing a re-pin just wrote is listed,
and a target that does not resolve is left to the findings that report it. A row names the
doc and the line of the anchor marker, or of the claim's `<!-- claim:<id> -->` marker, or 1
when no paragraph declares the claim; the pin and the current hash; and the `--re-pin`
command narrowed to that pin, each argument shell-quoted so it runs as printed:
`--claim <id> --evidence <entry>`, the entry as the claim spells it, which moves that pin alone
for an entry that names a part and, for a bare path, every entry of that file, so no command
moves the whole-file pin alone where a claim cites one file whole and by a part, or `--anchor <path#symbol>`,
which also moves any other anchor of the doc with the same `path#symbol`, since `--anchor`
names a target. Plain output prints one row per line and a count, and `--format json` prints
`{"version": 1, "stale": [...]}`. It writes nothing and exits 0, since the checks are the gate
([Code is named in code spans and bound by anchors](../decisions/code-is-named-in-code-spans-and-bound-by-anchors.md)),
and with `--re-pin` or `--suggest` it exits 2 and writes nothing: one action per run.
<!-- anchor: src/irminsul/anchors.py#stale_pins @sha256:94e535a13aba -->
<!-- anchor: tests/test_cli_anchors.py#test_stale_lists_a_component_claims_changed_evidence @sha256:8813bfe62f03 -->
<!-- anchor: tests/test_cli_anchors.py#test_stale_lists_nothing_when_every_pin_matches @sha256:266cf2aec24d -->
<!-- anchor: tests/test_cli_anchors.py#test_stale_with_another_action_exits_2_and_writes_nothing @sha256:f4c0c567ab07 -->
<!-- anchor: tests/test_cli_anchors.py#test_an_anchor_whose_target_no_longer_resolves_is_not_listed @sha256:4af54ba20883 -->
<!-- anchor: tests/test_cli_anchors.py#test_the_re_pin_of_a_row_runs_as_printed_when_a_path_holds_a_space @sha256:b11810f0ea13 -->

A pin can be stale with no check asking about it. `claim-provenance/evidence-drift` is
reported for the claims of stable docs alone, in every layer, and reads a pin that no longer matches as
no pin, falling back to commit times, so a doc committed after its evidence hides it
([checks](checks.md)). Each row's `reported_by` says which: the listing runs whichever of
`claim-anchor` and `claim-provenance` `checks.enabled` enables, over the same graph, so it
names only a finding `irminsul check` reports: `claim-anchor/pinned-drift` for a stale
anchor, `claim-provenance/evidence-drift` for each evidence entry of a claim that the finding
names, and null for a pin no finding names, such as a second stale pin of a claim whose
finding names only the evidence that changed after the doc.
<!-- anchor: src/irminsul/anchors.py#StalePin.reported_by @sha256:a0876d8fce1b -->
<!-- anchor: tests/test_cli_anchors.py#test_only_the_evidence_a_drift_finding_names_is_reported_by_it @sha256:08e704626739 -->
<!-- anchor: tests/test_cli_anchors.py#test_stale_lists_a_changed_anchor_with_its_finding @sha256:49567b7da15a -->
<!-- anchor: tests/test_cli_anchors.py#test_every_evidence_file_a_drift_finding_names_is_reported_by_it @sha256:1141f4a7bfa1 -->
<!-- anchor: tests/test_cli_anchors.py#test_reported_by_names_only_a_finding_of_an_enabled_check @sha256:cf7e9b2ad0eb -->

## Scope & Limitations

Anchors are opt-in — only paragraphs that carry a marker are checked; everything else
is left to `co-change` and the review queue, which ask by file and by name. In a Markdown file a marker is an HTML comment of the body that the parse finds, so one shown in a code span, a fenced or an indented code block or the frontmatter is an example, and `irminsul:part` written bare in prose is no marker; in any other file a marker is plain text, so `irminsul:part` written in a
string of a file counts as one. A key or a marker name that holds a space or an `@` cannot be
written in an anchor. `--suggest` searches the configured source roots for definitions, but not
a history file of [`paths.history_docs`](config.md) that one of them holds, and under `--doc`
the declared test roots for the tests that name them, each
read from the graph's [source tree](docgraph.md), and a check resolves an anchor through that
tree's [`SourceReader`](surface.md), so a file many anchors name is read and parsed once
per run. An anchor proves the *code* has not changed since the claim was pinned; it
cannot prove the prose was *correct* when pinned — that judgement remains human. It
covers only the symbol it names: a paragraph anchored to one function says nothing about
a second function the same paragraph describes, and a behaviour changed through code no
anchor names is not seen. Anchoring each name a paragraph depends on is the answer;
nothing derives that set.
<!-- anchor: tests/test_a_marker_is_a_comment_the_parse_found.py#test_a_part_marker_in_markdown_is_a_comment_of_its_body @sha256:4d7c3c8752b4 -->
<!-- anchor: tests/test_binding.py#test_a_history_file_a_source_root_holds_is_not_offered @sha256:849f0681ffcd -->

`--stale` lists pins and fails nothing: a pin it lists stays stale until someone re-reads
the prose and re-pins it, and no gate asks whether anyone ran it. It reads only what is
pinned, so an unpinned anchor or evidence entry is not listed, nor a pin on a path its claim
no longer cites, which nothing reads. A drift finding carries no target, claim or evidence
field, so `reported_by` is read from its message, where a quoted name ends at the first `'`:
a pin whose path or claim id holds one is reported by nothing. The MCP `anchors` tool
returns `claim-anchor` findings and has no such listing.

The tests `--suggest --doc` offers are found in the syntax tree, and nothing is run. A
test that reaches the function through a helper, a fixture or the command line is not
offered. A method is still found by name, since the tree does not say what class an
object has: a test whose file imports `Answer` and reads `finding.line` is offered for
`Answer.line`, and one that reads `load_graph(root).guidance_files` with no import of
`DocGraph` or its module is not offered for `DocGraph.guidance_files`. A name bound
anywhere in a test's body, a function nested in it included, counts as the test's own
throughout it, which can leave out a test that names the definition and never adds one
that does not. The three listed are the first by path and line, which for a widely used
class need not be the three that say most. Only test files under `paths.test_roots` are
read, in a language a reader reads, and with no test root declared the listing says that no
test file was read. Nothing measures how much of a function its tests guard.

## Implemented requirements

- **a-sentence-about-behaviour-is-anchored-to-the-test-that-asserts#suggest-offers-the-tests-of-a-definition** — `irminsul anchors --suggest --doc <doc>` SHALL list each code span of that doc that resolves to one function or class, with up to three test functions, in files under the configured test roots that import the defining module, whose body names that definition through the file's imports, each as an anchor marker ready to paste. A name the test binds itself SHALL NOT count as naming the definition. Without `--doc` it SHALL list what it lists today. The function or class and its tests are of any language a reader reads: the RFC offered Python's alone, and [Each language reads its code through one interface](../rfcs/each-language-reads-its-code-through-one-interface.md) widened it. (provenance: code; [RFC](../rfcs/a-sentence-about-behaviour-is-anchored-to-the-test-that-asserts.md))
  <!-- anchor: src/irminsul/binding.py#naming_tests @sha256:a48e8aeceb91 -->
  <!-- anchor: tests/test_binding.py#test_suggest_offers_the_test_that_calls_a_function_the_doc_names @sha256:94b5c37f7a7b -->
  <!-- anchor: tests/test_binding.py#test_a_name_the_test_binds_itself_does_not_name_the_definition @sha256:ad1bee32b830 -->
  <!-- anchor: tests/test_binding.py#test_suggest_says_so_when_no_test_names_the_definition @sha256:a96352d4b56f -->
  <!-- anchor: tests/test_binding.py#test_suggest_without_a_doc_lists_unbound_names_and_no_test @sha256:f8eaafd82094 -->
  <!-- anchor: tests/test_languages_typescript_reader.py#test_suggest_offers_the_test_function_that_calls_late_fee @sha256:296622051fe4 -->
  <!-- anchor: tests/test_languages_go_reader.py#test_suggest_offers_the_test_that_calls_late_fee_for_the_guide_sentence @sha256:697d9eb5462f -->
  <!-- anchor: tests/test_languages_rust_reader.py#test_suggest_offers_the_integration_test_that_calls_the_function_a_guide_names @sha256:6ed061e33ad5 -->
- **a-pin-that-no-longer-matches-its-file-is-listed#stale-pins-are-listed** — `irminsul anchors --stale` SHALL list each anchor and each claim evidence pin, in every doc or the one `--doc` names, whose target's current hash differs from its pin, each with the command that re-pins only that pin, or that pin and the other anchors of its doc that name the same target, and SHALL exit 0. (provenance: code; [RFC](../rfcs/a-pin-that-no-longer-matches-its-file-is-listed.md))
  <!-- anchor: src/irminsul/anchors.py#stale_pins @sha256:94e535a13aba -->
  <!-- anchor: tests/test_cli_anchors.py#test_stale_lists_a_component_claims_changed_evidence @sha256:8813bfe62f03 -->
  <!-- anchor: tests/test_cli_anchors.py#test_stale_lists_nothing_when_every_pin_matches @sha256:266cf2aec24d -->
  <!-- anchor: tests/test_cli_anchors.py#test_stale_with_another_action_exits_2_and_writes_nothing @sha256:f4c0c567ab07 -->
  <!-- anchor: tests/test_cli_anchors.py#test_anchors_that_share_a_target_are_each_listed_with_one_re_pin @sha256:f161a5bd8ee4 -->
- **claim-evidence-names-a-part#evidence-names-a-part** — A claim's evidence entry `path#part` SHALL resolve to the lines between `irminsul:part` and `irminsul:end` markers of that name when the file has them, and otherwise through the finder its extension selects. An entry whose file has neither SHALL be reported as `claim-provenance/evidence-part-unsupported`, a certain finding; a bare path SHALL keep the whole-file pin. (provenance: code; [RFC](../rfcs/claim-evidence-names-a-part.md))
  <!-- anchor: src/irminsul/evidence.py#resolve_entry @sha256:ea02e2c90322 -->
  <!-- anchor: src/irminsul/parts.py#find_part @sha256:2ed10c0db144 -->
  <!-- anchor: tests/test_claim_parts.py#test_a_marker_wins_over_the_function_of_its_name_for_evidence_too @sha256:9a8045190463 -->
  <!-- anchor: tests/test_claim_parts.py#test_a_part_of_a_file_no_finder_reads_is_unsupported_and_fails_the_run @sha256:8d8c5e4ece56 -->
  <!-- anchor: tests/test_claim_parts.py#test_a_section_cited_as_evidence_is_asked_about_when_it_changes_and_not_otherwise @sha256:58e53840e005 -->
  <!-- anchor: tests/test_claim_parts.py#test_a_key_cited_as_evidence_follows_its_value_and_no_other_table @sha256:03c16eb0a22e -->
  <!-- anchor: tests/test_claim_part_rules.py#test_a_bare_path_is_the_whole_file_so_a_change_anywhere_in_it_asks @sha256:eb02dd6545bc -->
- **claim-evidence-names-a-part#re-pin-writes-part-pins** — `irminsul anchors --re-pin` SHALL write one pin per evidence entry, keep it while the part does not resolve or its file could not be read, and drop a pin on a spelling the claim no longer cites. `--evidence` SHALL accept a part spelling, and a bare path SHALL select every entry of that file. (provenance: code; [RFC](../rfcs/claim-evidence-names-a-part.md))
  <!-- anchor: src/irminsul/anchors.py#repin_claims @sha256:e1ea7c3193df -->
  <!-- anchor: tests/test_claim_parts.py#test_a_bare_path_selects_every_part_of_that_file_and_no_other @sha256:edc7f7ffdd7c -->
  <!-- anchor: tests/test_claim_parts.py#test_a_re_pin_follows_a_renamed_part_and_drops_the_pin_of_the_old_spelling @sha256:11899126ba21 -->
- **claim-evidence-names-a-part#anchors-resolve-through-part-finders** — An anchor's symbol SHALL resolve through the same markers and finders as an evidence part, never by searching the text for the name, and otherwise SHALL be reported as `claim-anchor/part-unsupported`, a certain finding. `irminsul anchors --suggest` SHALL offer a `path#name` marker only where it resolves. (provenance: code; [RFC](../rfcs/claim-evidence-names-a-part.md))
  <!-- anchor: src/irminsul/anchors.py#resolve @sha256:9521704f1527 -->
  <!-- anchor: tests/test_binding.py#test_a_symbol_in_a_file_no_reader_reads_is_unsupported_without_markers @sha256:837deb964faf -->
  <!-- anchor: tests/test_binding.py#test_a_file_level_anchor_on_a_file_no_reader_reads_keeps_its_hash @sha256:18dd96d25f8a -->
  <!-- anchor: tests/test_binding.py#test_suggest_offers_the_file_where_no_finder_reads_the_name @sha256:89b218eef49d -->
- **a-doc-is-read-through-its-one-parse#a-marker-is-a-comment-the-parse-found** — Every reader of markers, the re-pin included, SHALL read a marker only from an HTML comment that the parse of a Markdown file finds, of its body when the file is a doc. A claim reference written bare in prose is no marker. (provenance: code; [RFC](../rfcs/a-doc-is-read-through-its-one-parse.md))
  <!-- anchor: src/irminsul/anchors.py#_anchor_markers @sha256:25e2e31344a3 -->
  <!-- anchor: src/irminsul/anchors.py#claim_markers @sha256:ddff44b4154f -->
  <!-- anchor: tests/test_a_marker_is_a_comment_the_parse_found.py#test_a_claim_marker_in_an_indented_code_block_is_an_example @sha256:8b6b0345881a -->
  <!-- anchor: tests/test_a_marker_is_a_comment_the_parse_found.py#test_an_anchor_in_a_fence_inside_a_quote_is_an_example @sha256:fd34808e5d14 -->
  <!-- anchor: tests/test_a_marker_is_a_comment_the_parse_found.py#test_an_anchor_in_the_frontmatter_is_not_pinned_by_a_re_pin @sha256:5ad54451a6df -->
  <!-- anchor: tests/test_a_marker_is_a_comment_the_parse_found.py#test_a_bare_claim_reference_in_prose_is_no_marker @sha256:deb37fd34fe5 -->
