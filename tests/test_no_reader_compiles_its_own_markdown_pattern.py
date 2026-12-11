"""The layout's module is the one reader of a doc's fences."""

from __future__ import annotations

from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "irminsul"


def test_only_the_layout_module_reads_a_fence_itself() -> None:
    """A second local reading is the defect itself, so this fails when one reappears.

    The inputs are asserted before the conclusion: a scan that silently matched nothing
    would report success for ever while reading no files at all.
    """
    scanned = sorted(SRC.rglob("*.py"))
    assert "markdown_layout.py" in {path.name for path in scanned}, "the scan found no layout"
    assert len(scanned) > 50, f"only {len(scanned)} files scanned, so the scan is not working"

    offenders: dict[str, list[str]] = {}
    for path in scanned:
        if path.name == "markdown_layout.py":
            continue
        reasons = []
        body = path.read_text(encoding="utf-8")
        if "in_fence" in body:
            reasons.append("tracks fenced-block state in a local variable")
        reasons += [
            f"compiles its own fence pattern: {line.strip()}"
            for line in body.splitlines()
            if "re.compile" in line and ("```" in line or "~~~" in line)
        ]
        if reasons:
            offenders[path.relative_to(SRC).as_posix()] = reasons
    assert offenders == {}, f"fence reading outside the layout: {offenders}"
