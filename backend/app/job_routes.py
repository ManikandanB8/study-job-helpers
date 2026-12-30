from fastapi import APIRouter
from pydantic import BaseModel, Field

from app import job_docs, jobs
from app.chat import ask
from app.job_agent import job_agent
from app.schemas import ChatRequest

router = APIRouter(prefix="/api/job", tags=["job"])


class PastedText(BaseModel):
    content: str = Field(min_length=30, max_length=50_000)


@router.post("/chat")
def job_chat(req: ChatRequest):
    return {"answer": ask(req.history(), system=jobs.JOB_CHAT)}


@router.get("/resume")
def read_resume():
    return jobs.current_resume()


@router.put("/resume")
def write_resume(req: PastedText):
    return jobs.save_resume(req.content)


@router.get("/jobs")
def all_jobs():
    return jobs.list_jobs()


@router.post("/jobs", status_code=201)
def new_job(req: PastedText):
    return jobs.add_job(req.content)


@router.get("/jobs/{job_id}")
def one_job(job_id: int):
    return jobs.get_job(job_id)


@router.delete("/jobs/{job_id}", status_code=204)
def remove_job(job_id: int):
    jobs.delete_job(job_id)


@router.post("/jobs/{job_id}/match")
def match(job_id: int):
    return jobs.match_job(job_id)


@router.post("/agent")
def job_agent_chat(req: ChatRequest):
    return job_agent(req.history())


@router.get("/documents")
def all_documents():
    return job_docs.list_docs()
