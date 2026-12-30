import os
from openai import OpenAI
from pydantic import BaseModel, Field, model_validator, ValidationError

client = OpenAI()

class QuizQuestion(BaseModel):
    question: str
    options: list[str] = Field(min_length=2)
    answer: str

    @model_validator(mode="after")
    def answer_is_an_option(self):
        if self.answer not in self.options:
            raise ValueError("answer must be one of the options")
        return self

class NoteSummary(BaseModel):
    summary: str
    key_points: list[str] = Field(min_length=3, max_length=5)
    quiz: list[QuizQuestion] = Field(min_length=3, max_length=3)



PROMPT = """You turn study notes into a summary and a quiz.
Reply with JSON only, in this shape:
{"summary": "...", "key_points": ["..."], "quiz": [{"question": "...", "options": ["...", "...", "...", "..."], "answer": "..."}]}
Write 3 to 5 key points and 3 quiz questions. Use only facts from the notes."""

def summarise_notes(text: str) -> NoteSummary:
    response = client.chat.completions.create(
        model=os.environ["OPENAI_MODEL"],
        response_format={"type": "json_object"},
        messages=[ 
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": text},
        ],
    )
    return NoteSummary.model_validate_json(response.choices[0].message.content)

def summarise_with_retry(text: str) -> NoteSummary:
    try:
        return summarise_notes(text)
    except ValidationError:
        return summarise_notes(text)