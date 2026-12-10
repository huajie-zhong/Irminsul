"""`irminsul list review` — sentences to re-read, each paired with the code it names.

Items are selected by facts alone, and each label names the fact: a function or class the
change touched that a sentence names, a claim whose evidence it touched, a file it moved to
another doc, a summary it left behind, a line it edited or deleted, or, across the whole
tree, a sentence that names code. The sentences a change wrote or deleted are a list of
their own, `--written`, so `--changed` asks about what the change left as it was, and about
the places that still hold words of a sentence it rewrote or deleted.
What a sentence means is the reader's to judge, so no list of words decides what is shown.
The output explains each label it shows from `MARKER_MEANINGS`, the one place a label's
meaning is written.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Collection, Iterator
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import TYPE_CHECKING, Final, Literal

import typer

from irminsul.change.footprint import OPEN_TASKS_REMINDER, open_rfc_tasks
from irminsul.checks.change_range import after_text
from irminsul.checks.code_spans import is_live_doc
from irminsul.code_references import CodeResolver, Reference
from irminsul.config import IrminsulConfig, docs_root_prefix, in_layer
from irminsul.docgraph import (
    DocGraph,
    DocNode,
    build_graph,
    resolve_doc_target,
)
from irminsul.docgraph_index import extract_section
from irminsul.errors import UserError
from irminsul.evidence import EvidenceReader, Sides
from irminsul.git.blame import LineTimes
from irminsul.git.changes import (
    GitChangesError,
    changed_since,
    unmerged_branch_commits,
    working_tree_changed_paths,
)
from irminsul.git.mtime import git_root_for
from irminsul.sentences import body_of, prose_sentences

if TYPE_CHECKING:
    from irminsul.git.reader import GitReader
    from irminsul.listing.changed_code import ChangedCode, ChangePairing

REVIEW_VERSION = 2

ReviewList = Literal["changed", "written"]
"""The two lists of one change: what it may have made stale, and what it wrote or deleted."""

UNBOUND_ADVICE: Final = "bind it with an anchor (irminsul anchors --suggest)"

MARKER_MEANINGS: Final[dict[str, str]] = {
    "names-code": (
        "a sentence naming code, which is listed under it; [code changed after doc] marks "
        "code that changed after the doc's last commit"
    ),
    "edited": (
        "a sentence this change added or reworded, whatever it says; `was` gives the sentence "
        "it replaced. Re-read it against the code it names, and correct the doc if it is wrong"
    ),
    "unbound-name": (
        f"a code name nothing resolves and no anchor binds; {UNBOUND_ADVICE}, reword the "
        "sentence if it is not this repository's code, leave it if no anchor can reach it"
    ),
    "names-changed-code": (
        "a sentence naming a function or class this change edited, renamed or deleted; "
        "the item gives each one's file and line and says which were removed. Re-read it "
        "against the current code"
    ),
    "governing-claim": (
        "a claim whose evidence this change touched or rewrote. Under governs-evidence ask "
        "whether the code still obeys it (the claim wins; changing it takes a trailer naming "
        "it); under review-on-divergence, which side is now wrong"
    ),
    "evidence": (
        "an entry of the claim's evidence: a file this change touched, a part of one that "
        "it changed, or an entry it wrote into the claim"
    ),
    "stale-summary": (
        "a doc's summary: line, left unchanged by an edit to its body; the manifest, orient "
        "and MCP show it to every agent, so check it still fits"
    ),
    "moved-file": (
        "a sentence an old owning doc still has about a file this change moved to another "
        "doc; delete it or rewrite it"
    ),
    "removed-sentence": (
        "a sentence the change deleted outright. Keep it only if the behaviour is "
        "gone or the sentence only repeats a surface query, one file or another doc, with no "
        "reason or gotcha of its own"
    ),
    "open-task": (
        "an accepted RFC that declares a component this change touched, with its open "
        f"tasks to re-read: {OPEN_TASKS_REMINDER}; if not, leave it. A reminder, never a "
        "finding"
    ),
    "rewritten-copy": (
        "a place holding words of a sentence the change rewrote or deleted, named under it. "
        "Stale if it says what that sentence said; leave it if it only shares the words"
    ),
}

REWRITTEN_COPY_WORDS = 6
"""How many consecutive words a place must share with a sentence the change rewrote or
deleted, and its file no longer has, to be listed as `rewritten-copy`."""

_PLACE_GAP = 3
"""Hits this many lines apart or fewer, in one file, are one place."""


class UnknownDocError(UserError, ValueError):
    """`--doc` named no doc atom and no guidance file."""


_GLOSSARY_META_RE = re.compile(r"^\s*(?:match|forbidden_synonyms|case_sensitive):")
_SPAN_RE = re.compile(r"(`+)(.+?)\1")
_ORDERED_MARKER_RE = re.compile(r"^\d+[.)]\s+")
_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")
_CODE_OR_COMMENT_RE = re.compile(r"(`+).+?\1|<!--.*?-->")
_WORD_RE = re.compile(r"\w+(?:-\w+)*")
ChangedLines = dict[str, set[int] | None]
"""Changed line numbers by repo-relative path; None means every line of the file."""


@dataclass(frozen=True)
class RewrittenFrom:
    """The sentence a `rewritten-copy` place shares words with.

    `line` is where the sentence that replaced it stands in `path`, or the line it had at
    the base when the change deleted it, which `now` being None says.
    """

    path: str
    line: int
    was: str
    now: str | None


@dataclass
class ReviewItem:
    path: str
    line: int
    sentence: str
    markers: list[str]
    references: list[Reference] = field(default_factory=list)
    code_changed_after_doc: bool = False
    unbound: list[str] = field(default_factory=list)
    was: str | None = None
    """The sentence an edit replaced, so a reader sees both texts."""
    changed_code: list[ChangedCode] = field(default_factory=list)
    """The functions and classes the sentence names that the change touched, and where."""
    rewritten_from: RewrittenFrom | None = None
    """The sentence the change rewrote or deleted whose words this place still holds."""


def shipped_draft_evidence(resolver: CodeResolver, node: DocNode) -> list[str] | None:
    """Live identities a draft names, or None when it names something absent or too little."""
    from irminsul.checks.code_spans import code_spans

    present: set[str] = set()
    for span in code_spans(node.body):
        text, invoked = resolver.strip_program(span.text)
        for kind, regexes in resolver.mentions.items():
            live = resolver.surfaces.get(kind, {})
            named = [m.group(0) for regex in regexes for m in regex.finditer(text)]
            if any(identity not in live for identity in named):
                return None
            present.update(named)
        refs = resolver.resolve(span.text)
        if invoked:
            commands = [ref for ref in refs if ref.kind in resolver.command_kinds]
            if not commands:
                return None
            present.update(ref.identity for ref in commands)
        for ref in refs:
            if (
                ref.kind not in resolver.mentions
                and ref.kind not in resolver.command_kinds
                and ref.kind not in ("symbol", "path")
            ):
                present.add(ref.identity)
    return sorted(present) if len(present) >= 2 else None


def _review_sentences(
    config: IrminsulConfig, graph: DocGraph, read: Callable[[str], str | None]
) -> dict[str, list[tuple[int, int, str]]]:
    """Each file the queue reads, with its sentences as (first line, last line, sentence),
    from the text `read` returns for it.

    That is all prose in live docs, the `## Decision` section of each decision record,
    and the guidance files, the glossary's definitions among them.
    """
    guidance = {file.display for file in graph.guidance_files}
    paths = [
        node.path.as_posix()
        for node in sorted(graph.nodes.values(), key=lambda n: n.path.as_posix())
        if is_live_doc(node, config) or in_layer(config, node.path, "decisions")
    ]
    paths.extend(file.display for file in graph.guidance_files)
    out: dict[str, list[tuple[int, int, str]]] = {}
    for path in paths:
        text = read(path)
        if text is None:
            continue
        out[path] = prose_sentences(_reviewed_text(text, path, guidance, config))
    return out


def _guidance_prose(display: str, text: str, config: IrminsulConfig) -> str:
    """A guidance file's prose: the manifest's generated table and the glossary's metadata
    lines blanked, keeping line numbers."""
    if display == f"{docs_root_prefix(config)}/AGENTS.md":
        from irminsul.regen.agents_md import without_generated_region

        text = without_generated_region(text)
    return "\n".join("" if _GLOSSARY_META_RE.match(line) else line for line in text.splitlines())


def _decision_prose(body: str) -> str:
    """`body` with every line outside its `## Decision` section blanked, keeping line numbers."""
    section = extract_section(body, "decision")
    kept = {number for number, _ in section.lines} if section is not None else set()
    return "\n".join(
        line if number in kept else "" for number, line in enumerate(body.splitlines(), start=1)
    )


def _reviewed_text(text: str, path: str, guidance: set[str], config: IrminsulConfig) -> str:
    """`text` as the queue reads that file, keeping line numbers.

    Frontmatter is blanked, and so is whatever the queue does not read: a decision record
    outside its `## Decision`, and in a guidance file the manifest's generated table and the
    glossary's metadata lines, which a regeneration rewrites without deleting prose.
    """
    body = body_of(text)
    if path in guidance:
        return _guidance_prose(path, body, config)
    if in_layer(config, Path(path), "decisions"):
        return _decision_prose(body)
    return body


def build_review(
    repo_root: Path,
    config: IrminsulConfig,
    graph: DocGraph,
    changed: ChangedLines | None = None,
    base_ref: str = "HEAD",
    *,
    committed_only: bool = False,
    listed: ReviewList = "changed",
) -> list[ReviewItem]:
    """The sentences to re-read, each with the code it names.

    With `changed`, a change has two lists, and `listed` picks one. `"changed"` holds the
    sentences the change left as they were and may have made stale: each sentence, in any
    file the queue reads, whose code span names a function or class the change touched,
    each claim whose evidence it touched, the sentences an old owner still has about a file
    it moved, a summary its body edit left behind, and each place elsewhere in the tree that
    still holds a run of words of a sentence the change rewrote or deleted, as
    `rewritten-copy`, with the sentence it came from. `"written"` holds what the change
    wrote, for whoever reviews it: every sentence on a changed line that its doc did not
    already say at `base_ref`, kept as `edited`, and every sentence the change deleted. A
    sentence that replaced one in place is one edit, which carries the sentence it replaced
    as `was`, so the deletion is not queued twice. A doc the change added has no base, so
    all its sentences are `edited`. An edited sentence naming code that nothing resolves
    and no anchor in its doc binds lists those names as `unbound`, so the writer binds them,
    and one naming a function or class the change touched carries `names-changed-code`
    there. The written sentences are found for `"changed"` too, so that a sentence the
    change wrote is not asked about again as one it left. Without `changed`, every sentence
    that names code is kept as `names-code`, and marked when that code changed after the
    doc, and `listed` is not read.

    The prose is read from the working tree, or from `HEAD` under `committed_only`.
    """
    from irminsul.binding import bound_names, unbound_names
    from irminsul.listing.changed_code import ChangePairing

    head = "HEAD" if committed_only else None

    def read(path: str) -> str | None:
        return after_text(graph.git, repo_root, head, path)

    resolver = CodeResolver(graph.source)
    lines = LineTimes(graph.git)
    guidance = {guidance.display for guidance in graph.guidance_files}
    items: list[ReviewItem] = []
    bound_by_path: dict[str, set[str]] = {}
    uncommitted: dict[str, bool] = {}
    revisions: dict[str, _Revision] = {}
    queued: dict[str, set[int]] = {}
    written: dict[tuple[str, int], ReviewItem] = {}
    sentences = _review_sentences(config, graph, read)
    for path, rows in sentences.items():
        if changed is not None and path not in changed:
            continue
        revision: _Revision | None = None
        if changed is not None:
            revision = revisions[path] = _revision(
                repo_root, config, graph, base_ref, path, guidance, rows
            )
        for position, (file_line, last_line, sentence) in enumerate(rows):
            if changed is not None and not _touches(changed, path, file_line, last_line):
                continue
            if revision is not None and (
                _comparable(sentence) in revision.known or position in revision.renumbered
            ):
                continue
            spans = [m.group(2) for m in _SPAN_RE.finditer(sentence)]
            references = [ref for span in spans for ref in resolver.resolve(span)]
            references.extend(resolver.resolve_prose(_SPAN_RE.sub(" ", sentence)))
            unbound: list[str] = []
            if revision is None:
                if not references:
                    continue
                markers = ["names-code"]
                if path not in uncommitted:
                    uncommitted[path] = _never_committed(repo_root, config, graph, path, guidance)
                if uncommitted[path]:
                    markers.append("edited")
            else:
                markers = ["edited"]
                if path not in bound_by_path:
                    bound_by_path[path] = bound_names(read(path) or "")
                unbound = unbound_names(spans, resolver, bound_by_path[path])
                if unbound:
                    markers.append("unbound-name")
            item = ReviewItem(
                path=path,
                line=file_line,
                sentence=sentence,
                markers=markers,
                references=references,
                unbound=unbound,
                was=None if revision is None else revision.replaced_text(position),
            )
            if references:
                item.code_changed_after_doc = resolver.changed_after(
                    graph.git, repo_root / path, references, lines
                )
            items.append(item)
            if revision is not None:
                queued.setdefault(path, set()).add(position)
                written[path, position] = item
    if changed is not None:
        pairing = ChangePairing(graph, resolver, changed, base_ref, committed_only=committed_only)
        named = _sentences_naming_changed_code(sentences, pairing, written)
        if listed == "written":
            items.extend(_removed_sentences(revisions, queued))
        else:
            items = [
                *named,
                *_stale_summaries(graph, changed, read),
                *_governing_claims_over_changed_code(
                    graph, changed, read, Sides(graph.git, repo_root, base_ref, head)
                ),
                *_moved_file_sentences(graph, changed, base_ref, read),
                *_open_rfc_tasks(graph, repo_root, changed, base_ref, committed_only),
                *_rewritten_copies(
                    graph, config, changed, sentences, revisions, read, guidance, committed_only
                ),
            ]
    return sorted(
        items,
        key=lambda i: (not i.code_changed_after_doc, not i.references, i.path, i.line),
    )


def docs_naming(
    config: IrminsulConfig, graph: DocGraph, displays: Collection[str]
) -> dict[tuple[str, str], int]:
    """How many sentences of each file the queue reads name code in each of `displays`, by
    (named path, file).

    A sentence counts for a path when one of its code spans names anything the queue's
    pairing resolves to that path: a function or class, a command, an environment
    variable, or any other surface identity the configured extractors and rules declare
    there, such as a TypeScript export or an MCP tool. An option counts for the file of its
    command, and only when one command alone declares it: several commands declare
    `--confirm`, and a sentence about one is not about the others' files. A sentence that
    names the option's command counts through the command. A span that names the file by
    its path does not count.

    A `context` packet asks this before a change, so the docs that speak of a file are read
    before it is edited.
    """
    from irminsul.inventory.cli_options import CliOptionsExtractor

    assert graph.repo_root is not None
    repo_root = graph.repo_root
    resolver = CodeResolver(graph.source)
    option_files = resolver.sole_option_files()
    sentences = _review_sentences(
        config, graph, lambda path: after_text(graph.git, repo_root, None, path)
    )
    counts: dict[tuple[str, str], int] = {}
    for path, rows in sentences.items():
        for _, _, sentence in rows:
            named: set[str] = set()
            for span in dict.fromkeys(m.group(2) for m in _SPAN_RE.finditer(sentence)):
                for ref in resolver.resolve(span):
                    if ref.kind == CliOptionsExtractor.kind:
                        if ref.identity in option_files:
                            named.add(option_files[ref.identity])
                    elif ref.kind != "path" and ref.defined_at:
                        named.add(ref.defined_at)
            for display in named.intersection(displays):
                counts[display, path] = counts.get((display, path), 0) + 1
    return counts


def _sentences_naming_changed_code(
    sentences: dict[str, list[tuple[int, int, str]]],
    pairing: ChangePairing,
    written: dict[tuple[str, int], ReviewItem],
) -> list[ReviewItem]:
    """The sentences whose code span names a function or class the change edited, renamed
    or deleted.

    Every file the queue reads is asked, whether the change touched it or not, because the
    doc that names a function is often one nobody opened: a guide that owns no code, or the
    README. Each such sentence is an item marked `names-changed-code`. A sentence the change
    itself wrote is already queued as `edited`, in `written` by file and position, and takes
    the marker on that item instead of a second one, so these items are about sentences the
    change left as they were. A sentence that names a command, an option, an environment
    variable or a path the change touched is not asked about: `ChangePairing` pairs nothing
    but a function or class. Nothing here says a sentence is wrong: the fact is that the
    code under its name changed.
    """
    out: list[ReviewItem] = []
    for path, rows in sentences.items():
        for position, (file_line, _, sentence) in enumerate(rows):
            spans = [m.group(2) for m in _SPAN_RE.finditer(sentence)]
            touched = list(dict.fromkeys(code for span in spans for code in pairing.touched(span)))
            if not touched:
                continue
            own = written.get((path, position))
            if own is not None:
                own.markers.append("names-changed-code")
                own.changed_code = touched
                continue
            references = [ref for span in spans for ref in pairing.after.resolve(span)]
            references.extend(pairing.after.resolve_prose(_SPAN_RE.sub(" ", sentence)))
            out.append(
                ReviewItem(
                    path=path,
                    line=file_line,
                    sentence=sentence,
                    markers=["names-changed-code"],
                    references=references,
                    changed_code=touched,
                )
            )
    return out


def _open_rfc_tasks(
    graph: DocGraph, repo_root: Path, changed: ChangedLines, base_ref: str, committed_only: bool
) -> list[ReviewItem]:
    """The accepted RFCs the change may be the work of, each with its open tasks.

    The change's paths come from `changed_since`, as `change verify` reads them: a file the
    change deleted or only renamed has no changed line and is still a change to its component.
    """
    paths = changed_since(graph.git, repo_root, base_ref, committed_only=committed_only)
    touched = set(changed) if paths is None else paths.changed | set(changed)
    return [
        ReviewItem(
            path=work.rfc.path.as_posix(),
            line=work.line,
            sentence=work.summary,
            markers=["open-task"],
        )
        for work in open_rfc_tasks(graph, touched)
    ]


def _governing_claims_over_changed_code(
    graph: DocGraph, changed: ChangedLines, read: Callable[[str], str | None], sides: Sides
) -> list[ReviewItem]:
    """`governs-evidence` claims whose evidence this change touched, or rewrote.

    Like the sentences that name a changed function or class, these are reached from
    changed *code* and not from a changed doc line. For a contract that names no function or
    class in a code span it is the only way its document gets re-read when nobody opened it,
    which is exactly the change that most needs a reader.
    """
    from irminsul.context import claim_reviews_for_paths

    assert graph.config is not None
    ends = EvidenceReader(sides, graph.config.paths.source_roots, graph.source)
    reviews = claim_reviews_for_paths(
        graph, changed, after_change=True, ends=ends, rewritten_in=changed
    )
    out: list[ReviewItem] = []
    for review in reviews:
        line = _claim_line(read(review.doc.path), review.claim_id)
        out.append(
            ReviewItem(
                path=review.doc.path,
                line=line,
                sentence=review.claim,
                markers=["governing-claim", *(f"evidence:{path}" for path in review.evidence)],
            )
        )
    return out


def _claim_line(text: str | None, claim_id: str) -> int:
    """The frontmatter line declaring this claim's id, or 1 when the text cannot be read."""
    if text is None:
        return 1
    for number, line in enumerate(text.splitlines(), start=1):
        if line.strip() in (f"- id: {claim_id}", f"id: {claim_id}"):
            return number
    return 1


