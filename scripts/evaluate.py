"""Measure execution accuracy of the assistant on the 20-question benchmark.

    python scripts/evaluate.py
    python scripts/evaluate.py --limit 5 --verbose
    python scripts/evaluate.py --out eval/results/latest.md
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.config import load_settings  # noqa: E402
from src.db import Database  # noqa: E402
from src.evaluation import accuracy, load_questions, run_benchmark, to_markdown  # noqa: E402
from src.llm import LLMClient, LLMConfig  # noqa: E402
from src.pipeline import Pipeline  # noqa: E402


def main() -> int:
    settings = load_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", default=str(REPO_ROOT / "eval/questions.json"))
    parser.add_argument("--database", default=settings.database_url)
    parser.add_argument("--base-url", default=settings.llm_base_url)
    parser.add_argument("--model", default=settings.llm_model)
    parser.add_argument("--api-key", default=settings.llm_api_key)
    parser.add_argument("--limit", type=int, default=0, help="only run the first N questions")
    parser.add_argument("--max-rows", type=int, default=settings.max_rows)
    parser.add_argument("--max-attempts", type=int, default=settings.max_attempts)
    parser.add_argument("--out", default="", help="write a markdown report to this path")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    if not args.model or not args.base_url:
        print("Set LLM_BASE_URL and LLM_MODEL in .env (or pass --base-url/--model).", file=sys.stderr)
        return 2

    questions = load_questions(args.questions)
    if args.limit:
        questions = questions[: args.limit]

    database = Database(args.database, timeout_s=settings.query_timeout_s)
    llm = LLMClient(
        LLMConfig(
            base_url=args.base_url,
            model=args.model,
            api_key=args.api_key,
            temperature=0.0,
        )
    )
    pipeline = Pipeline(
        database,
        llm,
        max_rows=args.max_rows,
        max_attempts=args.max_attempts,
        query_timeout_s=settings.query_timeout_s,
    )

    def report(result) -> None:
        mark = "PASS" if result.passed else "FAIL"
        print(f"[{result.id:>2}] {mark}  {result.question}")
        if not result.passed and args.verbose:
            if result.error:
                print(f"       error: {result.error}")
            if result.generated_sql:
                print(f"       sql: {result.generated_sql}")

    results = run_benchmark(pipeline, questions, on_progress=report)
    passed = sum(1 for result in results if result.passed)
    print()
    print(f"execution accuracy: {passed}/{len(results)} ({accuracy(results) * 100:.1f}%)")

    if args.out:
        out_path = Path(args.out)
        if not out_path.is_absolute():
            out_path = REPO_ROOT / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        markdown = to_markdown(results, model=args.model, database=args.database)
        markdown += f"\n_generated {datetime.now().isoformat(timespec='seconds')}_\n"
        out_path.write_text(markdown, encoding="utf-8")
        print(f"report written to {out_path}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
