"""A pretend OpenAI client that plays back a script."""
import json
from types import SimpleNamespace as NS


def text(answer):
    return NS(output=[NS(type="message")], output_text=answer)


def calls(*wanted):
    """calls(("tool", {...}), ...): the model asks for these tools in one turn."""
    return NS(
        output=[
            NS(type="function_call", name=n, call_id=f"call_{i}", arguments=a if isinstance(a, str) else json.dumps(a))
            for i, (n, a) in enumerate(wanted)
        ],
        output_text="",
    )


class FakeOpenAI:
    """Each script entry is a reply, or a function that gets the request and returns one."""

    def __init__(self, *script):
        self.script, self.requests = list(script), []
        self.responses = self

    def create(self, **request):
        self.requests.append({**request, "input": list(request["input"])})
        reply = self.script.pop(0)
        return reply(request) if callable(reply) else reply


def tool_outputs(request):
    return [json.loads(i["output"]) for i in request["input"] if isinstance(i, dict) and i.get("type") == "function_call_output"]
