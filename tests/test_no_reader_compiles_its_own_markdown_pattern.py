"""No module but the layout's holds a regular expression that reads a fence, a code span or a
heading line.

A second reading of what the parse already says is the defect the layout exists to end, so a
pattern that matches a sample of one whole, and is not a pattern that matches anything, fails
here unless it is named below with its reason. Two scans judge each pattern on its own: the
patterns a module holds at its top level, in any depth of tuples, lists, sets and dicts, and the
string literals a function, a lambda or a class passes as the pattern to `re.compile`,
`re.match` and the other functions of `re`.
"""

from __future__ import annotations

import ast
import importlib
import re
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

import irminsul

SRC = Path(irminsul.__file__).resolve().parent
LAYOUT_MODULE = "irminsul.markdown_layout"

SAMPLES = {
    "fence line": ["```", "```python", "~~~", "````markdown"],
    "code span": ["`code`", "``a b``"],
    "heading line": ["# Title", "## A heading", "### Third level"],
}
PROSE = "plain words"
"""A sample with no punctuation, which a pattern that matches anything matches whole."""

RE_FUNCTIONS = frozenset(
    {"compile", "match", "search", "fullmatch", "sub", "subn", "split", "findall", "finditer"}
)

EXCEPTIONS = {
    ("irminsul.listing.review", "_SPAN_RE"): (
        "reads the code spans of a sentence, and sentences are read as they were until where "
        "one ends is measured"
    ),
    ("irminsul.listing.review", "_CODE_OR_COMMENT_RE"): (
        "reads the code spans and comments of a sentence, as the pattern above does"
    ),
    ("irminsul.checks.sections", "_MARKDOWN_DECORATION_RE"): (
        "strips decoration characters from a section's text to see whether anything is left, "
        "and reads no structure"
    ),
    ("irminsul.docgraph_index", "_TASK_ID_RE"): (
        "reads a task's id written as a code span inside a task item, a list item the layout "
        "leaves to the readers of lists"
    ),
}
"""The module-level patterns that match a sample and stay, each with the reason."""

FUNCTION_EXCEPTIONS = {
    ("irminsul.context", r"[\W_]+"): (
        "turns each run of punctuation and white space in a topic phrase into one space, and "
        "reads no structure"
    ),
}
"""The patterns a function passes to `re` that match a sample and stay, by module and literal."""


def _modules() -> dict[str, Path]:
    modules = {}
    for path in sorted(SRC.rglob("*.py")):
        parts = ["irminsul", *path.relative_to(SRC).with_suffix("").parts]
        if parts[-1] == "__init__":
            parts.pop()
        if parts[-1] != "__main__":
            modules[".".join(parts)] = path
    return modules


