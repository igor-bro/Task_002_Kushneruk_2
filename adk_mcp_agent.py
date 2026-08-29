"""Крок 6. ADK-агент + MCP через McpToolset (опційний бонус).

Той самий mcp_server.py. ADK сам піднімає stdio-сервер і проксіює tools.
tool_filter = allowlist (без save_report).

Залежність важка:  pip install google-adk litellm
Запуск:             python adk_mcp_agent.py
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


def make_model():
    """LiteLlm: Mistral через OpenAI-compatible API."""
    from google.adk.models.lite_llm import LiteLlm

    if os.getenv("MISTRAL_API_KEY"):
        return LiteLlm(
            model=f"openai/{os.getenv('MISTRAL_MODEL', 'mistral-small-latest')}",
            api_base="https://api.mistral.ai/v1",
            api_key=os.environ["MISTRAL_API_KEY"],
        )
    if os.getenv("GOOGLE_API_KEY"):
        return LiteLlm(
            model=f"gemini/{os.getenv('GEMINI_MODEL', 'gemini-2.5-flash')}",
            api_key=os.environ["GOOGLE_API_KEY"],
        )
    return LiteLlm(
        model=f"openai/{os.environ['LLM_MODEL']}",
        api_base=os.environ.get("OPENAI_BASE_URL"),
        api_key=os.environ["OPENAI_API_KEY"],
    )


def build_root_agent():
    """Збирає LlmAgent з McpToolset (lazy import ADK)."""
    from google.adk.agents import LlmAgent
    from google.adk.tools.mcp_tool import McpToolset
    from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
    from mcp import StdioServerParameters

    return LlmAgent(
        model=make_model(),
        name="research_mcp_agent",
        instruction=(
            "Ти research-агент. Використовуй MCP-tools для пошуку й читання "
            "документів. Відповідай українською, коротко."
        ),
        tools=[
            McpToolset(
                connection_params=StdioConnectionParams(
                    server_params=StdioServerParameters(
                        command=sys.executable,
                        args=[str(ROOT / "mcp_server.py")],
                    )
                ),
                tool_filter=["search_web", "read_document", "check_facts"],
            )
        ],
    )


# Для `adk web` (опційно)
try:
    root_agent = build_root_agent()
except ImportError:
    root_agent = None


async def ask(query: str) -> str:
    """Headless-прогін через Runner."""
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.genai import types

    agent = root_agent or build_root_agent()
    session_service = InMemorySessionService()
    await session_service.create_session(
        app_name="research_mcp", user_id="demo", session_id="s1"
    )
    runner = Runner(
        agent=agent,
        app_name="research_mcp",
        session_service=session_service,
    )

    final = ""
    async with runner:
        async for event in runner.run_async(
            user_id="demo",
            session_id="s1",
            new_message=types.Content(
                role="user",
                parts=[types.Part(text=query)],
            ),
        ):
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.text:
                        final = part.text
    return final


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if root_agent is None:
        print("google-adk не встановлено. pip install google-adk litellm")
        print("Обов'язкова інтеграція MCP — langchain_mcp_agent.py (крок 7).")
        sys.exit(0)

    query = "Знайди через search_web інформацію про CrewAI і коротко підсумуй."
    print("=" * 60)
    print("ADK + McpToolset")
    print("=" * 60)
    print(f"запит: {query}\n")
    answer = asyncio.run(ask(query))
    print(f"відповідь: {answer}")


if __name__ == "__main__":
    main()
