"""Measure execution accuracy of the assistant on the 20-question benchmark.

    python scripts/evaluate.py                     # all questions, writes a report
    python scripts/evaluate.py --limit 5 --resume  # work through a few at a time
    python scripts/evaluate.py --sql-only          # skip the written summary, faster

Progress is checkpointed to eval/results/latest.json, so a rate-limited or
interrupted run continues where it stopped instead of starting over.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from src.config import load_settings  # noqa: E402
from src.db import Database  # noqa: E402
from src.evaluation import (  # noqa: E402
    accuracy,
    dicts_to_results,
    load_questions,
    results_to_dicts,
    run_benchmark,
    to_markdown,
)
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
    parser.add_argument("--limit", type=int, default=0, help="run at most N questions this pass")
    parser.add_argument("--resume", action="store_true", help="skip questions already in --json-out")
    parser.add_argument("--sql-only", action="store_true", help="skip the written summary call")
    parser.add_argument("--max-rows", type=int, default=settings.max_rows)
    parser.add_argument("--max-attempts", type=int, default=settings.max_attempts)
    parser.add_argument("--out", default="eval/results/latest.md", help="markdown report path")
    parser.add_argument("--json-out", default="eval/results/latest.json", help="checkpoint path")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    if not args.model or not args.base_url:
        print("Set LLM_BASE_URL and LLM_MODEL in .env (or pass --base-url/--model).", file=sys.stderr)
        return 2

    questions = load_questions(args.questions)
    json_path = Path(args.json_out) if Path(args.json_out).is_absolute() else REPO_ROOT / args.json_out
    json_path.parent.mkdir(parents=True, exist_ok=True)

    done: list[dict] = []
    if args.resume and json_path.exists():
        done = json.loads(json_path.read_text(encoding="utf-8"))
    done_ids = {item["id"] for item in done}

    pending = [question for question in questions if question["id"] not in done_ids]
    if args.limit:
        pending = pending[: args.limit]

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
        summarize=not args.sql_only,
    )

    def report(result) -> None:
        mark = "PASS" if result.passed else "FAIL"
        print(f"[{result.id:>2}] {mark}  {result.question}", flush=True)
        if not result.passed and args.verbose:
            if result.error:
                print(f"       error: {result.error}", flush=True)
            if result.generated_sql:
                print(f"       sql: {result.generated_sql}", flush=True)

    started = time.monotonic()
    fresh = run_benchmark(pipeline, pending, on_progress=report)
    done.extend(results_to_dicts(fresh))
    done.sort(key=lambda item: item["id"])
    json_path.write_text(json.dumps(done, ensure_ascii=False, indent=2), encoding="utf-8")

    results = dicts_to_results(done)
    passed = sum(1 for result in results if result.passed)
    print()
    print(f"this pass: {len(fresh)} questions in {time.monotonic() - started:.0f}s")
    print(f"progress: {len(done)}/{len(questions)} questions, {passed} correct")

    if len(done) < len(questions):
        print("run again with --resume to continue")
        return 0

    print(f"execution accuracy: {passed}/{len(results)} ({accuracy(results) * 100:.1f}%)")
    out_path = Path(args.out) if Path(args.out).is_absolute() else REPO_ROOT / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    markdown = to_markdown(results, model=args.model, database=args.database)
    markdown += f"\n_generated {datetime.now().isoformat(timespec='seconds')}_\n"
    out_path.write_text(markdown, encoding="utf-8")
    print(f"report written to {out_path}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
