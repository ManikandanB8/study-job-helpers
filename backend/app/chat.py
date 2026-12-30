from app import llm

SYSTEM = "You are a study helper. Explain simply, with one example."


def ask(history: list[dict], system: str = SYSTEM) -> str:
    messages = [{"role": "system", "content": system}] + history
    response = llm.client.chat.completions.create(
        model=llm.model_name(), messages=messages
    )
    return response.choices[0].message.content
