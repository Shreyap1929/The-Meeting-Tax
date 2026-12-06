"""Legacy data/processed exporter; prefer scripts/export_marts.py for safe exports."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "processed" / "meeting_tax.db"
PROCESSED_DIR = ROOT / "data" / "processed"
COST_SQL = ROOT / "sql" / "meeting_cost_rollup.sql"
SCORE_SQL = ROOT / "sql" / "meeting_value_score.sql"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default=str(DEFAULT_DB))
    args = parser.parse_args()
    db_path = Path(args.database)
    if not db_path.exists():
        raise SystemExit(f"Database not found: {db_path}\nRun scripts/02b_load_to_db.py first.")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(COST_SQL.read_text(encoding="utf-8"))
        conn.executescript(SCORE_SQL.read_text(encoding="utf-8"))
        meeting_costs = pd.read_sql_query("SELECT * FROM meeting_costs", conn)
        burn_scores = pd.read_sql_query("SELECT * FROM meeting_burn_scores", conn)

    cost_columns = [
        "meeting_id", "meeting_date", "department_id", "department_name", "meeting_type",
        "organizer_seniority", "is_recurring", "recurring_series_id", "duration_hours", "attendee_count", "meeting_cost",
    ]
    score_columns = cost_columns + [
        "type_points", "attendee_bloat_ratio", "attendee_bloat_points", "recurring_points", "raw_burn_points", "meeting_burn_score",
    ]
    meeting_costs[cost_columns].to_csv(PROCESSED_DIR / "meeting_costs.csv", index=False)
    burn_scores[score_columns].to_csv(PROCESSED_DIR / "meeting_burn_scores.csv", index=False)


if __name__ == "__main__":
    main()
