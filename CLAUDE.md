# Study & Job Helpers

Two learning apps, a study helper and a job search helper, that Mani is building to learn AI development.

## The rule: Mani writes the AI parts himself

Mani writes all of these:

- OpenAI calls
- Prompts
- Chat history
- Function calling
- The agent loop

For those parts, Claude explains each step and reviews Mani's code. Claude does not write them for him.

Claude may do setup, config and CSS.

## Stages

1. Gen AI chat
2. AI automation
3. AI agent
4. Agentic AI

## Stack

- Front end: React + TypeScript with Vite (`frontend/`)
- Back end: Python FastAPI (`backend/`)
- AI: OpenAI API with plain function calling
- Database: Postgres + pgvector (the image includes pgvector; the extension is not enabled yet)
- Docker for the local database
- Hosting, later: a Hostinger VPS

## Commands (PowerShell, from the project root)

- Database: `docker compose up -d`
- Back end: `cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`
- Front end: `cd frontend; npm run dev`
- Front end checks: `npm run build` and `npm run lint` in `frontend/`

Secrets go in `backend/.env`, copied from `backend/.env.example`. Never commit `.env`.
