"""Stage 4: from a goal to finished drafts, as two LangGraph graphs.

Application graph:  choose --> prepare (one per job, in parallel) --> summarise
Draft graph:        write --> review --> good enough? if not, back to write

Nothing is ever sent. The user reads each application and approves it.
"""
from concurrent.futures import ThreadPoolExecutor
from operator import add
from typing import Annotated, TypedDict

from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy, Send
from psycopg.types.json import Jsonb
from pydantic import Field

from app import jobs
from app.agent import ToolError, run_agent
from app.db import connect
from app.job_agent import compare_jobs
from app.job_docs import Kind, Review, review_doc, save_doc, write_doc
from app.llm import AIReplyError, complete, embed

MAX_APPLICATIONS = 3
MAX_REVISIONS = 2

# A model reply can be unusable once in a while: run the node again before giving up.
RETRY = RetryPolicy(max_attempts=2, retry_on=AIReplyError)

CHOOSE = f"""You choose which of the user's saved jobs to prepare applications for. Work on your own:
1. Search the saved jobs with search_saved_jobs. Try different words if the results don't fit the goal.
2. Rank the promising ones with compare_jobs.
3. Call choose_jobs once with the best for the goal: at most {MAX_APPLICATIONS}, or the number the user asked
   for if lower. Skip jobs that don't fit the goal or that miss most required skills. Fewer good
   ones are better. If none fit, don't call choose_jobs.
Then say in a few lines which jobs you chose or skipped, and why."""

SUMMARISE = """Write a short summary for a user whose job applications were just prepared: what was prepared and why,
what was skipped and why, and anything they must check, such as missing skills or open review problems.
Use only the information given. The drafts are not sent: the user approves them and applies.
Use plain text, no Markdown."""


def search_saved_jobs(query: str, limit: int = 10) -> list[dict]:
    """Saved jobs, closest in meaning first."""
    vector = embed([query])[0]
    with connect() as conn:
        return conn.execute(
            """SELECT id AS job_id, title, company, summary FROM jobs
               ORDER BY embedding <=> %s::vector LIMIT %s""",
            (vector, limit),
        ).fetchall()


# ---------- draft graph: write, review, revise ----------

class DraftState(TypedDict, total=False):
    kind: Kind
    job: dict
    resume: str
    draft: str
    review: Review
    revisions: int


def write_node(state: DraftState) -> DraftState:
    kind, job, resume = state["kind"], state["job"], state["resume"]
    if "draft" not in state:
        return {"draft": write_doc(kind, job, resume), "revisions": 0}
    review = state["review"]
    feedback = [f"Remove or correct: {c}" for c in review.unsupported_claims] + review.improvements
    draft = write_doc(kind, job, resume, previous=state["draft"], feedback=feedback)
    return {"draft": draft, "revisions": state["revisions"] + 1}


def review_node(state: DraftState) -> DraftState:
    return {"review": review_doc(state["kind"], state["draft"], state["job"], state["resume"])}


def good_enough(state: DraftState) -> str:
    return END if state["review"].approved or state["revisions"] >= MAX_REVISIONS else "write"


def build_draft_graph():
    graph = StateGraph(DraftState)
    graph.add_node("write", write_node, retry_policy=RETRY)
    graph.add_node("review", review_node, retry_policy=RETRY)
    graph.add_edge(START, "write")
    graph.add_edge("write", "review")
    graph.add_conditional_edges("review", good_enough, ["write", END])
    return graph.compile()


DRAFT_GRAPH = build_draft_graph()


def write_and_review(kind: Kind, job: dict, resume: str) -> tuple[str, Review, int]:
    """Draft, review, and revise until the review passes or the tries run out."""
    end = DRAFT_GRAPH.invoke({"kind": kind, "job": job, "resume": resume})
    return end["draft"], end["review"], end["revisions"]


# ---------- application graph ----------

class RunState(TypedDict, total=False):
    run_id: int
    goal: str
    chosen: list[int]
    reasons: str
    steps: list[dict]
    # Several prepare nodes finish at the same time. `add` joins their lists.
    prepared: Annotated[list[dict], add]
    summary: str


