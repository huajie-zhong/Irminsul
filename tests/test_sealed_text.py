"""Tests for the comparison that seals an implemented RFC but for its comments."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from irminsul.anchors import repin_text
from irminsul.checks.sealed_text import same_but_comments

_HEAD = "---\nid: x\ntitle: X\n---\n\n"
_C = '<!-- irminsul:ignore claim-anchor reason="the symbol is generated" -->'

_BOTH_WAYS: list[Any] = [
    pytest.param("One.\n\n@\n\nTwo.\n", "One.\n\nTwo.\n", id="between-paragraphs"),
    pytest.param("One.\n\n@\n\nTwo.\n", "One.\n\n\n\nTwo.\n", id="its-blank-lines-left"),
    pytest.param("One.\n@\nTwo.\n", "One.\nTwo.\n", id="between-lines"),
    pytest.param("One.\n@\nTwo.\n", "One.\n\nTwo.\n", id="an-empty-line-left"),
    pytest.param("One.\n@\n@\n\nTwo.\n", "One.\n\nTwo.\n", id="two-comments"),
    pytest.param("One @ two.\n", "One two.\n", id="inside-a-sentence"),
    pytest.param("One @ two.\n", "One  two.\n", id="two-spaces-left"),
    pytest.param("One. @\n", "One.\n", id="at-the-end-of-a-line"),
    pytest.param("- One.\n  @\n- Two.\n", "- One.\n- Two.\n", id="in-a-list"),
    pytest.param("- One. @\n- Two.\n", "- One.\n- Two.\n", id="at-the-end-of-a-list-item"),
    pytest.param("> One.\n> @\n> Two.\n", "> One.\n> Two.\n", id="in-a-quote"),
    pytest.param("> One.\n> @\n> Two.\n", "> One.\n>\n> Two.\n", id="a-quote-mark-left"),
    pytest.param("> One.\n> @\n\nTwo.\n", "> One.\n\nTwo.\n", id="last-in-a-quote"),
    pytest.param(
        "| A | B |\n| --- | --- |\n| one @ | two |\n",
        "| A | B |\n| --- | --- |\n| one | two |\n",
        id="in-a-table",
    ),
    pytest.param("## One @\n\nTwo.\n", "## One\n\nTwo.\n", id="after-a-heading"),
    pytest.param("@\n\n# One\n", "# One\n", id="before-everything"),
    pytest.param("One.\n\n@\n", "One.\n", id="after-everything"),
    pytest.param("One.\n\n<!--\n\nnote\n-->\n", "One.\n", id="one-that-wraps"),
    pytest.param("One <!-- a\nnote --> two.\n", "One two.\n", id="one-that-wraps-in-a-sentence"),
    pytest.param("> One <!-- a\n> note --> two.\n", "> One two.\n", id="and-in-a-quote"),
    pytest.param("- One <!-- a\n  note -->\n- Two.\n", "- One\n- Two.\n", id="and-in-a-list"),
]


@pytest.mark.parametrize(("held", "plain"), _BOTH_WAYS)
def test_a_comment_added_or_taken_out_leaves_the_text_the_same(held: str, plain: str) -> None:
    held, plain = _HEAD + held.replace("@", _C), _HEAD + plain

    assert same_but_comments(held, plain)
    assert same_but_comments(plain, held)
    assert same_but_comments(held, held.replace("generated", "written later"))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param("@ A **runs**.\n", "A **runs**.\n", id="a-sentence"),
        pytest.param("<!-- a\nnote --> A **runs**.\n", "A **runs**.\n", id="where-it-wraps"),
        pytest.param("@## One\n", "## One\n", id="a-heading"),
    ],
)
def test_a_comment_may_leave_the_front_of_a_line_and_not_be_put_there(old: str, new: str) -> None:
    """A line that starts with a comment is HTML, so its Markdown shows as it is typed."""
    old, new = _HEAD + old.replace("@", _C), _HEAD + new

    assert same_but_comments(old, new)
    assert not same_but_comments(new, old)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        pytest.param("- A.\n  - B:\n\n    C.\n", "- A.\n  - B:\n@\n    C.\n", id="code-in-a-list"),
        pytest.param(
            "| A |\n| --- |\n| 1 |\n| 2 |\n", "| A |\n| --- |\n| 1 |\n@\n| 2 |\n", id="a-table"
        ),
        pytest.param("One.\n---\n", "One.\n@\n---\n", id="an-underlined-heading"),
        pytest.param("Run `git\nlog`.\n", "Run `git\n@\nlog`.\n", id="a-code-span-that-wraps"),
        pytest.param("One\ntwo.\n", "One\n\n@\n\ntwo.\n", id="a-paragraph-split-by-blank-lines"),
        pytest.param(
            "<details>\n@\n**b**\n</details>\n",
            "<details>\n\n**b**\n</details>\n",
            id="html-read-as-markdown",
        ),
    ],
)
def test_a_comment_that_makes_another_line_something_else_is_a_change(old: str, new: str) -> None:
    assert not same_but_comments(_HEAD + old.replace("@", _C), _HEAD + new.replace("@", _C))


_CHANGES: list[Any] = [
    pytest.param("One. Two.\n", "One. <!-- Two. -->\n", id="a-sentence-in-a-comment"),
    pytest.param("One.\n\nTwo.\n", "One.\n\n<!--\nTwo.\n-->\n", id="a-paragraph-in-a-comment"),
    pytest.param("One.\n\nTwo.\n", "One.\n\n<!--\n\nTwo.\n", id="everything-after-an-opener"),
    pytest.param("`<!-- a -->` is one.\n", "`<!-- b -->` is one.\n", id="one-in-a-code-span"),
    pytest.param("```\n<!-- a -->\n```\n", "```\n<!-- b -->\n```\n", id="one-in-a-fence"),
    pytest.param("One.\n\nTwo.\n", "One.\nTwo.\n", id="a-blank-line"),
    pytest.param("One.\n\nTwo.\n", "One.\n\n\nTwo.\n", id="a-second-blank-line"),
    pytest.param("One.\n\n---\n", "One.\n---\n", id="a-rule-that-turns-into-a-heading"),
    pytest.param("One  \ntwo.\n", "One\ntwo.\n", id="a-hard-line-break"),
    pytest.param("See `a  b`.\n", "See `a b`.\n", id="a-space-in-a-code-span"),
    pytest.param(f"See `a  b`. {_C}\n", f"See `a b`. {_C}\n", id="one-beside-a-comment"),
    pytest.param(
        "One <!-- a\nb --> `x  y`.\n", "One `x y`.\n", id="one-after-a-comment-that-wraps"
    ),
    pytest.param("One <!-- a\nb --> two.\n", "One\ntwo.\n", id="the-line-break-it-wrapped-over"),
    pytest.param("- One.\n  - Two.\n", "- One.\n- Two.\n", id="a-list-items-level"),
    pytest.param(f"- One.\n  - Two. {_C}\n", "- One.\n- Two.\n", id="its-level-beside-a-comment"),
    pytest.param("```\na\n\nb\n```\n", "```\na\nb\n```\n", id="a-blank-line-in-code"),
    pytest.param("    code\n", "code\n", id="the-first-lines-indent"),
    pytest.param("[One](https://a.example)\n", "[One](https://b.example)\n", id="a-target"),
    pytest.param("[l]: a.md\n\n[l]\n", "[l]: a.md\n[l]\n", id="after-a-definition"),
    pytest.param(f"One. {_C}\n\nTwo.\n", f"One. {_C}\nTwo.\n", id="a-gap-under-a-commented-line"),
]


@pytest.mark.parametrize(("one", "other"), _CHANGES)
def test_every_other_edit_is_a_change(one: str, other: str) -> None:
    assert not same_but_comments(_HEAD + one, _HEAD + other)
    assert not same_but_comments(_HEAD + other, _HEAD + one)


@pytest.mark.parametrize("before", ["    ", "\t", "\u00a0\n"], ids=["spaces", "tab", "no-break"])
def test_a_comment_that_opens_the_body_is_one_however_it_is_indented(before: str) -> None:
    """The graph reads an anchor there and the re-pin writes its pin, since both strip the
    body before they parse it."""
    text = f"{_HEAD}{before}<!-- anchor: a.py#run -->\n\n# One\n"

    assert same_but_comments(text, text.replace("run -->", "run @sha256:000000000000 -->"))
    assert same_but_comments(text, _HEAD + "# One\n")


@pytest.mark.parametrize(
    "body",
    [
        "One <!-- anchor: a.py#run\n--> two.\n",
        "> One <!--anchor:a.py#run--> two.\n",
        "One.\n<!--\nanchor: a.py#run\n-->\n\nTwo.\n",
        "| A |\n| --- |\n| one <!--anchor:a.py#run--> |\n",
    ],
    ids=["in-a-sentence", "in-a-quote", "on-lines-of-its-own", "in-a-table"],
)
def test_what_a_re_pin_writes_leaves_the_text_the_same(tmp_path: Path, body: str) -> None:
    (tmp_path / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    text = _HEAD + body
    repinned, _, _ = repin_text(tmp_path, text)

    assert "@sha256:" in repinned
    assert same_but_comments(text, repinned)


def test_the_frontmatter_is_compared_as_written() -> None:
    text = _HEAD + "One.\n"

    assert not same_but_comments(text, text.replace("title: X", "title:  X"))
    assert not same_but_comments(text, text.replace("title: X", "title: X # a note"))
    assert not same_but_comments(text, text.replace("title: X", "title: <!-- c --> X"))
    assert not same_but_comments(text, text.replace("---\n\n", "--- \n\n"))
    assert not same_but_comments(text, "One.\n")
