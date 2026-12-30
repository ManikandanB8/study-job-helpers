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

-- Study helper, stage 4: plans that adjust to the student
CREATE TABLE IF NOT EXISTS study_plans (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    goal       text NOT NULL,
    test_date  date,
    status     text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'complete', 'stopped')),
    rounds     int NOT NULL DEFAULT 0,
    coach_note text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS plan_topics (
    id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    plan_id bigint NOT NULL REFERENCES study_plans ON DELETE CASCADE,
    name    text NOT NULL,
    why     text NOT NULL,
    lesson  text,
    mastery real,  -- share of right answers in the latest quiz, 0 to 1
    status  text NOT NULL DEFAULT 'todo' CHECK (status IN ('todo', 'weak', 'mastered', 'skipped'))
);

ALTER TABLE quiz_questions
    ADD COLUMN IF NOT EXISTS plan_topic_id bigint REFERENCES plan_topics ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS quiz_questions_plan_topic_idx ON quiz_questions (plan_topic_id);

-- Job helper, stage 2: pasted job posts, resumes and match scores
CREATE TABLE IF NOT EXISTS jobs (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title           text NOT NULL,
    company         text NOT NULL,
    summary         text NOT NULL,
    required_skills jsonb NOT NULL,
    nice_skills     jsonb NOT NULL,
    content         text NOT NULL,
    content_hash    text NOT NULL UNIQUE,
    embedding       vector(1536) NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now()
);

-- Every saved version is kept. The newest one is the current resume.
CREATE TABLE IF NOT EXISTS resumes (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    content    text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS job_matches (
    job_id    bigint NOT NULL REFERENCES jobs ON DELETE CASCADE,
    resume_id bigint NOT NULL REFERENCES resumes ON DELETE CASCADE,
    score     int NOT NULL,
    skills    jsonb NOT NULL,
    PRIMARY KEY (job_id, resume_id)
);

-- Job helper, stages 3 and 4: drafted documents and prepared applications
CREATE TABLE IF NOT EXISTS application_runs (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    goal       text NOT NULL,
    summary    text NOT NULL DEFAULT '',
    steps      jsonb NOT NULL DEFAULT '[]',
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS applications (
    id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id  bigint NOT NULL REFERENCES application_runs ON DELETE CASCADE,
    job_id  bigint NOT NULL REFERENCES jobs ON DELETE CASCADE,
    score   int NOT NULL,
    status  text NOT NULL CHECK (status IN ('ready', 'needs_attention', 'approved')),
    reviews jsonb NOT NULL,
    UNIQUE (run_id, job_id)
);

CREATE TABLE IF NOT EXISTS documents (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id         bigint NOT NULL REFERENCES jobs ON DELETE CASCADE,
    application_id bigint REFERENCES applications ON DELETE CASCADE,
    kind           text NOT NULL CHECK (kind IN ('resume', 'cover_letter')),
    content        text NOT NULL,
    created_at     timestamptz NOT NULL DEFAULT now()
);
