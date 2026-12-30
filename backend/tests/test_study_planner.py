import pytest
from fakes import calls, play, text, tool_outputs
from test_study_agent import notes  # noqa: F401  (fixture)

from app import quiz, study_planner
from app.db import connect
from app.notes import QuizQuestion


@pytest.fixture
def ready(notes, monkeypatch):  # noqa: F811
    monkeypatch.setattr(
        quiz, "structured",
        lambda *a: quiz.QuizDraft(questions=[QuizQuestion(question=f"Q{i}", options=["right", "wrong"], answer="right") for i in range(3)]),
    )


def topics(*names, day=None):
    return {"test_date": day, "topics": [{"name": n, "why": "w"} for n in names]}


def make_plan(client, monkeypatch):
    play(monkeypatch, calls(("save_plan", topics("plants light", "compound interest"))), text("Good luck"))
    r = client.post("/api/study/plans", json={"goal": "Pass Friday's test"})
    assert r.status_code == 201, r.text
    return r.json()


def answer(client, plan, wrong_topics=()):
    answers = {q["id"]: "wrong" if t["name"] in wrong_topics else "right" for t in plan["topics"] for q in t["open_questions"]}
    return client.post(f"/api/study/plans/{plan['id']}/answers", json={"answers": answers})


def test_plan_has_quizzes_and_hides_answers(client, monkeypatch, ready):
    plan = make_plan(client, monkeypatch)
    assert [len(t["open_questions"]) for t in plan["topics"]] == [3, 3]
    assert "answer" not in plan["topics"][0]["open_questions"][0]


def test_bad_topics_and_past_dates_are_sent_back(client, monkeypatch, ready):
    fake = play(monkeypatch, calls(("save_plan", topics("medieval castles"))),
                calls(("save_plan", topics("plants light", day="2001-01-01"))),
                calls(("save_plan", topics("plants light"))), text("ok"))
    assert client.post("/api/study/plans", json={"goal": "Pass"}).status_code == 201
    errors = [o.get("error", "") for o in tool_outputs(fake.requests[-1])]
    assert "don't cover" in errors[0] and "past" in errors[1] and errors[2] == ""


def test_no_plan_when_notes_do_not_fit(client, monkeypatch, ready):
    play(monkeypatch, text("Your notes have nothing on castles."))
    r = client.post("/api/study/plans", json={"goal": "castles"})
    assert r.status_code == 400 and "castles" in r.json()["detail"] and client.get("/api/study/plans").json() == []


def test_no_notes_is_a_clear_error(client):
    assert "Upload" in client.post("/api/study/plans", json={"goal": "Pass"}).json()["detail"]


def test_all_right_completes_without_ai(client, monkeypatch, ready):
    plan = make_plan(client, monkeypatch)
    play(monkeypatch)  # any AI call would fail
    done = answer(client, plan).json()
    assert done["status"] == "complete" and {t["status"] for t in done["topics"]} == {"mastered"}


def test_weak_topic_is_retaught_and_quizzed_again(client, monkeypatch, ready):
    plan = make_plan(client, monkeypatch)
    strong, weak = plan["topics"][0]["id"], plan["topics"][1]["id"]
    fake = play(
        monkeypatch, calls(("get_progress", {})),
        calls(("reteach_topic", {"topic_id": weak, "lesson": "Interest on interest"}), ("reteach_topic", {"topic_id": strong, "lesson": "no"})),
        calls(("make_practice_quiz", {"topic_id": weak, "focus": "f", "count": 2})), text("Nearly there"),
    )
    after = answer(client, plan, ["compound interest"]).json()
    a, b = after["topics"]
    assert a["status"] == "mastered" and a["open_questions"] == [] and a["lesson"] is None
    assert b["status"] == "weak" and b["mastery"] == 0 and b["lesson"] == "Interest on interest" and len(b["open_questions"]) == 2
    assert after["coach_note"] == "Nearly there" and after["status"] == "active"
    assert "not a weak topic" in str(tool_outputs(fake.requests[-1]))


def test_lazy_agent_still_leaves_a_quiz(client, monkeypatch, ready):
    plan = make_plan(client, monkeypatch)
    play(monkeypatch, text("Keep going"))  # the agent uses no tools at all
    assert len(answer(client, plan, ["compound interest"]).json()["topics"][1]["open_questions"]) == 3


def test_grades_survive_an_ai_failure(client, monkeypatch, ready):
    plan = make_plan(client, monkeypatch)
    play(monkeypatch, text(""), text(""))  # two empty replies: the retry fails too
    assert answer(client, plan, ["compound interest"]).status_code == 502
    saved = client.get(f"/api/study/plans/{plan['id']}").json()
    assert saved["rounds"] == 1 and saved["needs_next_step"] is True
    play(monkeypatch, text("Back on track"))
    assert client.post(f"/api/study/plans/{plan['id']}/next").json()["needs_next_step"] is False


def test_round_must_be_complete_and_is_graded_once(client, monkeypatch, ready):
    plan = make_plan(client, monkeypatch)
    q = plan["topics"][0]["open_questions"][0]["id"]
    assert client.post(f"/api/study/plans/{plan['id']}/answers", json={"answers": {q: "right"}}).status_code == 400
    assert quiz.check_answer(q, "right") is None  # the tutor agent can't answer plan questions
    play(monkeypatch)
    assert answer(client, plan).status_code == 200
    assert answer(client, plan).status_code == 400


def test_plan_stops_after_the_last_round(client, monkeypatch, ready):
    plan = make_plan(client, monkeypatch)
    with connect() as conn:
        conn.execute("UPDATE study_plans SET rounds = %s", (study_planner.MAX_ROUNDS - 1,))
    play(monkeypatch)
    assert answer(client, plan, ["compound interest"]).json()["status"] == "stopped"


def test_one_bad_reply_is_retried(client, monkeypatch, ready):
    plan = make_plan(client, monkeypatch)
    play(monkeypatch, text(""), text("Second try"))
    assert answer(client, plan, ["compound interest"]).json()["coach_note"] == "Second try"
