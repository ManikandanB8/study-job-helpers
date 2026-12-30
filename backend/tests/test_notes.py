import os
import time

import pytest
from conftest import fake_embed

from app import notes_store, worker
from app.db import connect
from app.notes import NoteSummary, QuizQuestion


def summary(text="s"):
    q = {"question": "Q?", "options": ["a", "b"], "answer": "a"}
    return NoteSummary(summary=text, key_points=["1", "2", "3"], quiz=[q, q, q])


@pytest.fixture
def ai(monkeypatch):
    monkeypatch.setattr(notes_store, "summarise_with_retry", lambda text: summary())
    monkeypatch.setattr(notes_store, "embed", fake_embed)


def upload(client, name="n.txt", data=b"Interest is money"):
    return client.post("/api/study/notes", files={"file": (name, data)})


def test_quiz_answer_must_be_an_option():
    with pytest.raises(ValueError):
        QuizQuestion(question="Q", options=["a", "b"], answer="c")


def test_upload_is_queued_then_processed(client, ai):
    r = upload(client)
    assert r.status_code == 202 and r.json()["status"] == "pending"
    assert worker.run_once() is True
    note = client.get(f"/api/study/notes/{r.json()['id']}").json()
    assert note["status"] == "ready" and note["key_points"] == ["1", "2", "3"] and len(note["quiz"]) == 3
    assert worker.run_once() is False


@pytest.mark.parametrize("name,data", [("a.pdf", b"x"), ("a.txt", b"  "), ("a.txt", b"x" * 100_001)])
def test_bad_files_are_refused(client, name, data):
    assert upload(client, name, data).status_code == 400


def test_same_text_is_stored_once(client, ai):
    assert upload(client).json()["id"] == upload(client, "copy.txt").json()["id"]
    assert len(client.get("/api/study/notes").json()) == 1


def test_processing_twice_does_not_duplicate(client, ai):
    note_id = upload(client).json()["id"]
    for _ in range(2):
        notes_store.process_note(note_id, "Interest is money")
    assert len(client.get(f"/api/study/notes/{note_id}").json()["quiz"]) == 3


def test_failure_waits_then_gives_up_after_three(client, monkeypatch):
    def boom(text):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(notes_store, "summarise_with_retry", boom)
    note_id = upload(client).json()["id"]
    assert worker.run_once()
    assert worker.run_once() is False  # not due yet
    for _ in range(2):
        with connect() as conn:
            conn.execute("UPDATE notes SET claimed_at = now() - interval '5 minutes'")
        assert worker.run_once()
    note = client.get(f"/api/study/notes/{note_id}").json()
    assert note["status"] == "failed" and "secret" not in note["error"]
    assert upload(client).json()["status"] == "pending"  # uploading again retries it


def test_two_workers_never_claim_the_same_note(client):
    upload(client, data=b"one")
    upload(client, data=b"two")
    ids = {worker.claim_note()["id"], worker.claim_note()["id"]}
    assert len(ids) == 2 and worker.claim_note() is None


def test_inbox_files_are_queued_and_moved(client, tmp_path):
    for name, text in [("good.txt", "Some notes"), ("empty.txt", "")]:
        (tmp_path / name).write_text(text)
        os.utime(tmp_path / name, (time.time() - 10,) * 2)
    (tmp_path / "still_writing.txt").write_text("half")
    assert worker.scan_inbox(tmp_path) == 1
    assert (tmp_path / "processed/good.txt").exists() and (tmp_path / "rejected/empty.txt").exists()
    assert (tmp_path / "still_writing.txt").exists()
    assert [n["filename"] for n in client.get("/api/study/notes").json()] == ["good.txt"]


def test_chunks_cover_the_text_without_cutting_words():
    text = " ".join(f"word{i}" for i in range(1000))
    chunks = notes_store.split_into_chunks(text)
    assert all(len(c) <= notes_store.CHUNK_CHARS for c in chunks)
    assert set(" ".join(chunks).split()) >= set(text.split())
    assert set(" ".join(chunks).split()) <= set(text.split())


def test_unknown_note_is_404(client):
    assert client.get("/api/study/notes/999").status_code == 404
    assert client.delete("/api/study/notes/999").status_code == 404
