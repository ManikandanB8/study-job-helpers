"""Tests use a real Postgres (a separate database) and a fake OpenAI."""
import os
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from dotenv import load_dotenv

load_dotenv()
_dev = urlsplit(os.environ.get("DATABASE_URL", "postgresql://app:app_local_dev@127.0.0.1:5432/helpers"))
os.environ["DATABASE_URL"] = urlunsplit(_dev._replace(path="/helpers_test"))
os.environ["OPENAI_API_KEY"] = "test-key-never-sent"
os.environ["OPENAI_MODEL"] = "test-model"

from app import db, llm  # noqa: E402  (must come after the env is set)


@pytest.fixture(scope="session", autouse=True)
def database():
    with psycopg.connect(urlunsplit(_dev), autocommit=True, connect_timeout=5) as conn:
        conn.execute("DROP DATABASE IF EXISTS helpers_test WITH (FORCE)")
        conn.execute("CREATE DATABASE helpers_test")
    db.init_db()
    yield
    db.close_db()


@pytest.fixture(autouse=True)
def clean(database, monkeypatch):
    with db.connect() as conn:
        tables = conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()
        conn.execute("TRUNCATE " + ", ".join(t["tablename"] for t in tables) + " CASCADE")

    class NoNetwork:
        def __getattr__(self, name):
            raise AssertionError("A test tried to call OpenAI for real")

    def no_model():
        raise AssertionError("A test tried to use the real chat model")

    monkeypatch.setattr(llm, "client", NoNetwork())
    monkeypatch.setattr(llm, "chat_model", no_model)


def fake_embed(texts):
    """Similar texts get similar vectors: one slot per word."""
    vectors = []
    for text in texts:
        v = [0.0] * llm.EMBED_DIMENSIONS
        for word in text.lower().split():
            v[sum(ord(c) * 31**i for i, c in enumerate(word.strip(".,?!"))) % llm.EMBED_DIMENSIONS] += 1.0
        v[0] += 0.01
        vectors.append(v)
    return vectors


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from app.main import app

    return TestClient(app)  # no `with`: the background worker stays off
