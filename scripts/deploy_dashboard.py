"""Deploy the evalforge static dashboard to Vercel.

Uses the Vercel MCP create_deployment tool with the dashboard HTML
inlined. Prints the deployment URL and id. Run once the dashboard
has been built from the final results.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

TEAM_ID = "team_2Xt0Jt7r2BkM9eKRSxxBA5eK"
PROJECT_NAME = "evalforge"


def main() -> int:
    html_path = Path(__file__).resolve().parent.parent / "dashboard" / "index.html"
    html = html_path.read_text(encoding="utf-8")
    arguments = {
        "teamId": TEAM_ID,
        "requestBody": {
            "name": PROJECT_NAME,
            "target": "production",
            "files": [
                {"file": "index.html", "data": html, "encoding": "utf-8"},
            ],
            "projectSettings": {
                "framework": None,
                "buildCommand": None,
            },
        },
    }
    proc = subprocess.run(
        ["/opt/hatch/bin/vercel", "call-tool", "--name", "create_deployment",
         "--arguments-json", json.dumps(arguments)],
        capture_output=True, text=True, timeout=180,
    )
    print(proc.stdout)
    print(proc.stderr, file=sys.stderr)
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
