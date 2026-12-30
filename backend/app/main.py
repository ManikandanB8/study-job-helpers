from fastapi import FastAPI
from dotenv import load_dotenv
load_dotenv()

from pydantic import BaseModel
from app.chat import ask

class ChatRequest(BaseModel):
    question: str


app = FastAPI(title="Study & Job Helpers API")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

@app.post("/api/study/chat")
def study_chat(req: ChatRequest):
    return {"answer": ask(req.question)}
