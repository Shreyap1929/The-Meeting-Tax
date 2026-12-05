"""Build the two CSV marts consumed by the Streamlit app.

Pipeline position:

    scripts/02b_load_to_db.py  ->  data/processed/meeting_tax.db
    scripts/03_build_marts.py  ->  meeting_costs.csv, meeting_burn_scores.csv

The mart logic itself lives in ``sql/meeting_cost_rollup.sql`` and
``sql/meeting_value_score.sql``. This script only runs those queries and adds
``department_name`` so the app can filter without a join.
"""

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


def first_statement(sql_text: str) -> str:
    """Return the first SQL statement, ignoring leading ``--`` comments."""
    without_comments = "\n".join(
        line for line in sql_text.splitlines() if not line.strip().startswith("--")
    )
    return without_comments.split(";")[0].strip()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        default=str(DEFAULT_DB),
        help="Path to the SQLite database built by scripts/02b_load_to_db.py",
    )
    args = parser.parse_args()

    db_path = Path(args.database)
    if not db_path.exists():
        raise SystemExit(
            f"Database not found: {db_path}\nRun scripts/02b_load_to_db.py first."
        )

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db_path) as conn:
        # Creating the cost view is idempotent; the rollup SELECTs in the same
        # file are harmless and can be ignored here.
        conn.executescript(COST_SQL.read_text(encoding="utf-8"))

        meeting_costs = pd.read_sql_query("SELECT * FROM meeting_costs", conn)
        departments = pd.read_sql_query("SELECT * FROM departments", conn)

        score_query = first_statement(SCORE_SQL.read_text(encoding="utf-8"))
        burn_scores = pd.read_sql_query(score_query, conn)

    dept_name = departments.set_index("department_id")["department_name"]
    for frame in (meeting_costs, burn_scores):
        frame["department_name"] = frame["department_id"].map(dept_name)

    cost_columns = [
        "meeting_id",
        "meeting_date",
        "department_id",
        "department_name",
        "meeting_type",
        "organizer_seniority",
        "is_recurring",
        "recurring_series_id",
        "duration_hours",
        "attendee_count",
        "meeting_cost",
    ]
    score_columns = [
        "meeting_id",
        "meeting_date",
        "department_id",
        "department_name",
        "meeting_type",
        "organizer_seniority",
        "is_recurring",
        "recurring_series_id",
        "duration_hours",
        "attendee_count",
        "meeting_cost",
        "type_points",
        "attendee_bloat_ratio",
        "attendee_bloat_points",
        "recurring_points",
        "raw_burn_points",
        "meeting_burn_score",
    ]

    costs_out = PROCESSED_DIR / "meeting_costs.csv"
    scores_out = PROCESSED_DIR / "meeting_burn_scores.csv"
    meeting_costs[cost_columns].to_csv(costs_out, index=False)
    burn_scores[score_columns].to_csv(scores_out, index=False)

    print("=== MARTS BUILT ===")
    print(f"meeting_costs      -> {costs_out.resolve()} ({len(meeting_costs):,} rows)")
    print(f"meeting_burn_scores-> {scores_out.resolve()} ({len(burn_scores):,} rows)")
    print("\nBurn score distribution:")
    print(burn_scores["meeting_burn_score"].value_counts().sort_index())


if __name__ == "__main__":
    main()
