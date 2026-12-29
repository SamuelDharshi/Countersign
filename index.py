"""Vercel entry point: serves the FastAPI app from apps/api/main.py (the same app the Dockerfile runs)."""
from apps.api.main import app  # noqa: F401
