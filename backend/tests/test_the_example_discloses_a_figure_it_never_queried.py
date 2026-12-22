"""The Chinook example may not publish a figure its database never returned.

Measured on `ollama:gpt-oss:120b-cloud`, 48 runs of "which genre earns the most
revenue": seven answered with an invented figure ($101,425.70, $1,329.45, ...)
after listing the tables and never calling `chinook_execute_sql`. The model
grader passed them, and nothing on the answer said so.

`guard.check`'s built-in `numbers_in_prose` compares the figures with what the
queries returned. This pins the shipped document to it: an invented figure that
survives the retries reaches the reader with the unverified notice, and a queried
figure reaches them without it.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from openstategraph import load_workflow
from openstategraph.abc.tool_notes import UnverifiedAnswer, notes_for_reader
from openstategraph.grounded_numbers import check_numbers_in_prose

from conftest import RespondingModel

PACKAGE = Path(__file__).resolve().parents[2] / "workflows" / "chinook-assistant"
QUESTION = "Which genre earns the most revenue? Name the genre and the figure."
SQL = (
    "SELECT g.Name, ROUND(SUM(il.UnitPrice * il.Quantity), 2) FROM InvoiceLine il "
    "JOIN Track t ON il.TrackId = t.TrackId JOIN Genre g ON t.GenreId = g.GenreId "
    "GROUP BY g.Name ORDER BY 2 DESC LIMIT 1"
)
NOTICE = notes_for_reader([UnverifiedAnswer(check="numbers_in_prose")])


def _model(figure: str, *, queries: bool) -> RespondingModel:
    """Routes to the data branch, passes the grader, answers with `figure`."""
    model = RespondingModel([], default="")

    routed: list[bool] = []

    def generate(messages, stop=None, run_manager=None, **kwargs):  # noqa: ANN001
        content = "\n".join(str(m.content) for m in messages)
        if not routed:  # the classifier is the run's first model call
            routed.append(True)
            return model._reply("data_query")
        if "You are a grader" in content:
            return model._reply("PASS")
        if queries and messages[-1].type != "tool":
            call = {"name": "chinook_execute_sql", "args": {"query": SQL}, "id": "c1"}
            message = AIMessage(content="", tool_calls=[call])
            return ChatResult(generations=[ChatGeneration(message=message)])
        return model._reply(f"Rock earns the most revenue: ${figure}.\n\n```sql\n{SQL}\n```")

    object.__setattr__(model, "_generate", generate)
    return model


def _ask(tmp_path: Path, model: RespondingModel, state: dict[str, Any] | None = None) -> Any:
    package = tmp_path / "chinook-assistant"
    shutil.copytree(PACKAGE, package)
    document = package / "workflow.json"
    saved = json.loads(document.read_text())
    for node in saved["document"]["nodes"]:
        node.get("data", {}).pop("model", None)
    document.write_text(json.dumps(saved))
    with load_workflow(package, model=model) as workflow:
        answer = workflow.ask(QUESTION, thread_id="t")
        if state is not None:
            config = {"configurable": {"thread_id": "t"}}
            state.update(workflow.graph.get_state(config).values)
        return answer


def test_the_notice_under_test_is_a_real_sentence() -> None:
    assert NOTICE.strip()


def test_an_invented_figure_is_disclosed(tmp_path: Path) -> None:
    answer = _ask(tmp_path, _model("2,294.89", queries=False))
    assert NOTICE in answer


def test_a_queried_figure_is_published_clean(tmp_path: Path) -> None:
    answer = _ask(tmp_path, _model("826.65", queries=True))
    assert "826.65" in answer
    assert NOTICE not in answer


class TestAQuotedQueryIsNotAClaim:
    """`LIMIT 10` in the stated SQL is not a figure the answer reports."""

    STATE = {
        "question": QUESTION,
        "messages": [],
        "tool_use": {"a": {"queries": [{"result": "| Rock | 826.65 |"}]}},
    }

    @pytest.mark.parametrize(
        "quoted",
        [
            "```sql\nSELECT ROUND(SUM(x), 2) AS r FROM t LIMIT 10\n```",
            "SQL: SELECT ROUND(x, 2) FROM t ORDER BY r DESC LIMIT 10",
            "```\nSELECT ROUND(SUM(a * b), 2)\nFROM t LIMIT 10 OFFSET 20;\n```",
        ],
    )
    def test_syntax_numbers_are_left_alone(self, quoted: str) -> None:
        answer = f"Rock: $826.65.\n\n{quoted}"
        assert check_numbers_in_prose(answer, self.STATE, ()) == ""

    @pytest.mark.parametrize(
        "smuggled",
        [
            "```sql\nSELECT 1;\n-- Result: Rock 2,294.89\n```",
            "```sql\nSELECT g FROM t;\n| Rock | 2,294.89 |\n```",
            "```sql\nSELECT g FROM t\n\nRock earned 2,294.89.\n```",
            "Rock earned a lot (all genres, 2294) in total.",
        ],
    )
    def test_a_figure_beside_the_query_is_still_refused(self, smuggled: str) -> None:
        reason = check_numbers_in_prose(smuggled, self.STATE, ())
        assert "2,294.89" in reason or "2294" in reason


def test_a_passing_check_does_not_report_itself_as_a_rejection(tmp_path: Path) -> None:
    """`check` on a verdict means "this check refused it" — every surface
    prints "rejected without a model call" from its presence alone."""
    state: dict[str, Any] = {}
    _ask(tmp_path, _model("826.65", queries=True), state)
    verdicts = state["verdicts"]["guard-figures"]
    assert verdicts["verdict"] == "pass"
    assert not verdicts.get("check")
