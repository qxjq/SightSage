"""Expose the FastAPI app when uvicorn is launched from the repo root."""

from backend.app.main import app

__all__ = ["app"]
