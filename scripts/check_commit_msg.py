"""Reject commit messages (or PR titles) that carry tool attribution.

Usage:
    python scripts/check_commit_msg.py <file>      # commit-msg hook: path to the message file
    python scripts/check_commit_msg.py --text "…"  # check a string, e.g. a PR title in CI

Exits 1 and names the offending pattern if any is found, otherwise exits 0.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

FORBIDDEN = (
    re.compile(r"co-authored-by", re.IGNORECASE),
    re.compile(r"generated with", re.IGNORECASE),
    re.compile(r"claude", re.IGNORECASE),
    re.compile(r"anthropic", re.IGNORECASE),
)


def find_violations(message: str) -> list[str]:
    """Return the forbidden patterns found in the message, ignoring git comment lines."""
    lines = [line for line in message.splitlines() if not line.startswith("#")]
    text = "\n".join(lines)
    return [pattern.pattern for pattern in FORBIDDEN if pattern.search(text)]


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "--text":
        message = argv[1]
    elif len(argv) == 1:
        message = Path(argv[0]).read_text(encoding="utf-8")
    else:
        print("usage: check_commit_msg.py <file> | --text <message>", file=sys.stderr)
        return 2

    violations = find_violations(message)
    if violations:
        print(f"attribution check failed: found {', '.join(violations)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
