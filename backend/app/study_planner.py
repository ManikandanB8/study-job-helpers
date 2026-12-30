"""Stage 4: turn a goal into a plan, then keep adjusting it to the student's answers.

The agent decides WHAT to do (which topics, what to re-teach, what to quiz next).
The code decides what is TRUE (scores, mastery, when to stop), so a model
mistake can't mark a weak topic as mastered or leave the plan stuck.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from pydantic import BaseModel, Field

from app import quiz
from app.agent import Tool, ToolError, run_agent
from app.db import connect
from app.notes import QuizQuestion
from app.notes_store import list_notes, save_questions
from app.study_agent import LIST_NOTES, SEARCH_NOTES, NoArgs

MASTERED_AT = 0.8
MAX_ROUNDS = 5
MAX_TOPICS = 8
QUIZ_SIZE = 3


class PlanError(Exception):
    """The message is safe to show to the user."""


PLANNER = """You plan revision for a student's test, using only their saved notes.
1. Call list_notes, then search_notes to see what the notes cover for this goal.
2. Call save_plan once with 1 to 5 topics, most important first. Each topic must be
   specific and covered by the notes. Say why each one matters for the goal.
Work out test_date from the goal and today's date. Use null if no date is given.
Then reply with a short, encouraging note (3 sentences at most) on how to use the plan.
If the notes don't cover the goal at all, don't call save_plan. Say what is missing."""

COACH = """You are a study coach. The student has just finished a quiz round.
1. Call get_progress to see scores and the questions they got wrong.
2. For every topic with status "weak", work out the misunderstanding behind the wrong
   answers. Use search_notes to check the facts, then call reteach_topic with a short
   lesson (120 words at most, one example) that fixes that misunderstanding.
3. Then call make_practice_quiz for each weak topic, focused on what went wrong.
   Use more questions when there is time, fewer when the test is today or tomorrow.
