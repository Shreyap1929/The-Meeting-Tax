"""Export SQL marts to a safe output folder and compare them with app CSVs."""

from __future__ import annotations

import argparse
import os
import tempfile
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "processed" / "meeting_tax.db"
SCHEMA_SQL = ROOT / "sql" / "schema.sql"
COST_SQL = ROOT / "sql" / "meeting_cost_rollup.sql"
SCORE_SQL = ROOT / "sql" / "meeting_value_score.sql"
COMMITTED_COSTS = ROOT / "data" / "processed" / "meeting_costs.csv"
COMMITTED_SCORES = ROOT / "data" / "processed" / "meeting_burn_scores.csv"


def split_sql_statements(sql_text: str) -> list[str]:
    """Split simple project SQL files after removing full-line comments."""
    uncommented = "\n".join(line for line in sql_text.splitlines() if not line.lstrip().startswith("--"))
    return [statement.strip() for statement in uncommented.split(";") if statement.strip()]


def run_sql_file(engine, sql_path: Path) -> None:
    for statement in split_sql_statements(sql_path.read_text(encoding="utf-8")):
        with engine.begin() as connection:
            connection.execute(text(statement))


def compare_mart(exported: pd.DataFrame, committed_path: Path, id_column: str) -> None:
    if not committed_path.exists():
        print(f"Comparison: no committed reference at {committed_path}")
        return

    committed = pd.read_csv(committed_path)
    columns_match = list(exported.columns) == list(committed.columns)
    total_diff = None
    if "meeting_cost" in exported and "meeting_cost" in committed:
        total_diff = abs(float(exported["meeting_cost"].sum()) - float(committed["meeting_cost"].sum()))
    print(f"  committed rows: {len(committed):,}; row-count match: {len(exported) == len(committed)}")
    print(f"  committed columns match: {columns_match}")
    if not columns_match:
        print(f"  exported-only columns: {sorted(set(exported.columns) - set(committed.columns))}")
        print(f"  committed-only columns: {sorted(set(committed.columns) - set(exported.columns))}")
    if total_diff is not None:
        print(f"  total-cost difference: ₹{total_diff:,.2f}; within ₹1: {total_diff <= 1.0}")
    if id_column == "meeting_burn_score" and id_column in exported and id_column in committed:
        score_columns = [id_column]
        left = exported[["meeting_id", *score_columns]].rename(columns={id_column: "exported_score"})
        right = committed[["meeting_id", *score_columns]].rename(columns={id_column: "committed_score"})
        joined = left.merge(right, on="meeting_id", how="outer", indicator=True)
        score_diff = int((joined["_merge"].ne("both") | joined["exported_score"].ne(joined["committed_score"])).sum())
        print(f"  Burn Index values differing (including unmatched IDs): {score_diff:,}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output folder (defaults to a new TEMP folder; never data/processed).",
    )
    args = parser.parse_args()
    output_dir = args.out or Path(tempfile.mkdtemp(prefix="meeting-tax-marts-"))
    output_dir.mkdir(parents=True, exist_ok=True)

    database_url = os.getenv("DATABASE_URL") or f"sqlite:///{DEFAULT_DB.as_posix()}"
    engine = create_engine(database_url, future=True)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1 FROM meetings LIMIT 1"))
        run_sql_file(engine, COST_SQL)
        run_sql_file(engine, SCORE_SQL)
        with engine.connect() as connection:
            costs = pd.read_sql_query(text("SELECT * FROM meeting_costs ORDER BY meeting_id"), connection)
            scores = pd.read_sql_query(text("SELECT * FROM meeting_burn_scores ORDER BY meeting_id"), connection)

        costs_path = output_dir / "meeting_costs.csv"
        scores_path = output_dir / "meeting_burn_scores.csv"
        costs.to_csv(costs_path, index=False)
        scores.to_csv(scores_path, index=False)

        print(f"SQL export folder: {output_dir.resolve()}")
        print(f"meeting_costs.csv: {len(costs):,} rows; total cost ₹{float(costs['meeting_cost'].sum()):,.2f}")
        print(f"meeting_burn_scores.csv: {len(scores):,} rows")
        print("Comparison with committed CSVs:")
        compare_mart(costs, COMMITTED_COSTS, "meeting_cost")
        compare_mart(scores, COMMITTED_SCORES, "meeting_burn_score")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
