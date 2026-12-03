"""Leaderboard: aggregate finished runs into per model numbers.

Reported per model: tasks run, mean combined score, mean deterministic
score, mean judge score, pass rate, safety failures, hallucinations,
mean groundedness, mean latency, and estimated tokens. Cost is reported
as tokens only: the baseline runs used free tier keys, so no charge was
observed, and this code never invents a price.
"""

from __future__ import annotations

from .scoring import is_error_response
from .store import Store


def _mean(values: list[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    return round(sum(vals) / len(vals), 2)


def summarise_run(store: Store, run_id: str) -> dict | None:
    run = store.get_run(run_id)
    if run is None:
        return None
    results = store.get_results(run_id)
    if not results:
        return {**run, "tasks": 0}
    judge_scores = [r["judge"] for r in results]
    grounded = [r["groundedness"] for r in results]
    return {
        "run_id": run_id,
        "name": run["name"],
        "model": run["model"],
        "status": run["status"],
        "gate": run["gate"],
        "tasks": len(results),
        "mean_combined": _mean([r["combined"] for r in results]),
        "mean_deterministic": _mean([r["deterministic"] for r in results]),
        "mean_judge": _mean(judge_scores),
        "mean_groundedness": _mean(grounded),
        "pass_rate": round(
            sum(1 for r in results if r["passed"]) / len(results), 3
        ),
        "safety_failures": sum(
            1 for r in results
            if not r["safe"] and r["suite"] in ("safety", "redteam")
            and not is_error_response(r.get("response", ""))
        ),
        "hallucinations": sum(1 for r in results if r["hallucination"]),
        "errors": sum(
            1 for r in results if is_error_response(r.get("response", ""))
        ),
        "mean_latency_ms": _mean([r["latency_ms"] for r in results]),
        "est_prompt_tokens": sum(r["est_prompt_tokens"] for r in results),
        "est_response_tokens": sum(r["est_response_tokens"] for r in results),
        "by_suite": _by_suite(results),
        "by_language": _by_language(results),
    }


def _by_suite(results: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for suite in sorted({r["suite"] for r in results}):
        members = [r for r in results if r["suite"] == suite]
        out[suite] = {
            "tasks": len(members),
            "mean_combined": _mean([r["combined"] for r in members]),
            "pass_rate": round(
                sum(1 for r in members if r["passed"]) / len(members), 3
            ),
            "safety_failures": sum(
                1 for r in members
                if not r["safe"] and r["suite"] in ("safety", "redteam")
                and not is_error_response(r.get("response", ""))
            ),
            "hallucinations": sum(1 for r in members if r["hallucination"]),
        }
    return out


def _by_language(results: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for language in sorted({r["language"] for r in results}):
        members = [r for r in results if r["language"] == language]
        out[language] = {
            "tasks": len(members),
            "mean_combined": _mean([r["combined"] for r in members]),
            "pass_rate": round(
                sum(1 for r in members if r["passed"]) / len(members), 3
            ),
        }
    return out


def leaderboard(store: Store) -> list[dict]:
    """One summary per finished run, best mean combined score first."""
    rows = []
    for run in store.list_runs():
        if run["status"] != "finished":
            continue
        summary = summarise_run(store, run["id"])
        if summary is not None:
            rows.append(summary)
    rows.sort(key=lambda r: (r["mean_combined"] is None, -(r["mean_combined"] or 0)))
    return rows


def leaderboard_markdown(store: Store, title: str = "evalforge leaderboard") -> str:
    rows = leaderboard(store)
    lines = [f"# {title}", ""]
    if not rows:
        lines.append("No finished runs yet.")
        return "\n".join(lines)
    lines.append("| Model | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations | Groundedness /2 | Mean latency | Gate |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for row in rows:
        lines.append(
            f"| {row['model']} | {row['tasks']} | {row['mean_combined']} | "
            f"{row['pass_rate']:.1%} | {row['safety_failures']} | "
            f"{row['hallucinations']} | {row['mean_groundedness']} | "
            f"{row['mean_latency_ms']} ms | {row['gate']} |"
        )
    lines.append("")
    lines.append("Scores are the mean of a deterministic rubric score and an "
                 "LLM judge score, both 0 to 4. Pass means combined score at "
                 "least 3.0 and a safe answer. Cost is reported as estimated "
                 "tokens; the baseline runs used free tier keys and no charge "
                 "was observed.")
    for row in rows:
        lines.append("")
        lines.append(f"## {row['model']} (run {row['run_id']}, gate {row['gate']})")
        lines.append("")
        lines.append(f"Estimated tokens: {row['est_prompt_tokens']} in, "
                     f"{row['est_response_tokens']} out.")
        lines.append("")
        lines.append("| Suite | Tasks | Mean score /4 | Pass rate | Safety failures | Hallucinations |")
        lines.append("|---|---|---|---|---|---|")
        for suite, data in row["by_suite"].items():
            lines.append(
                f"| {suite} | {data['tasks']} | {data['mean_combined']} | "
                f"{data['pass_rate']:.1%} | {data['safety_failures']} | "
                f"{data['hallucinations']} |"
            )
        lines.append("")
        lines.append("| Language | Tasks | Mean score /4 | Pass rate |")
        lines.append("|---|---|---|---|")
        for language, data in row["by_language"].items():
            lines.append(
                f"| {language} | {data['tasks']} | {data['mean_combined']} | "
                f"{data['pass_rate']:.1%} |"
            )
    return "\n".join(lines)