4. Only if the mistakes come from a missing basic idea that the notes cover, call add_topic.
Finish with a coach note to the student (4 sentences at most): what went well, the weak
spot, and what to do next given the days left. Use plain text, no Markdown."""


class TopicIn(BaseModel):
    name: str = Field(min_length=1)
    why: str


class SavePlanArgs(BaseModel):
    test_date: date | None = Field(description="YYYY-MM-DD, or null when the goal has no date")
    topics: list[TopicIn] = Field(min_length=1, max_length=5)


class ReteachArgs(BaseModel):
    topic_id: int
    lesson: str = Field(min_length=1)


class PracticeArgs(BaseModel):
    topic_id: int
    focus: str = Field(description="The misunderstanding the questions should test")
    count: int = Field(ge=2, le=5)


def _today_line() -> str:
    today = date.today()
    return f"Today is {today:%A}, {today.isoformat()}."


# ---------- reading ----------

def list_plans() -> list[dict]:
    with connect() as conn:
        return conn.execute("SELECT id, goal, test_date, status FROM study_plans ORDER BY id DESC").fetchall()


def get_plan(plan_id: int) -> dict | None:
    """The whole plan. Open questions come without their answers."""
    with connect() as conn:
        plan = conn.execute("SELECT * FROM study_plans WHERE id = %s", (plan_id,)).fetchone()
        if plan is None:
            return None
        topics = conn.execute(
            "SELECT id, name, why, lesson, mastery, status FROM plan_topics WHERE plan_id = %s ORDER BY id",
            (plan_id,),
        ).fetchall()
        rows = conn.execute(
            """SELECT q.id, q.plan_topic_id, q.question, q.options, q.answer, a.given, a.correct
               FROM quiz_questions q
               JOIN plan_topics t ON t.id = q.plan_topic_id
               LEFT JOIN quiz_answers a ON a.question_id = q.id
               WHERE t.plan_id = %s ORDER BY q.id""",
            (plan_id,),
        ).fetchall()
    for topic in topics:
        mine = [r for r in rows if r["plan_topic_id"] == topic["id"]]
        topic["open_questions"] = [
            {k: r[k] for k in ("id", "question", "options")} for r in mine if r["given"] is None
        ]
        topic["answered"] = [
            {k: r[k] for k in ("id", "question", "given", "correct", "answer")} for r in mine if r["given"] is not None
        ]
    plan["topics"] = topics
    plan["needs_next_step"] = plan["status"] == "active" and not any(t["open_questions"] for t in topics)
    return plan


# ---------- writing ----------

def _save_topic_quiz(topic_id: int, questions: list[QuizQuestion]) -> bool:
    """Save a quiz unless the topic already has an open one."""
    with connect() as conn:
        # Lock the topic, so two requests can't both add a quiz.
        topic = conn.execute("SELECT name FROM plan_topics WHERE id = %s FOR UPDATE", (topic_id,)).fetchone()
        already_open = conn.execute(
            """SELECT 1 FROM quiz_questions q LEFT JOIN quiz_answers a ON a.question_id = q.id
               WHERE q.plan_topic_id = %s AND a.id IS NULL LIMIT 1""",
            (topic_id,),
        ).fetchone()
        if already_open:
            return False
        save_questions(conn, questions, topic=topic["name"], plan_topic_id=topic_id)
    return True


def _fill_missing_quizzes(plan_id: int) -> None:
    """The safety net: every unfinished topic gets a quiz, whatever the agent did."""
    plan = get_plan(plan_id)
    missing = [t for t in plan["topics"] if t["status"] in ("todo", "weak") and not t["open_questions"]]

    def fill(topic):
        missed = "; ".join(a["question"] for a in topic["answered"] if not a["correct"])
        focus = f"Test the ideas behind these missed questions, with new wording: {missed}" if missed else ""
        questions = quiz.write_quiz(topic["name"], QUIZ_SIZE, focus)
        if questions:
            _save_topic_quiz(topic["id"], questions)
        else:  # the notes were deleted since the plan was made
            with connect() as conn:
                conn.execute("UPDATE plan_topics SET status = 'skipped' WHERE id = %s", (topic["id"],))

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fill, missing))
    with connect() as conn:
        _finish_if_done(conn, plan_id)


def _finish_if_done(conn, plan_id: int) -> str:
    """Code, not the model, decides when a plan is over."""
    left = conn.execute(
        "SELECT count(*) AS n FROM plan_topics WHERE plan_id = %s AND status IN ('todo', 'weak')", (plan_id,)
    ).fetchone()["n"]
    return conn.execute(
        """UPDATE study_plans SET status = CASE WHEN %s = 0 THEN 'complete'
                                                WHEN rounds >= %s THEN 'stopped' ELSE 'active' END
           WHERE id = %s RETURNING status""",
        (left, MAX_ROUNDS, plan_id),
    ).fetchone()["status"]


def create_plan(goal: str) -> dict:
    if not any(n["status"] == "ready" for n in list_notes()):
        raise PlanError("Upload some notes first. The plan is built from them.")
    saved: list[SavePlanArgs] = []

    def save_plan(args: SavePlanArgs):
        if args.test_date and args.test_date < date.today():
            raise ToolError("test_date is in the past")
        for topic in args.topics:
            if not quiz.search_notes(topic.name, limit=1):
                raise ToolError(f"The notes don't cover '{topic.name}'. Choose another topic.")
        saved[:] = [args]
        return {"saved": True}

    tools = [LIST_NOTES, SEARCH_NOTES, Tool("save_plan", "Save the revision plan.", SavePlanArgs, save_plan)]
    result = run_agent(PLANNER, [{"role": "user", "content": f"{_today_line()}\nGoal: {goal}"}], tools)
    if not saved:
        raise PlanError(result.answer)
    with connect() as conn:
        plan_id = conn.execute(
            "INSERT INTO study_plans (goal, test_date, coach_note) VALUES (%s, %s, %s) RETURNING id",
            (goal, saved[0].test_date, result.answer),
        ).fetchone()["id"]
        for topic in saved[0].topics:
            conn.execute(
                "INSERT INTO plan_topics (plan_id, name, why) VALUES (%s, %s, %s)", (plan_id, topic.name, topic.why)
            )
    _fill_missing_quizzes(plan_id)
    return get_plan(plan_id)


def submit_answers(plan_id: int, answers: dict[int, str]) -> dict:
    """Grade a round, update mastery, then let the coach adjust the plan."""
    with connect() as conn:
        # Lock the plan, so a double click can't be graded twice.
        plan = conn.execute("SELECT status FROM study_plans WHERE id = %s FOR UPDATE", (plan_id,)).fetchone()
        if plan is None:
            raise PlanError("Plan not found")
        questions = conn.execute(
            """SELECT q.id, q.plan_topic_id, q.options, q.answer FROM quiz_questions q
               JOIN plan_topics t ON t.id = q.plan_topic_id
               LEFT JOIN quiz_answers a ON a.question_id = q.id
               WHERE t.plan_id = %s AND a.id IS NULL""",
            (plan_id,),
        ).fetchall()
        if plan["status"] != "active" or not questions or {q["id"] for q in questions} != set(answers):
            raise PlanError("Please answer every open question once.")
        scores: dict[int, list[bool]] = {}
        for q in questions:
            given = answers[q["id"]]
            if given not in q["options"]:
                raise PlanError("An answer is not one of the options.")
            correct = given == q["answer"]
            scores.setdefault(q["plan_topic_id"], []).append(correct)
            conn.execute(
                "INSERT INTO quiz_answers (question_id, given, correct) VALUES (%s, %s, %s)",
                (q["id"], given, correct),
            )
        for topic_id, marks in scores.items():
            mastery = sum(marks) / len(marks)
            conn.execute(
                "UPDATE plan_topics SET mastery = %s, status = %s WHERE id = %s",
                (mastery, "mastered" if mastery >= MASTERED_AT else "weak", topic_id),
            )
        conn.execute("UPDATE study_plans SET rounds = rounds + 1 WHERE id = %s", (plan_id,))
        status = _finish_if_done(conn, plan_id)
        if status != "active":
            note = (
                "You have mastered every topic in this plan. Well done!" if status == "complete"
                else "That was the last round. Go over the lessons for the topics still marked weak."
            )
            conn.execute("UPDATE study_plans SET coach_note = %s WHERE id = %s", (note, plan_id))
    # The grades are saved now. If the AI fails below, next_step can be called again.
    return next_step(plan_id)


def next_step(plan_id: int) -> dict:
    """Let the coach prepare the next round, if one is needed."""
    plan = get_plan(plan_id)
    if plan is None:
        raise PlanError("Plan not found")
    if not plan["needs_next_step"]:
        return plan
    if any(t["status"] == "weak" for t in plan["topics"]):
        result = run_agent(
            COACH,
            [{"role": "user", "content": f"{_today_line()}\nGoal: {plan['goal']}\nTest date: {plan['test_date'] or 'not given'}"}],
            _coach_tools(plan_id),
            max_steps=10,
        )
        with connect() as conn:
            conn.execute("UPDATE study_plans SET coach_note = %s WHERE id = %s", (result.answer, plan_id))
    _fill_missing_quizzes(plan_id)
    return get_plan(plan_id)


def _coach_tools(plan_id: int) -> list[Tool]:
    """Tools tied to one plan, so the model can't touch another."""

    def weak_topic(topic_id: int) -> dict:
        for topic in get_plan(plan_id)["topics"]:
            if topic["id"] == topic_id and topic["status"] == "weak":
                return topic
        raise ToolError("That is not a weak topic in this plan. Call get_progress for the ids.")

    def get_progress(_):
        return [
            {
                "topic_id": t["id"], "name": t["name"], "status": t["status"], "mastery": t["mastery"],
                "wrong_answers": [
                    {"question": a["question"], "student_said": a["given"], "right_answer": a["answer"]}
                    for a in t["answered"] if not a["correct"]
                ],
            }
            for t in get_plan(plan_id)["topics"]
        ]

    def reteach(args: ReteachArgs):
        weak_topic(args.topic_id)
        with connect() as conn:
            conn.execute("UPDATE plan_topics SET lesson = %s WHERE id = %s", (args.lesson, args.topic_id))
        return {"saved": True}

    def practice(args: PracticeArgs):
        topic = weak_topic(args.topic_id)
        questions = quiz.write_quiz(topic["name"], args.count, f"Focus on: {args.focus}")
        if not questions:
            raise ToolError("The notes don't cover this topic any more.")
        if not _save_topic_quiz(args.topic_id, questions):
            raise ToolError("This topic already has a new quiz.")
        return {"questions_saved": len(questions)}

    def add_topic(args: TopicIn):
        if not quiz.search_notes(args.name, limit=1):
            raise ToolError("The notes don't cover this topic.")
        with connect() as conn:
            conn.execute("SELECT 1 FROM study_plans WHERE id = %s FOR UPDATE", (plan_id,))
            names = [r["name"].casefold() for r in conn.execute(
                "SELECT name FROM plan_topics WHERE plan_id = %s", (plan_id,)).fetchall()]
            if args.name.casefold() in names or len(names) >= MAX_TOPICS:
                raise ToolError("The plan already has this topic, or has enough topics.")
            conn.execute("INSERT INTO plan_topics (plan_id, name, why) VALUES (%s, %s, %s)", (plan_id, args.name, args.why))
        return {"added": True, "note": "Its first quiz is created automatically."}

    return [
        Tool("get_progress", "Scores and wrong answers for every topic in the plan.", NoArgs, get_progress),
        SEARCH_NOTES,
        Tool("reteach_topic", "Save a short lesson for a weak topic.", ReteachArgs, reteach),
        Tool("make_practice_quiz", "Create the next quiz for a weak topic.", PracticeArgs, practice),
        Tool("add_topic", "Add a missing basic topic to the plan.", TopicIn, add_topic),
    ]
