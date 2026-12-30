import pytest
from conftest import fake_embed

from app import jobs

RESUME = "Mani Example. Built REST APIs with Python and\nFastAPI at Acme for 2 years. Used Postgres daily."
POST = "Back end developer at Globex. Must have Python and Kubernetes. Docker is a plus."


@pytest.fixture
def ai(monkeypatch):
    """Extraction and checking replies; tests may change them."""
    replies = {
        jobs.JobInfo: jobs.JobInfo(is_job_post=True, title="Back end developer", company="Globex", summary="APIs.",
                                   required_skills=["Python", "Kubernetes", "python"], nice_skills=["Docker", "Python"]),
        jobs.SkillChecks: jobs.SkillChecks(checks=[
            {"skill": "Python", "evidence": "REST APIs with Python and FastAPI"},  # crosses a line break
            {"skill": "Kubernetes", "evidence": "ran Kubernetes clusters"},  # invented
        ]),
    }
    count = {"n": 0}

    def fake(instructions, text, shape):
        count["n"] += 1
        return replies[shape]

    monkeypatch.setattr(jobs, "structured", fake)
    monkeypatch.setattr(jobs, "embed", fake_embed)
    replies["count"] = count
    return replies


def test_job_is_saved_once_without_duplicate_skills(client, ai):
    job = client.post("/api/job/jobs", json={"content": POST}).json()
    assert job["required_skills"] == ["Python", "Kubernetes"] and job["nice_skills"] == ["Docker"]
    assert client.post("/api/job/jobs", json={"content": POST + "  "}).json()["id"] == job["id"]
    assert ai["count"]["n"] == 1


def test_text_that_is_not_a_job_is_refused(client, ai):
    ai[jobs.JobInfo].is_job_post = False
    assert client.post("/api/job/jobs", json={"content": POST}).status_code == 400
    assert client.get("/api/job/jobs").json() == []


def test_match_ignores_invented_evidence_and_is_reused(client, ai):
    job = client.post("/api/job/jobs", json={"content": POST}).json()
    assert client.post(f"/api/job/jobs/{job['id']}/match").status_code == 400  # no resume yet
    client.put("/api/job/resume", json={"content": RESUME})
    m = client.post(f"/api/job/jobs/{job['id']}/match").json()
    assert m["score"] == 40  # Python 2 of a possible 2 + 2 + 1
    assert [s["found"] for s in m["skills"]] == [True, False, False]
    calls = ai["count"]["n"]
    client.post(f"/api/job/jobs/{job['id']}/match")
    assert ai["count"]["n"] == calls
    client.put("/api/job/resume", json={"content": RESUME + " Kubernetes."})
    assert client.get(f"/api/job/jobs/{job['id']}").json()["score"] is None  # a new resume needs a new score


@pytest.mark.parametrize("quote,expected", [
    ("Postgres daily", True), ("postgres DAILY.", True), ("", False), ("...", False), ("Post", False), ("MySQL", False),
])
def test_is_quoted(quote, expected):
    assert jobs.is_quoted(quote, RESUME) is expected


def test_unknown_job(client):
    assert client.get("/api/job/jobs/9").status_code == 400
    assert client.delete("/api/job/jobs/9").status_code == 400
