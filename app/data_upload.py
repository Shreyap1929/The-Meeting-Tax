"""In-memory CSV upload validation and sample-template helpers."""

from __future__ import annotations

from io import BytesIO

import pandas as pd


MEETING_REQUIRED_COLUMNS = [
    "meeting_id",
    "meeting_date",
    "department_name",
    "meeting_type",
    "meeting_cost",
    "is_recurring",
    "attendee_count",
    "duration_hours",
    "meeting_burn_score",
]
PULSE_COLUMNS = ["week", "department", "hours_in_meetings", "self_reported_productivity"]
NUMERIC_COLUMNS = ["meeting_cost", "attendee_count", "duration_hours", "meeting_burn_score"]


def sample_csv_template() -> bytes:
    """Return an in-memory CSV with minimum meeting columns and examples."""
    sample = pd.DataFrame([
        ["M001", "2025-01-06", "Engineering", "status_update", 12500, True, 12, 0.75, 5],
        ["M002", "2025-01-07", "Finance", "decision_making", 8400, False, 6, 1.0, 3],
        ["M003", "2025-01-08", "Marketing", "all_hands", 36000, True, 18, 1.75, 4],
    ], columns=MEETING_REQUIRED_COLUMNS)
    return sample.to_csv(index=False).encode("utf-8")


def validate_uploaded_csv(contents: bytes) -> tuple[pd.DataFrame, pd.DataFrame | None, list[str]]:
    """Parse and normalize user CSV in memory; return meeting, optional pulse data, notes."""
    try:
        df = pd.read_csv(BytesIO(contents))
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise ValueError(f"Could not read the CSV. Please check its encoding and formatting. ({exc})") from exc

    missing = [column for column in MEETING_REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError("Your CSV is missing required columns: " + ", ".join(missing))
    if df.empty:
        raise ValueError("Your CSV has headers but no meeting rows.")

    df = df.copy()
    notes: list[str] = []
    original_count = len(df)
    for column in ("meeting_id", "department_name", "meeting_type"):
        df[column] = df[column].astype("string").str.strip().replace("", pd.NA)
    raw_dates = df["meeting_date"]
    parsed_dates = pd.to_datetime(raw_dates, errors="coerce")
    invalid_dates = raw_dates.notna() & parsed_dates.isna()
    if invalid_dates.any():
        examples = ", ".join(map(str, raw_dates[invalid_dates].astype(str).head(3).tolist()))
        raise ValueError(f"Some meeting_date values could not be parsed as dates (for example: {examples}). Use YYYY-MM-DD format.")
    df["meeting_date"] = parsed_dates

    for column in NUMERIC_COLUMNS:
        original = df[column]
        converted = pd.to_numeric(original, errors="coerce")
        invalid = original.notna() & converted.isna()
        if invalid.any():
            examples = ", ".join(map(str, original[invalid].astype(str).head(3).tolist()))
            raise ValueError(f"Column '{column}' must contain numbers (invalid examples: {examples}).")
        df[column] = converted

    recurring = df["is_recurring"].astype("string").str.strip().str.lower()
    bad_recurring = recurring.notna() & ~recurring.isin({"true", "false", "1", "0", "yes", "no", "y", "n"})
    if bad_recurring.any():
        raise ValueError("Column 'is_recurring' must use true/false or yes/no values.")
    missing_recurring = int(recurring.isna().sum())
    if missing_recurring:
        notes.append(f"Set {missing_recurring} missing is_recurring value(s) to false.")
    df["is_recurring"] = recurring.isin({"true", "1", "yes", "y"})

    essential = ["meeting_id", "meeting_date", "department_name", "meeting_type", "meeting_cost"]
    before_drop = len(df)
    df = df.dropna(subset=essential).copy()
    dropped = before_drop - len(df)
    if dropped:
        notes.append(f"Dropped {dropped} rows missing an ID, date, department, meeting type, or meeting cost.")

    for column in ("attendee_count", "duration_hours", "meeting_burn_score"):
        missing_values = int(df[column].isna().sum())
        if missing_values:
            median = df[column].median()
            if pd.isna(median):
                raise ValueError(f"Column '{column}' has no valid numeric values to use for missing-value imputation.")
            df[column] = df[column].fillna(median)
            notes.append(f"Imputed {missing_values} missing {column} value(s) with the column median ({median:g}).")

    df["is_recurring"] = df["is_recurring"].fillna(False).astype(bool)
    invalid_scores = ~df["meeting_burn_score"].between(1, 5)
    if invalid_scores.any():
        raise ValueError("Column 'meeting_burn_score' must be between 1 and 5.")
    df["meeting_burn_score"] = df["meeting_burn_score"].round().astype(int)
    df["attendee_count"] = df["attendee_count"].clip(lower=0)
    df["duration_hours"] = df["duration_hours"].clip(lower=0)
    df["meeting_cost"] = df["meeting_cost"].clip(lower=0)
    df["department_name"] = df["department_name"].astype(str).str.strip()
    df["meeting_type"] = df["meeting_type"].astype(str).str.strip()

    if df.empty:
        raise ValueError("No usable meeting rows remain after removing rows with missing required values.")
    if len(df) != original_count and not dropped:
        notes.append(f"Kept {len(df)} usable rows from {original_count} uploaded rows.")

    pulse_df = None
    if all(column in df.columns for column in PULSE_COLUMNS):
        pulse = df[PULSE_COLUMNS].copy()
        raw_weeks = pulse["week"]
        pulse["week"] = pd.to_datetime(raw_weeks, errors="coerce")
        invalid_weeks = raw_weeks.notna() & pulse["week"].isna()
        if invalid_weeks.any():
            raise ValueError("Some optional survey 'week' values could not be parsed as dates.")
        for column in ("hours_in_meetings", "self_reported_productivity"):
            raw_values = pulse[column]
            pulse[column] = pd.to_numeric(raw_values, errors="coerce")
            if (raw_values.notna() & pulse[column].isna()).any():
                raise ValueError(f"Optional survey column '{column}' must contain numbers.")
        pulse["department"] = pulse["department"].astype("string").str.strip().replace("", pd.NA)
        before_pulse_drop = len(pulse)
        pulse = pulse.dropna(subset=PULSE_COLUMNS)
        pulse_dropped = before_pulse_drop - len(pulse)
        if pulse_dropped:
            notes.append(f"Dropped {pulse_dropped} survey row(s) missing week, department, meeting hours, or productivity.")
        pulse_df = pulse
        if pulse_df.empty:
            notes.append("Productivity survey columns were present, but contained no complete survey rows; the productivity section is hidden.")
            pulse_df = None

    return df, pulse_df, notes
