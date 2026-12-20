from fastapi import FastAPI

app = FastAPI(title="Tilt")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
