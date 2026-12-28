import os

from fastapi import FastAPI
from .db import Base, engine
from . import models  # noqa: F401  # register tables on Base.metadata
from .routes import router as api_router

app = FastAPI(title="API Drift Sentinel", version="0.1.0")


@app.on_event("startup")
def on_startup():
    if os.getenv("SKIP_DB_INIT") == "1":
        return
    Base.metadata.create_all(bind=engine)


@app.get("/health")
def health():
    return {"status": "ok"}


app.include_router(api_router, prefix="/api/v1")

if os.getenv("DISABLE_SCHEDULER") != "1":
    from .scheduler import start_scheduler  # noqa: E402

    start_scheduler()
