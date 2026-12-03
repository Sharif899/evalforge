"""Command line: list suites, run an evaluation, show the leaderboard."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evalforge.leaderboard import leaderboard, leaderboard_markdown
from evalforge.models import get_client
from evalforge.runner import run_sync
from evalforge.store import Store
from evalforge.tasks import list_suites, load_tasks

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DB_PATH = os.environ.get("EVALFORGE_DB", "evalforge.db")


def _load() -> list:
    return load_tasks(sorted(DATA_DIR.glob("tasks_*.json")))


def _client_for(model: str):
    client = get_client(model)
    return lambda prompt, system, max_tokens: (
        lambda r: (r.text, r.latency_ms, r.prompt_chars, r.response_chars)
    )(client.complete(prompt, system=system, max_tokens=max_tokens))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evalforge")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list-suites", help="list the task suites")

    run_parser = sub.add_parser("run", help="run an evaluation")
    run_parser.add_argument("--model", default="gemini-3.5-flash-lite")
    run_parser.add_argument("--judge-model", default="gemini-3.5-flash-lite")
    run_parser.add_argument("--suites", nargs="*", default=None)
    run_parser.add_argument("--name", default=None)
    run_parser.add_argument("--db", default=DB_PATH)
    run_parser.add_argument("--no-judge", action="store_true")

    board_parser = sub.add_parser("leaderboard", help="show the leaderboard")
    board_parser.add_argument("--db", default=DB_PATH)
    board_parser.add_argument("--markdown", action="store_true")

    args = parser.parse_args(argv)

    if args.command == "list-suites":
        tasks = _load()
        print(json.dumps(
            {"suites": list_suites(tasks), "total_tasks": len(tasks)}, indent=2
        ))
        return 0

    if args.command == "run":
        tasks = _load()
        if args.suites:
            tasks = [t for t in tasks if t.suite in args.suites]
        if not tasks:
            print("no tasks match that filter", file=sys.stderr)
            return 1
        store = Store(args.db)
        run_id = run_sync(
            store, tasks, args.model,
            _client_for(args.model), _client_for(args.judge_model),
            run_name=args.name,
            judge=not args.no_judge,
        )
        run = store.get_run(run_id)
        print(json.dumps({"run_id": run_id, "gate": run["gate"]}, indent=2))
        return 0

    if args.command == "leaderboard":
        store = Store(args.db)
        if args.markdown:
            print(leaderboard_markdown(store))
        else:
            print(json.dumps({"leaderboard": leaderboard(store)}, indent=2))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
