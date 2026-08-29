"""Мінімальна обгортка над LangSmith REST для посилання на trace.

Повний звіт вартості — опційно; для практичної достатньо URL + run_id.
"""
from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv(".env")

TRACING = os.getenv("LANGSMITH_TRACING", "").lower() in {"1", "true", "yes"}
UI = "https://smith.langchain.com"
KEY = os.getenv("LANGSMITH_API_KEY", "")
PROJECT = os.getenv("LANGSMITH_PROJECT", "task-002-research-mas")


def trace_url(run_id) -> str | None:
    """Пряме посилання на run у LangSmith UI (якщо tracing увімкнено)."""
    if not (TRACING and KEY):
        return None
    return f"{UI}/o/default/projects/p/default/r/{run_id}"


def status_line() -> str:
    if not TRACING:
        return "LangSmith tracing: OFF"
    if not KEY:
        return "LangSmith tracing: ON, але LANGSMITH_API_KEY відсутній"
    return f"LangSmith tracing: ON (project={PROJECT})"
