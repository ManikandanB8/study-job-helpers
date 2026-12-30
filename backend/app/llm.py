"""The one place that talks to OpenAI. Everything else calls these helpers."""
import os
from typing import TypeVar

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from openai import OpenAI
from pydantic import BaseModel, ValidationError

load_dotenv()

client = OpenAI(timeout=90, max_retries=2)

EMBED_DIMENSIONS = 1536  # must match vector(1536) in schema.sql

T = TypeVar("T", bound=BaseModel)


class AIReplyError(Exception):
    """The model answered, but not with something we can use."""


def model_name() -> str:
    return os.environ["OPENAI_MODEL"]


def complete(instructions: str, text: str) -> str:
    """Plain text in, plain text out."""
    response = client.responses.create(
        model=model_name(), instructions=instructions, input=text, store=False
    )
    if not response.output_text.strip():
        raise AIReplyError("The AI returned an empty reply")
    return response.output_text.strip()


def structured(instructions: str, text: str, shape: type[T]) -> T:
    """Text in, a validated Pydantic object out. Retries once on a bad reply."""
    for _ in range(2):
        try:
            response = client.responses.parse(
                model=model_name(),
                instructions=instructions,
                input=text,
                text_format=shape,
                store=False,
            )
        except ValidationError:
            continue
        if response.output_parsed is not None:
            return response.output_parsed
    raise AIReplyError("The AI reply wasn't in the right format")


# ---------- LangChain versions, used from stage 3 on ----------

def chat_model() -> ChatOpenAI:
    return ChatOpenAI(
        model=model_name(),
        timeout=90,
        max_retries=2,
        # Our model supports tools together with reasoning only in the Responses API.
        use_responses_api=True,
        # Nothing is stored at OpenAI, so the model's reasoning travels with the messages.
        store=False,
        include=["reasoning.encrypted_content"],
    )


def embed(texts: list[str]) -> list[list[float]]:
    """Turn texts into vectors, in the same order."""
    return OpenAIEmbeddings(
        model=os.environ.get("OPENAI_EMBED_MODEL") or "text-embedding-3-small",
        dimensions=EMBED_DIMENSIONS,
        timeout=90,
        # Our chunks are far below the limit, so skip the local token count.
        check_embedding_ctx_length=False,
    ).embed_documents(texts)
