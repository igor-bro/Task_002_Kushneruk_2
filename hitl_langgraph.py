"""HITL для ризикового tool save_report (Варіант 2).

Граф зупиняється на interrupt() перед збереженням звіту.
Потрібні: checkpointer + thread_id у config.

Запуск:
    python hitl_langgraph.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import Command, interrupt

from guardrails import input_guardrail, output_guardrail, tool_guardrail
from mcp_server import save_report_payload

ROOT = Path(__file__).resolve().parent


class HitlState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    report_title: str
    report_content: str
    saved_path: str
    resolved: bool


def _safe_print(text: str) -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(text.encode(encoding, errors="replace").decode(encoding, errors="replace"))


def writer_save_node(state: HitlState) -> dict:
    """Writer хоче зберегти звіт — спочатку allowlist, потім HITL."""
    title = state.get("report_title") or "AI Agents Market 2026"
    content = state.get("report_content") or ""

    ok, reason = tool_guardrail(
        "writer",
        "save_report",
        {"title": title, "content": content},
    )
    if not ok:
        return {
            "resolved": True,
            "messages": [AIMessage(content=f"[writer] Відмова tool_guardrail: {reason}")],
        }

    # Пауза: людина підтверджує ризикову дію
    approval = interrupt(
        {
            "action": "save_report",
            "title": title,
            "chars": len(content),
            "preview": content[:280],
            "message": "Підтвердіть збереження фінального звіту на диск.",
        }
    )

    if not (isinstance(approval, dict) and approval.get("approved")):
        return {
            "resolved": True,
            "messages": [
                AIMessage(
                    content="[writer] Збереження скасовано оператором (HITL reject)."
                )
            ],
        }

    result = save_report_payload(title, content)
    if "error" in result:
        return {
            "resolved": True,
            "messages": [AIMessage(content=f"[writer] Помилка save_report: {result['error']}")],
        }

    reply = (
        f"[writer] Звіт збережено: {result.get('filename')} "
        f"({result.get('chars')} символів)."
    )
    clean, _ = output_guardrail(reply)
    return {
        "resolved": True,
        "saved_path": result.get("path", ""),
        "messages": [AIMessage(content=clean)],
    }


def build_hitl_app():
    graph = StateGraph(HitlState)
    graph.add_node("writer_save", writer_save_node)
    graph.add_edge(START, "writer_save")
    graph.add_edge("writer_save", END)
    return graph.compile(checkpointer=InMemorySaver())


def _sample_report() -> str:
    sample = ROOT / "outputs" / "langgraph_last_report.md"
    if sample.exists():
        text = sample.read_text(encoding="utf-8")
        if len(text) >= 100:
            return text
    return (
        "Аналітичний звіт про ринок AI-агентів 2026. " * 20
        + "Топ фреймворки: LangGraph, CrewAI, AutoGen, ADK, OpenAI Agents SDK."
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    query = "Збережи фінальний звіт про ринок AI-агентів 2026"
    ok, reason = input_guardrail(query)
    if not ok:
        _safe_print(reason)
        return

    app = build_hitl_app()
    report = _sample_report()
    init = {
        "messages": [HumanMessage(content=query)],
        "report_title": "AI Agents Market Analysis 2026",
        "report_content": report,
        "saved_path": "",
        "resolved": False,
    }

    _safe_print("=" * 60)
    _safe_print("HITL demo: save_report")
    _safe_print("=" * 60)

    # 1) Approve
    cfg_ok = {"configurable": {"thread_id": "save-approve-001"}}
    first = app.invoke(init, config=cfg_ok)
    pending = first.get("__interrupt__")
    _safe_print(f"\n[1] interrupt? {bool(pending)}")
    if pending:
        payload = pending[0].value
        _safe_print(f"    action={payload.get('action')} chars={payload.get('chars')}")
        second = app.invoke(Command(resume={"approved": True}), config=cfg_ok)
        _safe_print(f"    after approve: {second['messages'][-1].content}")
        _safe_print(f"    saved_path: {second.get('saved_path')}")

    # 2) Reject
    cfg_no = {"configurable": {"thread_id": "save-reject-001"}}
    first2 = app.invoke(init, config=cfg_no)
    if first2.get("__interrupt__"):
        second2 = app.invoke(Command(resume={"approved": False}), config=cfg_no)
        _safe_print(f"\n[2] after reject: {second2['messages'][-1].content}")

    # 3) Researcher escalation blocked
    blocked, why = tool_guardrail(
        "researcher",
        "save_report",
        {"title": "x", "content": report},
    )
    _safe_print(f"\n[3] researcher→save_report allowed? {blocked} | {why}")

    _safe_print("\nHITL demo done.")


if __name__ == "__main__":
    main()
