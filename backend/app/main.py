from fastapi import FastAPI

app = FastAPI(title="Study & Job Helpers API")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
