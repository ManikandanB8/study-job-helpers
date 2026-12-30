from fastapi import APIRouter, HTTPException, UploadFile

from app import notes_store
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
