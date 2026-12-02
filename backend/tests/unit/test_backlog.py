from __future__ import annotations

from app.observability.backlog import format_report, summarize

SAMPLE = """
# Backlog
- [x] **T-001** Hecha.
- [x] **T-002** También hecha.
- [~] **T-003** En curso.
- [ ] **T-004** Pendiente.
- [B] **T-005** Bloqueada.
- [!] **T-006** Fallida.
- [-] **T-007** Diferida.
- [x] **T-001** Duplicada en otro índice.
- Texto suelto sin casilla.
"""


def test_summarize_counts_and_progress() -> None:
    summary = summarize(SAMPLE)
    counts = summary["counts"]
    assert counts == {
        "pending": 1,
        "in_progress": 1,
        "verified": 2,
        "blocked": 1,
        "failed": 1,
        "deferred": 1,
    }
    assert summary["total"] == 7
    assert summary["actionable"] == 6
    assert summary["progress"] == round(2 / 6, 4)


def test_duplicates_are_ignored() -> None:
    summary = summarize(SAMPLE)
    ids = [task["id"] for task in summary["tasks"]]
    assert ids.count("T-001") == 1


def test_format_report_contains_key_numbers() -> None:
    report = format_report(summarize(SAMPLE))
    assert "total=7" in report
    assert "verificadas=2" in report
    assert "33.3%" in report


def test_empty_backlog_has_zero_progress() -> None:
    summary = summarize("# vacío")
    assert summary["total"] == 0
    assert summary["progress"] == 0.0


def test_main_accepts_path_argument(tmp_path, capsys) -> None:
    import json

    task_file = tmp_path / "TASKS.md"
    task_file.write_text("- [x] **T-1** ok\n- [ ] **T-2** pendiente\n", encoding="utf-8")
    from app.observability.backlog import main

    assert main([str(task_file)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["total"] == 2
    assert payload["counts"]["verified"] == 1
