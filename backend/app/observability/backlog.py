"""Cálculo automático del progreso del backlog SDD.

Evita contadores manuales inconsistentes: el estado se deriva de las líneas
`- [ ]`, `- [~]`, `- [x]`, `- [B]`, `- [!]` y `- [-]` de `.factory/TASKS.md`.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

TASK = re.compile(r"^- \[(?P<state>[ ~xB!\-\]])\] \*\*(?P<task>[A-Z0-9\-]+)\*\*")
STATES = {
    " ": "pending",
    "~": "in_progress",
    "x": "verified",
    "B": "blocked",
    "!": "failed",
    "-": "deferred",
}


def summarize(text: str) -> dict[str, object]:
    counts = {name: 0 for name in STATES.values()}
    seen: set[str] = set()
    tasks: list[dict[str, str]] = []
    for line in text.splitlines():
        match = TASK.match(line)
        if not match:
            continue
        task_id = match.group("task")
        if task_id in seen:
            continue
        seen.add(task_id)
        state = STATES[match.group("state")]
        counts[state] += 1
        tasks.append({"id": task_id, "state": state})
    total = sum(counts.values())
    actionable = total - counts["deferred"]
    progress = (counts["verified"] / actionable) if actionable else 0.0
    return {
        "counts": counts,
        "total": total,
        "actionable": actionable,
        "progress": round(progress, 4),
        "tasks": tasks,
    }


def format_report(summary: dict[str, object]) -> str:
    counts = summary["counts"]
    assert isinstance(counts, dict)
    progress = summary["progress"]
    assert isinstance(progress, float)
    parts = [f"{name}={value}" for name, value in counts.items() if value]
    return (
        f"total={summary['total']} verificadas={counts.get('verified', 0)} "
        f"accionables={summary['actionable']} progreso={progress:.1%} | "
        + " ".join(parts)
    )


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    target = Path(args[0]) if args else Path(".factory/TASKS.md")
    summary = summarize(target.read_text(encoding="utf-8"))
    print(json.dumps({k: v for k, v in summary.items() if k != "tasks"}, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
