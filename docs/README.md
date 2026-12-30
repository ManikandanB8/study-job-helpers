# Study & Job Helpers: guide

Two apps in one project, each built in four stages from a simple chat to an agentic system.

## Run it

You need Docker Desktop. All commands are for PowerShell, from the project root.

**First time only:**

1. Copy `.env.example` to `.env` and choose a `POSTGRES_PASSWORD` (letters and numbers only).
2. Copy `backend/.env.example` to `backend/.env`. Fill in `OPENAI_API_KEY` and `OPENAI_MODEL`, and put the same password in `DATABASE_URL`.

Never commit the `.env` files. Set the password before the first start: Postgres saves it in its data volume then, and changing `.env` later doesn't change it.

### Everything in Docker

```powershell
docker compose up -d --build
```

Open <http://localhost:8080>. To stop it, run `docker compose down`. Your data is kept. (`docker compose down -v` deletes all of it.)

### For development, with live reload

First time only:

```powershell
py -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
cd frontend; npm install; cd ..
```

Then use two terminals:

```powershell
# Terminal 1: database and back end
docker compose up -d db
cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

```powershell
# Terminal 2: front end
cd frontend; npm run dev
```

Open <http://localhost:5173>. The API has its own test page at <http://localhost:8000/docs>.

Both ways use the same database, so your data is the same in both.

### Tests

```powershell
cd backend; .\.venv\Scripts\python.exe -m pytest -q
cd frontend; npm run build; npm run lint
```

The back end tests need the database container. They use a separate database and a fake OpenAI, so they cost nothing and don't touch your data.

## Read it in this order

| Stage | Study helper | Job search helper | Main ideas |
|---|---|---|---|
| 1. Gen AI chat | [study-1-chat](study-1-chat.md) | [job-1-chat](job-1-chat.md) | roles, history, tokens, prompts |
| 2. AI automation | [study-2-automation](study-2-automation.md) | [job-2-automation](job-2-automation.md) | validated JSON, background jobs, checkable scores |
| 3. AI agent | [study-3-agent](study-3-agent.md) | [job-3-agent](job-3-agent.md) | function calling, LangChain, RAG, tool design |
| 4. Agentic AI | [study-4-agentic](study-4-agentic.md) | [job-4-agentic](job-4-agentic.md) | LangGraph, planning, self-review, human approval |

Each page has the steps, a flow diagram for each step, the reasons, and interview questions with answers about the current code. The diagrams are written in Mermaid. GitHub draws them. If the VS Code preview shows only code, install the extension "Markdown Preview Mermaid Support". To prepare for an interview, open the code next to the page, then try to explain it aloud without looking. An interviewer will ask about details, so make sure the answers are really yours.

### Which stage uses which framework

| Stage | Built with | Why |
|---|---|---|
| 1 and 2 | plain OpenAI API | one call at a time; you see exactly what is sent |
| 3 | LangChain | a ready agent loop, tools from Python functions, a retriever for the notes |
| 4 | LangGraph, with LangChain agents inside | fixed steps, branches, parallel work and retries |

[Study stage 3](study-3-agent.md) explains what LangChain does under the hood. [Study stage 4](study-4-agentic.md) does the same for LangGraph.

## How the parts fit together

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

| File in `backend/app` | Job |
|---|---|
| `main.py` | starts the app, turns errors into clear messages |
| `llm.py` | the OpenAI client and helpers for text, structured data and embeddings |
| `agent.py` | the LangChain agent, used by every agent feature |
| `db.py`, `schema.sql` | connections and tables |
| `study_routes.py`, `job_routes.py` | the API addresses |
| `chat.py` | stage 1, both apps |
| `notes.py`, `notes_store.py`, `worker.py` | study stage 2 |
| `quiz.py`, `study_agent.py` | study stage 3 |
| `study_planner.py` | study stage 4 |
| `jobs.py` | job stage 2 |
| `job_agent.py`, `job_docs.py` | job stage 3 |
| `job_apply.py` | job stage 4 |

## Good to know

- **Cost:** every chat message, note, match and agent run uses your OpenAI account. An application run makes the most calls. Set a spending limit in your OpenAI account.
- **Privacy:** notes, job posts and your resume are sent to OpenAI to be processed.
- **Local only:** there is no login. Don't put this on the internet, including your VPS, before adding one.

## If something goes wrong

| Problem | Try this |
|---|---|
| The back end doesn't start, "connection refused" | `docker compose up -d db`, wait a few seconds, try again |
| "The AI service failed" | see the terminal, or `docker compose logs api`. Often the key, the model name or the account balance |
| Every request takes 2 extra seconds on Windows | use `127.0.0.1`, not `localhost`, in `DATABASE_URL` |
| `--reload` hangs after a change | stop it with Ctrl+C and start it again |
| "password authentication failed" | the passwords in the two `.env` files must match the one used at the first start |
| A note is `failed` | read the reason in the log, then upload the file again |
