"""Python's reader answers the five questions of the language interface from `ast`."""

from __future__ import annotations

from pathlib import Path

import pytest

import irminsul
from irminsul.inventory.base import SourceReader
from irminsul.languages import PYTHON_PROFILE, READERS, reader_for
from irminsul.languages.python_reader import PYTHON_READER, PythonModule, PythonReading
from irminsul.languages.reader import Definition, imported_files

LEDGER = """\
import os
import loans.policy
import loans.fees as fees
from loans import rates as r, caps
from . import sibling
from ..shared.util import clamp as limit
from loans.everything import *

LIMIT, SPARE = 5, 6


@register
@register.with_args(1)
def late_fee(days):
    import loans.extra
    total = fees.base(days) + r.daily
    return limit(total, LIMIT)


class Ledger:
    RATE = 2

    def remove(self, entry):
        return entry

    class Entry:
        def close(self):
            pass


if os.environ:
    def hidden():
        pass

    def test_in_a_block():
        pass


def outer():
    def inner():
        pass
    local_name = 1
    return inner


def test_late_fee_caps():
    assert late_fee(3) == LIMIT


class TestLedger:
    def test_remove(self):
        pass

    def helper(self):
        pass
"""


def _read(text: str = LEDGER) -> PythonReading:
    return PYTHON_READER.read(text)


def _named(reading: PythonReading, symbol: str) -> Definition:
    return next(d for d in reading.definitions() if d.symbol == symbol)


def test_the_python_profile_names_its_reader() -> None:
    assert PYTHON_PROFILE.reader == "python"
    assert READERS["python"] is PYTHON_READER
    assert reader_for("src/loans/ledger.py") is PYTHON_READER
    assert reader_for(Path("src") / "ledger.py") is PYTHON_READER
    assert reader_for("src/fees.rb") is None
    assert PYTHON_READER.read("import fees\n").places_every_import(Path("src/ledger.py"))


def test_a_definition_carries_its_name_holder_and_lines() -> None:
    reading = _read()

    fee = _named(reading, "late_fee")
    assert (fee.kind, fee.first, fee.line, fee.end) == ("function", 12, 14, 17)
    assert fee.holder is None and fee.reachable

    remove = _named(reading, "Ledger.remove")
    assert (remove.kind, remove.holder, remove.line, remove.end) == ("function", "Ledger", 23, 24)

    entry = _named(reading, "Ledger.Entry")
    assert (entry.kind, entry.holder, entry.line, entry.end) == ("type", "Ledger", 26, 28)
    close = _named(reading, "Ledger.Entry.close")
    assert (close.holder, close.line) == ("Ledger.Entry", 27)


def test_an_assignment_outside_a_function_is_a_definition_and_a_local_is_not() -> None:
    reading = _read()

    assert [(d.symbol, d.kind, d.line) for d in reading.definitions() if d.kind == "variable"] == [
        ("LIMIT", "variable", 9),
        ("SPARE", "variable", 9),
        ("Ledger.RATE", "variable", 21),
    ]


def test_a_definition_no_dotted_path_reaches_says_so() -> None:
    reading = _read()

    hidden = _named(reading, "hidden")
    inner = _named(reading, "outer.inner")
    assert not hidden.reachable and hidden.holder is None
    assert not inner.reachable and inner.holder is None


def test_imports_say_what_they_bind_and_where() -> None:
    reading = _read()
    seen = [
        (i.source, [(n.local, n.name, n.reached_as, n.source) for n in i.names], i.scope)
        for i in reading.imports()
    ]

    assert seen == [
        ("os", [("os", None, "os", None)], ()),
        ("loans.policy", [("loans", None, "loans.policy", None)], ()),
        ("loans.fees", [("fees", None, "fees", None)], ()),
        ("loans", [("r", "rates", "r", "loans.rates"), ("caps", "caps", "caps", "loans.caps")], ()),
        (".", [("sibling", "sibling", "sibling", ".sibling")], ()),
        ("..shared.util", [("limit", "clamp", "limit", "..shared.util.clamp")], ()),
        ("loans.everything", [("*", "*", "*", None)], ()),
        ("loans.extra", [("loans", None, "loans.extra", None)], ("late_fee",)),
    ]


