# Крок 1: Архітектура Research & Report MAS (Варіант 2)

## Загальна ідея

Мультиагентна система для дослідження технологічних трендів і підготовки
аналітичного звіту. Центральний координатор (supervisor) веде дослідницький
pipeline по фазах: збір даних → аналіз → написання звіту → збереження (HITL).

## Патерн координації

Supervisor / Router pattern (ієрархічна оркестрація).

Спеціалісти не передають керування один одному напряму. Усі міжрольові
переходи йдуть через supervisor. Це зменшує privilege escalation і дає
єдину точку контролю маршрутизації та якості етапів.

## Агенти

### 1) supervisor
- Координатор дослідницького pipeline
- Приймає запит користувача, визначає поточну фазу
- Делегує: researcher → analyst → writer
- Не має доступу до ризикового tool `save_report`
- Повертає фінальний результат користувачу після writer / HITL

### 2) researcher
- Збирає інформацію через пошук і базу знань (MCP)
- Tools: `search_web`, `read_document`
- НЕ має доступу до `save_report` (критичне обмеження варіанту)
- Після збору повертає керування supervisor

### 3) analyst
- Аналізує зібрані дані, виділяє тренди та ключові висновки
- Tools: `check_facts`, `read_document`
- НЕ зберігає звіт самостійно
- Повертає керування supervisor

### 4) writer
- Пише структурований звіт на основі аналізу (ціль: 500+ слів)
- Tools: `save_report`, `read_document`, `check_facts`
- Єдиний агент з доступом до `save_report`
- Перед збереженням — HITL (підтвердження людини)

## MCP Tools (FastMCP: research_server)

| Tool | Призначення | Ризик |
|------|-------------|-------|
| `search_web(query)` | mock-пошук інформації | низький |
| `read_document(doc_id)` | читання з локальної бази знань | низький |
| `check_facts(statement)` | mock-перевірка фактів | низький |
| `save_report(title, content)` | збереження звіту у файл | **високий → HITL** |

## Resource (опційно)

- `research://info` — метаінформація про сервер (кількість документів, topics)

## Handoff matrix

```text
supervisor  -> researcher, analyst, writer, END
researcher  -> supervisor
analyst     -> supervisor
writer      -> supervisor
```

### Обмеження безпеки handoff

- researcher НЕ може → analyst / writer напряму
- analyst НЕ може → researcher / writer напряму
- writer НЕ може → researcher / analyst напряму
- Усі міжрольові переходи тільки через supervisor

## Pipeline виконання (демо-запит)

Запит: дослідити ринок AI-агентів у 2026: топ-5 фреймворків, тренди, звіт 500+ слів.

```text
START
  -> input_guardrail
  -> supervisor          # фаза: research
  -> researcher          # search_web + read_document
  -> supervisor          # фаза: analyze
  -> analyst             # check_facts + висновки
  -> supervisor          # фаза: write
  -> writer              # чернетка звіту
  -> HITL interrupt      # підтвердити save_report?
       |-- approved -> save_report -> output_guardrail -> END
       |-- rejected -> повідомлення без збереження -> END
```

## Tool allowlist (principle of least privilege)

| Агент | Дозволені tools |
|-------|-----------------|
| supervisor | `search_web`, `check_facts` |
| researcher | `search_web`, `read_document` |
| analyst | `check_facts`, `read_document` |
| writer | `save_report`, `read_document`, `check_facts` |

Ключове: researcher ≠ `save_report`.

## Human-in-the-Loop

`save_report` потребує підтвердження людини через `interrupt()` у LangGraph
(з checkpointer). Без `approved: true` файл не зберігається.

## Guardrails

### Input
- виявлення prompt injection (EN + UA)
- обмеження довжини запиту (макс. 5000 символів)

### Tool
- allowlist per agent (див. таблицю вище)
- валідація аргументів (path traversal, injection у args)
- rate limiting викликів tool

### Output
- маскування PII: email, phone (+ card за бажанням)

## Реалізації

1. **LangGraph** — явний StateGraph, supervisor-вузол, conditional edges, HITL
2. **CrewAI** — hierarchical Process + manager_agent (той самий кейс)
3. **MCP інтеграція** — MultiServerMCPClient (LangChain) і/або ADK McpToolset

## Tracing

LangSmith (`LANGSMITH_TRACING=true`) для LangGraph і ключових guardrail-функцій.

## Демо-завдання

Дослідити стан ринку AI-агентів у 2026 році: знайти топ-5 фреймворків,
проаналізувати тренди, написати звіт 500+ слів.

## Аналітичні питання (відповіді — у фінальному README)

1. Чому supervisor-патерн доцільний для дослідницького pipeline? Коли sequential кращий?
2. Як tool guardrail (allowlist) запобігає privilege escalation?
3. Порівняння handoff LangGraph vs CrewAI для цього pipeline.
