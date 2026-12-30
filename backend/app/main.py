from fastapi import FastAPI
from dotenv import load_dotenv
load_dotenv()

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
