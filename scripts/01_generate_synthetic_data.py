"""Generate the synthetic raw data for The Meeting Tax.

Run from anywhere:

    python scripts/01_generate_synthetic_data.py

Outputs (all INR):
    data/raw/employees.csv
    data/raw/meetings_raw.csv
    data/raw/pulse_raw.csv

Design notes
------------
* Recurring meetings are modelled as real series: each ``recurring_series_id``
  has a fixed department, type, duration, attendee set, weekday, and a weekly
  or biweekly cadence. Downstream series-level analysis is therefore possible.
* Pulse meeting hours are not sampled independently. They are aggregated from
  the attendee-level meeting log (after the same cleaning rules applied in
  notebook 02), so the log and the survey always agree.
* The data stays deliberately messy: missing durations, outlier durations, and
  1% duplicate attendee rows.
* Productivity and burnout decline after ``OVERLOAD_THRESHOLD_HOURS`` (10h/week),
  roughly the top decile of log-derived meeting load.
* Salaries and costs are Indian rupees. No USD conversion or US benchmark is
  applied anywhere in the project.
"""

from __future__ import annotations

from collections import OrderedDict
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

RANDOM_SEED = 42

ROOT = Path(__file__).resolve().parents[1]
RAW_DATA_DIR = ROOT / "data" / "raw"
RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
EMPLOYEES_OUT = RAW_DATA_DIR / "employees.csv"
MEETINGS_OUT = RAW_DATA_DIR / "meetings_raw.csv"
PULSE_OUT = RAW_DATA_DIR / "pulse_raw.csv"

# Core sizing parameters
N_EMPLOYEES = 650
N_WEEKS = 130  # 2.5 years
MEETINGS_PER_WEEK_TARGET = 430
RECURRING_SERIES = 300

# Categorical mixes
DEPARTMENTS = ["Marketing", "Engineering", "Sales", "Finance", "HR", "Operations"]
DEPARTMENT_WEIGHTS = OrderedDict(
    {
        "Engineering": 0.30,
        "Sales": 0.20,
        "Marketing": 0.15,
        "Operations": 0.15,
        "Finance": 0.12,
        "HR": 0.08,
    }
)

# The overload threshold is calibrated to the log-derived meeting load: about
# 10 hours/week is roughly the top decile, so the simulated decline is visible
# without pretending everyone is in back-to-back meetings all week.
OVERLOAD_THRESHOLD_HOURS = 10.0
PRODUCTIVITY_SLOPE = 0.12
BURNOUT_SLOPE = 0.15

MEETING_TYPES = ["status_update", "decision_making", "one_on_one", "brainstorm", "all_hands"]
MEETING_TYPE_WEIGHTS = [0.35, 0.20, 0.20, 0.15, 0.10]
MEETING_TYPE_WEIGHT_MAP = dict(zip(MEETING_TYPES, MEETING_TYPE_WEIGHTS))

SENIORITY_LEVELS = ["junior", "mid", "senior", "manager"]
SENIORITY_WEIGHTS = [0.55, 0.30, 0.12, 0.03]

WEEKDAY_ORDER = [0, 1, 2, 3, 4]  # Mon..Fri
WEEKDAY_WEIGHTS = [0.19, 0.22, 0.20, 0.20, 0.19]

START_WEEK = pd.Timestamp("2024-01-01")
WEEKS = pd.date_range(START_WEEK, periods=N_WEEKS, freq="W-MON")


def generate_salary(rng: np.random.Generator, seniority: str, size: int) -> np.ndarray:
    if seniority == "junior":
        values = rng.normal(600_000, 80_000, size)
        return np.clip(values, 400_000, 800_000)
    if seniority == "mid":
        values = rng.normal(1_150_000, 150_000, size)
        return np.clip(values, 800_000, 1_500_000)
    if seniority == "senior":
        values = rng.normal(2_150_000, 250_000, size)
        return np.clip(values, 1_500_000, 2_800_000)
    values = rng.normal(3_500_000, 400_000, size)
    return np.clip(values, 2_500_000, 4_500_000)