def _stale_summaries(
    graph: DocGraph, changed: ChangedLines, read: Callable[[str], str | None]
) -> list[ReviewItem]:
    """A doc's `summary` when the change rewrote its body but not the summary line.

    The summary is what the manifest, `orient`, and MCP show every agent, so a body edit
    that leaves it untouched is worth a second look.
    """
    out: list[ReviewItem] = []
    for node in sorted(graph.nodes.values(), key=lambda n: n.path.as_posix()):
        path = node.path.as_posix()
        summary = node.frontmatter.summary
        lines = changed.get(path) if path in changed else set()
        if not summary or lines is None or not lines:
            continue
        text = read(path)
        if text is None:
            continue
        text_lines = text.splitlines()
        summary_line = next(
            (n for n, line in enumerate(text_lines, start=1) if line.startswith("summary:")),
            None,
        )
        if summary_line is None:
            continue
        summary_end = summary_line
        while summary_end < len(text_lines) and text_lines[summary_end].startswith((" ", "\t")):
            summary_end += 1
        if any(summary_line <= line <= summary_end for line in lines):
            continue
        if not any(line >= node.body_offset for line in lines):
            continue
        out.append(
            ReviewItem(path=path, line=summary_line, sentence=summary, markers=["stale-summary"])
        )
    return out


