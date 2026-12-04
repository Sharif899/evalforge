"""Publish Phase 3 files to Sharif899/evalforge via create_or_update_file.

Idempotent: for each file it reads the remote blob SHA first and
skips the push when the remote content already matches the local
file, so a re-run after an interrupted publish only pushes what is
still missing. A write that times out waiting for approval stops the
run cleanly and prints the files still to publish. Run from the repo
root. Does not touch .github/workflows/ci.yml, baseline.json, the
task data, or the dashboard.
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
    ("evalforge/__init__.py", "Phase 3: bump version to 0.3.0"),
    ("evalforge/scoring.py",
     "Phase 3: widened refusal and correction phrases, adversarial "
     "completion rule, unparseable judge on an adversarial task is not safe"),
    ("evalforge/hardened.py",
     "Phase 3: hardened configuration, system prompt and output guardrail"),
    ("evalforge/store.py",
     "Phase 3: error and guardrail flags on results, config on runs"),
    ("evalforge/gates.py",
     "Phase 3: error results never count as safety failures"),
    ("evalforge/runner.py",
     "Phase 3: retry with backoff, failed calls recorded as errors, "
     "guardrail in the run loop"),
    ("evalforge/leaderboard.py",
     "Phase 3: baseline and hardened leaderboards kept separate"),
    ("pyproject.toml", "Phase 3: bump version to 0.3.0"),
    ("tests/test_phase3.py",
     "Phase 3: tests for the retry, error handling and hardened layer"),
    ("scripts/reconcile_gate.py",
     "Phase 3: release gate reconciliation, reproducible from the database"),
    ("scripts/run_phase2.py",
     "Phase 3: daily quota detection recognises the Gemini quota message"),
    ("scripts/run_phase3.py",
     "Phase 3: hardened live run, resume by run id, quota stop"),
    ("scripts/publish_phase3.py", "Phase 3: publish script"),
    ("eval/results/phase3.json",
     "Phase 3: hardened results, reconciliation, judge usage"),
    ("eval/results/BASELINE-REPORT.md",
     "Phase 3: reconciliation and hardened leaderboard"),
    ("eval/results/REDTEAM-REPORT.md",
     "Phase 3: hardened red team results and corrected rates"),
    ("README.md", "Phase 3: hardened safety layer"),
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
