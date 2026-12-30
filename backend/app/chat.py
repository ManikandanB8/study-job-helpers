import os
from openai import OpenAI

client = OpenAI()

SYSTEM = "You are a study helper. Explain simply, with one example."

def ask(history: list[dict]) -> str:
    messages = [{"role": "system", "content": SYSTEM}] + history
    response = client.chat.completions.create(
        model=os.environ["OPENAI_MODEL"], messages=messages
    )
    return response.choices[0].message.content