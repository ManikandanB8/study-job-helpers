import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from openai import OpenAIError

from app import job_routes, study_routes
from app.db import close_db, init_db
from app.jobs import JobError
from app.llm import AIReplyError
from app.study_planner import PlanError
from app.worker import start_worker

log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    stop_worker = start_worker()
    yield
    stop_worker.set()
    close_db()


app = FastAPI(title="Study & Job Helpers API", lifespan=lifespan)
app.include_router(study_routes.router)
app.include_router(job_routes.router)


@app.exception_handler(OpenAIError)
def openai_failed(request: Request, exc: OpenAIError):
    # Log the real reason, but don't send it to the browser.
    log.error("OpenAI error on %s: %s", request.url.path, exc)
    return JSONResponse({"detail": "The AI service failed. Please try again."}, 502)


@app.exception_handler(AIReplyError)
def bad_ai_reply(request: Request, exc: AIReplyError):
    log.error("Bad AI reply on %s: %s", request.url.path, exc)
    return JSONResponse({"detail": f"{exc}. Please try again."}, 502)


@app.exception_handler(PlanError)
@app.exception_handler(JobError)
def user_problem(request: Request, exc: Exception):
    return JSONResponse({"detail": str(exc)}, 400)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
