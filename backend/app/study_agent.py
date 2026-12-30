"""Stage 3: a study tutor that picks its own tools."""
from typing import Annotated

from langchain_core.tools import tool
from pydantic import Field

from app import quiz
from app.agent import AgentResult, ToolError, run_agent
from app.notes_store import list_notes as saved_notes

INSTRUCTIONS = """You are a friendly study tutor. You work from the student's own saved notes.

- For questions about the subject, call search_notes first and answer from what it returns.
  Name the file you used. If the notes don't cover it, say so, then you may help from
  general knowledge, clearly marked as not from the notes.
- To quiz the student, call make_quiz. Show every question as "Q<question_id>" with its
  lettered options. You are not told the right answers, so don't guess them.
- When the student answers a quiz question, call check_answer for each one. Never grade
  by yourself. Then explain briefly why the right answer is right.
- Explain simply, with one example. Use plain text, no Markdown."""


# @tool turns a function into something the model can call. The model reads the
# docstring to decide when to use it, and the type hints become the JSON schema.

@tool
def list_notes() -> list[dict]:
    """List the saved note files with their summaries."""
    return [{"filename": n["filename"], "summary": n["summary"]} for n in saved_notes() if n["status"] == "ready"]


@tool
def search_notes(query: Annotated[str, Field(description="What to look for, in natural language")]):
    """Search the student's saved notes by meaning."""
    return quiz.search_notes(query) or {"result": "Nothing in the notes matches this."}


@tool
def make_quiz(
    topic: Annotated[str, Field(description="Topic to test, as specific as the student asked")],
    count: Annotated[int, Field(ge=1, le=5, description="Number of questions, usually 3")],
):
    """Create and save a multiple-choice quiz from the notes."""
    questions = quiz.make_quiz(topic, count)
    if not questions:
        raise ToolError("The notes don't cover this topic. Use list_notes to see what there is.")
    return questions


@tool
def check_answer(
    question_id: Annotated[int, Field(description="The number after Q, for example 12 for Q12")],
    answer: Annotated[str, Field(description="The letter or the option text the student chose")],
):
    """Check the student's answer to one saved quiz question."""
    result = quiz.check_answer(question_id, answer)
    if result is None:
        raise ToolError(f"There is no question Q{question_id}")
    return result


TOOLS = [list_notes, search_notes, make_quiz, check_answer]


def study_agent(history: list[dict]) -> AgentResult:
    return run_agent(INSTRUCTIONS, history, TOOLS)
