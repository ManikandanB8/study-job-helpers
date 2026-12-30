"""Stage 4: from a goal to finished drafts: search, rank, tailor, self-review, revise.

Nothing is ever sent. The user reads each application and approves it.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from app import jobs
from app.agent import Tool, ToolError, run_agent
from app.db import connect
from app.job_agent import COMPARE, JobId, JobIds, compare_jobs
from app.job_docs import Kind, Review, review_doc, save_doc, write_doc
from app.llm import embed

MAX_APPLICATIONS = 3
MAX_REVISIONS = 2

INSTRUCTIONS = f"""You prepare job applications from the user's saved jobs and resume. Work on your own:
1. Search the saved jobs with search_saved_jobs. Try different words if the results don't fit the goal.
2. Rank the promising ones with rank_jobs.
3. Choose the best for the goal: at most {MAX_APPLICATIONS}, or the number the user asked for if lower.
   Skip jobs that don't fit the goal or that miss most required skills. Fewer good ones are better.
4. Call prepare_application for each one you chose. It writes a resume and a cover letter, reviews
   them and revises them.
Finish with a short summary: what you prepared and why, what you skipped and why, and anything
the user must check. Nothing is sent: the user approves and applies. Use plain text, no Markdown."""


class SearchArgs(BaseModel):
    query: str = Field(description="The kind of job to look for")


def search_saved_jobs(query: str, limit: int = 10) -> list[dict]:
    """Saved jobs, closest in meaning first."""
    vector = embed([query])[0]
    with connect() as conn:
        return conn.execute(
            """SELECT id AS job_id, title, company, summary FROM jobs
               ORDER BY embedding <=> %s::vector LIMIT %s""",
            (vector, limit),
        ).fetchall()


def write_and_review(kind: Kind, job: dict, resume: str) -> tuple[str, Review, int]:
    """Draft, review, and revise until the review passes or the tries run out."""
    draft = write_doc(kind, job, resume)
    review = review_doc(kind, draft, job, resume)
    revisions = 0
    while not review.approved and revisions < MAX_REVISIONS:
        feedback = [f"Remove or correct: {c}" for c in review.unsupported_claims] + review.improvements
        draft = write_doc(kind, job, resume, previous=draft, feedback=feedback)
        review = review_doc(kind, draft, job, resume)
        revisions += 1
    return draft, review, revisions


def prepare_application(run_id: int, job_id: int) -> dict:
    job, resume = jobs.get_job(job_id), jobs.need_resume()["content"]
    kinds: list[Kind] = ["resume", "cover_letter"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda k: write_and_review(k, job, resume), kinds))
    reviews = {k: {**review.model_dump(), "revisions": n} for k, (_, review, n) in zip(kinds, results, strict=True)}
    status = "ready" if all(r["approved"] for r in reviews.values()) else "needs_attention"
    with connect() as conn:
        app_id = conn.execute(
            """INSERT INTO applications (run_id, job_id, score, status, reviews)
               VALUES (%s, %s, %s, %s, %s) RETURNING id""",
            (run_id, job_id, job["score"], status, Jsonb(reviews)),
        ).fetchone()["id"]
        for kind, (draft, _, _) in zip(kinds, results, strict=True):
            save_doc(conn, kind, draft, job_id, app_id)
    return {"application_id": app_id, "status": status, "reviews": reviews}


def run_applications(goal: str) -> dict:
    jobs.need_resume()
    if not jobs.list_jobs():
        raise jobs.JobError("Add some job posts first. The agent only uses jobs you paste.")
    with connect() as conn:
        run_id = conn.execute("INSERT INTO application_runs (goal) VALUES (%s) RETURNING id", (goal,)).fetchone()["id"]

    started: set[int] = set()
    lock = Lock()  # the agent may ask for several applications at the same time

    def prepare(args: JobId) -> dict:
        try:
            job = jobs.get_job(args.job_id)
        except jobs.JobError as e:
            raise ToolError(str(e))
        if job["score"] is None:
            raise ToolError("Rank this job with rank_jobs first.")
        with lock:
            if args.job_id in started:
                raise ToolError("This application is already prepared.")
            if len(started) >= MAX_APPLICATIONS:
                raise ToolError(f"The limit is {MAX_APPLICATIONS} applications per run.")
            started.add(args.job_id)
        return prepare_application(run_id, args.job_id)

    result = run_agent(
        INSTRUCTIONS,
        [{"role": "user", "content": f"Goal: {goal}"}],
        [
            Tool("search_saved_jobs", "Search the user's saved jobs by meaning.", SearchArgs,
                 lambda a: search_saved_jobs(a.query)),
            Tool("rank_jobs", COMPARE, JobIds, compare_jobs),
            Tool("prepare_application", "Write, review and save the application for one ranked job.", JobId, prepare),
        ],
    )
    with connect() as conn:
        conn.execute(
            "UPDATE application_runs SET summary = %s, steps = %s WHERE id = %s",
            (result.answer, Jsonb(result.steps), run_id),
        )
    return get_run(run_id)


def list_runs() -> list[dict]:
    with connect() as conn:
        return conn.execute(
            """SELECT r.id, r.goal, count(a.id) AS applications
               FROM application_runs r LEFT JOIN applications a ON a.run_id = r.id
               GROUP BY r.id ORDER BY r.id DESC"""
        ).fetchall()


def get_run(run_id: int) -> dict:
    with connect() as conn:
        run = conn.execute("SELECT * FROM application_runs WHERE id = %s", (run_id,)).fetchone()
        if run is None:
            raise jobs.JobError("Run not found")
        run["applications"] = conn.execute(
            """SELECT a.id, a.score, a.status, a.reviews, j.title, j.company
               FROM applications a JOIN jobs j ON j.id = a.job_id
               WHERE a.run_id = %s ORDER BY a.score DESC, a.id""",
            (run_id,),
        ).fetchall()
        for application in run["applications"]:
            application["documents"] = conn.execute(
                "SELECT id, kind, content FROM documents WHERE application_id = %s ORDER BY kind DESC",
                (application["id"],),
            ).fetchall()
    return run


def approve(application_id: int) -> dict:
    """The human step. It only marks the application, it doesn't send anything."""
    with connect() as conn:
        row = conn.execute(
            "UPDATE applications SET status = 'approved' WHERE id = %s RETURNING run_id", (application_id,)
        ).fetchone()
    if row is None:
        raise jobs.JobError("Application not found")
    return get_run(row["run_id"])