def test_an_import_resolves_to_the_files_its_module_may_be(tmp_path: Path) -> None:
    reading = _read()
    src = tmp_path / "src"
    importer = src / "loans" / "book" / "ledger.py"

    assert reading.files("loans.fees", importer, [src]) == [
        src / "loans" / "fees.py",
        src / "loans" / "fees" / "__init__.py",
    ]
    assert reading.files(".", importer, [src]) == [src / "loans" / "book" / "__init__.py"]
    assert reading.files("..shared.util", importer, [src]) == [
        src / "loans" / "shared" / "util.py",
        src / "loans" / "shared" / "util" / "__init__.py",
    ]
    files = imported_files(reading, importer, [src])
    assert src / "loans" / "rates.py" in files
    assert src / "loans" / "extra.py" in files


DYNAMIC = """\
import importlib
import importlib as il
import importlib.util
from importlib import import_module
from importlib import import_module as load

first = importlib.import_module("loans.a")
second = il.import_module("loans.b"), import_module(name="loans.c")


@register(load("loans.d"))
def late():
    return load("loans.e")


if importlib.import_module("loans.f"):
    pass

importlib.import_module(".rel", package=__package__)
importlib.import_module(first)
importlib.import_module()
importlib.import_module("")
other.import_module("loans.g")
importlib.reload("loans.h")
importlib.util.import_module("loans.i")

import importlib.util as u
from importlib import reload

u.import_module("loans.j")
reload("loans.k")
"""


@pytest.mark.parametrize(
    ("text", "looked_for"),
    [
        ("import os\n", False),
        ("from importlib import import_module as load\n", True),
        ("import importlib as il\nil.import_module('a')\n", True),
    ],
)
def test_a_call_of_import_module_is_looked_for_only_where_the_text_spells_it(
    text: str, looked_for: bool
) -> None:
    module = PythonModule.parse(text)

    assert module is not None and module.spells_import_module is looked_for


def test_a_module_marked_as_not_spelling_import_module_is_not_searched_for_a_call() -> None:
    def called(module: PythonModule) -> list[str]:
        imports = PythonReading(module).imports()
        return [found.source for found in imports if found.source.startswith("loans")]

    parsed = PythonModule.parse(DYNAMIC)

    assert parsed is not None and called(parsed)
    assert called(PythonModule(parsed.tree, spells_import_module=False)) == []


def test_a_call_of_import_module_on_a_literal_is_an_import_that_binds_no_name(
    tmp_path: Path,
) -> None:
    """Each spelling an import of the file gives `importlib.import_module`, with the module
    named in full by a string literal, at any depth and in the scope that holds the call."""
    reading = _read(DYNAMIC)

    assert [(i.line, i.source, i.scope) for i in reading.imports() if not i.names] == [
        (7, "loans.a", ()),
        (8, "loans.b", ()),
        (8, "loans.c", ()),
        (11, "loans.d", ()),
        (13, "loans.e", ("late",)),
        (16, "loans.f", ()),
    ]
    src = tmp_path / "src"
    assert src / "loans" / "e.py" in imported_files(reading, src / "book.py", [src])


def test_a_call_spelled_import_module_is_no_import_where_no_import_binds_the_name() -> None:
    reading = _read(
        "def import_module(name):\n    return name\n\n\n"
        'import_module("loans.a")\nimportlib.import_module("loans.b")\n'
    )

    assert reading.imports() == ()


def test_a_body_refers_to_the_names_it_reads_and_binds_its_own() -> None:
    reading = _read()

    refs = reading.references(_named(reading, "late_fee"))

    assert {"fees", "r", "limit", "LIMIT"} <= refs.names
    assert ("fees", "base") in refs.attributes and ("r", "daily") in refs.attributes
    assert refs.bound == {"days", "total"}
    assert [i.source for i in refs.imports] == ["loans.extra"]


