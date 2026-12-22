"""A grader asked whether a figure came from the data is shown the data.

Seen on `claude-haiku-4-5`: the analyst queried, answered "$826.65", and the
grader, holding only the answer, decided from memory the figure should be
thousands of times larger. Three rejections later the correct answer reached
the reader marked as refused.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from openstategraph.executed_statements import statements_for_grader

from test_the_example_discloses_a_figure_it_never_queried import _ask, _model


def _grader_prompts(tmp_path: Path, *, queries: bool) -> list[str]:
    model = _model("826.65", queries=queries)
    answer_with = model._generate
    seen: list[str] = []

    def generate(messages: Any, *args: Any, **kwargs: Any) -> Any:
        content = "\n".join(str(m.content) for m in messages)
        if "You are a grader" in content:
            seen.append(content)
        return answer_with(messages, *args, **kwargs)

    object.__setattr__(model, "_generate", generate)
    _ask(tmp_path, model)
    return seen


def test_the_shipped_grader_sees_the_returned_row(tmp_path: Path) -> None:
    prompt = _grader_prompts(tmp_path, queries=True)[0]
    evidence = prompt.split("<context>")[1].split("</context>")[0]
    assert "826.65" in evidence
    assert "SELECT g.Name" in evidence


def test_a_run_that_queried_nothing_adds_nothing(tmp_path: Path) -> None:
    prompt = _grader_prompts(tmp_path, queries=False)[0]
    assert "returned" not in prompt.split("<context>")[-1].split("</context>")[0]


def _row(result: str, **extra: Any) -> dict[str, Any]:
    return {"sql": "SELECT 1", "tool": "t", "result": result, **extra}


def test_only_the_judged_steps_queries_are_shown() -> None:
    tool_use = {"a": {"queries": [_row("mine")]}, "b": {"queries": [_row("theirs")]}}
    block = statements_for_grader(tool_use, ["a"])
    assert "mine" in block and "theirs" not in block


def test_a_cut_result_says_it_was_cut() -> None:
    block = statements_for_grader({"a": {"queries": [_row("x", truncated=True)]}}, ["a"])
    assert "cut short" in block


def test_only_the_latest_few_are_shown() -> None:
    rows = [_row(f"result-{i}") for i in range(9)]
    block = statements_for_grader({"a": {"queries": rows}}, ["a"])
    assert "result-8" in block and "result-0" not in block


def test_nothing_queried_is_silence() -> None:
    assert statements_for_grader({"a": {"ran": ["web_search"]}}, ["a"]) == ""
    assert statements_for_grader(None, ["a"]) == ""


def test_queries_left_out_are_said_to_be_left_out() -> None:
    rows = [_row(f"result-{i}") for i in range(5)]
    block = statements_for_grader({"a": {"queries": rows}}, ["a"])
    assert "2 more queries are not shown" in block


def test_one_busy_step_does_not_hide_another() -> None:
    tool_use = {
        "a": {"queries": [_row("from-a")]},
        "b": {"queries": [_row(f"b-{i}") for i in range(3)]},
    }
    assert "from-a" in statements_for_grader(tool_use, ["a", "b"])


def test_a_mounted_workflows_rows_stay_inside_it() -> None:
    """It may redact its answer, and its rows are not rewritten with it."""
    tool_use = {"m/agent": {"queries": [_row("a@b.example")]}}
    assert statements_for_grader(tool_use, ["m"]) == ""


def test_a_step_between_keeps_the_rows_back() -> None:
    assert statements_for_grader({"a": {"queries": [_row("x")]}}, ["redact"]) == ""


def test_a_very_long_statement_is_cut() -> None:
    row = {"sql": "SELECT " + "y" * 5000, "result": "ok"}
    block = statements_for_grader({"a": {"queries": [row]}}, ["a"])
    assert len(block) < 2000 and "(statement cut short)" in block
