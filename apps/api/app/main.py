from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import get_settings
from .database import get_db
from .limits import BodySizeLimit
from .routes import chat, comparison, documents
from .services import generation, processing


@asynccontextmanager
async def lifespan(_app: FastAPI):
    processing.resume_unfinished()
    generation.mark_interrupted()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="ClauseLens API", lifespan=lifespan)
    # Middleware added later wraps the earlier ones, so CORS headers reach every reply.
    app.add_middleware(BodySizeLimit, max_bytes=(get_settings().max_upload_mb + 1) * 1024 * 1024)
    app.add_middleware(GZipMiddleware, minimum_size=2000)  # leaves event streams alone
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in get_settings().frontend_origin.split(",") if o.strip()],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Session-Token"],
        max_age=86400,  # one preflight a day instead of one per request
    )
    app.include_router(documents.router)
    app.include_router(chat.router)
    app.include_router(comparison.router)

    @app.get("/health")
    def health():
        # No database query: hosts call this constantly, which would stop it ever sleeping.
        return {"status": "ok"}

    @app.get("/health/db")
    def database_health(db: Session = Depends(get_db)):
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    return app


app = create_app()
