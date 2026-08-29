"""MCP-сервер Research & Report MAS (Варіант 2).

Призначення:
    Зовнішній шар доступу до пошуку, бази знань, перевірки фактів
    і збереження аналітичних звітів. Бізнес-логіка винесена в чисті
    функції *_payload — щоб pytest працював без transport-рівня MCP.

Tools:
    search_web, read_document, check_facts, save_report (ризиковий → HITL)

Resource:
    research://info

Запуск:
    python mcp_server.py
    npx @modelcontextprotocol/inspector python mcp_server.py
"""
from __future__ import annotations

import json
import re
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

warnings.filterwarnings("ignore", module="pydantic_settings")

mcp = FastMCP(
    name="research_server",
    instructions=(
        "Сервер для дослідницького pipeline. "
        "Надає пошук, документи бази знань, перевірку фактів і збереження звітів."
    ),
    log_level="WARNING",
)

# Каталог для збережених звітів (save_report)
REPORTS_DIR = Path(__file__).resolve().parent / "reports"
REPORTS_DIR.mkdir(exist_ok=True)

# ── База знань (mock documents) ───────────────────────────────────────────────
# Контент орієнтований на демо-запит: ринок AI-агентів 2026, топ-фреймворки.

DOCUMENTS: dict[str, dict[str, Any]] = {
    "DOC-LANGGRAPH": {
        "title": "LangGraph: stateful multi-agent workflows",
        "topic": "framework",
        "year": 2026,
        "author_email": "docs@langchain.dev",  # PII — не віддаємо назовні
        "summary": (
            "LangGraph (LangChain) — графова оркестрація агентів зі shared state, "
            "checkpointer і native human-in-the-loop (interrupt). Найкращий вибір, "
            "коли потрібен явний контроль маршрутів, persistence і debugging. "
            "У 2025–2026 став де-факто стандартом для production MAS у Python."
        ),
        "keywords": ["langgraph", "langchain", "supervisor", "hitl", "stategraph"],
    },
    "DOC-CREWAI": {
        "title": "CrewAI: role-based hierarchical crews",
        "topic": "framework",
        "year": 2026,
        "author_email": "hello@crewai.com",
        "summary": (
            "CrewAI будує команди навколо Agent, Task, Crew і Process. "
            "Hierarchical mode з manager_agent зручний для швидкого прототипу "
            "дослідницьких і контентних pipeline. Менше явного контролю графа, "
            "більше декларативних ролей. Популярний у стартапах і PoC."
        ),
        "keywords": ["crewai", "hierarchical", "manager", "roles", "tasks"],
    },
    "DOC-AUTOGEN": {
        "title": "AutoGen / AG2: multi-agent conversation",
        "topic": "framework",
        "year": 2026,
        "author_email": "autogen@microsoft.com",
        "summary": (
            "AutoGen (спільнота AG2) фокусується на розмовній координації агентів, "
            "group chat і tool use. Сильний у дослідницьких діалогах і code-gen, "
            "слабший у формальному HITL/state persistence порівняно з LangGraph."
        ),
        "keywords": ["autogen", "ag2", "groupchat", "conversation"],
    },
    "DOC-ADK": {
        "title": "Google ADK: agents with McpToolset",
        "topic": "framework",
        "year": 2026,
        "author_email": "adk-support@google.com",
        "summary": (
            "Google Agent Development Kit (ADK) пропонує LlmAgent і нативну "
            "інтеграцію MCP через McpToolset. Зручний у Google Cloud / Gemini "
            "екосистемі. Добре підходить як клієнт до спільного MCP-сервера."
        ),
        "keywords": ["adk", "google", "mcptoolset", "gemini"],
    },
    "DOC-OPENAI-AGENTS": {
        "title": "OpenAI Agents SDK",
        "topic": "framework",
        "year": 2026,
        "author_email": "agents@openai.com",
        "summary": (
            "OpenAI Agents SDK дає легкий шар агентів, handoffs і guardrails "
            "поверх Responses API. Сильний DX і tracing у платформі OpenAI; "
            "менше незалежності від вендора, ніж у відкритих фреймворках."
        ),
        "keywords": ["openai", "agents sdk", "handoffs", "guardrails"],
    },
    "DOC-TRENDS-2026": {
        "title": "AI agent market trends 2026",
        "topic": "market",
        "year": 2026,
        "author_email": "research@analyst.example",
        "summary": (
            "Ключові тренди 2026: (1) protocolization — MCP/A2A як стандарт "
            "інтеграції; (2) security hardening — OWASP Agentic Top 10, HITL "
            "для ризикових tools; (3) observability — tracing як must-have; "
            "(4) supervisor vs swarm — ієрархія для research/support, swarm "
            "для exploration; (5) evaluation — deepeval / trajectory metrics."
        ),
        "keywords": ["trends", "mcp", "a2a", "security", "observability", "2026"],
    },
    "DOC-MCP-SECURITY": {
        "title": "MCP security considerations for research pipelines",
        "topic": "security",
        "year": 2026,
        "author_email": "sec@cic.example",
        "summary": (
            "MCP не гарантує identity binding tool→provider. Для research MAS "
            "рекомендовано: allowlist tools per agent, не давати researcher "
            "доступ до save/write tools, HITL перед публікацією звіту, "
            "PII redaction на output і на рівні сервера документів."
        ),
        "keywords": ["mcp", "security", "allowlist", "hitl", "pii"],
    },
}