def _assigned_names(tree: ast.Module) -> list[str]:
    names: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names += [target.id for target in node.targets if isinstance(target, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.append(node.target.id)
    return names


def _held(value: object, depth: int = 0) -> Iterator[re.Pattern[str]]:
    """The patterns a value is or holds: in tuples, lists, sets and dicts of any depth, or the
    pattern a bound method of one, such as `compile(...).match`, belongs to."""
    if isinstance(value, re.Pattern):
        yield value
    elif isinstance(getattr(value, "__self__", None), re.Pattern):
        yield value.__self__  # type: ignore[attr-defined]
    elif depth < 20 and isinstance(value, tuple | list | frozenset | set):
        for item in value:
            yield from _held(item, depth + 1)
    elif depth < 20 and isinstance(value, dict):
        for item in (*value.keys(), *value.values()):
            yield from _held(item, depth + 1)


def _module_level(
    modules: dict[str, Path], load: Callable[[str], object] = importlib.import_module
) -> dict[tuple[str, str], list[re.Pattern[str]]]:
    """Each module-level name a module assigns, with the patterns it holds: a name it only
    imports is the defining module's."""
    found: dict[tuple[str, str], list[re.Pattern[str]]] = {}
    for name, path in modules.items():
        module = load(name)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for attr in _assigned_names(tree):
            held = list(_held(getattr(module, attr, None)))
            if held:
                found[(name, attr)] = held
    return found


def _in_functions(tree: ast.Module) -> Iterator[tuple[int, str]]:
    """The line and the literal of each pattern a function, a lambda or a class passes to a
    function of `re` by that name, positionally or as `pattern=`, as a string literal."""

    def walk(node: ast.AST, inside: bool) -> Iterator[tuple[int, str]]:
        inside = inside or isinstance(
            node, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef
        )
        if (
            inside
            and isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "re"
            and node.func.attr in RE_FUNCTIONS
        ):
            given = node.args[0] if node.args else None
            for keyword in node.keywords:
                if keyword.arg == "pattern":
                    given = keyword.value
            if isinstance(given, ast.Constant) and isinstance(given.value, str):
                yield node.lineno, given.value
        for child in ast.iter_child_nodes(node):
            yield from walk(child, inside)

    yield from walk(tree, False)


def _reads(pattern: re.Pattern[str]) -> list[str]:
    """What the pattern matches whole, each with its sample, unless it matches the prose too."""
    if pattern.fullmatch(PROSE):
        return []
    return [
        f"{kind} {sample!r}"
        for kind, samples in SAMPLES.items()
        for sample in samples
        if pattern.fullmatch(sample)
    ]


def _offenders(modules: dict[str, Path]) -> list[str]:
    out = [
        f"{name}.{attr} holds {pattern.pattern!r}, which matches the {read} whole"
        for (name, attr), held in _module_level(modules).items()
        if name != LAYOUT_MODULE and (name, attr) not in EXCEPTIONS
        for pattern in held
        for read in _reads(pattern)[:1]
    ]
    for name, path in modules.items():
        if name == LAYOUT_MODULE:
            continue
        for line, literal in _in_functions(ast.parse(path.read_text(encoding="utf-8"))):
            if (name, literal) in FUNCTION_EXCEPTIONS:
                continue
            try:
                pattern = re.compile(literal)
            except re.error:
                continue
            out += [
                f"{name}:{line} passes {literal!r} to re, which matches the {read} whole"
                for read in _reads(pattern)[:1]
            ]
    return out


def test_no_module_but_the_layout_holds_a_pattern_that_reads_a_fence_a_span_or_a_heading() -> None:
    """The inputs are asserted before the conclusion: a scan that silently matched nothing
    would report success for ever while reading no files at all."""
    modules = _modules()
    assert LAYOUT_MODULE in modules, "the scan found no layout module"
    assert len(modules) > 100, f"only {len(modules)} modules scanned, so the scan is not working"
    patterns = _module_level(modules)
    assert len(patterns) > 50, f"only {len(patterns)} patterns found, so the scan is not working"

    stale = [
        f"{name}.{attr} no longer matches a sample whole, or is gone: remove it from EXCEPTIONS"
        for (name, attr) in EXCEPTIONS
        if not any(_reads(pattern) for pattern in patterns.get((name, attr), []))
    ]

    function_literals = {
        (name, literal)
        for name, path in modules.items()
        for _, literal in _in_functions(ast.parse(path.read_text(encoding="utf-8")))
    }
    stale += [
        f"{name} passes {literal!r} to re no longer: remove it from FUNCTION_EXCEPTIONS"
        for (name, literal) in FUNCTION_EXCEPTIONS
        if (name, literal) not in function_literals
    ]

    assert _offenders(modules) == [], "a module reads what the layout already says"
    assert stale == []


_HEADER = "import re\n\n"
_PLANTED = {
    "a fence": _HEADER + '_FENCE_RE = re.compile(r"^\\s*(`{3,}|~{3,})(.*)$")\n',
    "a fence beside a pattern that matches anything": (
        _HEADER + '_PATTERNS = (re.compile(r".*"), re.compile(r"\\s*(`{3,}|~{3,}).*"))\n'
    ),
    "a fence in a tuple in a tuple": (_HEADER + '_PATTERNS = (("fence", re.compile(r"```")),)\n'),
    "a fence in a dict in a list": (_HEADER + '_PATTERNS = [{"fence": [re.compile(r"```")]}]\n'),
    "a code span": _HEADER + '_SPAN_RE = re.compile(r"`[^`]+`")\n',
    "a heading": _HEADER + '_HEADING_RE = re.compile(r"#{1,6} .+")\n',
    "the shape the fence reader had, in a function": (
        _HEADER + 'def reads(line):\n    return re.compile(r"^\\s*(`{3,}|~{3,})").match(line)\n'
    ),
    "a fence matched where it is used": (
        _HEADER + 'def reads(line):\n    return re.match(r"\\s*```", line)\n'
    ),
    "a fence given as the pattern keyword": (
        _HEADER + 'def reads(line):\n    return re.match(pattern=r"\\s*```.*", string=line)\n'
    ),
    "a fence in a lambda at the top level": (
        _HEADER + '_READS = lambda line: re.match(r"\\s*```.*", line)\n'
    ),
    "a fence as the bound method of a pattern": (
        _HEADER + '_MATCH_FENCE = re.compile(r"\\s*```.*").match\n'
    ),
    "a heading in a method": (
        _HEADER
        + 'class Reader:\n    def reads(self, line):\n        return re.search(r"#{1,6} .+", line)\n'
    ),
}


def _plant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, source: str
) -> dict[str, Path]:
    path = tmp_path / f"{name}.py"
    path.write_text(source, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    return {name: path}


@pytest.mark.parametrize("source", _PLANTED.values(), ids=_PLANTED)
def test_a_module_that_gains_a_pattern_for_what_the_layout_reads_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str
) -> None:
    modules = _plant(tmp_path, monkeypatch, "planted_check", source)
    try:
        offenders = _offenders(modules)
    finally:
        sys.modules.pop("planted_check", None)

    assert len(offenders) == 1
    assert offenders[0].startswith("planted_check")


_PASSED_OVER = {
    "a pattern that matches anything": _HEADER + '_ANY_RE = re.compile(r"(`{3,}|~{3,}).*|.*")\n',
    "a prefix of a heading": _HEADER + '_PREFIX_RE = re.compile(r"#{1,6}\\s")\n',
    "a pattern matching anything, in a function": (
        _HEADER + 'def reads(line):\n    return re.match(r".*", line)\n'
    ),
}


@pytest.mark.parametrize("source", _PASSED_OVER.values(), ids=_PASSED_OVER)
def test_a_pattern_that_matches_no_sample_whole_or_matches_anything_is_passed_over(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str
) -> None:
    modules = _plant(tmp_path, monkeypatch, "planted_passed", source)
    try:
        offenders = _offenders(modules)
    finally:
        sys.modules.pop("planted_passed", None)

    assert offenders == []
