"""InventoryDriftCheck — keep a doc's `inventory:` honest against the live surface.

Under "derive, don't materialize" a doc never mirrors a complete code surface; it
may declare a *curated subset* (`inventory:` frontmatter) of items it deliberately
calls out. By default this check only verifies each declared item still exists in
code — the anti-lie direction. It never demands completeness unless the
entry opts in.

An entry may opt into being a *watched surface*: with `complete: true` every live
identity must be either declared (`items`) or deliberately excluded (`omit`), so a
*new* surface element is flagged. A behavior change to a still-named item is an
anchor's to catch, not this check's.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterator
from typing import ClassVar, Final

from irminsul.checks.base import Answer, Finding, FindingClass, Fix, Severity
from irminsul.checks.code_spans import CodeSpan, code_spans, is_live_doc, mention_regex, names_token
from irminsul.checks.globs import inclusions
from irminsul.docgraph import DocGraph, DocNode
from irminsul.frontmatter import InventoryEntry
from irminsul.frontmatter_edit import remove_inventory_item
from irminsul.inventory import KNOWN_KINDS_TEXT, SurfaceItem, get_extractor, kind_capabilities
from irminsul.inventory.programs import program_names
from irminsul.languages import LANGUAGE_REGISTRY


def _invoker(text: str, ours: Collection[str]) -> str | None:
    """The program this code span invokes, or `None` when it invokes none: the span opens
    with a flag, names launchers alone, is empty, or opens with no command and names none of
    `ours`, this project's own programs.

    A span opens with no command when its first word is a label, a variable or a key:
    `Usage:`, `FOO=1`, the `run =` of a config example. What follows may be a command line,
    a value or a sentence, which only a reader can tell, so such a span is one of this
    project's programs' when one of its words is that program's name, the key itself
    included, and no program's otherwise. Taking the next word for a program would leave
    the flag of `Error: No such option: --gone` unjudged, as an argument of a program
    called `No`.

    Whose program it is decides how an undeclared flag of the span is judged. After one of
    this project's own programs it is a wrong flag of ours. After somebody else's program
    it describes *their* surface: the `--upgrade` in `pip install --upgrade irminsul` is
    pip's, and measuring it against our inventory reports a true sentence as a lie. With no
    program before it, it may be any tool's, which only a reader can tell.

    When the project's own program names are unknown, no invocation is known to be ours,
    and a certain finding needs better ground than a guess; `frameworks.command_names`
    supplies them where no package manifest does.

    Comparing the first token to the program names literally would read our own CLI's
    documented spellings, `python -m irminsul`, `uv run irminsul` and
    `.venv\\Scripts\\irminsul`, as somebody else's program, and the flags after them would go
    unmeasured. `_invoked_program` sees through a launcher and a path before the comparison.
    """
    tokens = text.strip().lstrip("$#").split()
    if not tokens or tokens[0].startswith("-"):
        return None
    if _opens_with_no_command(tokens):
        words = (_basename(word.strip(_WRAPPING)) for word in _WORD_BREAK.split(text))
        return next((word for word in words if word in ours), None)
    return _invoked_program(tokens)


#: What ends a word of a config example or a sentence, a key's `=` and `:` included.
_WORD_BREAK: Final = re.compile(r"[\s=:]+")
#: What a config example or a sentence puts around a program's name.
_WRAPPING: Final = "\"'`()[]{},;"
#: A variable a launcher sets for the program it runs, as the `FOO=1` of `env FOO=1 tool`.
_VARIABLE_SET: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=\S*")


#: Commands of the shell that run *another* command, so the program being invoked is further
#: along. A language's own, such as its package manager's, are its profile's `launchers`.
_LAUNCHERS: Final = frozenset({"sudo", "env", "time", "nice", "xargs"})
#: Words a launcher puts between itself and the program.
_LAUNCHER_VERBS: Final = frozenset({"run", "exec", "--"})


def _basename(token: str) -> str:
    """The command name in a token that may be a path: `.venv/Scripts/irminsul.exe`."""
    name = token.replace("\\", "/").rsplit("/", 1)[-1]
    return name[:-4] if name.endswith(".exe") else name


def _opens_with_no_command(tokens: list[str]) -> bool:
    return "=" in tokens[:2] or "=" in tokens[0] or tokens[0].endswith(":")


def _invoked_program(tokens: list[str]) -> str | None:
    """The program a command line actually runs, seen through launchers and paths.

    `None` when the line runs nothing identifiable. Deliberately shallow — only the spellings
    this project's own documentation uses — rather than an attempt to understand shell.
    """
    profiles = LANGUAGE_REGISTRY.values()
    launchers = _LAUNCHERS.union(*(profile.launchers for profile in profiles))
    index = 0
    while index < len(tokens):
        head = _basename(tokens[index])
        if any(
            profile.interpreter is not None and profile.interpreter.fullmatch(head)
            for profile in profiles
        ):
            # An interpreter runs the module `-m` names, past its own flags, or the script
            # it is given.
            for offset in range(index + 1, len(tokens)):
                token = tokens[offset]
                if token == "-m" and offset + 1 < len(tokens):
                    return _basename(tokens[offset + 1])
                if not token.startswith("-"):
                    return _basename(token)
            return head
        if head in launchers:
            index += 1
            while index < len(tokens) and (
                tokens[index].startswith("-")
                or tokens[index] in _LAUNCHER_VERBS
                or _VARIABLE_SET.fullmatch(tokens[index])
            ):
                index += 1
            continue
        return head
    return None


def _item_remover(kind: str, item: str) -> Callable[[str], str]:
    def apply(text: str) -> str:
        return remove_inventory_item(text, kind, item)

    return apply


CODE_NO_EXTRACTOR = "inventory-drift/no-extractor"
CODE_NO_SOURCE_GLOB = "inventory-drift/no-source-glob"
CODE_ITEM_NOT_FOUND = "inventory-drift/item-not-found"
CODE_UNDECLARED_LIVE_ITEM = "inventory-drift/undeclared-live-item"
CODE_STALE_OMIT = "inventory-drift/stale-omit"
CODE_UNEXPLAINED_LIVE_ITEM = "inventory-drift/unexplained-live-item"
CODE_UNKNOWN_MENTION = "inventory-drift/unknown-mention"
CODE_UNATTRIBUTED_MENTION = "inventory-drift/unattributed-mention"


def _source_globs(node: DocNode, entry: InventoryEntry) -> list[str]:
    """The entry's `source`, else the doc's `describes` where that claims anything."""
    if entry.source:
        return [entry.source]
    describes = node.frontmatter.describes
    return list(describes) if inclusions(describes) else []


class InventoryDriftCheck:
    name: ClassVar[str] = "inventory-drift"
    explanations: ClassVar[dict[str, str]] = {
        CODE_NO_EXTRACTOR: (
            "An `inventory:` entry names a kind with no registered extractor. Use a "
            f"known kind ({KNOWN_KINDS_TEXT}), or declare a surface rule "
            "(`surface.rules`) in irminsul.toml."
        ),
        CODE_NO_SOURCE_GLOB: (
            "An `inventory:` entry has no `source` glob and the doc declares no "
            "`describes` to extract from. Add a `source` glob to the entry."
        ),
        CODE_ITEM_NOT_FOUND: (
            "An inventory `items` entry no longer exists in the code it describes. "
            "Remove it, fix its identity, or check the `source` glob."
        ),
        CODE_UNDECLARED_LIVE_ITEM: (
            "A `complete: true` (watched) inventory entry has a live identity that is "
            "neither listed in `items` nor `omit`. Document it or add it to `omit`."
        ),
        CODE_STALE_OMIT: (
            "An inventory `omit` entry names an identity that is no longer in the live "
            "surface. Remove it from `omit`."
        ),
        CODE_UNEXPLAINED_LIVE_ITEM: (
            "An `explained_in` inventory entry has a live identity that no code span names: "
            "in the declaring doc for `explained_in: self`, in any stable live doc for "
            "`explained_in: any`. Explain it where a reader would look, or add it to `omit`."
        ),
        CODE_UNKNOWN_MENTION: (
            "A doc in the scope of an explained entry names, in a code span, something shaped "
            "like an identity of that kind (by the kind's mention pattern) that the code does "
            "not declare: a flag in a span attributed to one of this project's own programs, "
            "or an identity that is no flag, in such a span or in one attributed to no "
            "program. Correct it."
        ),
        CODE_UNATTRIBUTED_MENTION: (
            "A doc in the scope of an explained entry names, in a code span attributed to no "
            "program, a flag shaped like an identity of that kind (by the kind's mention "
            "pattern) that the code does not declare. A span is no program's when it opens "
            "with a flag, when launchers alone stand before the flag, or when it opens with "
            "a label, a variable or a key and names none of this project's programs. "
            "The flag may be another tool's, as git's `--no-verify` is, which only a reader "
            "can tell. Correct one that is meant to be this project's."
        ),
    }
    classes: ClassVar[dict[str, FindingClass]] = {
        CODE_NO_EXTRACTOR: FindingClass.certain,
        CODE_NO_SOURCE_GLOB: FindingClass.certain,
        CODE_ITEM_NOT_FOUND: FindingClass.certain,
        CODE_UNDECLARED_LIVE_ITEM: FindingClass.certain,
        CODE_STALE_OMIT: FindingClass.certain,
        CODE_UNEXPLAINED_LIVE_ITEM: FindingClass.certain,
        CODE_UNKNOWN_MENTION: FindingClass.certain,
        CODE_UNATTRIBUTED_MENTION: FindingClass.hint,
    }
    answers: ClassVar[dict[str, Answer]] = {
        CODE_UNATTRIBUTED_MENTION: Answer.line(
            "another tool's identity keeps a reasoned ignore comment on its line"
        ),
    }

    def run(self, graph: DocGraph) -> list[Finding]:
        if graph.config is None or graph.repo_root is None:
            return []

        cache: dict[tuple[str, tuple[str, ...]], dict[str, SurfaceItem]] = {}
        self._spans: dict[str, list[CodeSpan]] = {}
        self._programs = program_names(graph.repo_root, graph.config)
        out: list[Finding] = []

        for node in graph.nodes.values():
            for entry in node.frontmatter.inventory:
                extractor = get_extractor(entry.kind, graph.config)
                if extractor is None:
                    out.append(
                        Finding(
                            check=self.name,
                            code=CODE_NO_EXTRACTOR,
                            severity=Severity.error,
                            message=(
                                f"inventory kind '{entry.kind}' has no extractor "
                                f"(built-in: {KNOWN_KINDS_TEXT}; or a surface rule)"
                            ),
                            path=node.path,
                            doc_id=node.id,
                            suggestion="Use a known kind or declare a surface rule in irminsul.toml",
                        )
                    )
                    continue

                globs = _source_globs(node, entry)
                if not globs:
                    out.append(
                        Finding(
                            check=self.name,
                            code=CODE_NO_SOURCE_GLOB,
                            severity=Severity.error,
                            message=(
                                f"inventory ({entry.kind}) has no 'source' and the doc "
                                "declares no 'describes' to extract from"
                            ),
                            path=node.path,
                            doc_id=node.id,
                            suggestion="Add a 'source' glob to the inventory entry",
                        )
                    )
                    continue

                key = (entry.kind, tuple(globs))
                by_identity = cache.get(key)
                if by_identity is None:
                    by_identity = {
                        item.identity: item for item in graph.source.surface(entry.kind, key[1])
                    }
                    cache[key] = by_identity

                out.extend(self._check_entry(graph, node, entry, by_identity))

        return out

    def _check_entry(
        self,
        graph: DocGraph,
        node: DocNode,
        entry: InventoryEntry,
        by_identity: dict[str, SurfaceItem],
    ) -> list[Finding]:
        assert graph.repo_root is not None
        out: list[Finding] = []

        # Accuracy (default): a declared item must still exist in code.
        for item in entry.items:
            if item not in by_identity:
                out.append(
                    Finding(
                        check=self.name,
                        code=CODE_ITEM_NOT_FOUND,
                        severity=Severity.error,
                        message=(
                            f"inventory lists {entry.kind} '{item}' but it was "
                            "not found in the code it describes"
                        ),
                        path=node.path,
                        doc_id=node.id,
                        suggestion=(
                            "Remove the item, fix its identity, or check the "
                            f"'source' glob; see `irminsul surface {entry.kind}`"
                        ),
                    )
                )

        # Completeness (opt-in): every live identity must be declared or omitted.
        if entry.complete:
            declared = set(entry.items) | set(entry.omit)
            for identity in sorted(by_identity):
                if identity not in declared:
                    out.append(
                        Finding(
                            check=self.name,
                            code=CODE_UNDECLARED_LIVE_ITEM,
                            severity=Severity.error,
                            message=(
                                f"{entry.kind} '{identity}' exists in code but the "
                                "watched inventory neither lists nor omits it"
                            ),
                            path=node.path,
                            doc_id=node.id,
                            suggestion=(
                                f"Document it in 'items', or add it to 'omit'; see "
                                f"`irminsul surface {entry.kind}`"
                            ),
                        )
                    )

        # An omit entry that no longer names anything live is stale.
        for omitted in entry.omit:
            if omitted not in by_identity:
                out.append(
                    Finding(
                        check=self.name,
                        code=CODE_STALE_OMIT,
                        severity=Severity.error,
                        message=(
                            f"inventory omits {entry.kind} '{omitted}' but it is not "
                            "in the live surface"
                        ),
                        path=node.path,
                        doc_id=node.id,
                        suggestion="Remove it from 'omit'",
                    )
                )

        if entry.explained_in is not None:
            out.extend(self._explained_findings(graph, node, entry, by_identity))

        return out

    def _spans_for(self, node: DocNode) -> list[CodeSpan]:
        key = node.path.as_posix()
        spans = self._spans.get(key)
        if spans is None:
            spans = code_spans(node.layout)
            self._spans[key] = spans
        return spans

    def _attributed_spans(self, node: DocNode) -> Iterator[tuple[CodeSpan, str | None]]:
        """Each of this doc's code spans, with the program it invokes, if any.

        A fenced command wrapped over several lines arrives here as one span per line,
        and the later lines carry no program name of their own, so each inherits the
        program decided for the line that continued onto it.
        """
        inherited: str | None = None
        carrying = False
        for span in self._spans_for(node):
            text = span.text.strip()
            program = inherited if carrying else _invoker(text, self._programs)
            carrying = text.endswith("\\")
            inherited = program
            yield span, program

    def _explained_findings(
        self,
        graph: DocGraph,
        node: DocNode,
        entry: InventoryEntry,
        by_identity: dict[str, SurfaceItem],
    ) -> list[Finding]:
        scope = (
            [node]
            if entry.explained_in == "self"
            else [n for n in graph.nodes.values() if n is node or is_live_doc(n, graph.config)]
        )
        where = "this doc" if entry.explained_in == "self" else "any live doc"
        spans = [span for doc in scope for span in self._spans_for(doc)]
        out: list[Finding] = []
        omitted = set(entry.omit)
        for identity in sorted(by_identity):
            if identity in omitted or names_token(spans, identity):
                continue
            item = by_identity[identity]
            defined = f" (defined at {item.display}:{item.line})" if item.display else ""
            out.append(
                Finding(
                    check=self.name,
                    code=CODE_UNEXPLAINED_LIVE_ITEM,
                    severity=Severity.error,
                    message=(
                        f"{entry.kind} '{identity}' exists in code but no code span in "
                        f"{where} names it{defined}"
                    ),
                    path=node.path,
                    doc_id=node.id,
                    suggestion=f"Explain `{identity}` in the docs, or add it to 'omit'",
                    data={
                        "kind": entry.kind,
                        "identity": identity,
                    },
                )
            )

        assert graph.config is not None
        capabilities = kind_capabilities(entry.kind, graph.config)
        if not capabilities.mention_patterns:
            return out
        mentions = [mention_regex(pattern) for pattern in capabilities.mention_patterns]
        known = set(by_identity)
        reported: set[tuple[str, str, bool]] = set()
        for doc in scope:
            for span, program in self._attributed_spans(doc):
                ours = program in self._programs
                for match in (m for regex in mentions for m in regex.finditer(span.text)):
                    flag = match.group(0)
                    if program is not None and not ours and flag not in program:
                        # An argument of somebody else's command describes their surface.
                        # The head token itself is exempt: a span that *is* the identity
                        # invokes nothing, whatever its shape.
                        continue
                    # A flag alone may be any tool's. An identity of another shape is one
                    # the kind's own pattern found, and is taken as this project's.
                    certain = ours or not flag.startswith("-")
                    if flag in known or (doc.path.as_posix(), flag, certain) in reported:
                        continue
                    reported.add((doc.path.as_posix(), flag, certain))
                    named = f"code span names {entry.kind} '{flag}'"
                    out.append(
                        Finding(
                            check=self.name,
                            code=CODE_UNKNOWN_MENTION if certain else CODE_UNATTRIBUTED_MENTION,
                            severity=Severity.error if certain else Severity.warning,
                            message=(
                                f"{named} but the code does not declare it"
                                if certain
                                else f"{named} in a span attributed to no program, and the "
                                "code does not declare it"
                            ),
                            path=doc.path,
                            doc_id=doc.id,
                            line=doc.file_line(span.body_line),
                            suggestion=(
                                "Correct it"
                                if certain
                                else "Correct it if it is meant to be this project's"
                            ),
                            data={"identity": flag},
                        )
                    )
        return out

    def _missing_items(self, graph: DocGraph) -> Iterator[tuple[DocNode, str, str]]:
        """Yield (node, kind, item) for every declared inventory item gone from code."""
        if graph.config is None or graph.repo_root is None:
            return

        cache: dict[tuple[str, tuple[str, ...]], set[str]] = {}

        for node in graph.nodes.values():
            for entry in node.frontmatter.inventory:
                extractor = get_extractor(entry.kind, graph.config)
                if extractor is None:
                    continue
                globs = _source_globs(node, entry)
                if not globs:
                    continue

                key = (entry.kind, tuple(globs))
                identities = cache.get(key)
                if identities is None:
                    identities = {
                        item.identity for item in graph.source.surface(entry.kind, key[1])
                    }
                    cache[key] = identities

                for item in entry.items:
                    if item not in identities:
                        yield node, entry.kind, item

    def fixes(self, findings: list[Finding], graph: DocGraph) -> list[Fix]:
        """Drop drifted items from the `inventory:` block.

        Removes curated content, so it requires `--confirm`. Gated on the nodes
        that produced a drift finding.
        """
        fixable = {finding.doc_id for finding in findings if finding.code == CODE_ITEM_NOT_FOUND}
        if not fixable:
            return []

        out: list[Fix] = []
        for node, kind, item in self._missing_items(graph):
            if node.id not in fixable:
                continue
            out.append(
                Fix(
                    path=node.path,
                    description=f"remove {kind} '{item}' from inventory in {node.path.as_posix()}",
                    apply=_item_remover(kind, item),
                    requires_confirm=True,
                )
            )
        return out
