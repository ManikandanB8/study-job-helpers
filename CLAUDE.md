# Study & Job Helpers

Two learning apps, a study helper and a job search helper, that Mani uses to learn AI development.

## How we work

Claude may write all of the code, including the AI parts (OpenAI calls, prompts, chat history, function calling and the agent loop).

- Build stage by stage. Test each step and commit it with a clear message.
- Keep `docs/` up to date: one file per stage per app, with a Mermaid flow diagram for each step, and interview questions and answers about the current code only. Mani learns from these, so explain why, not only what.
- The job search helper only uses data Mani pastes or uploads. Never scrape job sites, and never send an application.
- Don't deploy anywhere unless Mani asks.

## Stages

1. Gen AI chat
2. AI automation
3. AI agent
4. Agentic AI

## Stack

- Front end: React + TypeScript with Vite (`frontend/`)
- Back end: Python FastAPI (`backend/`)
- AI: plain OpenAI API for stages 1 and 2, LangChain for stage 3 (agent, tools, note search), LangGraph for stage 4
- Database: Postgres + pgvector (tables are created from `backend/app/schema.sql` at startup)
- Docker: `docker compose` runs the database, or the whole app
- Hosting, later: a Hostinger VPS

## Commands (PowerShell, from the project root)

- Everything: `docker compose up -d --build`, then http://localhost:8080
- Database only: `docker compose up -d db`
- Back end: `cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`
- Front end: `cd frontend; npm run dev`
- Back end tests: `cd backend; .\.venv\Scripts\python.exe -m pytest -q` (needs the database; uses its own `helpers_test` database)
- Front end checks: `npm run build` and `npm run lint` in `frontend/`

Secrets go in `.env` (database password for Docker) and `backend/.env` (OpenAI key, database address), each copied from its `.env.example`. Never commit them. This repo is meant to be public: no secrets or private data in any file.
