# Research Report Multi-Agent System

Multi-agent research and report pipeline: a supervisor coordinates **researcher → analyst → writer**, backed by a custom FastMCP server, role-based guardrails, human approval before `save_report`, and optional LangSmith tracing.

Repository: https://github.com/igor-bro/research-report-multi-agent-system

Author: Igor Kushneruk

## How it works

The research pipeline follows a supervisor / router pattern. Specialists do not hand off to each other directly — every phase transition goes through the supervisor.

| Agent | Role | Allowed tools |
| ----- | ---- | ------------- |
| supervisor | Coordinates phases | `search_web`, `check_facts` |
| researcher | Collects data | `search_web`, `read_document` |
| analyst | Trends and conclusions | `check_facts`, `read_document` |
| writer | Drafts the report | `save_report`, `read_document`, `check_facts` |

- **Custom FastMCP server** (`mcp_server.py`, name `research_server`): tools `search_web`, `read_document`, `check_facts`, `save_report`, plus resource `research://info`. Business logic lives in `*_payload` helpers so pytest can run without MCP transport.
- **Guardrails** (`guardrails.py`): input (prompt-injection patterns EN/UA, max length 5000), tool (per-agent allowlist, dangerous-arg checks, rate limit), output (email / phone / card redaction). Researcher cannot call `save_report`.
- **Human approval**: `hitl_langgraph.py` pauses on LangGraph `interrupt()` before `save_report`; the file is written only when the operator resumes with `approved: true`.
- **LangSmith tracing**: enable via `.env`; `tracing_setup.py` demos `@traceable` spans and an MCP agent run. Guardrail functions are also `@traceable`.
- **Optional Google ADK MCP agent** (`adk_mcp_agent.py`): `McpToolset` over the same `mcp_server.py` (requires `google-adk` + `litellm`, commented out in `requirements.txt`).

Detailed role / handoff notes: [ARCHITECTURE.md](ARCHITECTURE.md).

```mermaid
flowchart TD
  START([START]) --> IG[input_guardrail]
  IG --> SUP[supervisor]
  SUP -->|research| RES[researcher]
  SUP -->|analyze| ANA[analyst]
  SUP -->|write| WRI[writer]
  SUP -->|done| HITL{HITL: save_report?}
  RES --> SUP
  ANA --> SUP
  WRI --> SUP
  HITL -->|approved| SAVE[save_report]
  HITL -->|rejected| END1([END])
  SAVE --> OG[output_guardrail]
  OG --> END2([END])
```

## LangGraph vs CrewAI

Both implementations cover the same research case (supervisor-style coordination of researcher, analyst, writer over the MCP payload tools). Differences visible in this repo:

| Aspect | LangGraph (`mas_langgraph.py`, ~324 LOC) | CrewAI (`mas_crewai.py`, ~206 LOC) |
| ------ | ---------------------------------------- | ---------------------------------- |
| Coordination | Explicit `StateGraph`: supervisor node + conditional edges; specialists always return to supervisor | Hierarchical `Process` with `manager_agent` that delegates |
| Tool wiring | Calls `*_payload` helpers from `mcp_server` inside nodes | CrewAI `@tool` wrappers over the same `*_payload` helpers |
| MCP stdio client | Separate demo in `langchain_mcp_agent.py` (`MultiServerMCPClient`) | Same payload wrappers (no separate stdio client in this file) |
| HITL for `save_report` | Dedicated graph in `hitl_langgraph.py` using `interrupt()` + checkpointer | Not implemented in `mas_crewai.py` |
| Guardrails | `input_guardrail` / `output_guardrail` around the LangGraph run; tool allowlist enforced in HITL demo | Tools attached per agent (allowlist by which tools each agent receives) |

**Takeaway from this codebase:** LangGraph fits when you want explicit phase routing and native interrupt-based approval; CrewAI is a shorter hierarchical crew for the same role split.

## Tech stack

- Python 3, `pytest` / `pytest-asyncio`
- FastMCP (`mcp`)
- LangGraph + LangChain (+ `langchain-mcp-adapters`, Mistral / Google / OpenAI providers via `provider.py`)
- CrewAI (optional heavy install)
- LangSmith (`langsmith`)
- Optional: Google ADK + LiteLLM

See pinned / ranged versions in [`requirements.txt`](requirements.txt).

## Quick start

```bash
git clone https://github.com/igor-bro/research-report-multi-agent-system.git
cd research-report-multi-agent-system
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # then set API keys
```

Useful entry points:

```bash
python guardrails.py
python langchain_mcp_agent.py
python tracing_setup.py
python mas_langgraph.py
python mas_crewai.py
python hitl_langgraph.py
# optional: pip install google-adk litellm && python adk_mcp_agent.py
```

Reports from the LangGraph / CrewAI demos are written under `outputs/` (gitignored). Approved HITL saves go to `reports/`.

## Configuration

Copy [`.env.example`](.env.example) to `.env`. Placeholders:

```env
# LLM — one provider
MISTRAL_API_KEY=your-mistral-api-key-here
MISTRAL_MODEL=mistral-small-latest

# Or Google:
# GOOGLE_API_KEY=
# GEMINI_MODEL=gemini-2.5-flash

# Or OpenAI-compatible gateway:
# LLM_PROVIDER=openai
# OPENAI_API_KEY=
# OPENAI_BASE_URL=
# LLM_MODEL=

# LangSmith tracing
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=
LANGSMITH_PROJECT=research-report-mas

# Optional Langfuse:
# LANGFUSE_PUBLIC_KEY=
# LANGFUSE_SECRET_KEY=
# LANGFUSE_HOST=https://cloud.langfuse.com
```

Example LangSmith UI capture (project name depends on `LANGSMITH_PROJECT`):

![LangSmith trace](docs/langsmith_trace.jpeg)

## Tests

```bash
pytest test_mcp_server.py test_guardrails.py -v
```

| File | Coverage |
| ---- | -------- |
| `test_mcp_server.py` | Payload helpers (`search_web`, `read_document`, `check_facts`, `save_report`) + one async stdio MCP session test |
| `test_guardrails.py` | Input injection / length, tool allowlist & rate limit, output PII masking |

You can also run the guardrails self-check: `python guardrails.py`.

## Project structure

| Path | Purpose |
| ---- | ------- |
| `ARCHITECTURE.md` | Roles, handoff matrix, guardrails, HITL |
| `mcp_server.py` | FastMCP `research_server` (4 tools + `research://info`) |
| `mas_langgraph.py` | LangGraph research MAS (supervisor pipeline) |
| `mas_crewai.py` | Same case as a CrewAI hierarchical crew |
| `langchain_mcp_agent.py` | LangChain agent via `MultiServerMCPClient` |
| `adk_mcp_agent.py` | Optional ADK `McpToolset` agent |
| `guardrails.py` | Input / tool / output guardrails |
| `hitl_langgraph.py` | `interrupt()` before `save_report` |
| `tracing_setup.py` | LangSmith `@traceable` demo + MCP run |
| `observability.py` | LangSmith status / trace URL helpers |
| `provider.py` | LLM factory (Mistral / Google / OpenAI-compatible) |
| `test_mcp_server.py` | MCP unit + transport tests |
| `test_guardrails.py` | Guardrail unit tests |
| `docs/` | LangSmith screenshot assets |
| `reports/` | Directory for HITL-approved saved reports |
| `.env.example` | Environment placeholders |
