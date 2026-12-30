import pytest
from fakes import FakeOpenAI, calls, text, tool_outputs
from test_jobs import POST, RESUME, ai  # noqa: F401  (fixture)

from app import job_docs, llm

HELLO = {"messages": [{"role": "user", "content": "hi"}]}


@pytest.fixture
def job(client, ai):  # noqa: F811
    client.put("/api/job/resume", json={"content": RESUME})
    return client.post("/api/job/jobs", json={"content": POST}).json()["id"]


@pytest.fixture
def writer(monkeypatch):
    """Drafts and reviews played from lists. The last one repeats."""
    state = {"drafts": ["Good draft"], "reviews": [(True, [])], "feedback": []}

    def take(items):
        return items.pop(0) if len(items) > 1 else items[0]

    def complete(instructions, text):
        state["feedback"].append(text)
        return take(state["drafts"])

    def structured(instructions, text, shape):
        approved, claims = take(state["reviews"])
        return job_docs.Review(approved=approved, unsupported_claims=list(claims), improvements=[])

    monkeypatch.setattr(job_docs, "complete", complete)
    monkeypatch.setattr(job_docs, "structured", structured)
    return state


def play(monkeypatch, *script):
    fake = FakeOpenAI(*script)
    monkeypatch.setattr(llm, "client", fake)
    return fake


def test_agent_compares_and_saves_a_letter(client, monkeypatch, job, writer):
    writer["drafts"] = ["I cut costs by 40% at Acme."]
    fake = play(monkeypatch, calls(("compare_jobs", {"job_ids": [job, job]}), ("draft_cover_letter", {"job_id": job})), text("ok"))
    assert client.post("/api/job/agent", json=HELLO).json()["answer"] == "ok"
    ranked, letter = tool_outputs(fake.requests[1])
    assert len(ranked) == 1 and ranked[0]["score"] == 40 and ranked[0]["missing_required"] == ["Kubernetes"]
    assert "40" in letter["warnings"][0]
    assert [d["kind"] for d in client.get("/api/job/documents").json()] == ["cover_letter"]


def test_agent_is_told_about_unknown_jobs(client, monkeypatch, job, writer):
    fake = play(monkeypatch, calls(("tailor_resume", {"job_id": 999}), ("compare_jobs", {"job_ids": [999]})), text("ok"))
    client.post("/api/job/agent", json=HELLO)
    assert all("no saved job" in o["error"] for o in tool_outputs(fake.requests[1]))


@pytest.mark.parametrize("draft,expected", [("2 years", []), ("Saved 1,000 hours, 40%", ["1000", "40"]), ("no numbers", [])])
def test_new_numbers(draft, expected):
    assert job_docs.new_numbers(draft, RESUME) == expected


def test_code_overrules_a_reviewer_that_misses_a_number(writer):
    review = job_docs.review_doc("resume", "Grew sales 300%", {"content": "300 people work here"}, RESUME)
    assert review.approved is False and "300" in review.unsupported_claims[0]
