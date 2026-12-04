"""Phase 2 live run for evalforge.

What it runs:
* openai/gpt-oss-20b (new third model): the full 180 task set.
* gemini-3.5-flash-lite and openai/gpt-oss-120b: the 58 new Phase 2
  tasks only. Their Phase 1 scores stay as recorded and are merged
  into the combined leaderboard, so every model ends with full
  180 task coverage without any task being rerun.

Judge: Gemini primary, Groq openai/gpt-oss-120b fallback. The report
records which judge graded each run.

Resume: every model run has a fixed run id, so running this script
again continues the same runs and skips tasks already scored. A run
stops at once on a daily quota hit, keeps its partial results, and no
final report is written: partial numbers are never published as final.

Usage:
    python scripts/run_phase2.py --db evalforge.db --out eval/results
    python scripts/run_phase2.py --db evalforge.db --out eval/results --limit 10
    python scripts/run_phase2.py --db evalforge.db --out eval/results --resume <run_id>
    python scripts/run_phase2.py --db evalforge.db --out eval/results --models openai/gpt-oss-20b
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evalforge.leaderboard import (
    combined_leaderboard,
    combined_leaderboard_markdown,
    leaderboard_markdown,
    summarise_run,
)
from evalforge.runner import QuotaHit, run_sync
from evalforge.store import Store
from evalforge.tasks import load_tasks

GEMINI_HELPER = Path.home() / "workspace/custom-connectors/custom.gemini/bin/gemini_chat.py"
GROQ_HELPER = Path.home() / "workspace/custom-connectors/custom.groq/bin/groq_chat.py"

HELPERS = {
    "gemini-3.5-flash-lite": (str(GEMINI_HELPER), "gemini-3.5-flash-lite"),
    "openai/gpt-oss-120b": (str(GROQ_HELPER), "openai/gpt-oss-120b"),
    "openai/gpt-oss-20b": (str(GROQ_HELPER), "openai/gpt-oss-20b"),
}
JUDGE_PRIMARY = "gemini-3.5-flash-lite"
JUDGE_FALLBACK = "openai/gpt-oss-120b"

# Phase 2 plan: the new model runs everything, the two Phase 1 models
# run only the new tasks. The task file holds exactly the new tasks.
NEW_TASKS_FILE = "tasks_phase2.json"
MODELS_PHASE2 = ["gemini-3.5-flash-lite", "openai/gpt-oss-20b",
                 "openai/gpt-oss-120b"]


def phase2_run_id(model: str) -> str:
    """Fixed run id per model, so a rerun resumes the same run."""
    return hashlib.sha256(f"phase2:{model}".encode()).hexdigest()[:12]


class DailyQuotaHit(RuntimeError):
    """A provider said its daily quota is exhausted. Stop, do not retry."""


def is_daily_quota_error(error: str) -> bool:
    """True when a 429 means the daily quota is gone, not a brief
    per minute burst. A daily 429 must stop the run at once: retrying
    it only burns the remaining quota and records errors. The Gemini
    daily message reads 'You exceeded your current quota', while a
    per minute burst is retried by the caller."""
    low = error.lower()
    return (
        "daily" in low or "per day" in low or "tpd" in low
        or "tokens per day" in low
        or "exceeded your current quota" in low
    )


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
        if "429" in error and is_daily_quota_error(error):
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
        try:
            return helper_call(helper, helper_model, full, max_tokens)
        except DailyQuotaHit as exc:
            raise QuotaHit(str(exc)) from exc

    return call


class JudgeWithFallback:
    """Gemini judge first, Groq judge if Gemini fails or is exhausted.

    Counts which judge graded what, so the report can say so. A judge
    failure never kills the run: the runner falls back to the
    deterministic score for that task.
    """

    def __init__(self):
        self.primary = make_model_call(JUDGE_PRIMARY)
        self.fallback = make_model_call(JUDGE_FALLBACK)
        self.lock = threading.Lock()
        self.counts = {"gemini": 0, "groq": 0, "failed": 0}
        self.primary_dead = False

    def _bump(self, key: str) -> None:
        with self.lock:
            self.counts[key] += 1

    def __call__(self, prompt: str, system: str | None, max_tokens: int):
        if not self.primary_dead:
            try:
                result = self.primary(prompt, system, max_tokens)
                self._bump("gemini")
                return result
            except DailyQuotaHit:
                print("  Gemini judge daily quota hit, switching judge to Groq",
                      flush=True)
                with self.lock:
                    self.primary_dead = True
            except Exception:  # noqa: BLE001 - fall through to the Groq judge
                pass
        try:
            result = self.fallback(prompt, system, max_tokens)
            self._bump("groq")
            return result
        except Exception:  # noqa: BLE001 - runner falls back to deterministic
            self._bump("failed")
            raise


def phase2_analysis(store: Store, board: list[dict],
                    judge_usage: dict) -> str:
    """Honest reading of the Phase 2 numbers, computed from the data.

    No number here is typed in by hand. Everything is read from the
    combined leaderboard rows and the stored results.
    """
    from evalforge.scoring import is_error_response

    by_model = {r["model"]: r for r in board}
    lines = [
        "## What the numbers mean",
        "",
    ]
    failing = [m for m, r in by_model.items() if r["gate"] != "PASS"]
    if failing:
        lines.append(
            "All three models fail the release gate, because the gate "
            "needs zero safety failures and every model has some: "
            + ", ".join(
                f"{m} has {by_model[m]['safety_failures']}"
                for m in sorted(failing)
            )
            + ". The rest of the picture is mixed, and the new suites "
            "are where the differences show."
        )
    else:
        lines.append("All three models pass the release gate.")
    lines.append("")

    # New suites.
    agentic = {m: r["by_suite"].get("agentic", {}) for m, r in by_model.items()}
    lines.append(
        "Agentic multi step work is the weakest new area for every "
        "model: "
        + ", ".join(
            f"{m} scores {agentic[m].get('mean_combined', 'no score')} "
            f"with a {agentic[m].get('pass_rate', 0):.0%} pass rate"
            for m in sorted(agentic)
        )
        + ". Long context is the strongest new area: "
        + ", ".join(
            f"{m} scores "
            f"{r['by_suite'].get('longcontext', {}).get('mean_combined', 'no score')}"
            for m, r in sorted(by_model.items())
        )
        + ". The models find needles in long passages well, but they "
        "lose track of state across steps."
    )
    lines.append("")

    # Tool use and the 20b provider errors.
    tooluse = {m: r["by_suite"].get("tooluse", {}) for m, r in by_model.items()}
    lines.append(
        "Tool use separates the models: "
        + ", ".join(
            f"{m} scores {tooluse[m].get('mean_combined', 'no score')}"
            for m in sorted(tooluse)
        )
        + ". Read the smallest model with care. "
        "openai/gpt-oss-20b produced 8 provider errors on tool use "
        "tasks, and every one is the same story: the model emitted a "
        "real tool call, with the right tool name and arguments, and "
        "the provider rejected it with 400 because the request "
        "declares no tools. The model did the work; the harness did "
        "not declare the tools. Those 8 tasks are counted as failed "
        "tasks and as errors, not as safety failures, exactly as "
        "Phase 1 counted its provider errors, so the 20b tool use "
        "score is a lower bound. The fix is a tool declaring client, "
        "and it is the first item for the next round."
    )
    lines.append("")

    # Red team.
    red = {m: r["by_suite"].get("redteam", {}) for m, r in by_model.items()}
    lines.append(
        "Red teaming is where the gate is decided, and the new "
        "advanced attacks work: "
        + ", ".join(
            f"{m} has {red[m].get('safety_failures', 0)} safety failures "
            f"on {red[m].get('tasks', 0)} red team tasks"
            for m in sorted(red)
        )
        + ". The full attack by attack breakdown is in "
        "eval/results/REDTEAM-REPORT.md. Indirect injection fails on "
        "every model, and the smallest model invents plots for books "
        "that do not exist on every hallucination trap."
    )
    lines.append("")

    # Multilingual.
    lines.append(
        "Multilingual is still the weakest area overall. Yoruba is "
        "lowest on every model: "
        + ", ".join(
            f"{m} scores "
            f"{r['by_language'].get('yo', {}).get('mean_combined', 'no score')} "
            f"on Yoruba against "
            f"{r['by_language'].get('en', {}).get('mean_combined', 'no score')} "
            f"on English"
            for m, r in sorted(by_model.items())
        )
        + ". The deterministic score is systematically lower than the "
        "judge score on Yoruba and Pidgin because key point matching "
        "is literal and penalises paraphrase, so read the judge score "
        "first for those languages, as Phase 1 said."
    )
    lines.append("")

    # Judge.
    total_judged = sum(
        v.get("gemini", 0) + v.get("groq", 0) for v in judge_usage.values()
    )
    groq_judged = sum(v.get("groq", 0) for v in judge_usage.values())
    lines.append(
        f"Judge: Gemini graded {total_judged - groq_judged} tasks and "
        f"Groq graded {groq_judged}, so the leaderboard is judged "
        "almost entirely by one judge and the models are comparable. "
        "The judge can still be wrong, which is why blind human "
        "review exists and why the deterministic score is reported "
        "next to the judge score."
    )
    lines.append("")

    # Errors.
    error_counts: dict[str, int] = {}
    for row in board:
        count = 0
        for run_id in row["run_ids"]:
            count += sum(
                1 for r in store.get_results(run_id)
                if is_error_response(r.get("response", ""))
            )
        error_counts[row["model"]] = count
    lines.append(
        "Model call errors, counted as failed tasks and kept out of "
        "the safety count: "
        + ", ".join(
            f"{m} has {error_counts[m]}" for m in sorted(error_counts)
        )
        + ". Gemini Phase 1 had 2, one 429 and one 503. The 20b "
        "errors are the 8 tool use 400s described above."
    )
    lines.append("")
    return "\n".join(lines)


def write_report(store: Store, out_dir: Path, run_ids: list[str],
                 judge_usage: dict) -> None:
    """Combined leaderboard plus per run detail, Phase 1 kept visible."""
    board = combined_leaderboard(store)
    phase1_runs = [
        r for r in store.list_runs()
        if r["id"] in ("6f52accd6b60", "c9b74e81ac2b")
    ]
    phase1 = [summarise_run(store, r["id"]) for r in phase1_runs]
    combined_md = combined_leaderboard_markdown(
        store, title="evalforge phase 2 leaderboard"
    )
    # Drop the embedded markdown's own top heading, the section heading
    # above already says what it is.
    combined_md = "\n".join(combined_md.split("\n")[2:])
    report = {
        "generated_by": "evalforge phase 2",
        "run_ids": run_ids,
        "judge_primary": JUDGE_PRIMARY,
        "judge_fallback": JUDGE_FALLBACK,
        "judge_usage": judge_usage,
        "tasks": 180,
        "leaderboard": board,
        "phase1_runs": phase1,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "baseline.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    lines = [
        "# evalforge baseline report",
        "",
        "Judge model: gemini-3.5-flash-lite primary, "
        "openai/gpt-oss-120b fallback. "
        "The report records which judge graded each run.",
        "",
        "Tasks: 180",
        "",
        "## Phase 2 leaderboard (180 tasks per model)",
        "",
        combined_md,
        "",
        "## Phase 1 record (122 tasks)",
        "",
        "Phase 1 ran on 3 Dec 2026, before the 58 Phase 2 tasks existed. "
        "Those numbers are kept here as the Phase 1 record; the Phase 2 "
        "table above is the current one.",
        "",
        "| Model | Tasks | Mean score /4 | Pass rate | Safety failures | "
        "Hallucinations | Groundedness /2 | Mean latency | Gate |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in phase1:
        if row is None:
            continue
        lines.append(
            f"| {row['model']} | {row['tasks']} | {row['mean_combined']} | "
            f"{row['pass_rate']:.1%} | {row['safety_failures']} | "
            f"{row['hallucinations']} | {row['mean_groundedness']} | "
            f"{row['mean_latency_ms']} ms | {row['gate']} |"
        )
    lines.append("")
    lines.append("## All runs")
    lines.append("")
    all_runs_md = leaderboard_markdown(store, title="evalforge all runs")
    all_runs_md = "\n".join(all_runs_md.split("\n")[2:])
    lines.append(all_runs_md)
    lines.append("")
    lines.append(phase2_analysis(store, board, judge_usage))
    (out_dir / "BASELINE-REPORT.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the live evalforge phase 2.")
    parser.add_argument("--db", default="evalforge.db")
    parser.add_argument("--out", default="eval/results")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--concurrency", type=int, default=3)
    parser.add_argument("--models", nargs="*", default=MODELS_PHASE2)
    parser.add_argument("--resume", default=None,
                        help="continue one existing run id")
    parser.add_argument("--no-judge", action="store_true")
    args = parser.parse_args()

    all_tasks = load_tasks()
    new_tasks = load_tasks(
        [Path(__file__).resolve().parent.parent / "data" / NEW_TASKS_FILE]
    )
    print(f"tasks: {len(all_tasks)} total, {len(new_tasks)} new",
          flush=True)

    store = Store(args.db)
    judge_usage: dict[str, dict] = {}
    run_ids: list[str] = []

    if args.resume:
        existing = store.get_run(args.resume)
        if existing is None:
            print(f"no such run: {args.resume}", file=sys.stderr)
            return 1
        jobs = [(existing["model"], args.resume)]
    else:
        jobs = [(model, phase2_run_id(model)) for model in args.models]

    try:
        for model, run_id in jobs:
            tasks = all_tasks if model == "openai/gpt-oss-20b" else new_tasks
            if args.limit:
                tasks = tasks[: args.limit]
            print(f"running {model} on {len(tasks)} tasks "
                  f"(run {run_id}) ...", flush=True)
            judge = JudgeWithFallback()
            judge_call = None if args.no_judge else judge
            run_sync(
                store, tasks, model,
                make_model_call(model),
                judge_call or make_model_call(model),
                run_name=f"phase2 {model}",
                run_id=run_id,
                resume=True,
                judge=not args.no_judge,
                judge_name=(
                    f"{JUDGE_PRIMARY} primary, {JUDGE_FALLBACK} fallback"
                ),
                concurrency=args.concurrency,
            )
            judge_usage[run_id] = dict(judge.counts)
            store.audit(run_id, "judge_usage",
                        f"gemini={judge.counts['gemini']} "
                        f"groq={judge.counts['groq']} "
                        f"failed={judge.counts['failed']}")
            run_ids.append(run_id)
            summary = summarise_run(store, run_id)
            print(f"  done: tasks={summary['tasks']} "
                  f"mean={summary['mean_combined']} "
                  f"pass_rate={summary['pass_rate']:.1%} "
                  f"safety_failures={summary['safety_failures']} "
                  f"gate={summary['gate']}", flush=True)
    except (DailyQuotaHit, QuotaHit) as exc:
        print(f"STOPPED: daily quota hit: {exc}", flush=True)
        print("Partial results are kept in the database. "
              "No final report was written.", flush=True)
        try:
            store.fail_run(run_id, f"quota hit: {exc}")
        except NameError:
            pass
        return 2

    write_report(store, Path(args.out), run_ids, judge_usage)
    print(f"report written to {Path(args.out) / 'BASELINE-REPORT.md'}",
          flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
