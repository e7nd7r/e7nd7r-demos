from fastapi import FastAPI

app = FastAPI()


@app.get("/health")
def health() -> dict[str, str]:
    """Tells the container's health check that the server is accepting requests."""
    return {"status": "ok"}
