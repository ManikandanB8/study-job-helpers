"""Save notes and their results in Postgres."""
import hashlib

from psycopg.types.json import Jsonb

from app.db import connect
from app.llm import embed
from app.notes import NoteSummary, QuizQuestion, summarise_with_retry

MAX_BYTES = 100_000
CHUNK_CHARS = 900
CHUNK_OVERLAP = 150


class BadNoteFile(ValueError):
    """The file can't be used. The message is safe to show to the user."""


def read_note(filename: str, data: bytes) -> str:
    if not filename.lower().endswith(".txt"):
        raise BadNoteFile("Please upload a .txt file")
    if len(data) > MAX_BYTES:
        raise BadNoteFile("File is too big")
    # Postgres text can't hold NUL characters.
    text = data.decode("utf-8-sig", errors="ignore").replace("\x00", "").strip()
    if not text:
        raise BadNoteFile("The file is empty")
    return text


def add_note(filename: str, text: str) -> int:
    """Queue a note. The same text is stored once; a failed one is tried again."""
    digest = hashlib.sha256(text.encode()).hexdigest()
    with connect() as conn:
        row = conn.execute(
            """
            INSERT INTO notes (filename, content, content_hash) VALUES (%s, %s, %s)
            ON CONFLICT (content_hash) DO UPDATE SET
                status = CASE WHEN notes.status = 'failed' THEN 'pending' ELSE notes.status END,
                attempts = CASE WHEN notes.status = 'failed' THEN 0 ELSE notes.attempts END,
                claimed_at = CASE WHEN notes.status = 'failed' THEN NULL ELSE notes.claimed_at END
            RETURNING id
            """,
            (filename, text, digest),
        ).fetchone()
    return row["id"]


def split_into_chunks(text: str) -> list[str]:
    """Overlapping pieces that start and end at a space, so no word is cut in half."""
    chunks, start = [], 0
    while start < len(text):
        end = start + CHUNK_CHARS
        if end < len(text):
            space = max(text.rfind(" ", start, end), text.rfind("\n", start, end))
            if space > start + CHUNK_OVERLAP:
                end = space
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        # Step back for the overlap, then forward to the start of a word.
        start = end - CHUNK_OVERLAP
        while start < end and not text[start - 1].isspace():
            start += 1
    return chunks


def save_questions(conn, questions: list[QuizQuestion], *, note_id=None, topic=None, plan_topic_id=None) -> list[int]:
    return [
        conn.execute(
            """INSERT INTO quiz_questions (note_id, topic, plan_topic_id, question, options, answer)
               VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
            (note_id, topic, plan_topic_id, q.question, Jsonb(q.options), q.answer),
        ).fetchone()["id"]
        for q in questions
    ]


def process_note(note_id: int, text: str) -> None:
    """Summarise and embed one note, then save everything together."""
    # The slow AI calls happen first, so no transaction stays open during them.
    result: NoteSummary = summarise_with_retry(text)
    chunks = split_into_chunks(text)
    vectors = embed(chunks)
    with connect() as conn:
        # Clear old results, so processing the same note twice is harmless.
        conn.execute("DELETE FROM note_chunks WHERE note_id = %s", (note_id,))
        conn.execute("DELETE FROM quiz_questions WHERE note_id = %s", (note_id,))
        for i, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True)):
            conn.execute(
                """INSERT INTO note_chunks (note_id, chunk_index, content, embedding)
                   VALUES (%s, %s, %s, %s::vector)""",
                (note_id, i, chunk, vector),
            )
        save_questions(conn, result.quiz, note_id=note_id)
        conn.execute(
            """UPDATE notes SET status = 'ready', error = NULL, summary = %s, key_points = %s
               WHERE id = %s""",
            (result.summary, Jsonb(result.key_points), note_id),
        )


def list_notes() -> list[dict]:
    with connect() as conn:
        return conn.execute(
            "SELECT id, filename, status, error, summary, created_at FROM notes ORDER BY id DESC"
        ).fetchall()


def get_note(note_id: int) -> dict | None:
    with connect() as conn:
        note = conn.execute(
            """SELECT id, filename, status, error, summary, key_points, created_at
               FROM notes WHERE id = %s""",
            (note_id,),
        ).fetchone()
        if note:
            note["quiz"] = conn.execute(
                """SELECT id, question, options, answer FROM quiz_questions
                   WHERE note_id = %s ORDER BY id""",
                (note_id,),
            ).fetchall()
    return note


def delete_note(note_id: int) -> bool:
    with connect() as conn:
        return conn.execute("DELETE FROM notes WHERE id = %s", (note_id,)).rowcount == 1
