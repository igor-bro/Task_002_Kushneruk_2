# Architecture: Research & Report Multi-Agent System

## Overview

Multi-agent system for researching technology trends and producing an analytical report. A central supervisor drives the pipeline by phase: collect data → analyze → write report → save (with human approval).

## Coordination pattern

Supervisor / router (hierarchical orchestration).

Specialists do not transfer control to each other directly. Inter-role transitions go through the supervisor. That keeps a single routing and quality checkpoint and reduces privilege escalation between roles.

## Agents

### supervisor

- Coordinates the research pipeline
- Accepts the user request and selects the current phase
- Delegates: researcher → analyst → writer
- Does not have access to the risky tool `save_report`
- Returns the final result after writer / HITL

### researcher

- Collects information via search and the knowledge base (MCP)
- Tools: `search_web`, `read_document`
- Does **not** have access to `save_report`
- Returns control to the supervisor after collection

### analyst

- Analyzes collected data; extracts trends and key conclusions
- Tools: `check_facts`, `read_document`
- Does not save the report itself
- Returns control to the supervisor

### writer

- Writes a structured report from the analysis (target: 500+ words in the demo prompt)
- Tools: `save_report`, `read_document`, `check_facts`
- Only agent with access to `save_report`
- Saving requires human-in-the-loop confirmation

## MCP tools (FastMCP: `research_server`)

| Tool | Purpose | Risk |
| ---- | ------- | ---- |
| `search_web(query)` | Mock web search | low |
| `read_document(doc_id)` | Read from local knowledge base | low |
| `check_facts(statement)` | Mock fact check | low |
| `save_report(title, content)` | Persist report to disk | **high → HITL** |

## Resource

- `research://info` — server metadata (document count, topics)

## Handoff matrix

```text
supervisor  -> researcher, analyst, writer, END
researcher  -> supervisor
analyst     -> supervisor
writer      -> supervisor
```

### Handoff constraints

- researcher cannot go directly to analyst / writer
- analyst cannot go directly to researcher / writer
- writer cannot go directly to researcher / analyst
- All inter-role transitions only through supervisor

## Pipeline (demo query)

Demo request: research the AI-agents market in 2026 — top frameworks, trends, report of 500+ words.

```text
START
  -> input_guardrail
  -> supervisor          # phase: research
  -> researcher          # search_web + read_document
  -> supervisor          # phase: analyze
  -> analyst             # check_facts + conclusions
  -> supervisor          # phase: write
  -> writer              # draft report
  -> HITL interrupt      # confirm save_report?
       |-- approved -> save_report -> output_guardrail -> END
       |-- rejected -> message without save -> END
```

## Tool allowlist (least privilege)

| Agent | Allowed tools |
| ----- | ------------- |
| supervisor | `search_web`, `check_facts` |
| researcher | `search_web`, `read_document` |
| analyst | `check_facts`, `read_document` |
| writer | `save_report`, `read_document`, `check_facts` |

Key rule: researcher ≠ `save_report`.

## Human-in-the-Loop

`save_report` requires human confirmation via LangGraph `interrupt()` (with a checkpointer). Without `approved: true`, the file is not written. See `hitl_langgraph.py`.

## Guardrails

### Input

- Prompt-injection detection (EN + UA)
- Request length limit (max 5000 characters)

### Tool

- Per-agent allowlist (table above)
- Argument validation (path traversal / suspicious strings)
- Tool call rate limiting

### Output

- PII masking: email, phone (and card patterns)

## Implementations

1. **LangGraph** — explicit `StateGraph`, supervisor node, conditional edges, HITL demo
2. **CrewAI** — hierarchical `Process` + `manager_agent` (same research case)
3. **MCP integration** — `MultiServerMCPClient` (LangChain) and optional ADK `McpToolset`

## Tracing

LangSmith (`LANGSMITH_TRACING=true`) for LangGraph / LangChain runs and `@traceable` guardrail / demo spans.
