"""One small client for any OpenAI-compatible model.

The app is not tied to a vendor: point it at a base URL, a model name and a
key, and it works the same with Gemini, OpenAI, Groq, OpenRouter, a local
Ollama/LM Studio model or a company gateway.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

LANGUAGE_NAMES = {"ar": "Arabic", "en": "English"}

SQL_SYSTEM_PROMPT = """You translate a business question into one read-only SQL query.

Rules:
- Target engine: {dialect}
- Use only the tables, columns and join paths in the schema below.
- Return the SQL only: no markdown, no comments, no explanation.
- One statement, starting with SELECT (a WITH ... SELECT is fine).
- Never write, update, delete or change anything.
- Filter text columns with the values that are actually stored, which the schema lists under "stored values include". The question may be in Arabic while the data is stored in English, or the other way round.
- When the question asks for a rate, percentage or share, compute it in SQL with an explicit denominator.
- When the question asks for a period such as a month, filter on the date column with explicit date literals.
- Alias computed columns with readable names, in the language of the question.

Schema:
{schema}"""

ANSWER_SYSTEM_PROMPT = """You are a data analyst writing the opening of a short report.

Rules:
- Answer the question using only the rows below. Do not invent numbers.
- Two or three sentences, plain prose, no bullet points, no SQL, no headings.
- Put the key numbers in the text and name the period or group they belong to.
- Write in {language}.
- If the rows are empty, say plainly that the database returned no matching rows and name the most likely filter to check."""


class LLMError(RuntimeError):
    """Raised when the model cannot be reached or returns nothing usable."""


@dataclass
class LLMConfig:
    base_url: str
    model: str
    api_key: str
    temperature: float = 0.0
    timeout_s: int = 90
    max_tokens: int = 1024


class LLMClient:
    """Thin wrapper around the OpenAI SDK, so any compatible endpoint works."""

    def __init__(self, config: LLMConfig):
        self.config = config
        self._client = None

    # ------------------------------------------------------------------ plumbing
    @property
    def client(self):
        if self._client is None:
            try:
                from openai import OpenAI
            except ImportError as exc:  # pragma: no cover - install issue
                raise LLMError("the openai package is missing: pip install openai") from exc
            self._client = OpenAI(
                base_url=self.config.base_url or None,
                api_key=self.config.api_key or "not-needed",
                timeout=self.config.timeout_s,
            )
        return self._client

    def chat(self, messages: list[dict], *, temperature: float | None = None) -> str:
        try:
            response = self.client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                temperature=self.config.temperature if temperature is None else temperature,
                max_tokens=self.config.max_tokens,
            )
        except Exception as exc:
            raise LLMError(f"{self.config.model}: {exc}") from exc

        content = (response.choices[0].message.content or "").strip() if response.choices else ""
        if not content:
            raise LLMError("the model returned an empty response")
        return content

    # ------------------------------------------------------------------ prompts
    def sql_for(
        self,
        question: str,
        schema: str,
        dialect: str = "sqlite",
        *,
        previous_sql: str | None = None,
        feedback: str | None = None,
    ) -> str:
        system = SQL_SYSTEM_PROMPT.format(dialect=dialect, schema=schema)
        user = f"Question: {question}"
        if previous_sql:
            user = (
                f"Question: {question}\n\n"
                f"Your previous attempt was:\n{previous_sql}\n\n"
                f"{feedback or 'That attempt did not work.'}\n"
                "Return one corrected query."
            )
        return self.chat([{"role": "system", "content": system}, {"role": "user", "content": user}])

    def answer_for(
        self,
        question: str,
        sql: str,
        dataframe: pd.DataFrame,
        language: str = "en",
        *,
        row_count: int | None = None,
    ) -> str:
        language_name = LANGUAGE_NAMES.get(language, "English")
        rows_text = _frame_to_markdown(dataframe)
        total = row_count if row_count is not None else len(dataframe)
        user = (
            f"Question: {question}\n\n"
            f"Query used:\n{sql}\n\n"
            f"Rows returned: {total}\n\n"
            f"Rows (first {len(dataframe)}):\n{rows_text}"
        )
        return self.chat(
            [
                {"role": "system", "content": ANSWER_SYSTEM_PROMPT.format(language=language_name)},
                {"role": "user", "content": user},
            ],
            temperature=0.2,
        )


def _frame_to_markdown(dataframe: pd.DataFrame, max_rows: int = 40) -> str:
    if dataframe.empty:
        return "(no rows)"
    frame = dataframe.head(max_rows).copy()
    for column in frame.columns:
        if pd.api.types.is_float_dtype(frame[column]):
            frame[column] = frame[column].map(lambda v: f"{v:,.2f}" if pd.notna(v) else "")
    header = "| " + " | ".join(str(c) for c in frame.columns) + " |"
    divider = "| " + " | ".join("---" for _ in frame.columns) + " |"
    body = "\n".join(
        "| " + " | ".join(str(value) for value in row) + " |" for row in frame.itertuples(index=False)
    )
    return "\n".join([header, divider, body])
