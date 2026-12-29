"""What the entries of a decision record's `governs:` name."""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul.governs import (
    Governs,
    Item,
    give_up,
    governing,
    governing_file,
    overlaps,
    resolve_governs,
)

from .conftest import (
    commit_all,
    component_doc,
    git_init,
    load_graph,
    write,
    write_config,
    write_record,
)


def _repo(tmp_path: Path) -> Path:
    root = tmp_path / "r"
    write_config(root, source_roots=["src"])
    write(
        root,
        "src/a.py",
        "def keep():\n    return 1\n\n\nclass C:\n    def m(self):\n        pass\n",
    )
    write(root, "src/b.py", "x = 1\n")
    write(root, "src/sub/c.py", "y = 1\n")
    write(root, "docs/guide.md", "# Guide\n\n## One\n\n### Two\n\ntext\n\n## Three\n")
    return root


def _resolve(root: Path, *entries: str) -> Governs:
    return resolve_governs(load_graph(root), entries)


def _shown(governs: Governs) -> list[str]:
    return sorted(item.shown for item in governs.items)


def test_a_setting_resolves_where_the_config_does_not_set_it(tmp_path: Path) -> None:
    root = _repo(tmp_path)

    governs = _resolve(root, "checks.external_links.ttl_hours")

    assert governs.unresolved == ()
    assert [item.setting for item in governs.items] == ["checks.external_links.ttl_hours"]


@pytest.mark.parametrize(
    ("entry", "why"),
    [
        ("src/nothing.py", "matches no file"),
        ("src/a.py/**", "matches no file"),
        ("!src/nothing.py", "matches no file"),
        ("nothing.at_all", "names no setting and matches no file"),
        ("component:nobody", "names no doc"),
        ("component:empty", "names a doc whose `describes:` matches no file"),
        ("check:nothing", "names no check"),
        ("check:uniqueness", "names a check whose module this repository does not hold"),
        ("irminsul.toml#checks.enabled", "names a setting as a part of the file"),
        ("src/gone.py#keep", "names a part of 'src/gone.py', which is no file here"),
        ("src/a.py#kept", "names no part of 'src/a.py'"),
        ("src/c.zzz#keep", "names a part of 'src/c.zzz', and no finder reads that type of file"),
        ("src/bad.toml#key", "names a part of 'src/bad.toml', which could not be read"),
        ("src/a.py#", "ends at its `#` and names no part"),
        ("", "names no setting and matches no file"),
        ("!", "matches no file"),
        ("!component:empty", "matches no file"),
        ("!checks.enabled", "matches no file"),
        ("#x", "names a part of '', which is no file here"),
        ("src\\", "names no setting and matches no file"),
        ("!src\\", "matches no file"),
        ("./src/a.py", "matches no file"),
    ],
)
def test_an_entry_that_names_nothing_says_why(tmp_path: Path, entry: str, why: str) -> None:
    root = _repo(tmp_path)
    write(root, "src/c.zzz", "keep\n")
    write(root, "src/bad.toml", "=\n")
    write(root, "docs/components/empty.md", component_doc("empty", "src/nothing/**"))

    governs = _resolve(root, entry)

    assert governs.items == () and governs.excluded == ()
    assert [failed.entry for failed in governs.unresolved] == [entry]
    assert governs.unresolved[0].why.startswith(why)


@pytest.mark.parametrize("entry", ["src/[z-a].py", "!src/[z-a].py"])
def test_a_pattern_git_cannot_read_names_nothing(tmp_path: Path, entry: str) -> None:
    governs = _resolve(_repo(tmp_path), entry)

    assert governs.items == ()
    assert [failed.entry for failed in governs.unresolved] == [entry]
    assert governs.unresolved[0].why.startswith("matches no file")


@pytest.mark.parametrize(
    ("path", "written"),
    [
        ("src/app/[id]/page.tsx", "src/app/[id]/page.tsx"),
        ("src/app/[id]/page.tsx", "src/app/[id]/pag.tsx"),
        ("[id].py", "[id].py"),
        ("src/C#/Program.cs", "src/C#/Program.cs"),
        ("src/C#/Program.cs", "src/C/Program.cs"),
        ("!note.txt", "!note.txt"),
        ("!notes/a.txt", "!notes/a.txt"),
    ],
    ids=["as-named", "misspelled", "root-file", "hash", "hash-dropped", "bang", "bang-folder"],
)
def test_the_spelling_offered_for_a_name_an_entry_reads_otherwise_resolves(
    tmp_path: Path, path: str, written: str
) -> None:
    root = _repo(tmp_path)
    write(root, path, "x\n")
    [failed] = _resolve(root, written).unresolved

    offered = failed.why.split("did you mean '")[1].removesuffix("'?)")

    assert [item.path for item in _resolve(root, offered).items] == [path]


