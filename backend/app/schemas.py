"""Request shapes shared by both apps."""
from typing import Literal

from pydantic import BaseModel, Field


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=50_000)


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1)

    def history(self) -> list[dict]:
        """The latest messages only, so a long chat doesn't cost more and more."""
        return [m.model_dump() for m in self.messages[-20:]]
