"""Інтеграція MCP tools у LangChain через MultiServerMCPClient.

Той самий mcp_server.py (research_server) піднімається через stdio.
Агент отримує звичайні LangChain-tools і не знає, що за ними MCP.

Запуск:
    python langchain_mcp_agent.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

from langchain.agents import create_agent
from langchain_mcp_adapters.client import MultiServerMCPClient

from provider import make_llm, text_of

ROOT = Path(__file__).resolve().parent

MCP_SERVERS: dict[str, Any] = {
    "research": {
        "transport": "stdio",
        "command": sys.executable,
        # Абсолютний шлях — щоб працювало з будь-якого cwd
        "args": [str(ROOT / "mcp_server.py")],
    }
}

# Для демо без HITL не даємо save_report (ризиковий tool — див. hitl_langgraph.py)
SAFE_TOOL_FILTER = {"search_web", "read_document", "check_facts"}


def _safe_print(text: str) -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(text.encode(encoding, errors="replace").decode(encoding, errors="replace"))


async def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    _safe_print("=" * 60)
    _safe_print("LangChain + MultiServerMCPClient (research_server)")
    _safe_print("=" * 60)

    client = MultiServerMCPClient(MCP_SERVERS)
    all_tools = await client.get_tools()
    tools = [t for t in all_tools if t.name in SAFE_TOOL_FILTER]

    _safe_print("\nTools з MCP-сервера:")
    for tool in all_tools:
        mark = "OK" if tool.name in SAFE_TOOL_FILTER else "filtered"
        desc = (tool.description or "").splitlines()[0][:80]
        _safe_print(f"  [{mark}] {tool.name:16} {desc}")

    agent = create_agent(
        model=make_llm(),
        tools=tools,
        system_prompt=(
            "Ти research-агент. Факти бери ЛИШЕ з MCP-tools "
            "(search_web, read_document, check_facts). "
            "Відповідай українською, коротко й по суті. "
            "Не вигадуй doc_id — використовуй ті, що повернув search_web."
        ),
    )

    questions = [
        "Знайди інформацію про LangGraph і коротко опиши його роль у 2026.",
        "Прочитай документ DOC-TRENDS-2026 і назви 3 ключові тренди.",
        "Перевір факт: MCP is a standard for agent-tool integration.",
    ]

    for question in questions:
        _safe_print(f"\n--- запит: {question}")
        result = await agent.ainvoke(
            {"messages": [{"role": "user", "content": question}]}
        )
        for message in result["messages"]:
            calls = getattr(message, "tool_calls", None)
            if calls:
                for call in calls:
                    _safe_print(f"  -> tool {call['name']}({call['args']})")
            elif getattr(message, "type", "") == "tool":
                content = str(message.content)
                _safe_print(f"  <- {content[:160]}...")
        answer = text_of(result["messages"][-1])
        _safe_print(f"\nвідповідь: {answer[:500]}")

    _safe_print("\n" + "=" * 60)
    _safe_print("MCP інтеграція OK: discovery + call_tool через MultiServerMCPClient")
    _safe_print("save_report відфільтровано (HITL — hitl_langgraph.py)")
    _safe_print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
