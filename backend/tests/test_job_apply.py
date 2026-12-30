import pytest
from conftest import fake_embed
from fakes import calls, text, tool_outputs
from test_job_agent import job, play, writer  # noqa: F401  (fixtures)
from test_jobs import POST, RESUME, ai  # noqa: F401  (fixture)

from app import job_apply


@pytest.fixture(autouse=True)
def fake_search(monkeypatch):
    monkeypatch.setattr(job_apply, "embed", fake_embed)


def test_bad_draft_is_revised_with_feedback(writer):  # noqa: F811
    writer["reviews"] = [(False, ["Led a team"]), (True, [])]
    draft, review, revisions = job_apply.write_and_review("resume", {"content": POST}, RESUME)
    assert review.approved and revisions == 1 and "Led a team" in writer["feedback"][1]


def test_revising_stops(writer):  # noqa: F811
    writer["reviews"] = [(False, ["x"])]
    _, review, revisions = job_apply.write_and_review("resume", {"content": POST}, RESUME)
    assert not review.approved and revisions == job_apply.MAX_REVISIONS


def test_full_run_then_human_approval(client, monkeypatch, job, writer):  # noqa: F811
    fake = play(
        monkeypatch, calls(("search_saved_jobs", {"query": "python"})),
        calls(("prepare_application", {"job_id": job})),  # not ranked yet: refused
        calls(("rank_jobs", {"job_ids": [job]})),
        calls(("prepare_application", {"job_id": job})), calls(("prepare_application", {"job_id": job})), text("Prepared 1"),
    )
    run = client.post("/api/job/runs", json={"goal": "Python jobs"}).json()
    assert run["summary"] == "Prepared 1"
    outputs = tool_outputs(fake.requests[-1])
    assert "Rank this job" in outputs[1]["error"] and "already" in outputs[4]["error"]
    [application] = run["applications"]
    assert application["status"] == "ready" and [d["kind"] for d in application["documents"]] == ["resume", "cover_letter"]
    assert client.get("/api/job/documents").json() == []
    assert client.post(f"/api/job/applications/{application['id']}/approve").json()["applications"][0]["status"] == "approved"


def test_unfixable_application_needs_attention(client, monkeypatch, job, writer):  # noqa: F811
    writer["reviews"] = [(False, ["Led a team"])]
    play(monkeypatch, calls(("rank_jobs", {"job_ids": [job]})), calls(("prepare_application", {"job_id": job})), text("check it"))
    assert client.post("/api/job/runs", json={"goal": "Python jobs"}).json()["applications"][0]["status"] == "needs_attention"


def test_run_needs_resume_and_jobs(client):
    assert "resume" in client.post("/api/job/runs", json={"goal": "Any job"}).json()["detail"]
    client.put("/api/job/resume", json={"content": RESUME})
    assert "job posts" in client.post("/api/job/runs", json={"goal": "Any job"}).json()["detail"]
