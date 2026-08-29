"""Реалізація Research & Report MAS у CrewAI (Варіант 2).

Патерн: hierarchical crew з manager_agent (supervisor).
Той самий кейс, що в mas_langgraph.py — для порівняльної таблиці.

Важливо (CrewAI):
    * Process.hierarchical вимагає manager_agent;
    * менеджер НЕ повинен мати business-tools (лише делегування);
    * allow_delegation=True тільки у manager.

Tools на цьому кроці — обгортки над *_payload з mcp_server
(без окремого stdio-процесу). Повна MCP-інтеграція — кроки 6–7.

Запуск:
    python mas_crewai.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from crewai import Agent, Crew, LLM, Process, Task
from crewai.tools import tool
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

from mcp_server import (  # noqa: E402
    check_facts_payload,
    read_document_payload,
    search_web_payload,
)

DEMO_QUERY = (
    "Дослідити стан ринку AI-агентів у 2026 році: знайти топ-5 фреймворків, "
    "проаналізувати тренди, написати звіт 500+ слів."
)


def make_crew_llm() -> LLM:
    """LLM для CrewAI (LiteLLM-префікси / OpenAI-сумісні шлюзи)."""
    # Mistral через OpenAI-compatible endpoint (без окремого litellm).
    if os.getenv("MISTRAL_API_KEY"):
        return LLM(
            model=f"openai/{os.getenv('MISTRAL_MODEL', 'mistral-small-latest')}",
            base_url="https://api.mistral.ai/v1",
            api_key=os.environ["MISTRAL_API_KEY"],
            temperature=0.2,
        )
    if os.getenv("GOOGLE_API_KEY"):
        return LLM(
            model=f"gemini/{os.getenv('GEMINI_MODEL', 'gemini-2.5-flash')}",
            temperature=0.2,
        )
    return LLM(
        model=f"openai/{os.environ['LLM_MODEL']}",
        base_url=os.environ.get("OPENAI_BASE_URL"),
        api_key=os.environ["OPENAI_API_KEY"],
        temperature=0.2,
    )


# ── Tools (allowlist застосований на рівні Agent.tools) ───────────────────────

@tool("search_web")
def search_web_tool(query: str) -> str:
    """Пошук інформації (mock MCP search_web)."""
    return json.dumps(search_web_payload(query), ensure_ascii=False)


@tool("read_document")
def read_document_tool(doc_id: str) -> str:
    """Читання документа з бази знань (mock MCP read_document)."""
    return json.dumps(read_document_payload(doc_id), ensure_ascii=False)


@tool("check_facts")
def check_facts_tool(statement: str) -> str:
    """Перевірка фактів (mock MCP check_facts)."""
    return json.dumps(check_facts_payload(statement), ensure_ascii=False)


def build_crew() -> Crew:
    """Збирає hierarchical crew: supervisor + 3 спеціалісти."""
    llm = make_crew_llm()

    # Manager без business-tools — вимога CrewAI hierarchical
    supervisor = Agent(
        role="Research Pipeline Supervisor",
        goal=(
            "Скоординувати дослідницький pipeline: спочатку збір даних, "
            "потім аналіз, потім написання звіту. Делегувати правильному спеціалісту."
        ),
        backstory=(
            "Ти координатор аналітичного дослідження технологій. "
            "Не пишеш звіт сам і не зберігаєш файли — лише делегуєш і контролюєш якість етапів."
        ),
        llm=llm,
        allow_delegation=True,
        verbose=True,
    )

    researcher = Agent(
        role="Technology Researcher",
        goal="Зібрати факти про фреймворки AI-агентів і тренди ринку 2026",
        backstory=(
            "Ти дослідник. Використовуй search_web і read_document. "
            "Не зберігаєш звіти (немає доступу до save_report)."
        ),
        llm=llm,
        tools=[search_web_tool, read_document_tool],
        allow_delegation=False,
        verbose=True,
    )

    analyst = Agent(
        role="Market Analyst",
        goal="Проаналізувати зібрані дані, виділити топ-5 фреймворків і тренди",
        backstory=(
            "Ти аналітик. Перевіряй ключові твердження через check_facts, "
            "формулюй висновки для writer."
        ),
        llm=llm,
        tools=[check_facts_tool, read_document_tool],
        allow_delegation=False,
        verbose=True,
    )

    writer = Agent(
        role="Report Writer",
        goal="Написати структурований аналітичний звіт українською на 500+ слів",
        backstory=(
            "Ти технічний письменник. Пишеш зв'язний звіт на основі аналізу. "
            "На цьому кроці лише формуєш текст звіту (збереження файлу — HITL окремо)."
        ),
        llm=llm,
        tools=[check_facts_tool, read_document_tool],
        allow_delegation=False,
        verbose=True,
    )

    # У hierarchical task не прив'язують жорстко до агента — менеджер делегує.
    research_task = Task(
        description=(
            "Оброби дослідницький запит: {query}\n"
            "1. Делегуй researcher: зібрати дані через search_web/read_document "
            "(документи DOC-LANGGRAPH, DOC-CREWAI, DOC-AUTOGEN, DOC-ADK, "
            "DOC-OPENAI-AGENTS, DOC-TRENDS-2026).\n"
            "2. Делегуй analyst: топ-5 фреймворків, тренди, check_facts.\n"
            "3. Делегуй writer: фінальний звіт українською ≥500 слів зі структурою "
            "вступ / топ-5 / тренди / безпека MCP-A2A / висновки.\n"
            "4. Поверни користувачу повний текст звіту."
        ),
        expected_output=(
            "Повний аналітичний звіт українською мовою обсягом щонайменше 500 слів, "
            "з топ-5 фреймворками та трендами 2026."
        ),
    )

    return Crew(
        agents=[researcher, analyst, writer],
        tasks=[research_task],
        process=Process.hierarchical,
        manager_agent=supervisor,
        verbose=True,
    )


def _safe_print(text: str) -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(text.encode(encoding, errors="replace").decode(encoding, errors="replace"))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    _safe_print("=" * 60)
    _safe_print("Research & Report MAS (CrewAI hierarchical)")
    _safe_print("=" * 60)

    crew = build_crew()
    result = crew.kickoff(inputs={"query": DEMO_QUERY})
    text = str(result)
    words = len(text.split())

    _safe_print("\n" + "=" * 60)
    _safe_print(f"CrewAI result words≈{words}")
    _safe_print("=" * 60)
    preview = text if len(text) < 1200 else text[:1200] + "..."
    _safe_print(preview)

    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    (out / "crewai_last_report.md").write_text(text, encoding="utf-8")
    _safe_print("Saved to outputs/crewai_last_report.md")


if __name__ == "__main__":
    main()
