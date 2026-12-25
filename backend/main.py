from fastapi import FastAPI

from backend.webhooks import router

app = FastAPI(title="SocialFlow AI", version="0.1.0")
app.include_router(router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
