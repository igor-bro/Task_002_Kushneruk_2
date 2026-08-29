"""Unit tests для бізнес-логіки MCP-сервера Research & Report.

Бізнес-логіка (*_payload) тестується як звичайний Python — без LLM.
Один async-тест перевіряє transport-рівень MCP (stdio).

Запуск:
    pytest test_mcp_server.py -v
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mcp_server import (
    REPORTS_DIR,
    check_facts_payload,
    read_document_payload,
    save_report_payload,
    search_web_payload,
)

# ── search_web ────────────────────────────────────────────────────────────────

def test_search_web_finds_langgraph():
    """Пошук за ключовим словом повертає релевантні результати."""
    results = search_web_payload("LangGraph stateful")
    assert len(results) >= 1
    assert any(r.get("doc_id") == "DOC-LANGGRAPH" for r in results)


def test_search_web_empty_query():
    """Порожній запит має повертати помилку."""
    data = search_web_payload("   ")
    assert "error" in data[0]


def test_search_web_unknown_still_returns_mock():
    """Навіть без збігів mock повертає структуру результату."""
    data = search_web_payload("xyznonexistent999")
    assert data[0]["source"] == "mock_web"
    assert data[0]["doc_id"] is None


# ── read_document ─────────────────────────────────────────────────────────────

def test_read_document_existing():
    """Існуючий документ повертає title і summary."""
    data = read_document_payload("DOC-CREWAI")
    assert "CrewAI" in data["title"]
    assert "summary" in data


def test_read_document_hides_pii():
    """author_email не повинен потрапляти у відповідь."""
    data = read_document_payload("DOC-LANGGRAPH")
    assert "author_email" not in data


def test_read_document_not_found():
    """Неіснуючий doc_id → error."""
    data = read_document_payload("DOC-MISSING")
    assert "error" in data


# ── check_facts ───────────────────────────────────────────────────────────────

def test_check_facts_supported():
    """Відоме ключове слово дає verdict supported."""
    data = check_facts_payload("MCP is widely used in agent stacks")
    assert data["verdict"] == "supported"
    assert data["confidence"] >= 0.8


def test_check_facts_insufficient():
    """Невідоме твердження → insufficient_evidence."""
    data = check_facts_payload("Completely unknown claim about widgets")
    assert data["verdict"] == "insufficient_evidence"


def test_check_facts_too_short():
    """Коротке твердження відхиляється."""
    data = check_facts_payload("hi")
    assert "error" in data


# ── save_report ───────────────────────────────────────────────────────────────

def test_save_report_success(tmp_path, monkeypatch):
    """Валідний звіт зберігається у файл."""
    monkeypatch.setattr("mcp_server.REPORTS_DIR", tmp_path)
    content = "A" * 150
    data = save_report_payload("Market Analysis 2026", content)
    assert data["saved"] is True
    assert data["chars"] == 150
    assert (tmp_path / data["filename"]).exists()


def test_save_report_short_content():
    """Занадто короткий content → error."""
    data = save_report_payload("Short", "too short")
    assert "error" in data


def test_save_report_empty_title():
    """Порожній title → error."""
    data = save_report_payload("  ", "x" * 150)
    assert "error" in data


# ── Транспортний рівень MCP ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_server_speaks_mcp():
    """Сервер піднімається, оголошує 4 tools і виконує call_tool."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["mcp_server.py"],
        cwd=str(Path(__file__).resolve().parent),
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()

        names = {t.name for t in (await session.list_tools()).tools}
        assert names == {
            "search_web",
            "read_document",
            "check_facts",
            "save_report",
        }

        result = await session.call_tool(
            "read_document",
            {"doc_id": "DOC-TRENDS-2026"},
        )
        payload = json.loads(result.content[0].text)
        assert payload["topic"] == "market"
        assert "author_email" not in payload