def _moved_file_sentences(
    graph: DocGraph, changed: ChangedLines, base_ref: str, read: Callable[[str], str | None]
) -> list[ReviewItem]:
    """The sentences a file's previous owner still has about a file the change moved away,
    each once however many moved files it names."""
    from irminsul.ownership_moves import leftovers, owner_moves

    found = leftovers(owner_moves(graph, set(changed), base_ref), read)
    return [
        ReviewItem(path=doc, line=line, sentence=sentence, markers=["moved-file"])
        for doc, line, sentence in dict.fromkeys(
            (left.doc, left.line, left.sentence) for left in found
        )
    ]


def _words(text: str) -> list[str]:
    """The lowercase words of one line, without HTML comments and link targets."""
    return _WORD_RE.findall(_LINK_RE.sub(r"\1", _uncommented(text)).lower())


def _word_lines(text: str) -> list[tuple[str, int]]:
    """Each word of `text` with the line it stands on."""
    return [
        (word, number)
        for number, line in enumerate(text.splitlines(), start=1)
        for word in _words(line)
    ]


def _runs(words: list[str], size: int) -> Iterator[tuple[str, ...]]:
    return (tuple(words[start : start + size]) for start in range(len(words) - size + 1))


def _searched_texts(
    graph: DocGraph,
    config: IrminsulConfig,
    sentences: dict[str, list[tuple[int, int, str]]],
    read: Callable[[str], str | None],
    guidance: set[str],
    committed_only: bool,
) -> Iterator[tuple[str, str]]:
    """(path, text) of each file a copy is looked for in: the files the queue reads, as it
    reads them, then every source file of the configured roots.

    Under `committed_only` a source file with no uncommitted change is read from the working
    tree, which holds what `HEAD` does and costs no git call; only the others are read at
    `HEAD`.
    """
    pending: frozenset[str] | None = frozenset()
    if committed_only:
        assert graph.repo_root is not None
        try:
            pending = frozenset(working_tree_changed_paths(graph.git, graph.repo_root))
        except GitChangesError:
            pending = None
    for path in sentences:
        text = read(path)
        if text is not None:
            yield path, _reviewed_text(text, path, guidance, config)
    for abs_path, display in graph.source.files:
        if display in sentences:
            continue
        at_head = committed_only and (pending is None or display in pending)
        text = read(display) if at_head else graph.source.text(abs_path)
        if text is not None:
            yield display, text


