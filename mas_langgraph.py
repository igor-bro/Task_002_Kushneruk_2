"""Мультиагентна система Research & Report у LangGraph.

Патерн: supervisor / router
Pipeline: START → supervisor ⇄ researcher | analyst | writer → END

Tools викликаються через бізнес-логіку mcp_server (*_payload).
Stdio MCP-інтеграція через MultiServerMCPClient — у langchain_mcp_agent.py.
HITL для save_report — у hitl_langgraph.py.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from guardrails import input_guardrail, output_guardrail
from mcp_server import (
    check_facts_payload,
    read_document_payload,
    search_web_payload,
)
from provider import make_llm, text_of

# ── State ─────────────────────────────────────────────────────────────────────

class ResearchState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    next_agent: str
    research_notes: str
    analysis: str
    report: str
    resolved: bool


def _last_user_message(state: ResearchState) -> str:
    """Повертає останнє повідомлення користувача зі state."""
    for message in reversed(state["messages"]):
        if isinstance(message, HumanMessage):
            return str(message.content)
    return ""


# ── Supervisor ────────────────────────────────────────────────────────────────

def supervisor_node(state: ResearchState) -> dict:
    """
    Координатор pipeline: вирішує, яку фазу запускати далі.

    Порядок фіксований: research → analyze → write → done.
    Спеціалісти не ходять один до одного напряму.
    """
    if not state.get("research_notes"):
        return {
            "next_agent": "researcher",
            "messages": [
                AIMessage(content="[supervisor] Фаза research → researcher.")
            ],
        }
    if not state.get("analysis"):
        return {
            "next_agent": "analyst",
            "messages": [
                AIMessage(content="[supervisor] Фаза analyze → analyst.")
            ],
        }
    if not state.get("report"):
        return {
            "next_agent": "writer",
            "messages": [
                AIMessage(content="[supervisor] Фаза write → writer.")
            ],
        }
    return {
        "next_agent": "done",
        "resolved": True,
        "messages": [
            AIMessage(
                content="[supervisor] Pipeline завершено. Звіт готовий "
                "(збереження — через HITL у hitl_langgraph.py)."
            )
        ],
    }


# ── Researcher ────────────────────────────────────────────────────────────────

def researcher_node(state: ResearchState) -> dict:
    """
    Збирає дані через search_web + read_document, формує research_notes.

    Allowlist (архітектура): search_web, read_document — без save_report.
    """
    llm = make_llm()
    query = _last_user_message(state)

    # 1) Пошук
    search_hits = search_web_payload(query)
    # 2) Читаємо знайдені документи
    docs: list[dict] = []
    for hit in search_hits:
        doc_id = hit.get("doc_id")
        if doc_id:
            docs.append(read_document_payload(doc_id))

    # Додатково підтягуємо огляд ринку, якщо його ще немає
    if not any(d.get("doc_id") == "DOC-TRENDS-2026" for d in docs):
        docs.append(read_document_payload("DOC-TRENDS-2026"))

    context = json.dumps(
        {"search": search_hits, "documents": docs},
        ensure_ascii=False,
        indent=2,
    )

    prompt = (
        "Ти researcher у дослідницькому MAS.\n"
        "На основі зібраних даних склади структуровані research notes "
        "українською: топ-фреймворки, ключові факти, джерела (doc_id).\n"
        "Не зберігай звіт і не викликай save_report.\n\n"
        f"Запит користувача: {query}\n\n"
        f"Дані MCP:\n{context}"
    )
    response = llm.invoke(prompt)
    notes = text_of(response)

    return {
        "research_notes": notes,
        "messages": [
            AIMessage(
                content=f"[researcher] Зібрано нотатки ({len(notes)} символів).\n\n{notes}"
            )
        ],
    }


# ── Analyst ───────────────────────────────────────────────────────────────────

def analyst_node(state: ResearchState) -> dict:
    """
    Аналізує research_notes, перевіряє факти через check_facts, виділяє тренди.

    Allowlist: check_facts, read_document.
    """
    llm = make_llm()
    notes = state.get("research_notes", "")

    # Перевірка кількох ключових тверджень
    fact_checks = [
        check_facts_payload("LangGraph is used for stateful multi-agent workflows"),
        check_facts_payload("MCP is a standard for agent-tool integration"),
        check_facts_payload("CrewAI supports hierarchical crews with manager agents"),
    ]

    prompt = (
        "Ти analyst у дослідницькому MAS.\n"
        "На основі research notes і результатів check_facts:\n"
        "1) виділи топ-5 фреймворків AI-агентів;\n"
        "2) сформулюй ключові тренди 2026;\n"
        "3) дай короткі висновки для звіту.\n"
        "Відповідай українською, структуровано.\n\n"
        f"Research notes:\n{notes}\n\n"
        f"Fact checks:\n{json.dumps(fact_checks, ensure_ascii=False, indent=2)}"
    )
    response = llm.invoke(prompt)
    analysis = text_of(response)

    return {
        "analysis": analysis,
        "messages": [
            AIMessage(
                content=f"[analyst] Аналіз готовий ({len(analysis)} символів).\n\n{analysis}"
            )
        ],
    }


# ── Writer ────────────────────────────────────────────────────────────────────

def writer_node(state: ResearchState) -> dict:
    """
    Пише структурований аналітичний звіт (ціль: 500+ слів).

    Лише формує текст у state['report'].
    save_report + HITL — окремо в hitl_langgraph.py.
    """
    llm = make_llm()
    query = _last_user_message(state)
    analysis = state.get("analysis", "")
    notes = state.get("research_notes", "")

    prompt = (
        "Ти writer у дослідницькому MAS.\n"
        "Напиши аналітичний звіт українською мовою обсягом щонайменше 500 слів.\n"
        "Структура:\n"
        "1. Вступ і мета дослідження\n"
        "2. Топ-5 фреймворків AI-агентів (з коротким описом кожного)\n"
        "3. Ключові тренди ринку 2026\n"
        "4. Ризики безпеки та протоколи (MCP/A2A)\n"
        "5. Висновки та рекомендації\n"
        "Пиши зв'язним текстом, без Markdown-таблиць.\n\n"
        f"Запит: {query}\n\n"
        f"Аналіз:\n{analysis}\n\n"
        f"Нотатки (для контексту):\n{notes[:2000]}"
    )
    response = llm.invoke(prompt)
    report = text_of(response)
    word_count = len(report.split())

    return {
        "report": report,
        "messages": [
            AIMessage(
                content=(
                    f"[writer] Звіт сформовано (~{word_count} слів).\n\n{report}"
                )
            )
        ],
    }


# ── Router ────────────────────────────────────────────────────────────────────

def route_after_supervisor(
    state: ResearchState,
) -> Literal["researcher", "analyst", "writer", "__end__"]:
    """Маршрутизація після supervisor. Спеціалісти завжди повертаються до нього."""
    agent = state.get("next_agent", "done")
    if agent == "researcher":
        return "researcher"
    if agent == "analyst":
        return "analyst"
    if agent == "writer":
        return "writer"
    return "__end__"


# ── Graph ─────────────────────────────────────────────────────────────────────

def build_graph():
    """Збирає і компілює StateGraph Research MAS."""
    graph = StateGraph(ResearchState)

    graph.add_node("supervisor", supervisor_node)
    graph.add_node("researcher", researcher_node)
    graph.add_node("analyst", analyst_node)
    graph.add_node("writer", writer_node)

    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges("supervisor", route_after_supervisor)
    # Спеціалісти повертають керування лише координатору
    graph.add_edge("researcher", "supervisor")
    graph.add_edge("analyst", "supervisor")
    graph.add_edge("writer", "supervisor")

    return graph.compile()


app = build_graph()


def initial_state(user_text: str) -> ResearchState:
    return {
        "messages": [HumanMessage(content=user_text)],
        "next_agent": "",
        "research_notes": "",
        "analysis": "",
        "report": "",
        "resolved": False,
    }


DEMO_QUERY = (
    "Дослідити стан ринку AI-агентів у 2026 році: знайти топ-5 фреймворків, "
    "проаналізувати тренди, написати звіт 500+ слів."
)


def _safe_print(text: str) -> None:
    """Друкує текст навіть у консолі Windows без UTF-8."""
    try:
        print(text)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(text.encode(encoding, errors="replace").decode(encoding, errors="replace"))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ok, reason = input_guardrail(DEMO_QUERY)
    if not ok:
        _safe_print(reason)
        raise SystemExit(1)

    result = app.invoke(initial_state(DEMO_QUERY))

    _safe_print("=" * 60)
    _safe_print("Research & Report MAS (LangGraph)")
    _safe_print("=" * 60)
    for message in result["messages"]:
        role = message.__class__.__name__
        text = str(message.content)
        preview = text if len(text) < 800 else text[:800] + "..."
        _safe_print(f"\n--- {role} ---\n{preview}")

    report = result.get("report", "")
    report, pii = output_guardrail(report)
    words = len(report.split())
    _safe_print("\n" + "=" * 60)
    _safe_print(
        f"resolved={result.get('resolved')} | report_words={words} | pii={pii}"
    )
    _safe_print("=" * 60)

    out = Path(__file__).resolve().parent / "outputs"
    out.mkdir(exist_ok=True)
    (out / "langgraph_last_report.md").write_text(report, encoding="utf-8")
    _safe_print("Full report saved to outputs/langgraph_last_report.md")
