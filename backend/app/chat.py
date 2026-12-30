import os
from openai import OpenAI

client = OpenAI()

def ask(question: str) -> str:
    response = client.chat.completions.create(
        model=os.environ["OPENAI_MODEL"],
        messages=[
            {"role": "system", "content": "You are a study helper. Explain simply, with one example."},
            {"role": "user", "content": question},
        ],
    )
    return response.choices[0].message.content