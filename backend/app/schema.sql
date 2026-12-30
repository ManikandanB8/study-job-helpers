-- Runs at every startup, so every statement must be safe to repeat.
CREATE EXTENSION IF NOT EXISTS vector;

-- Study helper, stage 2: notes and their results
CREATE TABLE IF NOT EXISTS notes (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    filename     text NOT NULL,
    content      text NOT NULL,
    content_hash text NOT NULL UNIQUE,
    status       text NOT NULL DEFAULT 'pending'
                 CHECK (status IN ('pending', 'processing', 'ready', 'failed')),
    attempts     int NOT NULL DEFAULT 0,
    claimed_at   timestamptz,
    error        text,
    summary      text,
    key_points   jsonb NOT NULL DEFAULT '[]',
    created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS note_chunks (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    note_id     bigint NOT NULL REFERENCES notes ON DELETE CASCADE,
    chunk_index int NOT NULL,
    content     text NOT NULL,
    embedding   vector(1536) NOT NULL,
    UNIQUE (note_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS note_chunks_embedding_idx
    ON note_chunks USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS quiz_questions (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    note_id    bigint REFERENCES notes ON DELETE CASCADE,
    topic      text,
    question   text NOT NULL,
    options    jsonb NOT NULL,
    answer     text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Study helper, stage 3: answers to saved quiz questions
CREATE TABLE IF NOT EXISTS quiz_answers (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    question_id bigint NOT NULL REFERENCES quiz_questions ON DELETE CASCADE,
    given       text NOT NULL,
    correct     boolean NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS quiz_answers_question_idx ON quiz_answers (question_id);
