"""Stage 3: a job search assistant that works on the saved jobs and resume."""
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel, Field

from app import jobs
from app.agent import AgentResult, Tool, ToolError, run_agent
from app.db import connect
from app.job_docs import Kind, new_numbers, save_doc, write_doc
from app.study_agent import NoArgs

INSTRUCTIONS = """You are a job search assistant. You work only with the jobs and the resume the user saved.
You can't search job sites or send applications. Say so if asked, and suggest pasting the job post.

- Use list_jobs to find job ids. Never guess an id.
- To compare jobs, call compare_jobs. Explain the scores by the matched and missing skills it returns.
- To write documents, call tailor_resume or draft_cover_letter. The full text is saved and shown to
  the user under the chat, so don't repeat it. Say in a few lines what you emphasised, and pass on
  any warnings.
- Be honest about gaps. Never suggest claiming a skill the user doesn't have.
- Use plain text, no Markdown."""


class JobIds(BaseModel):
    job_ids: list[int] = Field(min_length=1, max_length=10)


class JobId(BaseModel):
    job_id: int


def compare_jobs(args: JobIds) -> list[dict]:
    """Best match first, with the reasons."""
    def one(job_id: int) -> dict:
        try:
            job = jobs.match_job(job_id)
        except jobs.JobError as e:
            raise ToolError(str(e))
        return {
            "job_id": job["id"], "title": job["title"], "company": job["company"], "score": job["score"],
            "matched": [s["skill"] for s in job["skills"] if s["found"]],
            "missing_required": [s["skill"] for s in job["skills"] if not s["found"] and s["kind"] == "required"],
            "missing_nice": [s["skill"] for s in job["skills"] if not s["found"] and s["kind"] == "nice"],
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        return sorted(pool.map(one, dict.fromkeys(args.job_ids)), key=lambda r: -r["score"])


def _writer(kind: Kind):
    def write(args: JobId) -> dict:
        try:
            job, resume = jobs.get_job(args.job_id), jobs.need_resume()["content"]
        except jobs.JobError as e:
            raise ToolError(str(e))
        draft = write_doc(kind, job, resume)
        with connect() as conn:
            doc_id = save_doc(conn, kind, draft, args.job_id)
        invented = new_numbers(draft, resume, job["content"])
        return {
            "document_id": doc_id, "text": draft,
            "warnings": [f"Check the number {n}: it is not in your resume" for n in invented],
        }
    return write


def _list(_: NoArgs) -> list[dict]:
    return [{k: j[k] for k in ("id", "title", "company", "summary", "score")} for j in jobs.list_jobs()]


COMPARE = "Score saved jobs against the resume and rank them, with matched and missing skills."

TOOLS = [
    Tool("list_jobs", "List the saved jobs with their ids.", NoArgs, _list),
    Tool("compare_jobs", COMPARE, JobIds, compare_jobs),
    Tool("tailor_resume", "Write a version of the resume for one job.", JobId, _writer("resume")),
    Tool("draft_cover_letter", "Write a cover letter for one job.", JobId, _writer("cover_letter")),
]


def job_agent(history: list[dict]) -> AgentResult:
    return run_agent(INSTRUCTIONS, history, TOOLS)
