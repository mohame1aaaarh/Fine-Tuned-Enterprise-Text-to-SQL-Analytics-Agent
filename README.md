# Ask your database: text-to-SQL analytics assistant

An employee types a normal question in Arabic or English, for example *"what share of sales did each category make in November 2026"*, and the system answers with a readable report: one written sentence, a chart, the table behind it, and a CSV download. No SQL, no schema file, no analyst in the middle.

![The assistant answering an Arabic question with a written answer, a chart and the table](docs/screenshot.png)

## What it does

- **Reads the database by itself.** Tables, columns, types, primary and foreign keys, row counts and a sample of the values actually stored. Point it at a different database and it works; there is nothing to hand-write.
- **Speaks the user's language and the data's language.** The question can be Arabic while the rows say `Egypt`. The stored values are part of the prompt, so the filter matches the data instead of a translation of it.
- **Works with any model.** Any OpenAI-compatible endpoint: Gemini, OpenAI, Groq, OpenRouter, Ollama, LM Studio, vLLM or a company gateway. One base URL, one model name, one key in `.env`, or change them in the sidebar while the app is running.
- **Refuses to break the database.** Only one read-only `SELECT` statement is allowed, with a row cap and a timeout, on a connection that cannot write even if the parser were bypassed.
- **Repairs itself once.** If the query fails, is rejected, or comes back empty because a filter missed the data, the error goes back to the model for one corrected attempt before the user sees anything.
- **Turns rows into a report.** The chart type follows the shape of the result: one number becomes a KPI, a category column becomes a bar chart, a date column becomes a line chart, anything else stays a table.
- **Measured, not claimed.** A 20-question benchmark scores execution accuracy against reference queries, so the number on a CV has a script behind it.

## Skill pack for any agent

`skills/` holds a portable, model-agnostic pack for the same job: one main skill that owns the whole path (`skills/text-to-sql-report/SKILL.md`), plus twelve domain skills under `skills/domains/` carrying the metric definitions, formulas, edge cases and statistical rules for sales, marketing, finance, operations, HR, support, product, subscriptions, pricing, inventory, fraud and web analytics. `skills/README.md` is the entry document and explains the load order. It is plain markdown, so any agent that can read files and run read-only SQL can use it, with or without this Python code.

## How it works

```mermaid
flowchart LR
    A[Question<br/>Arabic or English] --> B[Schema reader<br/>tables, keys, stored values]
    B --> C[Model<br/>any OpenAI-compatible endpoint]
    C --> D{Safety layer<br/>single SELECT, row cap}
    D -->|rejected| C
    D --> E[(Read-only<br/>database)]
    E -->|error or empty| C
    E --> F[Report<br/>answer + chart + table + CSV]
```

## Quickstart

```bash
git clone https://github.com/mohame1aaaarh/Fine-Tuned-Enterprise-Text-to-SQL-Analytics-Agent.git
cd Fine-Tuned-Enterprise-Text-to-SQL-Analytics-Agent

python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env        # then put your model key in LLM_API_KEY
python database/create_db.py
streamlit run src/app.py
```

The app opens with the demo e-commerce database: 24 customers, 15 products, 70 orders and their line items, September to December 2026.

## Configure the model

Set these in `.env`, or in the sidebar:

| variable | meaning |
| --- | --- |
| `LLM_PROVIDER` | a preset name: `gemini`, `openai`, `groq`, `openrouter`, `ollama`, `lmstudio` |
| `LLM_BASE_URL` | any OpenAI-compatible base URL, e.g. `https://api.openai.com/v1` |
| `LLM_MODEL` | the model name the endpoint expects |
| `LLM_API_KEY` | the key for that endpoint (`ollama` and `lmstudio` accept any value) |
| `LLM_TEMPERATURE` | `0` keeps SQL generation stable |

Known good combinations:

| provider | base URL | model |
| --- | --- | --- |
| Google AI Studio | `https://generativelanguage.googleapis.com/v1beta/openai/` | `gemini-flash-latest` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| Groq | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` |
| OpenRouter | `https://openrouter.ai/api/v1` | `qwen/qwen-2.5-coder-32b-instruct` |
| Ollama (local) | `http://localhost:11434/v1` | `qwen2.5-coder:7b` |

