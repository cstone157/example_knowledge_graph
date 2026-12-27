"""FastAPI application entrypoint for the API service."""

from . import create_app

app = create_app()


if __name__ == "__main__":
    import uvicorn

    from .core.config import settings

    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
    )
