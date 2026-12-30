from fastapi import APIRouter, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app import notes_store, study_planner
from app.chat import ask
from app.schemas import ChatRequest
from app.study_agent import study_agent

router = APIRouter(prefix="/api/study", tags=["study"])


@router.post("/chat")
def study_chat(req: ChatRequest):
    return {"answer": ask(req.history())}


@router.post("/notes", status_code=202)
def upload_notes(file: UploadFile):
    """Queue the file and answer at once. The background job does the slow part."""
    data = file.file.read(notes_store.MAX_BYTES + 1)
    try:
        text = notes_store.read_note(file.filename or "", data)
    except notes_store.BadNoteFile as e:
        raise HTTPException(400, str(e))
    return notes_store.get_note(notes_store.add_note(file.filename, text))


@router.get("/notes")
def all_notes():
    return notes_store.list_notes()


@router.get("/notes/{note_id}")
def one_note(note_id: int):
    note = notes_store.get_note(note_id)
    if note is None:
        raise HTTPException(404, "Note not found")
    return note


@router.delete("/notes/{note_id}", status_code=204)
def remove_note(note_id: int):
    if not notes_store.delete_note(note_id):
        raise HTTPException(404, "Note not found")


@router.post("/agent")
def study_agent_chat(req: ChatRequest):
    return study_agent(req.history())


class GoalRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=1000)


class AnswersRequest(BaseModel):
    answers: dict[int, str]  # question id -> the chosen option


@router.get("/plans")
def all_plans():
    return study_planner.list_plans()


@router.post("/plans", status_code=201)
def new_plan(req: GoalRequest):
    return study_planner.create_plan(req.goal)


@router.get("/plans/{plan_id}")
def one_plan(plan_id: int):
    plan = study_planner.get_plan(plan_id)
    if plan is None:
        raise HTTPException(404, "Plan not found")
    return plan


@router.post("/plans/{plan_id}/answers")
def answer_plan(plan_id: int, req: AnswersRequest):
    return study_planner.submit_answers(plan_id, req.answers)


@router.post("/plans/{plan_id}/next")
def next_plan_step(plan_id: int):
    """Try again after the AI failed between two rounds."""
    return study_planner.next_step(plan_id)
