from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import get_settings
from .database import get_db
from .routes import chat, comparison, documents
from .services import generation, processing


@asynccontextmanager
async def lifespan(_app: FastAPI):
    processing.resume_unfinished()
    generation.mark_interrupted()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="ClauseLens API", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in get_settings().frontend_origin.split(",") if o.strip()],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "X-Session-Token"],
    )
    app.include_router(documents.router)
    app.include_router(chat.router)
    app.include_router(comparison.router)

    @app.get("/health")
    def health(db: Session = Depends(get_db)):
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    return app


app = create_app()
