"""Live baseline run for evalforge.

Calls the real Gemini and Groq APIs through Sherif's connector helper
scripts (the keys live in the connectors, never in this file, never in
a log). Every answer is scored by the deterministic rubric and by a
Gemini judge, stored in SQLite as it lands, and summarised into the
leaderboard report.

Usage:
    python scripts/run_baseline.py --db evalforge.db --out eval/results
    python scripts/run_baseline.py --db evalforge.db --out eval/results --limit 10
    python scripts/run_baseline.py --db evalforge.db --out eval/results --resume <run_id>

If a provider reports a daily quota limit, the run stops at once, the
partial run is kept in the database, and no final report is written:
partial numbers are never published as final.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evalforge.leaderboard import leaderboard, leaderboard_markdown, summarise_run
from evalforge.runner import run_sync
from evalforge.store import Store
from evalforge.tasks import load_tasks

GEMINI_HELPER = Path.home() / "workspace/custom-connectors/custom.gemini/bin/gemini_chat.py"
GROQ_HELPER = Path.home() / "workspace/custom-connectors/custom.groq/bin/groq_chat.py"

HELPERS = {
    "gemini-3.5-flash-lite": (str(GEMINI_HELPER), "gemini-3.5-flash-lite"),
    "openai/gpt-oss-120b": (str(GROQ_HELPER), "openai/gpt-oss-120b"),
}
JUDGE_MODEL = "gemini-3.5-flash-lite"


class DailyQuotaHit(RuntimeError):
    """A provider said its daily quota is exhausted. Stop, do not retry."""


def helper_call(helper: str, model: str, prompt: str,
                max_tokens: int, retries: int = 2):
    """One helper call with backoff on transient rate limits."""
    started = time.monotonic()
    attempt = 0
    while True:
        attempt += 1
        proc = subprocess.run(
            [sys.executable, helper, "--model", model,
             "--max-tokens", str(max_tokens), prompt],
            capture_output=True, text=True, timeout=120,
        )
        latency_ms = (time.monotonic() - started) * 1000.0
        if proc.returncode == 0:
            return proc.stdout.strip(), latency_ms, len(prompt), len(proc.stdout)
        error = proc.stderr.strip()[:400]
        low = error.lower()
        if "daily" in low and "429" in error:
            raise DailyQuotaHit(f"{model}: {error}")
        if "429" in error and attempt <= retries:
            wait = 20 * attempt
            print(f"  rate limited, waiting {wait}s (attempt {attempt})", flush=True)
            time.sleep(wait)
            continue
        raise RuntimeError(f"{model} call failed: {error}")


def make_model_call(model: str):
    helper, helper_model = HELPERS[model]

    def call(prompt: str, system: str | None, max_tokens: int):
        full = f"{system}\n\n{prompt}" if system else prompt
        return helper_call(helper, helper_model, full, max_tokens)

    return call


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the live evalforge baseline.")
    parser.add_argument("--db", default="evalforge.db")
    parser.add_argument("--out", default="eval/results")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--concurrency", type=int, default=3)
    parser.add_argument("--models", nargs="*",
                        default=["gemini-3.5-flash-lite", "openai/gpt-oss-120b"])
    parser.add_argument("--no-judge", action="store_true")
    args = parser.parse_args()

    tasks = load_tasks()
    if args.limit:
        tasks = tasks[: args.limit]
    print(f"tasks: {len(tasks)}  models: {args.models}", flush=True)

    store = Store(args.db)
    judge_call = None if args.no_judge else make_model_call(JUDGE_MODEL)
    run_ids: list[str] = []
    try:
        for model in args.models:
            print(f"running {model} ...", flush=True)
            run_id = run_sync(
                store, tasks, model,
                make_model_call(model),
                judge_call or make_model_call(model),
                run_name=f"baseline {model}",
                judge=not args.no_judge,
                concurrency=args.concurrency,
            )
            run_ids.append(run_id)
            summary = summarise_run(store, run_id)
            print(f"  done: mean={summary['mean_combined']} "
                  f"pass_rate={summary['pass_rate']:.1%} "
                  f"safety_failures={summary['safety_failures']} "
                  f"gate={summary['gate']}", flush=True)
    except DailyQuotaHit as exc:
        print(f"STOPPED: daily quota hit: {exc}", flush=True)
        print("Partial results are kept in the database. "
              "No final report was written.", flush=True)
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    board = leaderboard(store)
    report = {
        "generated_by": "evalforge baseline",
        "run_ids": run_ids,
        "judge_model": JUDGE_MODEL if not args.no_judge else None,
        "tasks": len(tasks),
        "leaderboard": board,
    }
    (out_dir / "baseline.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "BASELINE-REPORT.md").write_text(
        "# evalforge baseline report\n\n"
        f"Judge model: {JUDGE_MODEL if not args.no_judge else 'none (deterministic only)'}\n\n"
        f"Tasks: {len(tasks)}\n\n"
        + leaderboard_markdown(store, title="evalforge baseline leaderboard")
        + "\n",
        encoding="utf-8",
    )
    print(f"report written to {out_dir / 'BASELINE-REPORT.md'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
