"""Streamlit front end: ask a question, get a written answer, a chart and the table.

Run with:  streamlit run src/app.py
"""
from __future__ import annotations

import html
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import streamlit as st  # noqa: E402

from src.config import PROVIDER_PRESETS, load_settings  # noqa: E402
from src.db import Database  # noqa: E402
from src.llm import LLMClient, LLMConfig  # noqa: E402
from src.pipeline import Pipeline  # noqa: E402

TEXT = {
    "ar": {
        "title": "اسأل قاعدة البيانات",
        "subtitle": "اكتب سؤالك بالعربي العادي، والنظام يترجمه لـ SQL آمن وينفذه ويرجعلك تقرير: إجابة + جدول + رسم.",
        "question": "سؤالك",
        "placeholder": "مثال: نسبة مبيعات كل فئة من إجمالي المبيعات في نوفمبر ٢٠٢٦",
        "ask": "اعمل التقرير",
        "examples": "أسئلة جاهزة",
        "sidebar": "الإعدادات",
        "provider": "المزوّد",
        "base_url": "عنوان الـ API",
        "model": "اسم الموديل",
        "api_key": "المفتاح",
        "database": "قاعدة البيانات",
        "upload": "أو ارفع ملف SQLite",
        "max_rows": "أقصى عدد صفوف",
        "answer": "الإجابة",
        "table": "البيانات",
        "sql": "الـ SQL اللي اتنفذ",
        "attempts": "عدد المحاولات",
        "warnings": "ملاحظات",
        "download": "تحميل CSV",
        "rows": "صفوف",
        "elapsed": "زمن التنفيذ",
        "schema": "الجداول اللي النظام قرأها لوحده",
        "no_rows": "مفيش صفوف مطابقة.",
        "error": "حصل خطأ",
        "lang": "اللغة",
    },
    "en": {
        "title": "Ask your database",
        "subtitle": "Type a normal question. The system writes safe SQL, runs it, and returns a report: answer, table, chart.",
        "question": "Your question",
        "placeholder": "e.g. the share of each category in total sales in November 2026",
        "ask": "Build the report",
        "examples": "Example questions",
        "sidebar": "Settings",
        "provider": "Provider",
        "base_url": "API base URL",
        "model": "Model",
        "api_key": "API key",
        "database": "Database",
        "upload": "or upload a SQLite file",
        "max_rows": "Max rows",
        "answer": "Answer",
        "table": "Data",
        "sql": "SQL that ran",
        "attempts": "Attempts",
        "warnings": "Notes",
        "download": "Download CSV",
        "rows": "rows",
        "elapsed": "Elapsed",
        "schema": "Tables the system read by itself",
        "no_rows": "No matching rows.",
        "error": "Something went wrong",
        "lang": "Language",
    },
}

EXAMPLES = {
    "ar": [
        "نسبة مبيعات كل فئة من إجمالي المبيعات في نوفمبر ٢٠٢٦",
        "أعلى ٥ عملاء في الربح خلال الفترة من سبتمبر لديسمبر ٢٠٢٦",
        "إجمالي المبيعات والأرباح لكل شهر في ٢٠٢٦",
        "أسماء العملاء اللي من مصر وإيميلاتهم",
    ],
    "en": [
        "Revenue and profit per month in 2026",
        "Top 5 customers by profit between September and December 2026",
        "Which products were never ordered?",
        "Average order value for customers from Egypt vs Saudi Arabia",
    ],
}


