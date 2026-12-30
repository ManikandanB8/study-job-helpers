from typing import Annotated

import pytest
from conftest import fake_embed
from fakes import calls, play, text, tool_outputs
from langchain_core.tools import tool
from langchain_core.utils.function_calling import convert_to_openai_tool
from pydantic import Field

from app import notes_store, quiz
from app.agent import ToolError, run_agent
from app.db import connect
from app.notes import NoteSummary, QuizQuestion


@tool
def double(n: Annotated[int, Field(description="A number")]):
    """Doubles n"""
    if n < 0:
        raise ToolError("n must not be negative")
    return {"value": n * 2}


HELLO = [{"role": "user", "content": "hi"}]


def test_the_model_sees_docstring_and_types():
    spec = convert_to_openai_tool(double)["function"]
    assert spec["description"] == "Doubles n" and spec["parameters"]["required"] == ["n"]


def test_results_go_back_in_order(monkeypatch):
    fake = play(monkeypatch, calls(("double", {"n": 1}), ("double", {"n": 5})), text("done"))
    result = run_agent("x", HELLO, [double])
    assert result.answer == "done" and [s["args"]["n"] for s in result.steps] == [1, 5]
    assert tool_outputs(fake.requests[1]) == [{"value": 2}, {"value": 10}]


@pytest.mark.parametrize("name,args,word", [
    ("nope", {}, "not a valid tool"), ("double", {"n": "abc"}, "integer"), ("double", {}, "required"), ("double", {"n": -1}, "negative"),
])
def test_errors_are_sent_to_the_model(monkeypatch, name, args, word):
    fake = play(monkeypatch, calls((name, args)), text("sorry"))
    result = run_agent("x", HELLO, [double])
    assert word in tool_outputs(fake.requests[1])[0]["error"] and result.steps[0]["ok"] is False


def test_empty_list_is_not_sent_as_a_blank(client, monkeypatch):
    fake = play(monkeypatch, calls(("list_notes", {})), text("You have no notes yet"))
    client.post("/api/study/agent", json={"messages": HELLO})
    assert "empty" in tool_outputs(fake.requests[1])[0]["result"]


def test_step_limit_forces_an_answer(monkeypatch):
    fake = play(monkeypatch, *[calls(("double", {"n": 1}))] * 2, text("best I can do"))
    assert run_agent("x", HELLO, [double], max_steps=2).answer == "best I can do"
    assert [r["tool_choice"] for r in fake.requests] == [None, None, "none"]


@pytest.fixture
def notes(monkeypatch):
    monkeypatch.setattr(quiz, "embed", fake_embed)
    monkeypatch.setattr(notes_store, "embed", fake_embed)
    q = {"question": "Q?", "options": ["a", "b"], "answer": "a"}
    monkeypatch.setattr(notes_store, "summarise_with_retry",
                        lambda t: NoteSummary(summary="s", key_points=["1", "2", "3"], quiz=[q, q, q]))
    for name, body in [("plants.txt", "plants make glucose from light"), ("money.txt", "compound interest grows money")]:
        notes_store.process_note(notes_store.add_note(name, body), body)


def test_search_finds_the_right_note_and_nothing_else(notes):
    assert [r["filename"] for r in quiz.search_notes("plants light")] == ["plants.txt"]
    assert quiz.search_notes("medieval castles") == []


@pytest.mark.parametrize("given,expected", [
    ("B", "two"), ("b)", "two"), (" TWO ", "two"), ("Z", None), ("", None), ("two three", None),
])
def test_match_option(given, expected):
    assert quiz.match_option(given, ["one", "two"]) == expected


def test_quiz_hides_answers_and_check_grades(client, monkeypatch, notes):
    draft = quiz.QuizDraft(questions=[QuizQuestion(question="Food?", options=["glucose", "iron"], answer="glucose")])
    monkeypatch.setattr(quiz, "structured", lambda *a: draft)
    fake = play(monkeypatch, calls(("make_quiz", {"topic": "plants light", "count": 1})), text("Q1 ..."))
    r = client.post("/api/study/agent", json={"messages": HELLO})
    assert r.json()["steps"][0]["ok"], r.json()
    made = tool_outputs(fake.requests[1])[0][0]
    assert set(made) == {"question_id", "question", "options"}

    assert quiz.check_answer(made["question_id"], "iron")["correct"] is False
    assert quiz.check_answer(made["question_id"], "glucose")["correct"] is True
    assert quiz.check_answer(999999, "A") is None
    with connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM quiz_answers").fetchone()["n"] == 2


def test_no_quiz_on_a_topic_outside_the_notes(client, monkeypatch, notes):
    fake = play(monkeypatch, calls(("make_quiz", {"topic": "medieval castles", "count": 2})), text("not covered"))
    client.post("/api/study/agent", json={"messages": HELLO})
    assert "don't cover" in tool_outputs(fake.requests[1])[0]["error"]