Any other compatible gateway works the same way: the code never names a vendor.

## Point it at your own database

```bash
# SQLite
DATABASE_URL=sqlite:///data/company.db

# PostgreSQL (pip install psycopg2-binary first)
DATABASE_URL=postgresql://user:password@host:5432/dbname
```

Nothing else changes. The assistant introspects whatever it finds. In the app you can also upload a `.db` file from the sidebar.

For PostgreSQL, connect with a user that only has `SELECT` rights. The app already sets the session to read-only, but the grant is the guarantee that survives a bug.

## Safety

Two independent layers, because a generated query is untrusted input:

1. **Static check** (`src/guardrails.py`): the SQL is parsed, not pattern-matched. Exactly one statement, only `SELECT` / `WITH` / `UNION` shapes, no DDL, DML, `PRAGMA`, `ATTACH` or transaction statements, no filesystem or network functions (`load_extension`, `readfile`, `pg_read_file`, `dblink`, ...), and a `LIMIT` that is added or capped at `MAX_ROWS`.
2. **Read-only connection** (`src/db.py`): SQLite is opened with `mode=ro`, PostgreSQL with `default_transaction_read_only=on`. A write cannot commit even if the parser is bypassed.

A statement timeout (`QUERY_TIMEOUT_S`, 15 s by default) stops runaway queries.

What this does not do: it does not decide whether the data is sensitive. If the database holds columns an employee should not read, give the assistant a restricted view or a restricted user. Guardrails stop damage, not permissions.

## Evaluation

```bash
python scripts/evaluate.py --out eval/results/latest.md
```

It runs the 20 questions in `eval/questions.json` through the full pipeline, compares each result with the reference query result, and prints execution accuracy plus a markdown report you can attach or quote.

Comparison rules: column names are ignored, row order is ignored, floats are compared at two decimals. Column position counts, because a query that returns a different shape of answer is a different answer; when both results carry the same column names, the names are used to line them up. Progress is checkpointed, so `--resume` continues an interrupted run instead of starting over.

### Measured result

16 December 2026, `gemini-flash-lite-latest` through Google AI Studio, all 20 questions, SQL execution accuracy only (the written summary is not part of the score):

| | |
| --- | --- |
| execution accuracy | **17 / 20 (85%)** |
| full report | [`eval/report.md`](eval/report.md) |

The three misses are answer-shape disagreements, not broken SQL. On one question the model returned only product names where the reference also returns the stock level, on another it added category and price to the answer, and on the third it returned a ratio where the reference returns a percentage.

`gemini-flash-latest` did not produce this number: from the machine that ran the benchmark every call to it timed out at 40 s, so the faster Flash variant ran the questions. Run `python scripts/evaluate.py --model <model>` to score a different one.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

58 tests cover the guardrails (what must pass and what must be refused), schema introspection, the read-only connection, query timeouts, the repair loop, chart selection, and the accuracy comparison itself.

## Project structure

```text
├── src/
│   ├── app.py          Streamlit UI (Arabic/English)
│   ├── pipeline.py     question -> SQL -> validation -> execution -> report
│   ├── db.py           connect, introspect, describe any SQLite/PostgreSQL database
│   ├── guardrails.py   SQL safety layer
│   ├── executor.py     run a query with a timeout
│   ├── llm.py          one client for any OpenAI-compatible model
│   ├── report.py       written answer, chart choice, table
│   ├── evaluation.py   execution-accuracy comparison
│   └── config.py       settings and provider presets
├── scripts/evaluate.py 20-question benchmark
├── eval/questions.json questions + reference SQL
├── database/           demo schema, demo data, build script
├── tests/              pytest suite
└── docs/screenshot.png
```

## Demo data

`database/mock_data.sql` is deterministic demo data: 24 customers across five countries, 15 products with a `cost_price` so profit is answerable, 70 orders from September to December 2026 with statuses, and 137 order items. Two products are never ordered and two customers never order, so "never sold" and "no orders" questions have a real answer. `python database/create_db.py` rebuilds `database/ecommerce.db` from it.

## Roadmap

- Saved reports and a scheduled email of a recurring question.
- A semantic layer for business terms (`revenue` = which column, exactly).
- Row-level permissions per user, so one deployment can serve a whole company.
- Query cache for repeated questions.