def build_employees(rng: np.random.Generator, fake: Faker) -> pd.DataFrame:
    employees = pd.DataFrame(
        {
            "employee_id": np.arange(1, N_EMPLOYEES + 1),
            "employee_name": [fake.name() for _ in range(N_EMPLOYEES)],
            "department": [fake.random_element(elements=DEPARTMENT_WEIGHTS) for _ in range(N_EMPLOYEES)],
            "seniority": rng.choice(SENIORITY_LEVELS, size=N_EMPLOYEES, p=SENIORITY_WEIGHTS),
        }
    )

    employees["annual_salary"] = 0.0
    for level in SENIORITY_LEVELS:
        mask = employees["seniority"] == level
        employees.loc[mask, "annual_salary"] = generate_salary(rng, level, int(mask.sum()))

    employees["annual_salary"] = employees["annual_salary"].round(2)
    employees["hourly_rate"] = (employees["annual_salary"] / 1920.0).round(2)
    return employees


def pick_attendees(
    rng: np.random.Generator,
    meeting_type: str,
    department: str,
    attendee_count: int,
    all_employee_ids: np.ndarray,
    dept_to_employee_ids: dict[str, list[int]],
) -> np.ndarray:
    """Choose a unique attendee set for a meeting or series."""
    if meeting_type == "all_hands":
        return rng.choice(all_employee_ids, size=min(attendee_count, len(all_employee_ids)), replace=False)

    same_dept_ids = np.array(dept_to_employee_ids.get(department, []), dtype=int)
    if len(same_dept_ids) == 0:
        same_dept_ids = all_employee_ids

    same_n = int(round(attendee_count * 0.70))
    same_n = max(1, min(same_n, len(same_dept_ids), attendee_count))
    cross_n = attendee_count - same_n

    same_pick = rng.choice(same_dept_ids, size=same_n, replace=False)
    if cross_n > 0:
        cross_pool = np.setdiff1d(all_employee_ids, same_pick, assume_unique=False)
        cross_pick = rng.choice(cross_pool, size=min(cross_n, len(cross_pool)), replace=False)
        return np.concatenate([same_pick, cross_pick])
    return same_pick


