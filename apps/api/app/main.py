from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import applications, health, runs, sources
from app.core.config import get_settings
from app.core.middleware import RequestIDMiddleware
from app.db.base import Base
from app.db.session import engine
from app.ui import router as ui_router
from app.utils.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)
app = FastAPI(title="RoleForge API", version="0.1.0")
if settings.database_url.startswith("sqlite"):
    Base.metadata.create_all(bind=engine)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.api_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestIDMiddleware)

app.include_router(health.router)
app.include_router(sources.router, prefix="/sources", tags=["sources"])
app.include_router(runs.router, prefix="/runs", tags=["runs"])
app.include_router(applications.router, prefix="/applications", tags=["applications"])
app.include_router(ui_router)
app.mount("/static", StaticFiles(directory=str(Path(__file__).resolve().parent / "static")), name="static")