def choose_node(state: RunState) -> RunState:
    """An agent searches and ranks. It can only choose, not write anything."""
    chosen: list[int] = []

    @tool("search_saved_jobs")
    def search(query: Annotated[str, Field(description="The kind of job to look for")]) -> list[dict]:
        """Search the user's saved jobs by meaning."""
        return search_saved_jobs(query)

    @tool
    def choose_jobs(job_ids: Annotated[list[int], Field(min_length=1)]) -> dict:
        """Choose the jobs to prepare applications for."""
        ids = list(dict.fromkeys(job_ids))
        if len(ids) > MAX_APPLICATIONS:
            raise ToolError(f"The limit is {MAX_APPLICATIONS} applications per run.")
        for job_id in ids:
            try:
                job = jobs.get_job(job_id)
            except jobs.JobError as e:
                raise ToolError(str(e))
            if job["score"] is None:
                raise ToolError(f"Rank job {job_id} with compare_jobs first.")
        chosen[:] = ids
        return {"chosen": ids}

    message = {"role": "user", "content": f"Goal: {state['goal']}"}
    result = run_agent(CHOOSE, [message], [search, compare_jobs, choose_jobs])
    return {"chosen": chosen, "reasons": result.answer, "steps": result.steps}


def fan_out(state: RunState):
    """One prepare node per chosen job. With none, go straight to the summary."""
    return [Send("prepare", {"run_id": state["run_id"], "job_id": j}) for j in state["chosen"]] or "summarise"


def prepare_node(task: dict) -> RunState:
    job, resume = jobs.get_job(task["job_id"]), jobs.need_resume()["content"]
    kinds: list[Kind] = ["resume", "cover_letter"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda k: write_and_review(k, job, resume), kinds))
    reviews = {k: {**review.model_dump(), "revisions": n} for k, (_, review, n) in zip(kinds, results, strict=True)}
    status = "ready" if all(r["approved"] for r in reviews.values()) else "needs_attention"
    with connect() as conn:
        app_id = conn.execute(
            """INSERT INTO applications (run_id, job_id, score, status, reviews)
               VALUES (%s, %s, %s, %s, %s) RETURNING id""",
            (task["run_id"], job["id"], job["score"], status, Jsonb(reviews)),
        ).fetchone()["id"]
        for kind, (draft, _, _) in zip(kinds, results, strict=True):
            save_doc(conn, kind, draft, job["id"], app_id)
    missing = [s["skill"] for s in job["skills"] if not s["found"]]
    problems = [c for r in reviews.values() for c in r["unsupported_claims"]]
    return {"prepared": [{
        "title": job["title"], "company": job["company"], "score": job["score"],
        "status": status, "missing_skills": missing, "open_problems": problems,
    }]}


def summarise_node(state: RunState) -> RunState:
    if not state.get("prepared"):
        return {"summary": state["reasons"]}
    facts = f"Goal: {state['goal']}\nWhy these jobs: {state['reasons']}\nPrepared: {state['prepared']}"
    return {"summary": complete(SUMMARISE, facts)}


def build_run_graph():
    graph = StateGraph(RunState)
    graph.add_node("choose", choose_node, retry_policy=RETRY)
    graph.add_node("prepare", prepare_node)
    graph.add_node("summarise", summarise_node, retry_policy=RETRY)
    graph.add_edge(START, "choose")
    graph.add_conditional_edges("choose", fan_out, ["prepare", "summarise"])
    graph.add_edge("prepare", "summarise")
    graph.add_edge("summarise", END)
    return graph.compile()


RUN_GRAPH = build_run_graph()


def run_applications(goal: str) -> dict:
    jobs.need_resume()
    if not jobs.list_jobs():
        raise jobs.JobError("Add some job posts first. The agent only uses jobs you paste.")
    with connect() as conn:
        run_id = conn.execute("INSERT INTO application_runs (goal) VALUES (%s) RETURNING id", (goal,)).fetchone()["id"]
    end = RUN_GRAPH.invoke({"run_id": run_id, "goal": goal}, {"max_concurrency": MAX_APPLICATIONS})
    with connect() as conn:
        conn.execute(
            "UPDATE application_runs SET summary = %s, steps = %s WHERE id = %s",
            (end["summary"], Jsonb(end["steps"]), run_id),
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
