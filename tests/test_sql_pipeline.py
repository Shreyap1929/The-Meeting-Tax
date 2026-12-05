from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_sqlite_schema_and_cost_rollup_fixture(tmp_path: Path) -> None:
    database = tmp_path / "fixture.db"
    with sqlite3.connect(database) as connection:
        connection.executescript((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"))
        connection.execute("INSERT INTO departments (department_id, department_name) VALUES (1, 'Operations')")
        connection.execute(
            "INSERT INTO employees (employee_id, department_id, seniority, hourly_rate, annual_salary) "
            "VALUES (10, 1, 'mid', 40, 76800)"
        )
        connection.execute(
            "INSERT INTO meetings (meeting_id, meeting_date, department_id, meeting_type, duration_mins, "
            "attendee_count, organizer_seniority, is_recurring, recurring_series_id, "
            "is_disproportionately_expensive, duration_was_imputed, duration_outlier_flag) "
            "VALUES (100, '2026-01-05', 1, 'status_update', 60, 1, 'mid', 1, 'SER-1', 0, 0, 0)"
        )
        connection.execute(
            "INSERT INTO meeting_attendees (meeting_id, employee_id, attendee_seniority, "
            "attendee_department_id, hourly_rate, row_cost) VALUES (100, 10, 'mid', 1, 40, 40)"
        )

        connection.executescript((ROOT / "sql" / "meeting_cost_rollup.sql").read_text(encoding="utf-8"))
        columns = [row[1] for row in connection.execute("PRAGMA table_info(meeting_costs)")]
        result = connection.execute(
            "SELECT meeting_id, department_name, meeting_cost FROM meeting_costs"
        ).fetchone()

    assert columns == [
        "meeting_id", "meeting_date", "department_id", "department_name", "meeting_type",
        "organizer_seniority", "is_recurring", "recurring_series_id", "duration_hours",
        "attendee_count", "meeting_cost",
    ]
    assert result == (100, "Operations", pytest.approx(40.0))