def main() -> None:
    rng = np.random.default_rng(RANDOM_SEED)
    fake = Faker("en_IN")
    Faker.seed(RANDOM_SEED)

    employees = build_employees(rng, fake)
    dept_to_employee_ids = employees.groupby("department")["employee_id"].apply(list).to_dict()
    all_employee_ids = employees["employee_id"].to_numpy()

    meeting_type_config = {
        "status_update": {
            "duration_mean": 45,
            "duration_std": 15,
            "attendee_gen": lambda n=1: np.clip(rng.normal(5, 2, n), 2, 15).round().astype(int),
        },
        "decision_making": {
            "duration_mean": 50,
            "duration_std": 15,
            "attendee_gen": lambda n=1: np.clip(rng.normal(6, 2, n), 2, 15).round().astype(int),
        },
        "one_on_one": {
            "duration_mean": 30,
            "duration_std": 10,
            "attendee_gen": lambda n=1: np.full(n, 2, dtype=int),
        },
        "brainstorm": {
            "duration_mean": 60,
            "duration_std": 20,
            "attendee_gen": lambda n=1: np.clip(rng.normal(5, 1.5, n), 2, 12).round().astype(int),
        },
        "all_hands": {
            "duration_mean": 45,
            "duration_std": 10,
            "attendee_gen": lambda n=1: np.clip(rng.normal(60, 15, n), 20, 120).round().astype(int),
        },
    }

    def pick_department() -> str:
        return str(rng.choice(list(DEPARTMENT_WEIGHTS.keys()), p=list(DEPARTMENT_WEIGHTS.values())))

    # ------------------------------------------------------------------
    # Recurring series: one fixed definition, many regular occurrences.
    # ------------------------------------------------------------------
    series_records = []
    series_counter = 0
    for meeting_type in MEETING_TYPES:
        config = meeting_type_config[meeting_type]
        n_series = max(1, int(round(RECURRING_SERIES * MEETING_TYPE_WEIGHT_MAP[meeting_type])))
        for _ in range(n_series):
            series_counter += 1
            department = pick_department()
            attendee_count = int(config["attendee_gen"](1)[0])

            # Keep a small recurring-overstaffing pattern for discoverable
            # "this could have been an email" cases, but never for 1:1s.
            if meeting_type in {"status_update", "decision_making", "brainstorm"} and rng.random() < 0.04:
                attendee_count = int(rng.integers(9, 14))

            attendees = pick_attendees(
                rng, meeting_type, department, attendee_count, all_employee_ids, dept_to_employee_ids
            )
            series_records.append(
                {
                    "series_id": f"SER_{meeting_type.upper()}_{series_counter:04d}",
                    "meeting_type": meeting_type,
                    "department": department,
                    "organizer_seniority": str(rng.choice(SENIORITY_LEVELS, p=[0.20, 0.40, 0.25, 0.15])),
                    "duration_mins": int(np.clip(rng.normal(config["duration_mean"], config["duration_std"]), 15, 180)),
                    "attendee_ids": attendees,
                    "attendee_count": int(np.unique(attendees).size),
                    "cadence_weeks": 1 if rng.random() < 0.65 else 2,
                    "weekday": int(rng.choice(WEEKDAY_ORDER, p=WEEKDAY_WEIGHTS)),
                    "start_week_idx": int(rng.integers(0, 2)),
                }
            )

    series = pd.DataFrame(series_records)

    # ------------------------------------------------------------------
    # Meetings: series occurrences + one-off meetings.
    # ------------------------------------------------------------------
    meeting_records = []
    meeting_id = 1

    for week_idx, week_start in enumerate(WEEKS):
        # Recurring occurrences for this week.
        for row in series.itertuples(index=False):
            offset = week_idx - row.start_week_idx
            if offset < 0 or offset % row.cadence_weeks != 0:
                continue
            meeting_records.append(
                {
                    "meeting_id": meeting_id,
                    "date": pd.Timestamp(week_start + timedelta(days=row.weekday)),
                    "department": row.department,
                    "meeting_type": row.meeting_type,
                    "duration_mins": row.duration_mins,
                    "attendee_count": row.attendee_count,
                    "organizer_seniority": row.organizer_seniority,
                    "is_recurring": True,
                    "recurring_series_id": row.series_id,
                    "attendee_ids": row.attendee_ids,
                }
            )
            meeting_id += 1

        # One-off meetings fill out the week.
        n_series_this_week = sum(
            1
            for row in series.itertuples(index=False)
            if week_idx >= row.start_week_idx and (week_idx - row.start_week_idx) % row.cadence_weeks == 0
        )
        weekly_target = int(np.clip(rng.normal(MEETINGS_PER_WEEK_TARGET, 30), 320, 560))
        n_one_offs = max(1, weekly_target - n_series_this_week)

        for _ in range(n_one_offs):
            meeting_type = str(rng.choice(MEETING_TYPES, p=MEETING_TYPE_WEIGHTS))
            department = pick_department()
            organizer_seniority = str(rng.choice(SENIORITY_LEVELS, p=[0.20, 0.40, 0.25, 0.15]))
            config = meeting_type_config[meeting_type]
            duration = int(np.clip(rng.normal(config["duration_mean"], config["duration_std"]), 15, 180))
            attendee_count = int(config["attendee_gen"](1)[0])
            attendees = pick_attendees(
                rng, meeting_type, department, attendee_count, all_employee_ids, dept_to_employee_ids
            )
            weekday = int(rng.choice(WEEKDAY_ORDER, p=WEEKDAY_WEIGHTS))
            meeting_records.append(
                {
                    "meeting_id": meeting_id,
                    "date": pd.Timestamp(week_start + timedelta(days=weekday)),
                    "department": department,
                    "meeting_type": meeting_type,
                    "duration_mins": duration,
                    "attendee_count": int(np.unique(attendees).size),
                    "organizer_seniority": organizer_seniority,
                    "is_recurring": False,
                    "recurring_series_id": None,
                    "attendee_ids": attendees,
                }
            )
            meeting_id += 1

    meetings = pd.DataFrame(meeting_records)

    # Messiness is injected only into one-off meetings so recurring series
    # keep a stable duration and cadence.
    one_off_idx = meetings.index[~meetings["is_recurring"]].to_numpy()

    n_outliers = max(1, int(len(meetings) * 0.005))
    outlier_idx = rng.choice(one_off_idx, size=n_outliers, replace=False)
    meetings.loc[outlier_idx, "duration_mins"] = rng.integers(240, 481, size=n_outliers)

    n_missing_duration = max(1, int(len(meetings) * 0.03))
    remaining = np.setdiff1d(one_off_idx, outlier_idx, assume_unique=False)
    missing_duration_idx = rng.choice(remaining, size=n_missing_duration, replace=False)
    meetings.loc[missing_duration_idx, "duration_mins"] = np.nan

    meetings["is_disproportionately_expensive"] = (
        meetings["meeting_type"].isin(["status_update", "one_on_one"]) & (meetings["attendee_count"] > 8)
    )

    # ------------------------------------------------------------------
    # Attendee-level rows (clean, before duplicate injection).
    # ------------------------------------------------------------------
    attendee_pairs = []
    for row in meetings.itertuples(index=False):
        for emp_id in row.attendee_ids:
            attendee_pairs.append((row.meeting_id, int(emp_id)))

    meeting_attendees = pd.DataFrame(attendee_pairs, columns=["meeting_id", "employee_id"])

    meetings_raw_clean = (
        meeting_attendees.merge(meetings.drop(columns=["attendee_ids"]), on="meeting_id", how="left")
        .merge(
            employees[["employee_id", "department", "seniority", "hourly_rate"]].rename(
                columns={"department": "attendee_department", "seniority": "attendee_seniority"}
            ),
            on="employee_id",
            how="left",
        )
    )

    meetings_raw_clean["row_cost"] = (
        (meetings_raw_clean["duration_mins"] / 60.0) * meetings_raw_clean["hourly_rate"]
    ).round(2)

    # 1% duplicate logging errors.
    n_dupes = max(1, int(len(meetings_raw_clean) * 0.01))
    duplicate_rows = meetings_raw_clean.sample(n=n_dupes, random_state=RANDOM_SEED, replace=False)
    meetings_raw = pd.concat([meetings_raw_clean, duplicate_rows], ignore_index=True)

    meetings_raw["date"] = pd.to_datetime(meetings_raw["date"]).dt.date
    meetings_raw = meetings_raw[
        [
            "meeting_id",
            "date",
            "department",
            "meeting_type",
            "duration_mins",
            "attendee_count",
            "organizer_seniority",
            "is_recurring",
            "recurring_series_id",
            "is_disproportionately_expensive",
            "employee_id",
            "attendee_seniority",
            "attendee_department",
            "hourly_rate",
            "row_cost",
        ]
    ]

    # ------------------------------------------------------------------
    # Pulse survey: hours come from the meeting log, not a separate sampler.
    # Replicate the cleaning rules from notebook 02 so the two datasets agree
    # exactly after cleaning: drop duplicate attendee rows, impute missing
    # duration by meeting-type median, and cap durations at 240 minutes.
    # ------------------------------------------------------------------
    log = meetings_raw_clean.copy()
    log["date"] = pd.to_datetime(log["date"])
    log["week"] = log["date"] - pd.to_timedelta(log["date"].dt.weekday, unit="D")

    type_median_duration = log.groupby("meeting_type")["duration_mins"].median()
    overall_median_duration = float(log["duration_mins"].median())
    duration = log["duration_mins"].copy()
    missing_duration_mask = duration.isna()
    duration.loc[missing_duration_mask] = (
        log.loc[missing_duration_mask, "meeting_type"].map(type_median_duration).fillna(overall_median_duration)
    )
    duration = duration.clip(upper=240.0)
    log["duration_for_hours"] = duration

    weekly_log_hours = (
        log.groupby(["employee_id", "week"], as_index=False)["duration_for_hours"]
        .sum()
        .assign(hours_in_meetings=lambda d: (d["duration_for_hours"] / 60.0).round(2))
    )

    pulse = pd.DataFrame(
        {
            "employee_id": np.repeat(employees["employee_id"].to_numpy(), N_WEEKS),
            "week": np.tile(WEEKS, N_EMPLOYEES),
        }
    ).merge(
        employees[["employee_id", "department", "seniority"]],
        on="employee_id",
        how="left",
    )

    pulse = pulse.merge(
        weekly_log_hours[["employee_id", "week", "hours_in_meetings"]],
        on=["employee_id", "week"],
        how="left",
    )
    pulse["hours_in_meetings"] = pulse["hours_in_meetings"].fillna(0.0).astype(float).round(2)

    prod_noise = rng.normal(0, 0.5, len(pulse))
    burn_noise = rng.normal(0, 0.5, len(pulse))

    overload_hours = np.maximum(0, pulse["hours_in_meetings"].to_numpy() - OVERLOAD_THRESHOLD_HOURS)
    prod = 7 - overload_hours * PRODUCTIVITY_SLOPE + prod_noise
    burn = 3 + overload_hours * BURNOUT_SLOPE + burn_noise

    pulse["self_reported_productivity"] = np.rint(np.clip(prod, 1, 10)).astype(float)
    pulse["self_reported_burnout"] = np.rint(np.clip(burn, 1, 10)).astype(float)

    # Intentional missingness in pulse outcomes.
    n_missing_prod = max(1, int(len(pulse) * 0.03))
    n_missing_burn = max(1, int(len(pulse) * 0.02))
    prod_missing_idx = rng.choice(pulse.index.to_numpy(), size=n_missing_prod, replace=False)
    burn_missing_idx = rng.choice(pulse.index.to_numpy(), size=n_missing_burn, replace=False)
    pulse.loc[prod_missing_idx, "self_reported_productivity"] = np.nan
    pulse.loc[burn_missing_idx, "self_reported_burnout"] = np.nan

    pulse = pulse[
        [
            "employee_id",
            "week",
            "department",
            "seniority",
            "hours_in_meetings",
            "self_reported_productivity",
            "self_reported_burnout",
        ]
    ]

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------
    employees.to_csv(EMPLOYEES_OUT, index=False)
    meetings_raw.to_csv(MEETINGS_OUT, index=False)
    pulse.to_csv(PULSE_OUT, index=False)

    print("=== FILE EXPORTS ===")
    print(f"employees    -> {EMPLOYEES_OUT.resolve()}")
    print(f"meetings_raw -> {MEETINGS_OUT.resolve()}")
    print(f"pulse_raw    -> {PULSE_OUT.resolve()}")

    print("\n=== ROW COUNTS ===")
    print(f"employees                : {len(employees):,}")
    print(f"meeting series           : {len(series):,}")
    print(f"meetings (distinct)      : {len(meetings):,}")
    print(f"meeting_attendees (clean): {len(meetings_raw_clean):,}")
    print(f"meetings_raw (with dupes): {len(meetings_raw):,}")
    print(f"pulse_raw                : {len(pulse):,}")

    print("\n=== SERIES CHECK ===")
    recurring = meetings[meetings["is_recurring"]]
    occ = recurring.groupby("recurring_series_id").size()
    print(f"recurring meetings       : {len(recurring):,} ({len(recurring) / len(meetings) * 100:.1f}%)")
    print(f"occurrences per series   : min={occ.min()}, median={occ.median():.0f}, max={occ.max()}")
    attendee_sets = recurring.groupby("recurring_series_id")["attendee_count"].nunique()
    types = recurring.groupby("recurring_series_id")["meeting_type"].nunique()
    print(f"series with changing size: {(attendee_sets > 1).sum()} (should be 0)")
    print(f"series with changing type: {(types > 1).sum()} (should be 0)")

    print("\n=== PULSE / LOG CONSISTENCY ===")
    merged_check = pulse.merge(
        weekly_log_hours[["employee_id", "week", "hours_in_meetings"]],
        on=["employee_id", "week"],
        how="left",
        suffixes=("", "_log"),
    )
    merged_check["hours_in_meetings_log"] = merged_check["hours_in_meetings_log"].fillna(0.0)
    max_diff = float((merged_check["hours_in_meetings"] - merged_check["hours_in_meetings_log"]).abs().max())
    corr = merged_check[["hours_in_meetings", "hours_in_meetings_log"]].corr().iloc[0, 1]
    print(f"max |pulse hours - log hours|: {max_diff:.6f}")
    print(f"correlation                  : {corr:.6f}")

    print("\n=== MISSINGNESS CHECK ===")
    print(f"duration_mins missing %          : {meetings_raw['duration_mins'].isna().mean() * 100:.2f}%")
    print(f"self_reported_productivity miss %: {pulse['self_reported_productivity'].isna().mean() * 100:.2f}%")
    print(f"self_reported_burnout miss %     : {pulse['self_reported_burnout'].isna().mean() * 100:.2f}%")
    print(f"attendee-level exact duplicate % : {meetings_raw.duplicated().mean() * 100:.2f}%")

    print("\n=== PATTERN SANITY CHECKS ===")
    print("Meeting type share (%):")
    print((meetings["meeting_type"].value_counts(normalize=True) * 100).round(2))

    weekday_labels = pd.to_datetime(meetings["date"]).dt.day_name()
    print("\nMeeting weekday share (%):")
    print(
        (weekday_labels.value_counts(normalize=True) * 100)
        .round(2)
        .reindex(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"])
    )

    print("\nProductivity/Burnout by meeting-hour bucket:")
    pulse_summary = pulse.copy()
    pulse_summary["hour_bucket"] = pd.cut(
        pulse_summary["hours_in_meetings"],
        bins=[-0.1, 5, 10, 15, 20, 40],
        labels=["0-5", "5-10", "10-15", "15-20", "20+"],
    )
    print(
        pulse_summary.groupby("hour_bucket", observed=True)[["self_reported_productivity", "self_reported_burnout"]]
        .mean()
        .round(2)
    )

    # INR-only sanity check: compare meeting spend with payroll, not a US benchmark.
    years_covered = N_WEEKS / 52.0
    annual_cost_per_employee_inr = meetings_raw_clean["row_cost"].sum(skipna=True) / (N_EMPLOYEES * years_covered)
    average_salary_inr = float(employees["annual_salary"].mean())
    cost_share_of_salary = annual_cost_per_employee_inr / average_salary_inr * 100

    print("\n=== ANNUAL MEETING COST SANITY CHECK (INR) ===")
    print(f"Projected annual cost per employee: INR {annual_cost_per_employee_inr:,.0f}")
    print(f"Average annual salary             : INR {average_salary_inr:,.0f}")
    print(f"Meeting cost as share of salary   : {cost_share_of_salary:.1f}%")
    print("All amounts stay in INR; no USD conversion or US benchmark is applied.")


if __name__ == "__main__":
    main()
