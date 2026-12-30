"""Stage 3: a study tutor that picks its own tools."""
from pydantic import BaseModel, Field

from app import quiz
from app.agent import AgentResult, Tool, ToolError, run_agent
from app.notes_store import list_notes

INSTRUCTIONS = """You are a friendly study tutor. You work from the student's own saved notes.

- For questions about the subject, call search_notes first and answer from what it returns.
  Name the file you used. If the notes don't cover it, say so, then you may help from
  general knowledge, clearly marked as not from the notes.
- To quiz the student, call make_quiz. Show every question as "Q<question_id>" with its
  lettered options. You are not told the right answers, so don't guess them.
- When the student answers a quiz question, call check_answer for each one. Never grade
  by yourself. Then explain briefly why the right answer is right.
- Explain simply, with one example. Use plain text, no Markdown."""


class NoArgs(BaseModel):
    pass


class SearchArgs(BaseModel):
    query: str = Field(description="What to look for, in natural language")


class MakeQuizArgs(BaseModel):
    topic: str = Field(description="Topic to test, as specific as the student asked")
    count: int = Field(ge=1, le=5, description="Number of questions, usually 3")


class CheckArgs(BaseModel):
    question_id: int = Field(description="The number after Q, for example 12 for Q12")
    answer: str = Field(description="The letter or the option text the student chose")


def _search(args: SearchArgs):
    return quiz.search_notes(args.query) or {"result": "Nothing in the notes matches this."}


def _make_quiz(args: MakeQuizArgs):
    questions = quiz.make_quiz(args.topic, args.count)
    if not questions:
        raise ToolError("The notes don't cover this topic. Use list_notes to see what there is.")
    return questions


def _check(args: CheckArgs):
    result = quiz.check_answer(args.question_id, args.answer)
    if result is None:
        raise ToolError(f"There is no question Q{args.question_id}")
    return result


def _list(_: NoArgs):
    return [{"filename": n["filename"], "summary": n["summary"]} for n in list_notes() if n["status"] == "ready"]


LIST_NOTES = Tool("list_notes", "List the saved note files with their summaries.", NoArgs, _list)
SEARCH_NOTES = Tool("search_notes", "Search the student's saved notes by meaning.", SearchArgs, _search)

TOOLS = [
    LIST_NOTES,
    SEARCH_NOTES,
    Tool("make_quiz", "Create and save a multiple-choice quiz from the notes.", MakeQuizArgs, _make_quiz),
    Tool("check_answer", "Check the student's answer to one saved quiz question.", CheckArgs, _check),
]


def study_agent(history: list[dict]) -> AgentResult:
    return run_agent(INSTRUCTIONS, history, TOOLS)
