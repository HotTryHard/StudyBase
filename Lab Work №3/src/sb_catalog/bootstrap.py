import os
import secrets
from contextlib import asynccontextmanager
from fastapi import FastAPI
from sb_catalog.application.use_cases.submit_material import SubmitMaterialByUrl
from sb_catalog.domain.source_classifier import SourceClassifier
from sb_catalog.domain.url_normalizer import UrlNormalizer
from sb_catalog.entrypoints.http.error_handlers import register_error_handlers
from sb_catalog.entrypoints.http.router import router
from sb_catalog.infrastructure.clock import SystemClock, Uuid7Generator
from sb_catalog.infrastructure.db.repositories import SqlAlchemyUnitOfWork
from sb_catalog.infrastructure.db.session import DEFAULT_DATABASE_URL, create_database, init_db


def build_app(database_url: str | None = None, internal_token: str | None = None) -> FastAPI:
    engine, session_factory = create_database(database_url or os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL)

    @asynccontextmanager
    async def lifespan(app):
        try:
            await init_db(engine)
            yield
        finally:
            await engine.dispose()

    app = FastAPI(title="StudyBase Catalog", lifespan=lifespan)
    app.state.internal_token = internal_token or os.getenv("SB_INTERNAL_TOKEN") or secrets.token_urlsafe(32)
    app.state.engine, app.state.session_factory = engine, session_factory
    app.state.submit_material = SubmitMaterialByUrl(lambda: SqlAlchemyUnitOfWork(session_factory),
        UrlNormalizer(), SourceClassifier.default(), SystemClock(), Uuid7Generator())
    register_error_handlers(app)
    app.include_router(router)
    return app
