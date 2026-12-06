"""Claude Code Stop hook: ask for a LEARNINGS entry when code changed.

Blocks stopping (once) when files under src/, tests/ or scripts/ differ
from HEAD in the working tree (staged, unstaged or untracked) but
docs/LEARNINGS.md doesn't. Claude then adds an entry, or says
"No new lesson" in its final message.

Input fields (Claude Code 2.1.335, Stop event): cwd, stop_hook_active,
last_assistant_message. Output: {"decision": "block", "reason": ...}.
Standard library only; any failure lets Claude stop (fails open).
"""

import json
import os
import re
import subprocess
import sys

WATCHED = ("src", "tests", "scripts")
LEDGER = "docs/LEARNINGS.md"
OPT_OUT = re.compile(r"\bno new lesson\b", re.IGNORECASE)


def changed(root, *paths):
    out = subprocess.run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all", "--", *paths],
        cwd=root, capture_output=True, text=True, check=True,
    ).stdout
    return [line[3:] for line in out.splitlines() if line.strip()]


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = {}
    # Already blocked once this turn: let Claude stop, or it loops.
    if event.get("stop_hook_active"):
        return 0
    if OPT_OUT.search(event.get("last_assistant_message") or ""):
        return 0
    root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    try:
        code = changed(root, *WATCHED)
        ledger = changed(root, LEDGER)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"learnings_check: skipped ({exc})", file=sys.stderr)
        return 0
    if not code or ledger:
        return 0
    shown = ", ".join(code[:8]) + (f" and {len(code) - 8} more" if len(code) > 8 else "")
    reason = (
        f"Code changed ({shown}) but {LEDGER} didn't. If this work found a fix, "
        "workaround or root cause, or made a decision, add a one-line entry to "
        f"{LEDGER} (and details under docs/learnings/) in the same commit. "
        'If there is genuinely no new lesson, say "No new lesson" in your final message.'
    )
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
