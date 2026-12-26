"""FastAPI application package and app factory."""

from fastapi import FastAPI

from .core.config import settings
from .core.middleware import setup_middleware


def create_app() -> FastAPI:
    """Create and configure a FastAPI application instance."""
    app = FastAPI(
        title=settings.app_name,
        description="API for document ingestion, knowledge graph querying, and scheduling.",
        version="0.1.0",
    )

    setup_middleware(
        app,
        cors_origins=settings.cors_origin_list,
        debug=settings.debug,
    )
    return app
