"""Unit tests for the tasks section parser."""

from __future__ import annotations

from pathlib import Path

import pytest

from irminsul.docgraph_index import TasksSection, parse_tasks
from irminsul.markdown_layout import layout_of

_BODY = """# RFC

## Tasks

- `T1` Wire the OIDC client. (req: sso-login)
- `T2` Add expired-assertion coverage. (req: sso-login)
- `T3` Document the env var. (component: docgraph)
- `T4` A task with no reference.

## Drawbacks

- not a task item
"""


def test_parses_tasks() -> None:
    section = parse_tasks(layout_of(_BODY))
    assert section is not None
    tasks = section.tasks
    assert [t.task_id for t in tasks] == ["T1", "T2", "T3", "T4"]
    assert tasks[0].req_ref == "sso-login"
    assert tasks[0].component_ref is None
    assert tasks[0].text == "Wire the OIDC client."
    assert tasks[2].component_ref == "docgraph"
    assert tasks[2].req_ref is None
    assert tasks[3].req_ref is None and tasks[3].component_ref is None
    assert tasks[3].text == "A task with no reference."
    assert section.malformed == ()


def test_no_section_returns_none() -> None:
    assert parse_tasks(layout_of("# RFC\n\n## Summary\n\nWords.\n")) is None


def test_section_bounded_by_next_h2() -> None:
    section = parse_tasks(layout_of(_BODY))
    assert section is not None
    assert all(t.task_id.startswith("T") for t in section.tasks)
    assert section.malformed == ()


def test_fenced_examples_are_ignored() -> None:
    body = "# RFC\n\n```markdown\n## Tasks\n\n- `T1` Quoted. (req: x)\n```\n"
    assert parse_tasks(layout_of(body)) is None


def test_uppercase_tasks_heading_indexed() -> None:
    from irminsul.docgraph import DocNode
    from irminsul.docgraph_index import build_tasks
    from irminsul.frontmatter import DocFrontmatter

    body = "# RFC\n\n## TASKS\n\n- `T1` Shout the task. (req: x)\n"
    fm = DocFrontmatter.model_validate({"id": "x", "title": "X", "status": "draft"})
    node = DocNode(id="x", path=Path("docs/x.md"), frontmatter=fm, body=body)
    tasks = build_tasks({"x": node})
    assert [t.task_id for t in tasks["x"].tasks] == ["T1"]


def test_items_without_backtick_id_are_recorded_as_malformed() -> None:
    body = "# RFC\n\n## Tasks\n\n- plain bullet without an id\n- `T1` Real task.\n"
    section = parse_tasks(layout_of(body))
    assert section is not None
    assert [t.task_id for t in section.tasks] == ["T1"]
    assert [(m.line, m.reason) for m in section.malformed] == [(5, "missing-id")]


def test_section_of_only_unparseable_items_is_empty_not_absent() -> None:
    body = (
        "# RFC\n\n## Tasks\n\n- T1 Wire client (req: sso-login)\n- T2 Cover it (req: sso-login)\n"
    )
    section = parse_tasks(layout_of(body))
    assert section is not None
    assert section.line == 3
    assert section.tasks == ()
    assert [m.reason for m in section.malformed] == ["missing-id", "missing-id"]


def test_doubly_referenced_item_is_malformed() -> None:
    section = parse_tasks(layout_of("# RFC\n\n## Tasks\n\n- `T1` Do it. (req: a) (component: b)\n"))
    assert section is not None
    assert section.tasks == ()
    assert [m.reason for m in section.malformed] == ["multiple-references"]


def test_mid_line_reference_is_malformed() -> None:
    section = parse_tasks(layout_of("# RFC\n\n## Tasks\n\n- `T1` (req: a) then more text\n"))
    assert section is not None
    assert section.tasks == ()
    assert [m.reason for m in section.malformed] == ["misplaced-reference"]


def test_empty_reference_is_malformed() -> None:
    section = parse_tasks(layout_of("# RFC\n\n## Tasks\n\n- `T1` Do it. (req: )\n"))
    assert section is not None
    assert section.tasks == ()
    assert [m.reason for m in section.malformed] == ["empty-reference"]


def test_trailing_reference_still_parses() -> None:
    section = parse_tasks(layout_of("# RFC\n\n## Tasks\n\n- `T1` Do it. (component: auth)\n"))
    assert section is not None
    [task] = section.tasks
    assert task.component_ref == "auth"
    assert task.text == "Do it."
    assert section.malformed == ()


def test_a_commented_out_example_declares_no_task() -> None:
    body = (
        "# RFC\n\n## Tasks\n\n"
        "<!-- One item per step:\n\n- `T1` Write the writer. (req: example)\n-->\n\n"
        "- `T2` Real work.\n\n"
        "<!-- - `T3` Also commented out -->\n"
    )
    section = parse_tasks(layout_of(body))
    assert section is not None
    assert [t.task_id for t in section.tasks] == ["T2"]
    assert section.malformed == ()