def _rewritten_copies(
    graph: DocGraph,
    config: IrminsulConfig,
    changed: ChangedLines,
    sentences: dict[str, list[tuple[int, int, str]]],
    revisions: dict[str, _Revision],
    read: Callable[[str], str | None],
    guidance: set[str],
    committed_only: bool,
) -> list[ReviewItem]:
    """The places elsewhere in the tree that still hold a run of words of a sentence the
    change rewrote or deleted.

    A run of a gone sentence counts when the file it came from no longer has it. No source
    file is read when no run counts. A place the change itself touched is not listed; hits at
    most `_PLACE_GAP` lines apart in one file are one place, listed once for the first
    sentence, by doc and line, that reaches it.
    """
    size = REWRITTEN_COPY_WORDS
    sources: dict[tuple[str, ...], list[RewrittenFrom]] = {}
    today: dict[str, frozenset[tuple[str, ...]]] = {}

    def runs_today(path: str) -> frozenset[tuple[str, ...]]:
        if path not in today:
            text = _reviewed_text(read(path) or "", path, guidance, config)
            today[path] = frozenset(_runs([word for word, _ in _word_lines(text)], size))
        return today[path]

    for path, revision in revisions.items():
        gone = revision.gone(sentences[path], deletions=path.endswith(".md"))
        for line, sentence, line_now, sentence_now in gone:
            words = _words(sentence)
            source = RewrittenFrom(
                path, line if line_now is None else line_now, sentence, sentence_now
            )
            for run in set(_runs(words, size)) - runs_today(path):
                sources.setdefault(run, []).append(source)
    if not sources:
        return []
    firsts = {run[0] for run in sources}
    found: dict[str, tuple[list[str], list[tuple[int, int, RewrittenFrom]]]] = {}
    for display, text in _searched_texts(graph, config, sentences, read, guidance, committed_only):
        stream = _word_lines(text)
        words = [word for word, _ in stream]
        for start in range(len(words) - size + 1):
            if words[start] not in firsts:
                continue
            for source in sources.get(tuple(words[start : start + size]), ()):
                hits = found.setdefault(display, (text.splitlines(), []))[1]
                hits.append((stream[start][1], stream[start + size - 1][1], source))
    out: list[ReviewItem] = []
    for display, (lines, hits) in sorted(found.items()):
        places: list[tuple[int, int, list[RewrittenFrom]]] = []
        for first, last, source in sorted(hits, key=lambda hit: hit[:2]):
            if places and first - places[-1][1] <= _PLACE_GAP:
                begin, end, sources_here = places[-1]
                places[-1] = (begin, max(end, last), [*sources_here, source])
            else:
                places.append((first, last, [source]))
        for first, last, sources_here in places:
            if _touches(changed, display, first, last):
                continue
            text = " ".join(line.strip() for line in lines[first - 1 : last] if line.strip())
            out.append(
                ReviewItem(
                    path=display,
                    line=first,
                    sentence=text,
                    markers=["rewritten-copy"],
                    rewritten_from=min(sources_here, key=lambda s: (s.path, s.line)),
                )
            )
    return out


