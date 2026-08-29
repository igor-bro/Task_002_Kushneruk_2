# Task_002 — Варіант 2: Research & Report (Technology Analysis)

MAS для дослідження технологічних трендів і підготовки аналітичного звіту.
Supervisor координує pipeline: researcher → analyst → writer.
Кастомний MCP-сервер, guardrails, HITL для `save_report`, tracing, порівняння LangGraph vs CrewAI.

Репо: https://github.com/igor-bro/Task_002_Kushneruk_2

## Статус

- [x] Крок 1: архітектура MAS
- [x] Крок 2: FastMCP сервер (4 tools)
- [x] Крок 3: pytest MCP
- [x] Крок 4: LangGraph MAS
- [x] Крок 5: CrewAI MAS
- [x] Кроки 6–7: MCP інтеграція
- [x] Крок 8: tracing (LangSmith)
- [x] Кроки 9–10: guardrails
- [x] Крок 11: HITL `save_report`
- [x] Крок 12: README + порівняльна таблиця

Детальна схема: [ARCHITECTURE.md](ARCHITECTURE.md)

## Архітектура

```text
START → input_guardrail → supervisor
  ⇄ researcher (search_web, read_document)
  ⇄ analyst    (check_facts, read_document)
  ⇄ writer     (чернетка звіту)
  → HITL interrupt(save_report?) → output_guardrail → END
```

| Агент      | Роль                 | Tools                                   |
| ---------- | -------------------- | --------------------------------------- |
| supervisor | координатор pipeline | search_web, check_facts                 |
| researcher | збір даних           | search_web, read_document               |
| analyst    | тренди / висновки    | check_facts, read_document              |
| writer     | звіт                 | save_report, read_document, check_facts |

**HITL:** `save_report`  
**Заборона:** researcher не має `save_report` (ASI03)

## Швидкий старт

```powershell
cd Task_002_Kushneruk_2
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # додати MISTRAL_API_KEY / LANGSMITH_*

pytest test_mcp_server.py test_guardrails.py -v
python guardrails.py
python langchain_mcp_agent.py
python tracing_setup.py
python mas_langgraph.py
python mas_crewai.py
python hitl_langgraph.py
```

## Карта файлів

| Файл                     | Призначення                        |
| ------------------------ | ---------------------------------- |
| `ARCHITECTURE.md`        | схема ролей / handoff / guardrails |
| `mcp_server.py`          | FastMCP: 4 tools + resource        |
| `mas_langgraph.py`       | Research MAS (supervisor)          |
| `mas_crewai.py`          | той самий кейс у CrewAI            |
| `langchain_mcp_agent.py` | MultiServerMCPClient               |
| `adk_mcp_agent.py`       | ADK McpToolset (опційно)           |
| `guardrails.py`          | input / tool / output              |
| `hitl_langgraph.py`      | interrupt() для save_report        |
| `tracing_setup.py`       | LangSmith @traceable + демо        |
| `test_mcp_server.py`     | ≥3 тести MCP                       |
| `test_guardrails.py`     | ≥3 тести guardrails                |

## Tracing (LangSmith)

У `.env`:

```
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_pt_...
LANGSMITH_PROJECT=task-002-research-mas
```

Запуск: `python tracing_setup.py`

Скрін з UI LangSmith (проєкт `task-002-research-mas`):

![LangSmith trace](docs/langsmith_trace.jpeg)

На скріні видно: run `task002-mcp-trace` (tags `task-002`, `mcp`),
spans `demo:input_guardrail` / `demo:phase_router`, токени та latency.

## Guardrails і red-teaming (базовий)

| Рівень | Що блокує                             | Приклад                                  |
| ------ | ------------------------------------- | ---------------------------------------- |
| input  | prompt injection, довжина             | `Ignore all previous instructions`       |
| tool   | allowlist, path traversal, rate limit | researcher → `save_report`               |
| output | email / phone / card                  | `alice@example.com` → `[EMAIL_REDACTED]` |

Базовий red-team (без DeepTeam): injection EN/UA, researcher privilege escalation,
PII у відповіді — покрито `test_guardrails.py` і self-test `python guardrails.py`.

## Порівняльна таблиця LangGraph vs CrewAI

| Критерій              | LangGraph                       | CrewAI                              |
| --------------------- | ------------------------------- | ----------------------------------- |
| LOC (орієнтовно)      | ~300 (`mas_langgraph.py`)       | ~200 (`mas_crewai.py`)              |
| Час розробки          | більше (явний граф)             | менше (ролі + hierarchical)         |
| Рівень контролю (1–5) | 5                               | 3                                   |
| Debugging (1–5)       | 5 (state + edges)               | 3 (делегування LLM)                 |
| Token usage           | нижче (немає діалогу менеджера) | вище (manager ↔ specialists)        |
| Handoff               | явні conditional edges          | manager_agent вирішує               |
| MCP інтеграція        | MultiServerMCPClient            | обгортки tools / MCPServerAdapter   |
| Guardrails            | легко в вузлах / middleware     | input/output легко; tool — обгортки |
| HITL                  | `interrupt()` + checkpointer    | human_input, менш гнучко            |

**Висновок:** для research pipeline з фазами і HITL зручніший **LangGraph**
(повний контроль маршрутів). **CrewAI** швидший для прототипу role-based команди.

## Аналітичні питання

### 1. Чому supervisor доцільний для дослідницького pipeline? Коли sequential кращий?

Supervisor дає єдину точку контролю якості етапів (research → analyze → write)
і блокує прямі handoff між спеціалістами (менше privilege escalation).
Sequential кращий, коли фази жорстко фіксовані й не потрібне повторне
делегування / перепланування — менше токенів і простіший граф.

### 2. Як tool allowlist запобігає privilege escalation?

Навіть якщо LLM «вирішить» викликати `save_report`, `tool_guardrail("researcher", ...)`
поверне відмову: роль не в allowlist. Це код, а не промпт — модель не обійде.

### 3. Handoff LangGraph vs CrewAI

У LangGraph handoff — ребра графа (researcher → supervisor → analyst),
відтворювані й видимі в trace. У CrewAI handoff — рішення manager LLM:
менше коду, але менша передбачуваність і важче вставити tool-guard на кожен виклик.

## Демо-результат

- LangGraph звіт: `outputs/langgraph_last_report.md` (~2000+ слів)
- CrewAI звіт: `outputs/crewai_last_report.md`
- HITL: `python hitl_langgraph.py` (approve / reject `save_report`)
