# Study helper, stage 2: notes to summary, key points and quiz

**What you can do:** upload a `.txt` file, or drop one into `backend/notes_inbox/`. A background job turns it into a summary, 3 to 5 key points and a quiz, all saved in Postgres.

**Framework:** none. This stage calls the OpenAI API directly.

**What changed from stage 1:** the output is now **data for a program**, not text for a person. It needs a fixed shape, and it must be saved.

**Files:** `backend/app/notes.py`, `notes_store.py`, `worker.py`, `db.py`, `schema.sql`, `frontend/src/pages/study/Notes.tsx`

## The flow

```mermaid
flowchart TD
    U[Upload in the app] --> P[(notes row: pending)]
    I[File in notes_inbox] --> P
    P --> W[Worker claims it: processing]
    W --> S[AI writes summary, key points, quiz]
    S --> E[Create embeddings]
    E --> R[(Save everything together: ready)]
    R --> V[Page shows the result]
```

## How it was built, step by step

### 1. Ask for JSON and check it (`notes.py`)

```mermaid
flowchart TD
    N[Note text] --> A[OpenAI in JSON mode]
    A --> V{Pydantic check passes?}
    V -->|yes| S[NoteSummary object]
    V -->|no, first time| A
    V -->|no, second time| F[Error, the worker tries later]
```

The prompt describes the JSON shape, and `response_format={"type": "json_object"}` makes the model return valid JSON. **Valid JSON can still have the wrong content**, so Pydantic checks it:

```python
class NoteSummary(BaseModel):
    summary: str
    key_points: list[str] = Field(min_length=3, max_length=5)
    quiz: list[QuizQuestion] = Field(min_length=3, max_length=3)
```

`QuizQuestion` has its own rule: the answer must be one of the options. Without it, some quiz questions would be impossible to get right.

If the check fails, `summarise_with_retry` tries once more. A model reply varies, so a second try often works.

### 2. JSON mode and structured outputs

```mermaid
flowchart LR
    subgraph J[JSON mode: notes.py]
        J1[Shape described in the prompt] --> J2[Valid JSON] --> J3[Pydantic checks shape and rules]
    end
    subgraph T[Structured outputs: llm.structured]
        T1[Schema sent to the API] --> T2[Right shape] --> T3[Pydantic checks your rules]
    end
```

This code uses JSON mode. Everything built later uses `structured()` in `llm.py`, which sends the Pydantic model to OpenAI as a schema:

| | JSON mode (`notes.py`) | Structured outputs (`llm.structured`) |
|---|---|---|
| Valid JSON | yes | yes |
| Right fields and types | you hope and check | the API enforces it |
| Your own rules, such as "answer is an option" | you check | you check |

Both are kept so you can compare them. For new code, choose structured outputs.

### 3. Save in Postgres (`db.py`, `schema.sql`)

```mermaid
flowchart LR
    R[Request or worker] --> P[Connection pool]
    P --> T[Transaction]
    T --> Q{Any error?}
    Q -->|no| C[(Commit: all saved)]
    Q -->|yes| B[Rollback: nothing saved]
```

- `schema.sql` runs at every start. Each statement uses `IF NOT EXISTS`, so repeating it is safe.
- A **connection pool** keeps a few connections open, because opening a new one for every request is slow.
- Every query uses `%s` placeholders. Never build SQL with f-strings: that is how SQL injection happens.
- `with connect() as conn:` is one **transaction**. Either everything in it is saved or nothing is.

### 4. The background job (`worker.py`)

```mermaid
stateDiagram-v2
    [*] --> pending: upload or inbox file
    pending --> processing: worker claims it
    processing --> ready: success
    processing --> pending: error, wait and retry
    processing --> failed: third error
    processing --> processing: stuck for 15 minutes, claimed again
    failed --> pending: uploaded again
    ready --> [*]
```

An AI call takes seconds. The upload only saves the row and answers **202 Accepted**, "I have it and will work on it". The page then checks for changes every 3 seconds.

The worker is a thread that repeats: scan the inbox, claim one note, process it. The important part is how it claims:

```sql
SELECT id FROM notes WHERE status = 'pending' ... FOR UPDATE SKIP LOCKED LIMIT 1
```

`FOR UPDATE` locks the row, and `SKIP LOCKED` makes a second worker take the next row instead of waiting. Two workers never process the same note.

What happens when something goes wrong:

| Problem | What the code does |
|---|---|
| AI call fails | tries again after 20, then 40 seconds; `failed` after 3 attempts |
| The server crashes in the middle | a note stuck in `processing` for 15 minutes is taken again |
| A note is processed twice | old results are deleted first, so nothing is duplicated |
| The same text is uploaded twice | a SHA-256 hash of the text is unique, so it is stored once |
| A file is still being copied into the inbox | files changed in the last 2 seconds are left for the next round |

### 5. Preparing for search

```mermaid
flowchart LR
    T[Note text] --> C[Chunks of about 900 characters,<br/>150 overlap]
    C --> E[OpenAI embeddings]
    E --> V[(note_chunks with vectors)]
```

The worker also cuts the text into overlapping chunks and saves an embedding for each one. Stage 3 uses them. The embeddings come from the LangChain helper in `llm.py`, so notes and questions are always embedded the same way.

## Interview questions

**1. How do you get reliable JSON from an LLM?**
Use structured outputs with a JSON schema, so the API enforces the shape. Then validate again in code for rules a schema can't express, and retry a limited number of times. Never trust the reply without checking.

**2. What is the difference between JSON mode and structured outputs?**
JSON mode only guarantees that the text parses as JSON. Structured outputs guarantee that it follows your schema: field names, types and required fields. Neither guarantees that the content is true.

**3. Why return 202 instead of 200?**
202 Accepted says the request was received but isn't finished. It is right for background work. The client gets an id and checks the status later.

**4. Why use a background job at all?**
The request returns immediately, a closed browser tab doesn't lose the work, failures can be retried, and the number of simultaneous AI calls stays under control.

**5. Why use Postgres as a queue and not Redis or RabbitMQ?**
Postgres is already there, and the job and its result live in the same database, so there is no extra system to run. `FOR UPDATE SKIP LOCKED` makes it safe for several workers. At a much higher volume I would move to a dedicated queue.

**6. What does idempotent mean, and why does it matter here?**
Doing something twice has the same result as doing it once. Background jobs can always run twice, for example after a crash, so processing deletes a note's old results before saving new ones, in one transaction.

**7. Why are the AI calls outside the database transaction?**
A transaction holds a connection and possibly locks. Keeping it open during a ten-second AI call would block others and use up the pool. So I do the slow work first, then save quickly.

**8. How do you handle a file that always makes the job fail?**
Limit the attempts. After three, the note is marked `failed`, so it doesn't block the queue or cost money forever. Uploading it again resets it.
