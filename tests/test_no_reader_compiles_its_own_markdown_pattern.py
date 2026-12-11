"""No module but the layout's holds a module-level pattern that reads a fence, a code span or a
heading line.

A second reading of what the parse already says is the defect the layout exists to end, so a
pattern that matches a sample of one whole, and is not a pattern that matches anything, fails
here unless it is named below with its reason.
"""

from __future__ import annotations

import ast
import importlib
import re
import sys
from collections.abc import Callable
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
"""The patterns that match a sample and stay, each with the reason."""


def _modules() -> dict[str, Path]:
    modules = {}
    for path in sorted(SRC.rglob("*.py")):
        parts = ["irminsul", *path.relative_to(SRC).with_suffix("").parts]
        if parts[-1] == "__init__":
            parts.pop()
        if parts[-1] != "__main__":
            modules[".".join(parts)] = path
    return modules


def _assigned_names(path: Path) -> list[str]:
    names: list[str] = []
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign):
            names += [target.id for target in node.targets if isinstance(target, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.append(node.target.id)
    return names


def _patterns(
    modules: dict[str, Path], load: Callable[[str], object] = importlib.import_module
) -> dict[tuple[str, str], list[re.Pattern[str]]]:
    """Each module-level name a module assigns that holds a compiled pattern, or a collection
    of them: a name it only imports is the defining module's."""
    found: dict[tuple[str, str], list[re.Pattern[str]]] = {}
    for name, path in modules.items():
        module = load(name)
        for attr in _assigned_names(path):
            value = getattr(module, attr, None)
            if isinstance(value, re.Pattern):
                held = [value]
            elif isinstance(value, tuple | list | frozenset | set):
                held = [item for item in value if isinstance(item, re.Pattern)]
            elif isinstance(value, dict):
                held = [item for item in value.values() if isinstance(item, re.Pattern)]
            else:
                continue
            if held:
                found[(name, attr)] = held
    return found


def _reads(patterns: list[re.Pattern[str]]) -> list[str]:
    """What the patterns match whole, each with its sample, unless one matches the prose too."""
    if any(pattern.fullmatch(PROSE) for pattern in patterns):
        return []
    return [
        f"{kind} {sample!r}"
        for kind, samples in SAMPLES.items()
        for sample in samples
        if any(pattern.fullmatch(sample) for pattern in patterns)
    ]


def _offenders(modules: dict[str, Path]) -> list[str]:
    return [
        f"{name}.{attr} matches the {read} whole"
        for (name, attr), held in _patterns(modules).items()
        if name != LAYOUT_MODULE and (name, attr) not in EXCEPTIONS
        for read in _reads(held)[:1]
    ]


def test_no_module_but_the_layout_holds_a_pattern_that_reads_a_fence_a_span_or_a_heading() -> None:
    """The inputs are asserted before the conclusion: a scan that silently matched nothing
    would report success for ever while reading no files at all."""
    modules = _modules()
    assert LAYOUT_MODULE in modules, "the scan found no layout module"
    assert len(modules) > 100, f"only {len(modules)} modules scanned, so the scan is not working"
    patterns = _patterns(modules)
    assert len(patterns) > 50, f"only {len(patterns)} patterns found, so the scan is not working"

    stale = [
        f"{name}.{attr} no longer matches a sample whole, or is gone: remove it from EXCEPTIONS"
        for (name, attr) in EXCEPTIONS
        if not _reads(patterns.get((name, attr), []))
    ]

    assert _offenders(modules) == [], "a module reads what the layout already says"
    assert stale == []


_PLANTED = {
    "a fence": 'import re\n\n_FENCE_RE = re.compile(r"^\\s*(`{3,}|~{3,})(.*)$")\n',
    "a fence in a tuple": 'import re\n\nPATTERNS = (re.compile(r"```"),)\n',
    "a code span": 'import re\n\n_SPAN_RE = re.compile(r"`[^`]+`")\n',
    "a heading": 'import re\n\n_HEADING_RE = re.compile(r"#{1,6} .+")\n',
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
    assert offenders[0].startswith("planted_check.")


def test_a_pattern_that_matches_anything_is_passed_over(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = 'import re\n\n_ANY_RE = re.compile(r"(?P<marker>`{3,}|~{3,}).*|.*")\n'
    modules = _plant(tmp_path, monkeypatch, "planted_anything", source)
    try:
        patterns = _patterns(modules)
        offenders = _offenders(modules)
    finally:
        sys.modules.pop("planted_anything", None)

    [held] = patterns.values()
    assert held[0].fullmatch("```") and held[0].fullmatch(PROSE)
    assert offenders == []


def test_no_function_compiles_a_fence_pattern_or_tracks_a_fence_in_a_variable() -> None:
    """The module-level scan cannot see a pattern compiled inside a function."""
    offenders: dict[str, list[str]] = {}
    for name, path in _modules().items():
        if name == LAYOUT_MODULE:
            continue
        body = path.read_text(encoding="utf-8")
        reasons = []
        if "in_fence" in body:
            reasons.append("tracks fenced-block state in a local variable")
        reasons += [
            f"compiles its own fence pattern: {line.strip()}"
            for line in body.splitlines()
            if "re.compile" in line and ("```" in line or "~~~" in line)
        ]
        if reasons:
            offenders[name] = reasons

    assert offenders == {}