@dataclass(frozen=True)
class _Revision:
    """How one file's sentences read at the base and now.

    `known` holds the base's sentences, so a sentence already there is not new. `replaced`
    pairs each new sentence that took the place of an old one: {position now: position at
    the base}. `now` holds every sentence now, one to a line, so a deleted sentence whose
    words the file still has inside a merged sentence is not deleted. `renumbered` pairs the
    ordered list items that only took a new number, the same way round as `replaced`: they
    are neither new nor deleted.
    """

    before: list[tuple[int, int, str]]
    known: frozenset[str]
    replaced: dict[int, int]
    now: str
    renumbered: dict[int, int]

    def replaced_text(self, position: int) -> str | None:
        old = self.replaced.get(position)
        return None if old is None else self.before[old][2]

    def deleted(self, queued: set[int]) -> list[tuple[int, str]]:
        """(line, sentence) of each base sentence that no queued edit replaced and no line
        still carries. Only a replacement the queue showed takes a base sentence: an edit it
        did not queue was never read, so the sentence it stood for is still to be read."""
        taken = {self.replaced[position] for position in queued if position in self.replaced}
        taken.update(self.renumbered.values())
        return [
            (line, sentence)
            for index, (line, _, sentence) in enumerate(self.before)
            if index not in taken and _comparable(sentence) not in self.now
        ]

    def gone(
        self, rows: list[tuple[int, int, str]], *, deletions: bool
    ) -> list[tuple[int, str, int | None, str | None]]:
        """(line, sentence, line now, sentence now) of each base sentence the file no longer
        has: one a sentence replaced, which names the replacement, and with `deletions`, one
        nothing replaced, which has no line or sentence now. A renumbered item is not gone."""
        out: list[tuple[int, str, int | None, str | None]] = []
        for position, old in self.replaced.items():
            line, _, sentence = self.before[old]
            out.append((line, sentence, rows[position][0], rows[position][2]))
        if deletions:
            paired = {(line, sentence) for line, sentence, _, _ in out}
            out.extend(
                (line, sentence, None, None)
                for line, sentence in self.deleted(set())
                if (line, sentence) not in paired
            )
        return out


