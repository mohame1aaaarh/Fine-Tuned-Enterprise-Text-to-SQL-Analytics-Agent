# Text-to-SQL & Analytics Agent

Ask a business question in plain Arabic or English and get back a written answer, a chart and a table. No fine-tuning, no vendor lock-in: the app talks to any OpenAI-compatible endpoint (Gemini, OpenAI, Groq, OpenRouter, a local Ollama or LM Studio model, or a company gateway).

![The app answering an Arabic question with a written answer, a chart and a table](docs/screenshot.png)

## What it does

- **Reads the schema itself.** The tables, columns, join paths and the values actually stored are read from the database and handed to the model, so the same code works on a new database without rewriting prompts.
- **Writes one read-only query.** The SQL guard parses every statement and refuses anything that is not a single `SELECT` / `WITH ... SELECT`. No writes, ever.
- **Runs it safely.** Row limit and query timeout are enforced, and a failed query gets one repair attempt before the app reports it.
- **Answers, then charts.** The result comes back as a short written answer in the language of the question, plus a chart and the table underneath.
- **Knows the domain.** A skill pack of 12 domain sub-skills (sales, finance, inventory, HR, marketing, pricing, risk, SaaS, support, operations, product, web analytics) tells the model which formulas and definitions apply, so rates and shares are computed with an explicit denominator instead of guessed.

## Results

**17/20 (85%) execution accuracy** on a 20-question benchmark over a sample e-commerce database, model `gemini-flash-lite-latest`, first attempt per question. The three misses are listed in the report with the SQL the model produced.

Full report: [`eval/report.md`](eval/report.md)

## Quick start

```bash
git clone https://github.com/mohame1aaaarh/Fine-Tuned-Enterprise-Text-to-SQL-Analytics-Agent.git
cd Fine-Tuned-Enterprise-Text-to-SQL-Analytics-Agent
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env          # then set LLM_API_KEY
python database/create_db.py  # builds database/ecommerce.db with sample data
streamlit run src/app.py
```

The sidebar also lets you switch provider, model, database and row limit without touching the `.env` file.

## Configuration

Everything provider-specific lives in `.env`:

| Variable | Meaning |
| --- | --- |
| `LLM_PROVIDER` | preset name: `gemini`, `openai`, `groq`, `openrouter`, `ollama`, `lmstudio` |
| `LLM_BASE_URL` / `LLM_MODEL` | set these yourself instead of a preset, or point at a company gateway |
| `LLM_API_KEY` | the key for that endpoint |
| `DATABASE_URL` | `sqlite:///relative/path.db` or `postgresql://user:pass@host:5432/db` |
| `MAX_ROWS` / `QUERY_TIMEOUT_S` | result cap and statement timeout (defaults 500 rows, 15 s) |
| `MAX_ATTEMPTS` | how many times a failed query is repaired before giving up (default 2) |

## Evaluation

```bash
python scripts/evaluate.py            # all questions, writes eval/report.md
python scripts/evaluate.py --limit 5 --resume   # work through a few at a time
python scripts/evaluate.py --sql-only           # skip the written summary, faster
```

Progress is checkpointed to `eval/results/latest.json`, so an interrupted or rate-limited run continues where it stopped. Questions live in `eval/questions.json`.

## Project layout

```
src/config.py      settings and provider presets
src/llm.py         one small client for any OpenAI-compatible model
src/db.py          schema reading and the database connection
src/guardrails.py  SELECT-only SQL guard
src/executor.py    runs the query with row and time limits
src/pipeline.py    question -> SQL -> result -> report
src/report.py      the written answer
src/evaluation.py  the benchmark runner and accuracy
src/app.py         Streamlit front end
skills/            the skill pack: one main skill plus 12 domain sub-skills
eval/              questions, runner output and the report
tests/             pytest suite for the guard, executor, pipeline and report
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Limits

SQLite and PostgreSQL are supported. The agent is read-only by design: it answers questions about data, it does not change it. The accuracy figure comes from a 20-question benchmark, not from a production workload.
