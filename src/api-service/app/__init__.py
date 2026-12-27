"""FastAPI application package and app factory."""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI

from .core.config import settings
from .core.database import dispose_database
from .core.middleware import setup_middleware
from .api import auth_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application resources for the lifetime of the API process."""
    yield
    await dispose_database()


def create_app() -> FastAPI:
    """Create and configure a FastAPI application instance."""
    app = FastAPI(
        title=settings.app_name,
        description="API for document ingestion, knowledge graph querying, and scheduling.",
        version="0.1.0",
        lifespan=lifespan,
    )

    setup_middleware(
        app,
        cors_origins=settings.cors_origin_list,
        debug=settings.debug,
    )

    # Register API routers
    app.include_router(auth_router)

    @app.get("/health", tags=["health"], summary="Service health check")
    async def health() -> dict[str, str]:
        """Return a lightweight liveness response."""
        return {"status": "ok"}

    return app
