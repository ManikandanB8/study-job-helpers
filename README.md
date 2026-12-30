# Study & Job Helpers

Two AI apps in one project. Each one grows in four stages, from a simple chat to an agentic system, to show what changes at every step.

- **Study helper:** upload your notes and get a summary and a quiz. A tutor agent answers from your notes, and an exam planner finds your weak spots and adjusts.
- **Job search helper:** paste job posts and your resume and get a match score with proof. An agent compares jobs and writes drafts, then reviews its own work. You approve everything, and nothing is ever sent.

## The four stages

| Stage | Study helper | Job search helper | Built with |
|---|---|---|---|
| 1. Gen AI chat | chat with history | career advice chat | OpenAI API |
| 2. AI automation | notes to summary, key points and quiz, in a background job | job post to skills and match score | OpenAI API |
| 3. AI agent | searches notes (RAG), makes quizzes, checks answers | compares jobs, tailors the resume, drafts cover letters | LangChain |
| 4. Agentic AI | plans topics, quizzes, re-teaches, adjusts | searches, ranks, writes, self-reviews, revises | LangGraph |

## Ideas worth a look

- **The AI reads, the code decides.** The model finds skills and quotes the resume. Code checks that each quote is real and calculates the score.
- **Guardrails in code.** Step limits, checked tool arguments, and a draft with an invented number is never approved.
- **A Postgres job queue** with `FOR UPDATE SKIP LOCKED`, retries, and safe repeats.
- **Tests without AI costs.** The tests use a real Postgres and a scripted fake model.

## How it fits together

```mermaid
flowchart TD
    B[Browser: React] -->|/api| F[FastAPI]
    F --> S12[Stages 1 and 2<br/>plain OpenAI API]
    F --> S3[Stage 3<br/>LangChain agents]
    F --> S4[Stage 4<br/>LangGraph graphs]
    S4 --> S3
    S12 --> O[OpenAI]
    S3 --> O
    S4 --> O
    F --> P[(Postgres + pgvector)]
    I[notes_inbox/*.txt] --> W[Worker thread]
    W --> S12
    W --> P
```

## Tech stack

React, TypeScript and Vite · Python and FastAPI · OpenAI API, LangChain and LangGraph · Postgres with pgvector · Docker Compose · pytest

## Run it

You need Docker and an OpenAI API key. Using the app costs a little OpenAI credit.

1. Copy `.env.example` to `.env` and choose a `POSTGRES_PASSWORD`.
2. Copy `backend/.env.example` to `backend/.env`. Fill in `OPENAI_API_KEY` and `OPENAI_MODEL`, and put the same password in `DATABASE_URL`.
3. Start everything:

   ```bash
   docker compose up -d --build
   ```

4. Open <http://localhost:8080>. To try the study helper, upload `backend/sample_notes.txt`.

For development with live reload, and for the tests, see the [guide](docs/README.md).

## Documentation

The [guide](docs/README.md) links to one page per stage and app. Each page explains how it was built and why, with a flow diagram for every step and interview questions with answers.

## Before you deploy it

**Don't put this on the internet as it is.** It is made for one person on their own computer. There is no login, so anyone who can open it would see all the data and spend your OpenAI credit. Notes, job posts and resumes are sent to OpenAI to be processed.
