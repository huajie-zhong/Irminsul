"""`write_atomic`: a file is replaced whole or not at all, in the line endings it had."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from irminsul.atomic import read_lf, write_atomic


def test_the_endings_a_file_had_are_kept_unless_the_caller_pins_them(tmp_path: Path) -> None:
    crlf, fresh = tmp_path / "crlf.md", tmp_path / "nested" / "fresh.md"
    crlf.write_bytes(b"one\r\ntwo\r\n")

    write_atomic(crlf, "one\ntwo\nthree\n")
    write_atomic(fresh, "one\ntwo\n")

    assert crlf.read_bytes() == b"one\r\ntwo\r\nthree\r\n"
    assert fresh.read_bytes() == b"one\ntwo\n"
    write_atomic(crlf, "one\n", newline="\n")
    assert crlf.read_bytes() == b"one\n"


def test_a_mixed_file_takes_the_ending_most_of_its_lines_had(tmp_path: Path) -> None:
    mostly_crlf, mostly_lf = tmp_path / "a.md", tmp_path / "b.md"
    mostly_crlf.write_bytes(b"one\r\ntwo\r\nthree\n")
    mostly_lf.write_bytes(b"one\r\ntwo\nthree\nfour\n")

    write_atomic(mostly_crlf, "x\ny\n")
    write_atomic(mostly_lf, "x\ny\n")

    assert mostly_crlf.read_bytes() == b"x\r\ny\r\n"
    assert mostly_lf.read_bytes() == b"x\ny\n"


def test_a_file_that_ends_its_lines_with_a_carriage_return_is_read_and_written_as_one(
    tmp_path: Path,
) -> None:
    old = tmp_path / "cr.md"
    old.write_bytes(b"one\rtwo\r")

    assert read_lf(old) == "one\ntwo\n"
    write_atomic(old, "one\ntwo\nthree\n")
    assert old.read_bytes() == b"one\rtwo\rthree\r"


def test_a_carriage_return_beside_a_newline_is_text(tmp_path: Path) -> None:
    """The third file holds more carriage returns than line endings, as the output of a
    progress bar pasted into a doc does."""
    lf, crlf, bar = tmp_path / "lf.md", tmp_path / "crlf.md", tmp_path / "bar.md"
    lf.write_bytes(b"one\rstill one\ntwo\n")
    crlf.write_bytes(b"one\rstill one\r\ntwo\r\n")
    bar.write_bytes(b"1%\r2%\r3%\rdone\r\nend\r\n")

    assert read_lf(lf) == "one\rstill one\ntwo\n"
    assert read_lf(crlf) == "one\rstill one\ntwo\n"
    assert read_lf(bar) == "1%\r2%\r3%\rdone\nend\n"
    write_atomic(bar, read_lf(bar) + "more\n")
    assert bar.read_bytes() == b"1%\r2%\r3%\rdone\r\nend\r\nmore\r\n"


def test_a_file_named_like_the_temporary_one_is_never_overwritten(tmp_path: Path) -> None:
    target = tmp_path / "doc.md"
    target.write_text("before\n", encoding="utf-8")
    neighbour = tmp_path / "doc.md.tmp"
    neighbour.write_text("somebody's file\n", encoding="utf-8")

    write_atomic(target, "after\n")

    assert target.read_text(encoding="utf-8") == "after\n"
    assert neighbour.read_text(encoding="utf-8") == "somebody's file\n"


def test_a_failed_replace_leaves_the_file_and_no_temporary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "doc.md"
    target.write_text("before\n", encoding="utf-8")

    def refuse(src: object, dst: object) -> None:
        raise PermissionError("locked")

    monkeypatch.setattr(os, "replace", refuse)

    with pytest.raises(PermissionError):
        write_atomic(target, "after\n")

    assert sorted(path.name for path in tmp_path.iterdir()) == ["doc.md"]
    assert target.read_text(encoding="utf-8") == "before\n"