def test_canonical_text_ignores_comments_and_layout_and_not_the_code() -> None:
    reading = _read()
    reformatted = _read(
        LEDGER.replace(
            "    total = fees.base(days) + r.daily\n",
            "    # the fee and the rate\n    total = (fees.base(days)\n             + r.daily)\n",
        )
    )
    changed = _read(LEDGER.replace("r.daily", "r.weekly"))

    assert reading.canonical("late_fee") == reformatted.canonical("late_fee")
    assert reading.canonical("late_fee") != changed.canonical("late_fee")
    assert reading.canonical("Ledger.remove") == changed.canonical("Ledger.remove")
    assert reading.canonical("LIMIT") == reading.canonical("SPARE")
    assert reading.canonical() is not None and reading.canonical() != changed.canonical()


def test_canonical_text_reaches_only_what_an_anchor_names() -> None:
    reading = _read()

    assert reading.canonical("Ledger.Entry.close") is not None
    assert reading.canonical("hidden") is None
    assert reading.canonical("outer.inner") is None
    assert reading.canonical("LIMIT.real") is None
    assert reading.canonical("missing") is None


def test_tests_are_functions_named_test_that_an_anchor_reaches() -> None:
    reading = _read()

    assert [d.symbol for d in reading.tests()] == ["test_late_fee_caps", "TestLedger.test_remove"]


def test_a_file_saved_with_a_byte_order_mark_reads_as_the_file_without_it() -> None:
    """Python runs such a file, so its mark is no part of its code: the same definitions on
    the same lines, the same imports and the same text for a pin. Only one mark, and only at
    the start, is dropped: Python refuses a file with two, and one inside a string is the
    string's."""
    plain, marked = _read(LEDGER), _read("\ufeff" + LEDGER)

    assert marked.parsed
    assert marked.definitions() == plain.definitions() != ()
    assert marked.imports() == plain.imports()
    assert marked.canonical() == plain.canonical()
    assert marked.canonical("late_fee") == plain.canonical("late_fee")
    assert not _read("\ufeff\ufeff" + LEDGER).parsed
    assert _read('MARK = "\ufeff"\n').canonical() != _read('MARK = ""\n').canonical()


def test_a_file_that_does_not_parse_answers_nothing_and_says_so(tmp_path: Path) -> None:
    reading = _read("def late_fee(:\n    return 1\n")

    assert not reading.parsed
    assert reading.definitions() == ()
    assert reading.imports() == ()
    assert reading.tests() == ()
    assert reading.canonical() is None and reading.canonical("late_fee") is None
    assert imported_files(reading, tmp_path / "a.py", [tmp_path]) == []


@pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="BACKLOG.md python-reader-lists-a-trys-else-before-its-handlers",
)
def test_what_a_try_statement_holds_is_listed_in_the_order_the_file_holds_it() -> None:
    reading = _read(
        "try:\n    import a\nexcept ImportError:\n    import b\n"
        "else:\n    import c\nfinally:\n    import d\n"
    )

    assert [found.line for found in reading.imports()] == [2, 4, 6, 8]


def test_only_the_reader_and_the_framework_extractors_import_pythons_parser() -> None:
    package = Path(irminsul.__file__).parent

    importing = {
        path.relative_to(package).as_posix()
        for path in package.rglob("*.py")
        if any(found.source == "ast" for found in _read(path.read_text("utf-8")).imports())
    }

    assert importing == {
        "checks/glossary.py",
        "inventory/cli_options.py",
        "inventory/cli_typer.py",
        "inventory/http_fastapi.py",
        "inventory/mcp.py",
        "languages/python_reader.py",
    }


def test_a_source_reader_keeps_one_reading_of_a_file_and_shares_its_parse(tmp_path: Path) -> None:
    path = tmp_path / "ledger.py"
    path.write_text(LEDGER, encoding="utf-8")
    source = SourceReader()

    on_disk = source.reading(path)

    assert on_disk is not None and on_disk is source.reading(path)
    assert on_disk.definitions() == _read().definitions()
    assert on_disk.canonical("Ledger") == _read().canonical("Ledger")
    assert source.reading(tmp_path / "fees.rb") is None
    assert source.module(path) is not None
    assert isinstance(on_disk, PythonReading) and source.module(path) is on_disk.module
