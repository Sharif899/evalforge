"""Publish Phase 2 files to Sharif899/evalforge via create_or_update_file.

Idempotent: for each file it reads the remote blob SHA first and
skips the push when the remote content already matches the local
file, so a re-run after an interrupted publish only pushes what is
still missing. A write that times out waiting for approval stops the
run cleanly and prints the files still to publish. Run from the repo
root.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GITHUB = "/opt/hatch/bin/github"

FILES: list[tuple[str, str]] = [
    ("data/tasks_phase2.json",
     "Phase 2: 58 new tasks, tool use, long context, agentic, multilingual, red team"),
    ("evalforge/__init__.py", "Phase 2: bump version to 0.2.0"),
    ("evalforge/app.py", "Phase 2: home page shows the combined leaderboard"),
    ("evalforge/leaderboard.py", "Phase 2: combined per model leaderboard"),
    ("evalforge/models.py", "Phase 2: add openai/gpt-oss-20b"),
    ("evalforge/runner.py", "Phase 2: resumable runs and quota stop"),
    ("evalforge/tasks.py",
     "Phase 2: tool use, long context and agentic suites"),
    ("pyproject.toml", "Phase 2: bump version to 0.2.0"),
    ("tests/test_app.py", "Phase 2: update red team count to 20"),
    ("tests/test_tasks.py", "Phase 2: update full set counts to 180"),
    ("scripts/run_phase2.py",
     "Phase 2: live run script with resume and judge fallback"),
    ("scripts/redteam_report.py", "Phase 2: red team deep dive report builder"),
    ("scripts/build_dashboard.py", "Phase 2: static dashboard builder"),
    ("scripts/deploy_dashboard.py", "Phase 2: Vercel dashboard deploy script"),
    ("eval/results/REDTEAM-REPORT.md", "Phase 2: red team deep dive report"),
    ("eval/results/baseline.json",
     "Phase 2: live baseline results, 180 tasks, three models"),
    ("eval/results/BASELINE-REPORT.md",
     "Phase 2: live baseline report, 180 tasks, three models"),
    ("dashboard/index.html", "Phase 2: live public dashboard"),
    ("README.md", "Phase 2: 180 tasks, three models, live dashboard"),
    ("scripts/publish_phase2.py", "Phase 2: publish script"),
]


def blob_sha(data: bytes) -> str:
    """Git blob SHA for file content."""
    head = f"blob {len(data)}\0".encode()
    return hashlib.sha1(head + data).hexdigest()


def remote_sha(path: str) -> str | None:
    """Blob SHA of the file on main, or None when it does not exist."""
    proc = subprocess.run(
        [GITHUB, "call-read-tool", "--name", "get_file_contents",
         "--arguments-json", json.dumps(
             {"owner": "Sharif899", "repo": "evalforge",
              "path": path, "ref": "main"})],
        capture_output=True, text=True, timeout=120,
    )
    try:
        data = json.loads(proc.stdout)
        text = data["result"]["content"][0]["text"]
        match = re.search(r"SHA: ([0-9a-f]{40})", text)
        return match.group(1) if match else None
    except Exception:  # noqa: BLE001 - missing file or read error
        return None


def push(path: str, message: str, sha: str | None) -> str:
    """Push one file. Returns the new commit SHA, or raises on timeout."""
    content = (ROOT / path).read_text(encoding="utf-8")
    args: dict = {
        "owner": "Sharif899", "repo": "evalforge", "path": path,
        "content": content, "message": message, "branch": "main",
    }
    if sha:
        args["sha"] = sha
    try:
        proc = subprocess.run(
            [GITHUB, "call-tool", "--name", "create_or_update_file",
             "--arguments-json", json.dumps(args)],
            capture_output=True, text=True, timeout=300,
        )
    except subprocess.TimeoutExpired:
        raise
    try:
        data = json.loads(proc.stdout)
        text = json.loads(data["result"]["content"][0]["text"])
        return text["commit"]["sha"][:12]
    except Exception as exc:  # noqa: BLE001 - surface raw output for diagnosis
        raise RuntimeError(
            f"{exc}; stdout={proc.stdout[:300]!r} "
            f"stderr={proc.stderr[:200]!r} exit={proc.returncode}"
        ) from exc


def main() -> int:
    skipped = 0
    pushed = 0
    failed: list[str] = []
    for index, (path, message) in enumerate(FILES):
        local = blob_sha((ROOT / path).read_bytes())
        remote = remote_sha(path)
        if remote == local:
            print(f"SKIP {path} (already up to date)", flush=True)
            skipped += 1
            continue
        try:
            commit = push(path, message, remote)
        except subprocess.TimeoutExpired:
            remaining = [p for p, _ in FILES[index:]]
            print("STOPPED: approval still pending, write timed out.",
                  flush=True)
            print(f"REMAINING {len(remaining)} files: {remaining}",
                  flush=True)
            return 2
        except Exception as exc:  # noqa: BLE001 - report and move on
            print(f"FAIL {path}: {exc}", flush=True)
            failed.append(path)
            continue
        print(f"OK {path} -> {commit}", flush=True)
        pushed += 1
    if failed:
        print(f"FAILED: {len(failed)} files: {failed}")
        return 1
    print(f"DONE: {pushed} pushed, {skipped} already up to date, "
          f"{len(FILES)} total")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