def _revision(
    repo_root: Path,
    config: IrminsulConfig,
    graph: DocGraph,
    base_ref: str,
    path: str,
    guidance: set[str],
    rows: list[tuple[int, int, str]],
) -> _Revision:
    """Pair the sentences a file had at `base_ref` with those it has now, in order.

    `SequenceMatcher` lines the two lists up without a similarity threshold, so a sentence
    that only moved is an unchanged run in both places and pairs with nothing. Within a
    `replace` run the old sentences the file no longer has pair, in order, with the new
    sentences the base did not have; what is left over is an addition or a deletion. Both
    sides are filtered before pairing, so a sentence the file still has is never named as
    replaced. An insertion before a rewrite can still shift the pairing: order is the only
    thing that pairs them.

    An ordered list item whose words the base has under another number is set aside first,
    when the file gained or lost an ordered item: adding or removing a step renumbers the
    steps after it without changing a word of them. With as many ordered items gone as new,
    nothing explains a changed number, so it stays an edit: the number may be what the line
    says, as in a table of exit codes or a year that opens a paragraph. Markdown only,
    because a deletion is queued only there, and a renumbered step is the one trace a
    deleted step leaves in any other file.
    """
    base = _prose_at_ref(repo_root, config, graph, base_ref, path, guidance)
    before = [] if base is None else prose_sentences(base)
    old = [_comparable(sentence) for _, _, sentence in before]
    new = [_comparable(sentence) for _, _, sentence in rows]
    known = frozenset(old)
    current = frozenset(new)
    runs: list[tuple[list[int], list[int]]] = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag != "equal":
            gone = [index for index in range(i1, i2) if old[index] not in current]
            fresh = [position for position in range(j1, j2) if new[position] not in known]
            runs.append((gone, fresh))
    renumbered = _renumbered(old, new, runs) if path.endswith(".md") else {}
    replaced: dict[int, int] = {}
    for gone, fresh in runs:
        gone = [index for index in gone if index not in renumbered.values()]
        fresh = [position for position in fresh if position not in renumbered]
        replaced.update(zip(fresh, gone, strict=False))
    return _Revision(before, known, replaced, "\n".join(new), renumbered)