def main() -> None:
    st.set_page_config(page_title="Ask your database", page_icon="📊", layout="wide")
    settings = load_settings()

    lang = st.sidebar.radio(TEXT["ar"]["lang"], ["ar", "en"], index=0, horizontal=True)
    t = TEXT[lang]

    with st.sidebar:
        st.subheader(t["sidebar"])
        provider_options = ["custom"] + list(PROVIDER_PRESETS)
        provider = st.selectbox(
            t["provider"],
            provider_options,
            index=provider_options.index(settings.provider) if settings.provider in provider_options else 0,
        )
        preset = PROVIDER_PRESETS.get(provider, {})
        base_url = st.text_input(t["base_url"], value=settings.llm_base_url or preset.get("base_url", ""))
        model = st.text_input(t["model"], value=settings.llm_model or preset.get("model", ""))
        api_key = st.text_input(
            t["api_key"],
            value=settings.llm_api_key,
            type="password",
            help=preset.get("api_key_hint", ""),
        )
        database_url = st.text_input(t["database"], value=settings.database_url)
        uploaded = st.file_uploader(t["upload"], type=["db", "sqlite", "sqlite3"])
        if uploaded is not None:
            suffix = Path(uploaded.name).suffix or ".db"
            target = Path(tempfile.mkdtemp()) / f"uploaded{suffix}"
            target.write_bytes(uploaded.getbuffer())
            database_url = str(target)
        max_rows = st.slider(t["max_rows"], min_value=10, max_value=5000, value=settings.max_rows, step=10)

    st.title(t["title"])
    st.caption(t["subtitle"])

    if "question" not in st.session_state:
        st.session_state.question = ""

    st.write(t["examples"])
    for start in range(0, len(EXAMPLES[lang]), 2):
        columns = st.columns(2)
        for column, example in zip(columns, EXAMPLES[lang][start:start + 2]):
            if column.button(example, width="stretch"):
                st.session_state.question = example
                st.session_state.auto_run = True

    question = st.text_area(t["question"], key="question", placeholder=t["placeholder"], height=90)
    run = st.button(t["ask"], type="primary") or st.session_state.pop("auto_run", False)

    if run and question.strip():
        with st.spinner("..." if lang == "ar" else "Working..."):
            try:
                answer = ask(question.strip(), settings, base_url, model, api_key, database_url, max_rows)
                st.session_state.answer = answer
                st.session_state.answer_error = ""
            except Exception as exc:  # noqa: BLE001 - shown to the user as-is
                st.session_state.answer = None
                st.session_state.answer_error = str(exc)

    error = st.session_state.get("answer_error")
    if error:
        st.error(f"{t['error']}: {error}")

    answer = st.session_state.get("answer")
    if answer:
        render_answer(answer, t, lang)


def ask(question, settings, base_url, model, api_key, database_url, max_rows):
    llm = LLMClient(
        LLMConfig(
            base_url=base_url,
            model=model,
            api_key=api_key,
            temperature=settings.llm_temperature,
        )
    )
    database = Database(database_url, timeout_s=settings.query_timeout_s)
    pipeline = Pipeline(
        database,
        llm,
        max_rows=max_rows,
        max_attempts=settings.max_attempts,
        query_timeout_s=settings.query_timeout_s,
    )
    return pipeline.ask(question)


def render_answer(answer, t: dict, lang: str) -> None:
    report = answer.report
    dataframe = report.dataframe

    st.subheader(t["answer"])
    direction = "rtl" if lang == "ar" else "ltr"
    align = "right" if lang == "ar" else "left"
    st.markdown(
        f"<div style='direction:{direction};text-align:{align};font-size:1.05rem;line-height:1.9'>"
        f"{html.escape(report.answer)}</div>",
        unsafe_allow_html=True,
    )
    if report.note:
        st.caption(report.note)

    if report.chart is not None and not dataframe.empty:
        chart = report.chart
        if chart.kind == "kpi" and chart.y:
            value = dataframe.iloc[0][chart.y[0]]
            st.metric(label=str(chart.y[0]), value=f"{value:,.2f}" if isinstance(value, float) else f"{value:,}")
        elif chart.kind in {"bar", "line"} and chart.x and chart.y:
            frame = dataframe.copy()
            frame[chart.x] = frame[chart.x].astype(str)
            frame = frame.sort_values(chart.x) if chart.kind == "line" else frame
            indexed = frame.set_index(chart.x)[chart.y]
            if chart.kind == "bar":
                st.bar_chart(indexed)
            else:
                st.line_chart(indexed)

    if dataframe.empty:
        st.info(t["no_rows"])
    else:
        st.subheader(t["table"])
        st.dataframe(dataframe, width="stretch", hide_index=True)
        st.download_button(
            t["download"],
            data=dataframe.to_csv(index=False).encode("utf-8-sig"),
            file_name="report.csv",
            mime="text/csv",
        )

    meta = f"{t['rows']}: {report.row_count} · {t['elapsed']}: {answer.result.elapsed_ms} ms · {t['attempts']}: {answer.attempts}"
    st.caption(meta)

    with st.expander(t["sql"]):
        st.code(answer.sql, language="sql")
        if answer.warnings:
            st.write(f"**{t['warnings']}**")
            for warning in answer.warnings:
                st.write(f"- {warning}")


if __name__ == "__main__":
    main()