def _section(*items: str) -> TasksSection:
    section = parse_tasks(layout_of("# RFC\n\n## Tasks\n\n" + "\n".join(items) + "\n"))
    assert section is not None
    return section


def test_a_ticked_box_marks_the_task_done_and_leaves_the_rest_as_written() -> None:
    [task] = _section("- [x] `T1` Write the parser. (req: task-checkboxes-parse)").tasks
    assert task.done is True
    assert (task.task_id, task.text, task.req_ref) == (
        "T1",
        "Write the parser.",
        "task-checkboxes-parse",
    )


def test_an_open_box_marks_the_task_open_and_leaves_the_rest_as_written() -> None:
    [task] = _section("- [ ] `T1` Write the parser. (req: task-checkboxes-parse)").tasks
    assert task.done is False
    assert (task.task_id, task.text, task.req_ref) == (
        "T1",
        "Write the parser.",
        "task-checkboxes-parse",
    )


def test_an_uppercase_x_ticks_the_task() -> None:
    [task] = _section("- [X] `T1` Write the parser.").tasks
    assert task.done is True


def test_a_task_with_no_box_has_no_done_state() -> None:
    [task] = _section("- `T1` Write the parser. (component: docgraph)").tasks
    assert task.done is None
    assert task.component_ref == "docgraph"


def test_a_box_before_a_component_reference_reads_it_as_without_the_box() -> None:
    [task] = _section("* [x] `T1` Do it. (component: auth)").tasks
    assert (task.done, task.text, task.component_ref, task.req_ref) == (
        True,
        "Do it.",
        "auth",
        None,
    )


def test_a_box_without_an_id_is_malformed_and_quoted_as_written() -> None:
    section = _section("- [x] Write the parser.")
    assert section.tasks == ()
    [bad] = section.malformed
    assert (bad.reason, bad.text) == ("missing-id", "[x] Write the parser.")


@pytest.mark.parametrize(
    "item",
    [
        "- [] `T1` Do it.",
        "- [y] `T1` Do it.",
        "- [x]`T1` Do it.",
        "- [xx] `T1` Do it.",
        "- [ x] `T1` Do it.",
    ],
)
def test_brackets_that_are_not_a_box_leave_the_item_without_an_id(item: str) -> None:
    section = _section(item)
    assert section.tasks == ()
    assert [(m.reason, m.text) for m in section.malformed] == [("missing-id", item[2:])]


@pytest.mark.parametrize(
    ("item", "reason"),
    [
        ("- [x] `T1` Do it. (req: a) (component: b)", "multiple-references"),
        ("- [ ] `T1` (req: a) then more text", "misplaced-reference"),
        ("- [x] `T1` Do it. (req: )", "empty-reference"),
        ("- [ ] T1 Do it. (req: a)", "missing-id"),
    ],
)
def test_a_box_leaves_the_malformed_reason_as_it_is_without_one(item: str, reason: str) -> None:
    boxed = _section(item)
    plain = _section(item.replace("[x] ", "").replace("[ ] ", ""))
    assert boxed.tasks == ()
    assert [m.reason for m in boxed.malformed] == [reason]
    assert [m.reason for m in plain.malformed] == [reason]


def test_a_section_with_no_boxes_is_not_tracked() -> None:
    section = parse_tasks(layout_of(_BODY))
    assert section is not None
    assert (section.tracked, section.done_count, section.all_done) == (False, 0, False)


def test_a_section_with_some_boxes_is_tracked_and_counts_a_boxless_task_as_open() -> None:
    section = _section("- [x] `T1` One.", "- [ ] `T2` Two.", "- `T3` Three.", "- [x] `T4` Four.")
    assert (section.tracked, section.done_count, section.all_done) == (True, 2, False)


def test_a_section_with_every_task_ticked_is_all_done() -> None:
    section = _section("- [x] `T1` One.", "- [X] `T2` Two.")
    assert (section.tracked, section.done_count, section.all_done) == (True, 2, True)


def test_a_ticked_task_beside_a_boxless_one_is_not_all_done() -> None:
    section = _section("- [x] `T1` One.", "- `T2` Two.")
    assert section.all_done is False


def test_every_task_ticked_beside_a_malformed_item_is_not_all_done() -> None:
    section = _section("- [x] `T1` One.", "- [x] `T2` Two.", "- [x] Three, with no id.")
    assert (section.done_count, section.all_done) == (2, False)


def test_a_section_with_no_task_is_not_all_done() -> None:
    section = _section("Prose and no items.")
    assert (section.tracked, section.done_count, section.all_done) == (False, 0, False)