def _renumbered(
    old: list[str], new: list[str], runs: list[tuple[list[int], list[int]]]
) -> dict[int, int]:
    """{position now: position at the base} of ordered list items that only took a new number.

    Within a run the change rewrote, a new item pairs with the first old item that has its
    words under another number. The pairs count only when the ordered items left over, gone
    and new, differ in number across the file, which is what adding or removing an item does.
    """
    pairs: dict[int, int] = {}
    surplus = 0
    for gone, fresh in runs:
        unpaired = [index for index in gone if _ORDERED_MARKER_RE.match(old[index])]
        for position in fresh:
            if not _ORDERED_MARKER_RE.match(new[position]):
                continue
            words = _ORDERED_MARKER_RE.sub("", new[position], count=1)
            match = next(
                (i for i in unpaired if _ORDERED_MARKER_RE.sub("", old[i], count=1) == words),
                None,
            )
            if match is None:
                surplus += 1
            else:
                unpaired.remove(match)
                pairs[position] = match
        surplus -= len(unpaired)
    return pairs if surplus else {}


def _removed_sentences(
    revisions: dict[str, _Revision], queued: dict[str, set[int]]
) -> list[ReviewItem]:
    """Sentences the change deleted, which no surviving line can carry.

    Every other item here is built from a line that still exists, so deleting a sentence
    removed it from the queue as well as from the doc — the one edit that makes a doc say
    less was the one edit nothing asked about. Whether the deletion was right is a
    judgment: the code it described may be gone too. So it is queued, not reported as a
    finding. A doc deleted whole is not in `changed`, so its sentences are not queued.
    """
    out: list[ReviewItem] = []
    for path, revision in sorted(revisions.items()):
        if not path.endswith(".md"):
            continue
        out.extend(
            ReviewItem(path=path, line=line, sentence=sentence, markers=["removed-sentence"])
            for line, sentence in revision.deleted(queued.get(path, set()))
        )
    return out


def _prose_at_ref(
    repo_root: Path,
    config: IrminsulConfig,
    graph: DocGraph,
    base_ref: str,
    path: str,
    guidance: set[str],
) -> str | None:
    """A file's prose as the queue reads it at `base_ref`, or None when it had none there."""
    from irminsul.git.changes import GitChangesError, file_at_ref

    try:
        text = file_at_ref(graph.git, repo_root, base_ref, path)
    except GitChangesError:
        return None
    if text is None:
        return None
    return _reviewed_text(text, path, guidance, config)


def _never_committed(
    repo_root: Path, config: IrminsulConfig, graph: DocGraph, path: str, guidance: set[str]
) -> bool:
    """Whether git holds no commit of this file yet, so it has no "since" and every sentence
    of it is new. A file outside any repository has no history to be absent from."""
    if git_root_for(repo_root / path) is None:
        return False
    return _prose_at_ref(repo_root, config, graph, "HEAD", path, guidance) is None


def _comparable(text: str) -> str:
    """`text` reduced to what a claim asserts, for telling a deletion from a rewording.

    A markdown link is reduced to a placeholder, so renaming a document — which rewrites
    both the label and the target of every link to it — does not read as deleting every
    sentence that links it. What the queue asks is whether the claim is gone, and the
    claim is the prose around the link rather than the file it points at. An HTML comment
    after a sentence, such as an anchor's pin, is dropped for the same reason; one quoted
    in a code span is prose and stays.

    Reduce one sentence at a time on both sides: a `[` that never closes pairs with the
    next link's brackets however much text lies between, so a whole file does not reduce
    to the sentences it holds.
    """
    return " ".join(_LINK_RE.sub("[]", _uncommented(text)).split())


def _uncommented(text: str) -> str:
    return _CODE_OR_COMMENT_RE.sub(lambda m: m.group(0) if m.group(1) else "", text)


def marker_meanings(items: list[ReviewItem]) -> dict[str, str]:
    """What each marker the items carry means, in the order `MARKER_MEANINGS` lists them.

    A marker with a payload, such as `evidence:<path>`, is explained by its name. A marker
    with no entry raises `KeyError`, so a new marker cannot be shown without its meaning.
    """
    shown = {marker.split(":", 1)[0] for item in items for marker in item.markers}
    meanings = {name: MARKER_MEANINGS[name] for name in shown}
    return {name: meanings[name] for name in MARKER_MEANINGS if name in meanings}


def unread_commits_note(git: GitReader, repo_root: Path) -> str | None:
    """What a queue run without a base cannot see, when the branch has committed work.

    Without a base the queue compares the working tree with `HEAD`, so a commit the branch
    already holds changes nothing in it. The note names the ref that would cover them.
    """
    unmerged = unmerged_branch_commits(git, repo_root)
    if unmerged is None:
        return None
    ref, count = unmerged
    return (
        f"this branch has {count} commit{'s' if count != 1 else ''} that {ref} does not, "
        f"and without a base the queue does not read them; --base-ref {ref} covers them"
    )


