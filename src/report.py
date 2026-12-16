"""Turn a result set into something a non-technical employee can read."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

ARABIC_LETTERS = re.compile(r"[\u0600-\u06FF]")


@dataclass
class Chart:
    kind: str  # kpi | bar | line
    x: str | None = None
    y: list[str] = field(default_factory=list)
    title: str = ""


@dataclass
class Report:
    answer: str
    chart: Chart | None
    dataframe: pd.DataFrame
    row_count: int
    language: str
    note: str = ""


def detect_language(text: str) -> str:
    return "ar" if ARABIC_LETTERS.search(text or "") else "en"


def _looks_like_dates(series: pd.Series) -> bool:
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    if pd.api.types.is_numeric_dtype(series):
        return False
    sample = series.dropna().astype(str).head(50)
    if sample.empty:
        return False
    parsed = pd.to_datetime(sample, errors="coerce", format="mixed")
    return parsed.notna().mean() >= 0.8


def pick_chart(dataframe: pd.DataFrame) -> Chart | None:
    """Choose the simplest chart that fits the shape of the result."""
    if dataframe is None or dataframe.empty:
        return None

    numeric = [c for c in dataframe.columns if pd.api.types.is_numeric_dtype(dataframe[c])]
    if not numeric:
        return None

    if len(dataframe) == 1:
        return Chart(kind="kpi", y=numeric[:1], title=str(numeric[0]))

    date_columns = [c for c in dataframe.columns if c not in numeric and _looks_like_dates(dataframe[c])]
    if date_columns:
        return Chart(kind="line", x=date_columns[0], y=numeric[:2], title=str(date_columns[0]))

    label_columns = [c for c in dataframe.columns if c not in numeric and c not in date_columns]
    if label_columns and len(dataframe) <= 50:
        return Chart(kind="bar", x=label_columns[0], y=numeric[:2], title=str(label_columns[0]))

    if len(dataframe.columns) >= 2 and len(dataframe) <= 50:
        return Chart(kind="bar", x=str(dataframe.columns[0]), y=numeric[:2], title=str(dataframe.columns[0]))

    return None


def _format_number(value) -> str:
    if isinstance(value, float):
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{value:,}" if isinstance(value, int) else str(value)


def fallback_answer(dataframe: pd.DataFrame, language: str) -> str:
    """A written answer that never depends on the model being available."""
    if dataframe is None or dataframe.empty:
        return (
            "الاستعلام اشتغل لكن مفيش صفوف مطابقة للفلتر ده."
            if language == "ar"
            else "The query ran but no rows matched those filters."
        )

    rows = len(dataframe)
    if rows == 1:
        cells = "، ".join(f"{column}: {_format_number(value)}" for column, value in dataframe.iloc[0].items())
        return f"النتيجة صف واحد. {cells}." if language == "ar" else f"One row came back. {cells}."
    return (
        f"النتيجة {rows} صف، وأول صف هو {dataframe.iloc[0].to_dict()}."
        if language == "ar"
        else f"The result has {rows} rows; the first is {dataframe.iloc[0].to_dict()}."
    )


def build_report(question: str, sql: str, result, llm=None, *, max_rows_in_prompt: int = 40) -> Report:
    dataframe = result.to_dataframe()
    language = detect_language(question)
    chart = pick_chart(dataframe)

    answer = ""
    note = ""
    if llm is not None:
        try:
            answer = llm.answer_for(
                question=question,
                sql=sql,
                dataframe=dataframe.head(max_rows_in_prompt),
                language=language,
                row_count=len(dataframe),
            )
        except Exception as exc:  # a report without prose is still a report
            note = f"written answer unavailable ({exc})"
    if not answer:
        answer = fallback_answer(dataframe, language)

    return Report(
        answer=answer.strip(),
        chart=chart,
        dataframe=dataframe,
        row_count=len(dataframe),
        language=language,
        note=note,
    )
