from fastapi import FastAPI
from dotenv import load_dotenv
load_dotenv()

from fastapi import UploadFile, HTTPException
from pydantic import ValidationError
from openai import OpenAIError
from app.notes import summarise_with_retry, NoteSummary

MAX_BYTES = 100_000

from pydantic import BaseModel, Field
from app.chat import ask

from typing import Literal

class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)

class ChatRequest(BaseModel):
    messages: list[Message]


app = FastAPI(title="Study & Job Helpers API")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

@app.post("/api/study/chat")
def study_chat(req: ChatRequest):
    return {"answer": ask([m.model_dump() for m in req.messages])}


@app.post("/api/study/notes", response_model=NoteSummary)
def upload_notes(file: UploadFile):
    if not file.filename.endswith(".txt"):
        raise HTTPException(400, "Please upload a .txt file")
    data = file.file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File is too big")
    text = data.decode("utf-8", errors="ignore").strip()
    if not text:
        raise HTTPException(400, "The file is empty")
    try:
        return summarise_with_retry(text)
    except ValidationError:
        raise HTTPException(502, "The AI reply wasn't in the right format. Please try again.")
    except OpenAIError:
        raise HTTPException(502, "The AI service failed. Please try again.")
    