def review_to_json(
    items: list[ReviewItem],
    *,
    show_all: bool = False,
    compared_with: str | None = None,
    note: str | None = None,
    listed: ReviewList | None = None,
) -> str:
    """The queue as JSON. A queue of one change also says which of its two lists it is,
    as `list`, what it compared with, and the `note` that a base other than the one it used
    would read more."""
    shown = (
        items
        if show_all
        else [item for item in items if item.code_changed_after_doc or "edited" in item.markers]
    )
    payload: dict[str, object] = {"version": REVIEW_VERSION}
    if listed is not None:
        payload["list"] = listed
    payload |= {
        "total": len(items),
        "shown": len(shown),
        "items": [asdict(item) for item in shown],
        "markers": marker_meanings(shown),
    }
    if compared_with is not None:
        payload["base"] = compared_with
        payload["note"] = note
    return json.dumps(payload, indent=2)


def _touches(changed: ChangedLines, path: str, first: int, last: int) -> bool:
    if path not in changed:
        return False
    lines = changed[path]
    return lines is None or any(first <= line <= last for line in lines)


def review_json(
    repo_root: Path,
    config: IrminsulConfig,
    doc: str | None = None,
    *,
    show_all: bool = False,
    changed: ChangedLines | None = None,
    base_ref: str = "HEAD",
    committed_only: bool = False,
    compared_with: str | None = None,
    note: str | None = None,
    listed: ReviewList = "changed",
) -> str:
    """The queue as JSON; with `changed`, the one of the change's two lists `listed` names."""
    graph = build_graph(repo_root, config, committed_only=committed_only)
    items = build_review(
        repo_root, config, graph, changed, base_ref, committed_only=committed_only, listed=listed
    )
    if changed is not None:
        show_all = True
    if doc is not None:
        wanted = resolve_doc_target(graph, doc)
        if wanted is None:
            raise UnknownDocError(f"--doc: no doc with id or path {doc}")
        items = [item for item in items if item.path == wanted]
    return review_to_json(
        items,
        show_all=show_all,
        compared_with=compared_with,
        note=note,
        listed=None if changed is None else listed,
    )


def list_review(
    repo_root: Path,
    config: IrminsulConfig,
    *,
    fmt: str,
    doc: str | None,
    show_all: bool = False,
    changed: ChangedLines | None = None,
    base_ref: str = "HEAD",
    committed_only: bool = False,
    compared_with: str | None = None,
    note: str | None = None,
    listed: ReviewList = "changed",
) -> None:
    report = review_json(
        repo_root,
        config,
        doc,
        show_all=show_all,
        changed=changed,
        base_ref=base_ref,
        committed_only=committed_only,
        compared_with=compared_with,
        note=note,
        listed=listed,
    )
    if fmt == "json":
        typer.echo(report)
        return
    data = json.loads(report)
    items = data["items"]
    if changed is not None:
        base = data.get("base", "HEAD")
        against = "HEAD" if base == "HEAD" else f"the merge base of {base} and HEAD"
        if listed == "written":
            typer.echo(
                f"{data['shown']} sentences this change wrote or deleted, for whoever reviews "
                f"it (compared with {against})"
            )
        else:
            typer.echo(
                f"{data['shown']} items this change asks to re-read (compared with {against})"
            )
        if data.get("note"):
            typer.echo(f"note: {data['note']}")
    elif not show_all:
        typer.echo(
            f"{data['shown']} of {data['total']} sentences naming code are new or name code "
            "changed since their doc was last committed; pass --all for all of them"
        )
    for item in items:
        flag = " [code changed after doc]" if item["code_changed_after_doc"] else ""
        typer.echo(f"{item['path']}:{item['line']} ({', '.join(item['markers'])}){flag}")
        typer.echo(f"  {item['sentence']}")
        if item["was"] is not None:
            typer.echo(f"  was: {item['was']}")
        for ref in item["references"]:
            if ref["line"] and ref["line_end"] and ref["line_end"] != ref["line"]:
                where = f"{ref['defined_at']}:{ref['line']}-{ref['line_end']}"
            elif ref["line"]:
                where = f"{ref['defined_at']}:{ref['line']}"
            else:
                where = ref["defined_at"]
            typer.echo(f"    `{ref['span']}` -> {ref['kind']} {ref['identity']} ({where})")
        for name in item.get("unbound", []):
            typer.echo(f"    `{name}` -> unbound; {UNBOUND_ADVICE}")
        for code in item["changed_code"]:
            where = code["path"] if code["line"] is None else f"{code['path']}:{code['line']}"
            if code["removed"]:
                typer.echo(f"    removed: `{code['span']}`, at {where} before this change")
            else:
                typer.echo(f"    changed: `{code['span']}` at {where}")
        origin = item["rewritten_from"]
        if origin is not None:
            if origin["now"] is None:
                typer.echo(f"    deleted from {origin['path']} (line {origin['line']} at the base)")
            else:
                typer.echo(f"    rewritten at {origin['path']}:{origin['line']}")
            typer.echo(f"      was: {origin['was']}")
            if origin["now"] is not None:
                typer.echo(f"      now: {origin['now']}")
    if not items:
        typer.echo("(none)")
        return
    typer.echo()
    typer.echo("markers:")
    width = max(len(name) for name in data["markers"])
    for name, meaning in data["markers"].items():
        typer.echo(f"  {name:<{width}}  {meaning}")
