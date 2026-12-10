"""Tests for `code_spans`, the one reader of the code spans in a doc body."""

from __future__ import annotations

from irminsul.checks.code_spans import CodeSpan, code_spans


def _texts(body: str, **kwargs: bool) -> list[str]:
    return [span.text for span in code_spans(body, **kwargs) if not span.fenced]


def test_a_code_span_wrapped_over_a_line_break_is_read_whole_on_its_opening_line() -> None:
    body = "Intro.\n\nRun `irminsul check\n--gone` first.\n"

    assert code_spans(body) == [CodeSpan(3, "irminsul check --gone")]


def test_a_wrapped_span_does_not_invent_a_stray_span_from_its_closing_backtick() -> None:
    body = "Run `irminsul check\n--gone` and then `irminsul fix` after.\n"

    assert _texts(body) == ["irminsul check --gone", "irminsul fix"]


def test_a_wrapped_span_in_a_list_item_or_quote_is_read_without_its_indent_or_marker() -> None:
    body = "- Run `irminsul\n  check` now.\n\n> Or `irminsul\n> fix` later.\n"

    assert [(span.body_line, span.text) for span in code_spans(body)] == [
        (1, "irminsul check"),
        (4, "irminsul fix"),
    ]


def test_a_span_does_not_run_past_the_end_of_its_paragraph() -> None:
    body = "An odd ` tick.\n\nThen `real`.\n"

    assert _texts(body) == ["real"]


def test_a_span_does_not_run_into_a_heading_a_list_item_a_table_row_or_a_fence() -> None:
    body = (
        "One ` tick\n# Heading `a`\n\n"
        "Two ` tick\n- item `b`\n\n"
        "Three ` tick\n| `c` |\n\n"
        "Four ` tick\n```\nfenced `d`\n```\n"
    )

    assert _texts(body) == ["a", "b", "c"]
    assert [span.text for span in code_spans(body) if span.fenced] == ["fenced `d`"]


def test_an_indented_line_that_opens_a_paragraph_is_read_alone() -> None:
    body = "Intro.\n\n    one ` tick\n    two ` tick\n\n- item `a\n    b`\n"

    assert _texts(body) == ["a b"]


def test_a_comment_line_is_a_paragraph_of_its_own() -> None:
    body = "Run `irminsul\n<!-- a `tick` -->\ncheck`.\n"

    assert _texts(body) == ["tick"]


def test_a_wrapped_span_inside_an_html_comment_is_left_out_when_asked() -> None:
    body = "<!-- Run `tool\ncheck` here. -->\n\nSee `tool\nfix`.\n"

    assert _texts(body, skip_comments=True) == ["tool fix"]
    assert _texts(body) == ["tool check", "tool fix"]


def test_a_marker_quoted_in_a_wrapped_span_does_not_open_a_comment() -> None:
    body = "Write `<!--\nanchor` to open one.\n\nThen `kept`.\n"

    assert _texts(body, skip_comments=True) == ["<!-- anchor", "kept"]
