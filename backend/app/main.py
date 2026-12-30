from fastapi import FastAPI
from dotenv import load_dotenv
load_dotenv()

app = FastAPI(title="Study & Job Helpers API")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