def test_the_spelling_offered_for_an_exclusion_is_an_exclusion(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "src/pages/[id].tsx", "x\n")
    write(root, "src/pages/list.tsx", "x\n")

    for written, offered in [
        ("!src/pages/[id].tsx", "!src/pages/\\[id\\].tsx"),
        ("!src/pages/lst.tsx", "!src/pages/list.tsx"),
    ]:
        [failed] = _resolve(root, "src/pages/**", written).unresolved
        assert failed.why == f"matches no file (did you mean '{offered}'?)"


def test_a_bare_word_the_schema_declares_is_a_setting_and_any_other_a_path(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    write(root, "layers", "x\n")
    write(root, "Makefile", "x\n")

    governs = _resolve(root, "layers", "Makefile")

    assert [(item.setting, item.path) for item in governs.items] == [
        ("layers", None),
        (None, "Makefile"),
    ]
    assert _shown(_resolve(root, "/layers")) == ["layers"]
    assert _resolve(root, "/layers").items[0].path == "layers"


def test_a_component_follows_its_describes_and_a_check_its_module(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "src/pkg/checks/uniqueness.py", "x = 1\n")
    write(root, "src/[id].py", "x = 1\n")
    write(
        root,
        "docs/components/core.md",
        component_doc("core", "src/*.py", "!src/b.py"),
    )
    write(root, "src/irminsul/checks/uniqueness.py", "x = 1\n")

    governs = _resolve(root, "component:core", "check:uniqueness")

    assert governs.unresolved == ()
    assert _shown(governs) == ["src/[id].py", "src/a.py", "src/irminsul/checks/uniqueness.py"]


def test_an_exclusion_takes_files_and_parts_out_in_the_order_written(tmp_path: Path) -> None:
    root = _repo(tmp_path)

    governs = _resolve(root, "src/**", "!src/sub/**", "!src/a.py#C", "!src/b.py", "src/b.py")
    early = _resolve(root, "!src/b.py", "src/*.py")
    part = _resolve(root, "src/a.py#C", "src/a.py#keep", "!src/a.py#C")

    assert _shown(governs) == ["src/a.py", "src/b.py"]
    assert [item.shown for item in governs.excluded] == ["src/a.py#C"]
    assert _shown(early) == ["src/a.py", "src/b.py"]
    assert _shown(part) == ["src/a.py#keep"]


def test_a_part_listed_by_name_stays_when_its_file_is_taken_out(tmp_path: Path) -> None:
    root = _repo(tmp_path)

    governs = _resolve(root, "src/a.py#keep", "!src/a.py")

    assert _shown(governs) == ["src/a.py#keep"]


def test_a_file_whose_name_holds_a_hash_is_named_with_a_question_mark(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "src/a#b.py", "x = 1\n")

    assert _shown(_resolve(root, "src/a?b.py")) == ["src/a#b.py"]
    assert _shown(_resolve(root, "src/*.py", "!src/a?b.py")) == ["src/a.py", "src/b.py"]


def test_an_untracked_file_is_covered_and_an_ignored_one_is_not(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    git_init(root)
    write(root, ".gitignore", "notes/ignored.txt\n")
    write(root, "notes/ignored.txt", "x\n")
    write(root, "notes/new.txt", "x\n")

    assert _shown(_resolve(root, "notes/**")) == ["notes/new.txt"]


def test_a_file_deleted_but_still_in_the_index_is_no_file(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "notes/a.md", "# a\n\n## Kept\n")
    git_init(root)
    from .conftest import commit_all

    commit_all(root)
    (root / "notes" / "a.md").unlink()

    governs = _resolve(root, "notes/a.md", "notes/a.md#kept")

    assert governs.items == ()
    assert [failed.why.split(",")[0] for failed in governs.unresolved] == [
        "matches no file",
        "names a part of 'notes/a.md'",
    ]


def test_a_record_is_resolved_where_there_is_no_git(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "node_modules/dep/index.js", "x\n")

    governs = _resolve(root, "docs/guide.md", "node_modules/dep/index.js")

    assert _shown(governs) == ["docs/guide.md"]
    assert [failed.entry for failed in governs.unresolved] == ["node_modules/dep/index.js"]


def test_a_file_put_back_by_a_later_entry_is_governed_for_every_reader(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write_record(root, "kept", "src/**", "!src/a.py", "src/**")
    graph = load_graph(root)

    assert "src/a.py" in _shown(resolve_governs(graph, ["src/**", "!src/a.py", "src/**"]))
    assert [node.id for node, _ in governing_file(graph, "src/a.py")] == ["kept"]


def test_an_ignored_file_is_governed_by_no_record_until_it_is_listed(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    git_init(root)
    write(root, ".gitignore", "notes/ignored.txt\n")
    write(root, "notes/ignored.txt", "x\n")
    write(root, "notes/new.txt", "x\n")
    write_record(root, "area", "notes/**")
    graph = load_graph(root)

    assert [node.id for node, _ in governing_file(graph, "notes/new.txt")] == ["area"]
    assert governing_file(graph, "notes/ignored.txt") == []


def test_a_file_not_on_disk_is_matched_by_a_records_globs(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write_record(root, "area", "src/sub/**")
    write_record(root, "draft", "src/**", status="draft")

    found = governing_file(load_graph(root), "src/sub/new.py")

    assert [(node.id, [item.entry for item in items]) for node, items in found] == [
        ("area", ["src/sub/**"])
    ]


def test_governing_names_the_records_that_cover_what_is_wanted(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write_record(root, "area", "src/a.py")
    write_record(root, "other", "src/b.py")
    graph = load_graph(root)

    found = governing(graph, resolve_governs(graph, ["src/a.py#keep"]))

    assert [(node.id, [met.item.shown for met in overlapped]) for node, overlapped in found] == [
        ("area", ["src/a.py#keep"])
    ]


def test_parts_found_by_their_lines_overlap_where_the_lines_meet(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(
        root,
        "src/r.py",
        "# irminsul:part outer\n# irminsul:part inner\nx = 1\n# irminsul:end inner\n"
        "# irminsul:end outer\n# irminsul:part cross\ny = 1\n# irminsul:part late\nw = 1\n"
        "# irminsul:end cross\nz = 1\n# irminsul:end late\n",
    )
    write(root, "docs/front.md", "---\nk: v\n---\n# Top\n\n## One\n\n## Three\n")

    def shared(first: str, second: str) -> list[str]:
        return [met.item.shown for met in overlaps(_resolve(root, first), _resolve(root, second))]

    assert shared("docs/guide.md#one", "docs/guide.md#two") == ["docs/guide.md#two"]
    assert shared("docs/guide.md#two", "docs/guide.md#three") == []
    assert shared("docs/guide.md#one", "docs/guide.md#three") == []
    assert shared("src/r.py#outer", "src/r.py#inner") == ["src/r.py#inner"]
    assert shared("src/r.py#cross", "src/r.py#late") == ["src/r.py#late"]
    assert shared("src/r.py#inner", "src/r.py#cross") == []
    assert _resolve(root, "docs/front.md#one").items[0].lines == (6, 7)


def test_a_region_is_the_lines_between_its_markers(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(
        root,
        "docs/marked.md",
        "# Top\n\n## One\n\nfirst\n\n<!-- irminsul:part rules -->\n## Two\n\nsecond\n\n"
        "<!-- irminsul:end rules -->\n## Three\n",
    )
    write(
        root,
        "src/r.py",
        "# irminsul:part a\nx = 1\n# irminsul:end a irminsul:part b\ny = 1\n# irminsul:end b\n",
    )

    def shared(first: str, second: str) -> list[str]:
        return [met.item.shown for met in overlaps(_resolve(root, first), _resolve(root, second))]

    assert shared("docs/marked.md#one", "docs/marked.md#rules") == []
    assert shared("src/r.py#a", "src/r.py#b") == []
    assert _resolve(root, "src/r.py#a").items[0].lines == (2, 2)


def test_a_file_of_a_sibling_source_or_test_root_is_there(tmp_path: Path) -> None:
    root = tmp_path / "docs"
    write_config(root, source_roots=["../code/src"], extra='test_roots = ["../code/tests"]\n')
    write(tmp_path, "code/src/app.py", "def run():\n    pass\n")
    write(tmp_path, "code/tests/test_app.py", "def test_run():\n    pass\n")
    entries = ["app.py", "app.py#run", "test_app.py", "test_app.py#test_run"]

    governs = _resolve(root, *entries)

    assert governs.unresolved == ()
    assert _shown(governs) == entries


def test_two_regions_whose_names_nest_but_whose_lines_do_not_are_not_shared(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path)
    write(
        root,
        "src/r.py",
        "# irminsul:part cache\nx = 1\n# irminsul:end cache\n"
        "# irminsul:part cache.ttl\ny = 1\n# irminsul:end cache.ttl\n",
    )

    assert overlaps(_resolve(root, "src/r.py#cache"), _resolve(root, "src/r.py#cache.ttl")) == []


def test_a_dotted_part_holds_what_is_under_it_and_not_what_only_starts_alike(
    tmp_path: Path,
) -> None:
    held = Item("e", path="p", part="C")

    assert held.covers(Item("e", path="p", part="C.m"))
    assert not held.covers(Item("e", path="p", part="Cm"))
    assert Item("e", setting="checks.link").shared_with(Item("e", setting="checks.links")) is None


@pytest.mark.parametrize("entry", ["src/**", "src/a.py#keep"])
def test_an_entry_both_records_hold_is_removed_from_either(tmp_path: Path, entry: str) -> None:
    root = _repo(tmp_path)
    write(root, "src/a.py", "def keep():\n    pass\n")
    one, two = _resolve(root, entry), _resolve(root, entry)

    for met in overlaps(one, two):
        assert give_up(met.first, met.second, met.item) == f"remove `{entry}`"


def test_an_entry_that_names_the_shared_part_is_removed(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "src/a.py", "def keep():\n    pass\n")

    [met] = overlaps(_resolve(root, "src/a.py"), _resolve(root, "src/a.py#keep"))

    assert give_up(met.second, met.first, met.item) == "remove `src/a.py#keep`"


def test_an_entry_anchored_at_the_root_is_removed_and_not_excluded(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "top.md", "x\n")
    anywhere, anchored = _resolve(root, "*.md"), _resolve(root, "/top.md")
    [met] = [met for met in overlaps(anywhere, anchored) if met.item.path == "top.md"]

    assert give_up(met.second, met.first, met.item) == "remove `/top.md`"


def test_the_suggested_edit_is_written_for_one_file(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    write(root, "src/[it's].py", "x = 1\n")
    wide = _resolve(root, "src/*.py")
    narrow = _resolve(root, "src/\\[it's\\].py")
    [met] = overlaps(wide, narrow)

    assert give_up(met.first, met.second, met.item) == (
        "add `'!src/\\[it''s\\].py'` after `src/*.py`"
    )
    assert give_up(met.second, met.first, met.item) == "remove `src/\\[it's\\].py`"
    part = _resolve(root, "src/[it's].py#x")
    [met] = overlaps(wide, part)
    assert give_up(met.first, met.second, met.item) == (
        "add `'!src/[it''s].py#x'` after `src/*.py`"
    )


def test_a_part_of_a_file_here_is_not_looked_up_in_a_sibling_test_root(tmp_path: Path) -> None:
    docs, code = tmp_path / "docs-repo", tmp_path / "code"
    write_config(
        docs,
        source_roots=["../code/src"],
        extra='test_roots = ["../code/tests"]\nsource_excludes = ["*.md"]\n',
    )
    write(docs, "README.md", "# Here\n\n## Install\n\nText.\n")
    write(code, "src/core.py", "A = 0\n")
    write(code, "tests/README.md", "# Tests\n")

    found = _resolve(docs, "README.md#install")

    assert found.unresolved == ()
    assert [item.shown for item in found.items] == ["README.md#install"]


def test_an_ignored_file_of_a_sibling_repository_is_governed_by_no_record(tmp_path: Path) -> None:
    docs, code = tmp_path / "docs-repo", tmp_path / "code"
    write_config(docs, source_roots=["../code/src"])
    write(code, "src/app/main.py", "x = 1\n")
    write(code, "src/app/gen/g.py", "y = 1\n")
    write(code, ".gitignore", "src/app/gen/\n")
    git_init(code)
    git_init(docs)
    write_record(docs, "area", "app/**")
    graph = load_graph(docs)

    assert [node.id for node, _ in governing_file(graph, "app/main.py")] == ["area"]
    assert governing_file(graph, "app/gen/g.py") == []


def test_a_project_the_repository_around_it_ignores_is_read_from_disk(tmp_path: Path) -> None:
    write(tmp_path, ".gitignore", "tool/\n")
    git_init(tmp_path)
    commit_all(tmp_path, "first")
    root = tmp_path / "tool"
    write_config(root, source_roots=["src"])
    write(root, "src/a.py", "A = 1\n")
    write(root, "conf/app.yml", "a: 1\n")

    found = resolve_governs(load_graph(root), ["conf/app.yml"])

    assert found.unresolved == ()
    assert [item.path for item in found.items] == ["conf/app.yml"]
