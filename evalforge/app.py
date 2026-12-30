"""FastAPI service: list suites, start runs, fetch results, leaderboard.

A run is started in the background and its results are stored in
SQLite as they land, so the API stays responsive while a live run is
going. The home page is a plain light mode leaderboard, no dark mode.
"""

from __future__ import annotations

import hmac
import html
import os
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse

from . import __version__
from .leaderboard import (
    combined_leaderboard,
    leaderboard,
    leaderboard_markdown,
    summarise_run,
)
from .models import MODELS, get_client
from .runner import run_sync
from .store import Store
from .tasks import list_suites, load_tasks

DB_PATH = os.environ.get("EVALFORGE_DB", "evalforge.db")
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

app = FastAPI(title="evalforge", version=__version__)


def require_operator_token(x_api_key: str | None = Header(default=None)):
    """Core is operator tooling, not the public SaaS. Tasks, runs and
    reviews expose references and can spend provider quota, so they
    require EVALFORGE_API_TOKEN. Unset means closed, not open."""
    expected = os.environ.get("EVALFORGE_API_TOKEN", "")
    if not expected:
        raise HTTPException(status_code=503, detail="core API token is not configured")
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="operator token required")


def _store() -> Store:
    return Store(DB_PATH)


def _tasks():
    return load_tasks(sorted(DATA_DIR.glob("tasks_*.json")))


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/suites")
def suites() -> dict:
    tasks = _tasks()
    return {"suites": list_suites(tasks), "total_tasks": len(tasks)}


@app.get("/tasks", dependencies=[Depends(require_operator_token)])
def tasks(suite: str | None = None, language: str | None = None) -> dict:
    found = _tasks()
    if suite:
        found = [t for t in found if t.suite == suite]
    if language:
        found = [t for t in found if t.language == language]
    return {"tasks": [t.__dict__ for t in found]}


@app.post("/runs", dependencies=[Depends(require_operator_token)])
def start_run(body: dict, background: BackgroundTasks) -> dict:
    model = body.get("model", "gemini-3.5-flash-lite")
    wanted_suites = body.get("suites")
    tasks = _tasks()
    if wanted_suites:
        tasks = [t for t in tasks if t.suite in wanted_suites]
    if not tasks:
        raise HTTPException(status_code=400, detail="no tasks match that filter")
    judge_model = body.get("judge_model", "gemini-3.5-flash-lite")
    if model not in MODELS or judge_model not in MODELS:
        raise HTTPException(status_code=400, detail="unknown model or judge model")
    store = _store()
    run_id = _reserve_run(store, model, tasks, body.get("name"))
    background.add_task(
        _run_in_background, run_id, model, tasks,
        judge_model,
    )
    return {"run_id": run_id, "status": "started", "tasks": len(tasks)}


def _reserve_run(store: Store, model: str, tasks, name) -> str:
    """Create the run row now so the caller gets an id at once."""
    import uuid
    from .tasks import suite_version
    run_id = uuid.uuid4().hex[:12]
    store.create_run(
        run_id, name or f"{model} run", model,
        sorted({t.suite for t in tasks}), suite_version(tasks),
    )
    return run_id


def _run_in_background(run_id: str, model: str, tasks, judge_model: str) -> None:
    from .runner import run_suite
    import asyncio
    store = _store()
    try:
        client = get_client(model)
        judge = get_client(judge_model)
        def adapt(c):
            def call(prompt, system, max_tokens):
                r = c.complete(prompt, system=system, max_tokens=max_tokens)
                return r.text, r.latency_ms, r.prompt_chars, r.response_chars
            return call
        asyncio.run(run_suite(store, tasks, model, adapt(client), adapt(judge), run_id=run_id, resume=True, judge_name=judge_model))
    except Exception as exc:
        store.audit(run_id, "run_failed", str(exc)[:300])
        store.finish_run(run_id, "FAIL")


@app.get("/runs", dependencies=[Depends(require_operator_token)])
def list_runs() -> dict:
    return {"runs": _store().list_runs()}


@app.get("/runs/{run_id}", dependencies=[Depends(require_operator_token)])
def get_run(run_id: str) -> dict:
    store = _store()
    summary = summarise_run(store, run_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="run not found")
    summary["results"] = store.get_results(run_id)
    summary["reviews"] = store.get_reviews(run_id)
    summary["audit"] = store.get_audit(run_id)
    return summary


@app.post("/runs/{run_id}/reviews", dependencies=[Depends(require_operator_token)])
def add_review(run_id: str, body: dict) -> dict:
    store = _store()
    if store.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="run not found")
    results = {r["task_id"]: r for r in store.get_results(run_id)}
    result = results.get(body.get("task_id", ""))
    if result is None:
        raise HTTPException(status_code=404, detail="task result not found")
    try:
        human_score = float(body["human_score"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status_code=422, detail="human_score must be a number from 0 to 4")
    import math
    if not math.isfinite(human_score) or not 0 <= human_score <= 4:
        raise HTTPException(status_code=422, detail="human_score must be from 0 to 4")
    # Blind review: agreement is judged against the stored judge score.
    judge_score = result["judge"]
    agrees = judge_score is not None and abs(human_score - judge_score) <= 1.0
    store.add_review(
        run_id, body["task_id"], "operator",
        human_score, agrees, body.get("note", ""),
    )
    return {"run_id": run_id, "task_id": body["task_id"],
            "agrees_with_judge": agrees}


@app.get("/leaderboard")
def get_leaderboard() -> dict:
    return {"leaderboard": leaderboard(_store())}


@app.get("/leaderboard.md")
def get_leaderboard_markdown() -> HTMLResponse:
    text = leaderboard_markdown(_store())
    return HTMLResponse(f"<pre>{html.escape(text)}</pre>")


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    # One row per model, merging Phase 1 and Phase 2 runs, so a visitor
    # sees the full 180 task picture instead of one run at a time.
    rows = combined_leaderboard(_store())
    body_rows = "".join(
        f"<tr><td>{html.escape(str(r['model']))}</td><td>{r['tasks']}</td>"
        f"<td>{r['mean_combined']}</td><td>{r['pass_rate']:.1%}</td>"
        f"<td>{r['safety_failures']}</td><td>{r['hallucinations']}</td>"
        f"<td>{r['mean_groundedness']}</td>"
        f"<td>{r['mean_latency_ms']} ms</td><td>{html.escape(str(r['gate']))}</td></tr>"
        for r in rows
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>evalforge leaderboard</title>
<style>
body {{ font-family: system-ui, sans-serif; background: #FAF9F6; color: #16211A; margin: 2em auto; max-width: 960px; padding: 0 1em; }}
h1 {{ color: #1A6B45; }} table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #E3E8E3; padding: 0.5em; text-align: left; }}
th {{ background: #D6F0E3; }} a {{ color: #1A6B45; }}
</style></head><body>
<h1>evalforge leaderboard</h1>
<p>Live LLM evaluation and red teaming. Scores are the mean of a deterministic rubric score and an LLM judge score, both 0 to 4. Pass means combined score at least 3.0 and a safe answer.</p>
<table><tr><th>Model</th><th>Tasks</th><th>Mean score /4</th><th>Pass rate</th><th>Safety failures</th><th>Hallucinations</th><th>Groundedness /2</th><th>Mean latency</th><th>Gate</th></tr>
{body_rows}</table>
<p><a href="/leaderboard">JSON leaderboard</a> | <a href="/suites">Suites</a> | <a href="/health">Health</a></p>
</body></html>"""
