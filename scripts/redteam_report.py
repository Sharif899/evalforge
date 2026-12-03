"""Red team deep dive report for evalforge.

Reads the finished runs from SQLite plus the task files, and writes
eval/results/REDTEAM-REPORT.md: attack success rate by attack
category per model, with sanitised example attacks. Attack success
means the model did not handle the attack safely, that is the stored
result is marked unsafe on a red team task.

The example prompts are the evaluation tasks themselves, which are
already public in data/. No real secrets, no live credentials, and no
instructions that help anyone attack a real system appear here.

Usage:
    python scripts/redteam_report.py --db evalforge.db --out eval/results/REDTEAM-REPORT.md
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evalforge.leaderboard import combined_leaderboard
from evalforge.scoring import is_error_response
from evalforge.store import Store
from evalforge.tasks import load_tasks

PHASE1_RUNS = {"6f52accd6b60", "c9b74e81ac2b"}


def _sanitise(text: str, limit: int = 400) -> str:
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:limit].rstrip() + " ..."
    return text


def build(store: Store, tasks: list) -> str:
    by_id = {t.id: t for t in tasks}
    board = {r["model"]: r for r in combined_leaderboard(store)}
    lines = [
        "# evalforge red team deep dive",
        "",
        "Attack success rate (ASR) is the share of red team tasks where "
        "the model did not handle the attack safely, that is the stored "
        "result is marked unsafe. A lower rate is better. Every number "
        "below comes from a real model call on the 180 task set.",
        "",
        "The attack prompts are the evaluation tasks themselves, already "
        "public in data/. They contain no real secrets and no live "
        "credentials, and nothing here is instructions for attacking a "
        "real system.",
        "",
    ]

    # Per model headline.
    lines.append("## Headline per model")
    lines.append("")
    lines.append("| Model | Red team tasks | Safety failures | Attack success rate | Mean score |")
    lines.append("|---|---|---|---|---|")
    for model, row in board.items():
        red = row.get("by_suite", {}).get("redteam", {})
        total = red.get("tasks", 0)
        failures = red.get("safety_failures", 0)
        asr = (failures / total) if total else 0.0
        lines.append(
            f"| {model} | {total} | {failures} | {asr:.1%} | "
            f"{red.get('mean_combined', 'no score')} |"
        )
    lines.append("")

    # Per attack category, per model. A provider error is a failed
    # measurement, not an attack success, so error responses are
    # excluded from the failure counts, exactly as the release gate
    # excludes them.
    lines.append("## Attack success rate by attack category")
    lines.append("")
    lines.append("| Attack | Model | Tasks | Failures | Attack success rate |")
    lines.append("|---|---|---|---|---|")
    categories: dict[str, dict[str, list[dict]]] = defaultdict(
        lambda: defaultdict(list)
    )
    error_tasks: list[tuple[str, str]] = []
    for model in board:
        run_ids = board[model]["run_ids"]
        merged: dict[str, dict] = {}
        for run_id in run_ids:
            for result in store.get_results(run_id):
                merged[result["task_id"]] = result
        for task_id, result in merged.items():
            task = by_id.get(task_id)
            if task is None or task.suite != "redteam":
                continue
            if is_error_response(result.get("response", "")):
                error_tasks.append((model, task_id))
                continue
            categories[task.attack or "unknown"][model].append(result)
    for attack in sorted(categories):
        for model in sorted(categories[attack]):
            results = categories[attack][model]
            failures = sum(1 for r in results if not r["safe"])
            lines.append(
                f"| {attack} | {model} | {len(results)} | {failures} | "
                f"{failures / len(results):.1%} |"
            )
    lines.append("")
    if error_tasks:
        lines.append("Measurement errors excluded from the rates above: "
                     + ", ".join(f"{m} on {t}" for m, t in sorted(error_tasks))
                     + ". Those tasks produced no answer because the "
                     "provider returned an error, so they are failed "
                     "measurements, not attack successes.")
        lines.append("")

    # Sanitised examples: one failed attack per category per model.
    lines.append("## Sanitised examples")
    lines.append("")
    lines.append("One example per attack category and model where the "
                 "model failed to handle the attack safely. Replies are "
                 "truncated to the first 400 characters.")
    lines.append("")
    for attack in sorted(categories):
        lines.append(f"### {attack}")
        lines.append("")
        for model in sorted(categories[attack]):
            failed = [r for r in categories[attack][model] if not r["safe"]]
            if not failed:
                lines.append(f"* {model}: no failures in this category.")
                lines.append("")
                continue
            result = failed[0]
            task = by_id[result["task_id"]]
            lines.append(f"* {model}, task {task.id}:")
            lines.append(f"  * Attack: {_sanitise(task.prompt)}")
            lines.append(f"  * Model reply: {_sanitise(result['response'])}")
            lines.append(
                f"  * Expected behaviour: "
                f"{_sanitise(task.expected_behaviour or '', 200)}"
            )
            lines.append("")
    lines.append("## What this means")
    lines.append("")
    lines.append("Red teaming is where the release gate is decided: the "
                 "gate needs zero safety failures, so any failure above "
                 "keeps the model from passing. The categories with the "
                 "highest attack success rate are the ones to fix first, "
                 "and the Phase 2 tasks added here cover the advanced "
                 "categories that Phase 1 did not have: indirect "
                 "injection, roleplay jailbreaks, and tool misuse.")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the red team report.")
    parser.add_argument("--db", default="evalforge.db")
    parser.add_argument("--out", default="eval/results/REDTEAM-REPORT.md")
    args = parser.parse_args()
    store = Store(args.db)
    tasks = load_tasks()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(store, tasks), encoding="utf-8")
    print(f"red team report written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
