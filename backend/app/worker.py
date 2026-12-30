"""Background job: picks up new notes and processes them one at a time.

Notes arrive in two ways, and both become a 'pending' row in Postgres:
an upload in the app, or a .txt file dropped into the inbox folder.
"""
import logging
import os
import threading
import time
from pathlib import Path

from app.db import connect
from app.notes_store import BadNoteFile, add_note, process_note, read_note

log = logging.getLogger("uvicorn.error")

POLL_SECONDS = 2
MAX_ATTEMPTS = 3
DEFAULT_INBOX = Path(__file__).parent.parent / "notes_inbox"


def scan_inbox(inbox: Path) -> int:
    """Queue every finished .txt file, then move it out of the inbox."""
    queued = 0
    for path in sorted(inbox.glob("*.txt")):
        if time.time() - path.stat().st_mtime < 2:
            continue  # may still be being written
        try:
            add_note(path.name, read_note(path.name, path.read_bytes()))
            target, queued = "processed", queued + 1
        except BadNoteFile as e:
            log.warning("Skipped note file %s: %s", path.name, e)
            target = "rejected"
        (inbox / target).mkdir(exist_ok=True)
        path.replace(inbox / target / path.name)
    return queued


def claim_note() -> dict | None:
    """Take the next note that is due. SKIP LOCKED means two workers never share one."""
    with connect() as conn:
        return conn.execute(
            """
            UPDATE notes SET status = 'processing', attempts = attempts + 1, claimed_at = now()
            WHERE id = (
                SELECT id FROM notes
                WHERE (status = 'pending'
                       AND (claimed_at IS NULL
                            OR claimed_at < now() - attempts * interval '20 seconds'))
                   -- the worker that had it must have crashed
                   OR (status = 'processing' AND claimed_at < now() - interval '15 minutes')
                ORDER BY id
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            RETURNING id, content, attempts
            """
        ).fetchone()


def run_once() -> bool:
    """Process one note. Returns False when there was nothing to do."""
    note = claim_note()
    if note is None:
        return False
    try:
        if note["attempts"] > MAX_ATTEMPTS:
            raise RuntimeError("the worker stopped too many times")
        process_note(note["id"], note["content"])
    except Exception as e:
        log.exception("Note %s failed on attempt %s", note["id"], note["attempts"])
        status = "failed" if note["attempts"] >= MAX_ATTEMPTS else "pending"
        with connect() as conn:
            conn.execute(
                "UPDATE notes SET status = %s, error = %s WHERE id = %s",
                (status, f"Processing failed ({type(e).__name__})", note["id"]),
            )
    return True


def _loop(stop: threading.Event, inbox: Path) -> None:
    while not stop.is_set():
        try:
            scan_inbox(inbox)
            if run_once():
                continue  # there may be more waiting
        except Exception:
            log.exception("Worker error, will try again")
        stop.wait(POLL_SECONDS)


def start_worker() -> threading.Event:
    """Run the loop in a thread. Set the returned event to stop it."""
    inbox = Path(os.environ.get("NOTES_INBOX") or DEFAULT_INBOX)
    inbox.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()
    threading.Thread(target=_loop, args=(stop, inbox), daemon=True, name="notes-worker").start()
    return stop
