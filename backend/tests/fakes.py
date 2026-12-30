"""A pretend chat model that plays back a script."""
import json
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app import llm


def text(answer):
    return AIMessage(answer)


def calls(*wanted):
    """calls(("tool", {...}), ...): the model asks for these tools in one turn."""
    return AIMessage("", tool_calls=[{"name": n, "args": a, "id": f"{n}_{i}"} for i, (n, a) in enumerate(wanted)])


class FakeChat(BaseChatModel):
    script: list = []
    requests: list = []

    @property
    def _llm_type(self) -> str:
        return "fake"

    def bind_tools(self, tools, **kwargs: Any):
        return self.bind(tools=tools, **kwargs)

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.requests.append({"input": list(messages), "tool_choice": kwargs.get("tool_choice")})
        reply = self.script.pop(0)
        return ChatResult(generations=[ChatGeneration(message=reply.model_copy(update={"id": f"m{len(self.requests)}"}))])


def play(monkeypatch, *script):
    fake = FakeChat(script=list(script), requests=[])
    monkeypatch.setattr(llm, "chat_model", lambda: fake)
    return fake


def tool_outputs(request):
    return [
        {"error": m.text} if m.status == "error" else json.loads(m.text)
        for m in request["input"] if isinstance(m, ToolMessage)
    ]
