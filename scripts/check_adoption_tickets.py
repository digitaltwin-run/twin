#!/usr/bin/env python3
"""Verify that at most one standard-adoption ticket is active in project/."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS_RE = re.compile(r"^- \*\*Status\*\*:\s*([A-Z_]+)\s*$", re.MULTILINE)


def active_adoption_tickets(root: Path = ROOT) -> list[str]:
    active: list[str] = []
    project_dir = root / "project"
    if not project_dir.is_dir():
        return active
    for ticket_dir in sorted(project_dir.glob("ticket-*")):
        intent_path = ticket_dir / "intent.json"
        readme_path = ticket_dir / "README.md"
        if not intent_path.is_file() or not readme_path.is_file():
            continue
        intent = json.loads(intent_path.read_text(encoding="utf-8"))
        allowed = intent.get("allowedPaths") or []
        touches_adoption = any(
            path.startswith(".governance/") or path == ".governance/**"
            for path in allowed
            if isinstance(path, str)
        )
        if not touches_adoption:
            continue
        match = STATUS_RE.search(readme_path.read_text(encoding="utf-8"))
        status = match.group(1) if match else ""
        if status == "IN_PROGRESS":
            active.append(ticket_dir.name)
    return active


def main() -> int:
    active = active_adoption_tickets()
    if len(active) > 1:
        print(
            f"GOV-SYNC-001: multiple active standard-adoption tickets: {', '.join(active)}",
            file=sys.stderr,
        )
        return 1
    print(f"OK: active standard-adoption tickets={active}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
