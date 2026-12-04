from __future__ import annotations

from fastapi import FastAPI

from app.api.taxonomy import router as taxonomy_router

app = FastAPI(title="Taxonomy Service", version="1.0.0")
app.include_router(taxonomy_router)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}