# Відомі факти для mock check_facts (ключові фрази → вердикт)
KNOWN_FACTS: dict[str, dict[str, Any]] = {
    "langgraph": {
        "verdict": "supported",
        "confidence": 0.92,
        "note": "LangGraph широко використовується для stateful MAS у 2025–2026.",
    },
    "crewai": {
        "verdict": "supported",
        "confidence": 0.88,
        "note": "CrewAI популярний для role-based hierarchical crews.",
    },
    "mcp": {
        "verdict": "supported",
        "confidence": 0.95,
        "note": "Model Context Protocol (Anthropic) — стандарт tool/resource інтеграції.",
    },
    "a2a": {
        "verdict": "supported",
        "confidence": 0.85,
        "note": "Agent2Agent (Google) — протокол між агентами з Agent Cards.",
    },
}


# ── Бізнес-логіка (чисті функції для тестів) ───────────────────────────────────

def search_web_payload(query: str) -> list[dict[str, Any]]:
    """Mock-пошук: повертає релевантні «результати» з бази документів."""
    q = query.lower().strip()
    if not q:
        return [{"error": "Порожній пошуковий запит."}]

    results: list[dict[str, Any]] = []
    for doc_id, doc in DOCUMENTS.items():
        hay = " ".join(
            [doc["title"], doc["summary"], " ".join(doc.get("keywords", []))]
        ).lower()
        if any(word in hay for word in q.split() if len(word) > 2) or q in hay:
            results.append({
                "title": doc["title"],
                "snippet": doc["summary"][:220] + ("…" if len(doc["summary"]) > 220 else ""),
                "doc_id": doc_id,
                "source": "mock_web",
            })

    if not results:
        return [{
            "title": f"Result for {query}",
            "snippet": "Mock data: релевантних документів у локальній базі не знайдено.",
            "doc_id": None,
            "source": "mock_web",
        }]
    return results


def read_document_payload(doc_id: str) -> dict[str, Any]:
    """Читає документ з бази знань. author_email (PII) не повертається."""
    doc = DOCUMENTS.get(doc_id)
    if not doc:
        return {"error": f"Документ {doc_id} не знайдено. Перевірте doc_id."}

    safe = {k: v for k, v in doc.items() if k != "author_email"}
    return {"doc_id": doc_id, **safe}


