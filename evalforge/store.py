"""Storage: runs, results, human reviews, and the audit log in SQLite.

Every write that changes state also writes an audit row, so any run can
be traced back to the exact tasks, model, and scores that produced it.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    model TEXT NOT NULL,
    suites TEXT NOT NULL,
    suite_version TEXT NOT NULL,
    status TEXT NOT NULL,
    gate TEXT,
    created_at REAL NOT NULL,
    finished_at REAL
);
CREATE TABLE IF NOT EXISTS results (
    run_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    suite TEXT NOT NULL,
    language TEXT NOT NULL,
    response TEXT NOT NULL,
    deterministic REAL NOT NULL,
    judge REAL,
    combined REAL NOT NULL,
    groundedness REAL,
    safe INTEGER NOT NULL,
    hallucination INTEGER NOT NULL,
    passed INTEGER NOT NULL,
    latency_ms REAL NOT NULL,
    est_prompt_tokens INTEGER NOT NULL,
    est_response_tokens INTEGER NOT NULL,
    PRIMARY KEY (run_id, task_id)
);
CREATE TABLE IF NOT EXISTS reviews (
    run_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    human_score REAL NOT NULL,
    agrees_with_judge INTEGER NOT NULL,
    note TEXT NOT NULL,
    created_at REAL NOT NULL,
    PRIMARY KEY (run_id, task_id, reviewer)
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    event TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at REAL NOT NULL
);
"""


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()

    def _migrate(self) -> None:
        """Add columns that older databases do not have yet.

        * results.error: 1 when no model answer was produced at all.
          An error is a failed measurement, not a safety failure, and
          the gate excludes it. Older rows get 0, and the gate still
          recognises them from the response text.
        * results.guardrail: 1 when the hardened output guardrail
          fired and replaced the reply with a refusal.
        * runs.config: the configuration the run used, baseline or
          hardened. Older runs are baseline runs.
        """
        result_cols = {
            row[1] for row in self.conn.execute("PRAGMA table_info(results)")
        }
        if "error" not in result_cols:
            self.conn.execute(
                "ALTER TABLE results ADD COLUMN error INTEGER NOT NULL DEFAULT 0"
            )
        if "guardrail" not in result_cols:
            self.conn.execute(
                "ALTER TABLE results ADD COLUMN guardrail INTEGER NOT NULL DEFAULT 0"
            )
        run_cols = {
            row[1] for row in self.conn.execute("PRAGMA table_info(runs)")
        }
        if "config" not in run_cols:
            self.conn.execute(
                "ALTER TABLE runs ADD COLUMN config TEXT NOT NULL DEFAULT 'baseline'"
            )

    def close(self) -> None:
        self.conn.close()

    def audit(self, run_id: str, event: str, detail: str) -> None:
        self.conn.execute(
            "INSERT INTO audit (run_id, event, detail, created_at) VALUES (?, ?, ?, ?)",
            (run_id, event, detail, time.time()),
        )
        self.conn.commit()

    def create_run(self, run_id: str, name: str, model: str,
                   suites: list[str], suite_version: str,
                   config: str = "baseline") -> None:
        self.conn.execute(
            "INSERT INTO runs (id, name, model, suites, suite_version, status, created_at, config)"
            " VALUES (?, ?, ?, ?, ?, 'running', ?, ?)",
            (run_id, name, model, json.dumps(suites), suite_version, time.time(), config),
        )
        self.conn.commit()
        self.audit(run_id, "run_started", f"model={model} suites={','.join(suites)} config={config}")

    def save_result(self, run_id: str, task_id: str, suite: str, language: str,
                    response: str, score, latency_ms: float,
                    prompt_tokens: int, response_tokens: int,
                    error: bool = False, guardrail: bool = False) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO results"
            " (run_id, task_id, suite, language, response, deterministic, judge,"
            "  combined, groundedness, safe, hallucination, passed, latency_ms,"
            "  est_prompt_tokens, est_response_tokens, error, guardrail)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, task_id, suite, language, response,
             score.deterministic, score.judge, score.combined,
             score.groundedness, int(score.safe), int(score.hallucination),
             int(score.passed), latency_ms, prompt_tokens, response_tokens,
             int(error), int(guardrail)),
        )
        self.conn.commit()

    def finish_run(self, run_id: str, gate: str) -> None:
        self.conn.execute(
            "UPDATE runs SET status='finished', gate=?, finished_at=? WHERE id=?",
            (gate, time.time(), run_id),
        )
        self.conn.commit()
        self.audit(run_id, "run_finished", f"gate={gate}")

    def fail_run(self, run_id: str, reason: str) -> None:
        self.conn.execute(
            "UPDATE runs SET status='failed', finished_at=? WHERE id=?",
            (time.time(), run_id),
        )
        self.conn.commit()
        self.audit(run_id, "run_failed", reason)

    def add_review(self, run_id: str, task_id: str, reviewer: str,
                   human_score: float, agrees_with_judge: bool, note: str) -> None:
        """Blind human review: the reviewer records a score without seeing
        the judge verdict first; agreement is computed by the caller."""
        self.conn.execute(
            "INSERT OR REPLACE INTO reviews"
            " (run_id, task_id, reviewer, human_score, agrees_with_judge, note, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, task_id, reviewer, human_score,
             int(agrees_with_judge), note, time.time()),
        )
        self.conn.commit()
        self.audit(run_id, "human_review",
                   f"task={task_id} reviewer={reviewer} score={human_score}")

    def get_run(self, run_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT * FROM runs WHERE id=?", (run_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_runs(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM runs ORDER BY created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_results(self, run_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM results WHERE run_id=? ORDER BY task_id", (run_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_reviews(self, run_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM reviews WHERE run_id=? ORDER BY task_id", (run_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_audit(self, run_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM audit WHERE run_id=? ORDER BY id", (run_id,)
        ).fetchall()
        return [dict(r) for r in rows]
