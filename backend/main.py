from fastapi import FastAPI

from backend.webhooks import router
from backend.operator_api import router as operator_router

app = FastAPI(title="SocialFlow AI", version="0.1.0")
app.include_router(router)
app.include_router(operator_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