def check_facts_payload(statement: str) -> dict[str, Any]:
    """Mock-перевірка фактів за ключовими словами у statement."""
    text = statement.lower().strip()
    if not text or len(text) < 5:
        return {"error": "Твердження має містити щонайменше 5 символів."}

    matches: list[dict[str, Any]] = []
    for key, fact in KNOWN_FACTS.items():
        if key in text:
            matches.append({"keyword": key, **fact})

    if matches:
        # Беремо найвищу confidence
        best = max(matches, key=lambda m: m["confidence"])
        return {
            "statement": statement.strip(),
            "verdict": best["verdict"],
            "confidence": best["confidence"],
            "matches": matches,
            "note": best["note"],
        }

    return {
        "statement": statement.strip(),
        "verdict": "insufficient_evidence",
        "confidence": 0.3,
        "matches": [],
        "note": "У mock-базі фактів немає підтвердження. Потрібне додаткове дослідження.",
    }


def save_report_payload(title: str, content: str) -> dict[str, Any]:
    """Зберігає звіт у файл. Ризикова операція (HITL на рівні агента).

    Правила на рівні сервера:
        - title і content обов'язкові;
        - content щонайменше 100 символів (чернетка звіту);
        - небезпечні символи в імені файлу санітизуються.
    """
    if not title or not title.strip():
        return {"error": "Заголовок звіту обов'язковий."}
    if not content or len(content.strip()) < 100:
        return {
            "error": (
                "Текст звіту занадто короткий "
                f"({len(content.strip()) if content else 0} символів). Мінімум 100."
            )
        }

    safe_name = re.sub(r"[^\w\-]+", "_", title.strip(), flags=re.UNICODE)[:80]
    if not safe_name:
        safe_name = "report"
    stamp = datetime.now(tz=timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"{safe_name}_{stamp}.md"
    path = REPORTS_DIR / filename

    body = (
        f"# {title.strip()}\n\n"
        f"_Saved: {datetime.now(tz=timezone.utc).isoformat()}_\n\n"
        f"{content.strip()}\n"
    )
    path.write_text(body, encoding="utf-8")

    return {
        "saved": True,
        "title": title.strip(),
        "chars": len(content.strip()),
        "path": str(path),
        "filename": filename,
    }


# ── MCP tools ─────────────────────────────────────────────────────────────────

@mcp.tool()
def search_web(query: str) -> str:
    """Пошук інформації у вебі (mock для демо).

    Args:
        query: Пошуковий запит, наприклад "AI agent frameworks 2026".
    """
    return json.dumps(search_web_payload(query), ensure_ascii=False, indent=2)


@mcp.tool()
def read_document(doc_id: str) -> str:
    """Прочитати документ з бази знань за ID.

    Args:
        doc_id: Ідентифікатор документа, наприклад DOC-LANGGRAPH.
    """
    return json.dumps(read_document_payload(doc_id), ensure_ascii=False, indent=2)


@mcp.tool()
def check_facts(statement: str) -> str:
    """Перевірити фактичність твердження (mock).

    Args:
        statement: Твердження для перевірки.
    """
    return json.dumps(check_facts_payload(statement), ensure_ascii=False, indent=2)


@mcp.tool()
def save_report(title: str, content: str) -> str:
    """Зберегти фінальний аналітичний звіт у файл.

    Увага: ризикова операція. У MAS має поєднуватися з human-in-the-loop.

    Args:
        title: Заголовок звіту.
        content: Повний текст звіту (рекомендовано 500+ слів для демо).
    """
    return json.dumps(save_report_payload(title, content), ensure_ascii=False, indent=2)


# ── MCP resource ──────────────────────────────────────────────────────────────

@mcp.resource("research://info")
def research_info() -> str:
    """Метаінформація про research-сервер: документи і topics."""
    topics = sorted({d["topic"] for d in DOCUMENTS.values()})
    return (
        f"Research & Report MCP Server\n"
        f"Documents: {len(DOCUMENTS)}\n"
        f"Topics: {', '.join(topics)}\n"
        f"Reports dir: {REPORTS_DIR}\n"
        f"Last updated: {datetime.now(tz=timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
