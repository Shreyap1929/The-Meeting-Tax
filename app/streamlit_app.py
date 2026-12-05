"""The Meeting Tax — Streamlit dashboard (colorful, full-width edition).

Visual identity
---------------
A bold, colorful "money report" that fills the whole screen:
  * a deep-violet -> magenta banner up top that carries the title,
  * four solid-color KPI cards (violet, rose, teal, fuchsia),
  * white section cards, each with its own colored top edge,
  * green reserved for savings, rose reserved for "this is costing you".

Text is deliberately large and dark-on-light (or white-on-saturated) so
everything is readable at a glance. The default Streamlit chrome (menu,
Deploy button, footer) is hidden.
"""

from __future__ import annotations

import html
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from scipy.stats import pearsonr, spearmanr

# =============================================================================
# CONSTANTS
# =============================================================================
APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR.parent / "data" / "processed"

MEETING_COSTS_CSV = DATA_DIR / "meeting_costs.csv"
MEETING_BURN_SCORES_CSV = DATA_DIR / "meeting_burn_scores.csv"
PULSE_CLEAN_CSV = DATA_DIR / "pulse_clean.csv"
CLEANED_MEETINGS_CSV = DATA_DIR / "meetings_clean.csv"
ALL_OPTION = "All"

# meeting_burn_score is an NTILE(5) bucket, 5 = worst offender (see
# sql/meeting_value_score.sql). This is the threshold used for the
# "% of spend from high-burn meetings" KPI below.
HIGH_BURN_SCORE = 5
TOP_OFFENDERS_COUNT = 10

# The meeting_type the "what-if" slider targets — see
# sql/meeting_value_score.sql's header for why status_update is the
# canonical "this could have been an email" category.
WHATIF_TARGET_MEETING_TYPE = "status_update"
WHATIF_DEFAULT_CUT_PCT = 50

# Productivity chart: people are grouped by how many hours a week they spend
# in meetings, and we show the average productivity score of each group.
# Right-open bins, so "5–10 hrs" means 5 <= hours < 10.
MEETING_LOAD_BINS = [0, 5, 10, 15, 20, float("inf")]
MEETING_LOAD_LABELS = ["0–5 hrs", "5–10 hrs", "10–15 hrs", "15–20 hrs", "20+ hrs"]
# Groups with fewer survey responses than this are hidden: an average built
# from a handful of rows would look precise but mean nothing.
MIN_BAND_SAMPLE = 100

# Columns from meeting_burn_scores.csv that aren't already in
# meeting_costs.csv — pulled in via a merge so the app works from one
# combined dataframe instead of juggling two.
BURN_ONLY_COLUMNS = [
    "meeting_id",
    "type_points",
    "attendee_bloat_ratio",
    "attendee_bloat_points",
    "recurring_points",
    "raw_burn_points",
    "meeting_burn_score",
]

MEETING_COSTS_REQUIRED_COLUMNS = {
    "meeting_id",
    "meeting_date",
    "department_name",
    "meeting_type",
    "meeting_cost",
    "is_recurring",
    "attendee_count",
    "duration_hours",
}
BURN_SCORES_REQUIRED_COLUMNS = set(BURN_ONLY_COLUMNS)
PULSE_REQUIRED_COLUMNS = {
    "week",
    "department",
    "hours_in_meetings",
    "self_reported_productivity",
}

# ---------------------------------------------------------------------------
# VISUAL IDENTITY
# ---------------------------------------------------------------------------
COLOR_INK = "#111827"
COLOR_INK_SOFT = "#374151"
COLOR_RULE = "#E5E7EB"
COLOR_VIOLET = "#7C3AED"
COLOR_ROSE = "#E11D48"
COLOR_GREEN = "#059669"

# One color per department, assigned by alphabetical order so a department
# keeps the same color in every chart and table regardless of filters.
DEPARTMENT_PALETTE = [
    "#4F46E5",  # indigo
    "#EC4899",  # pink
    "#F59E0B",  # amber
    "#10B981",  # emerald
    "#06B6D4",  # cyan
    "#8B5CF6",  # violet
    "#EF4444",  # red
    "#84CC16",  # lime
    "#F97316",  # orange
    "#14B8A6",  # teal
]

# 1 (fine) -> 5 (worst): a green-to-red traffic-light ramp. Reused for the
# meeting-load groups (light load = green, heavy load = red).
RAMP_GOOD_TO_BAD = ["#10B981", "#84CC16", "#FBBF24", "#F97316", "#E11D48"]
BURN_SCORE_COLORS = RAMP_GOOD_TO_BAD
MEETING_LOAD_COLORS = RAMP_GOOD_TO_BAD

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,700;12..96,800&family=Inter:wght@400;500;600;700&display=swap');

/* ------------------------------------------------------------------ page */
.stApp {
    background: linear-gradient(135deg, #EEF2FF 0%, #FDF2F8 48%, #ECFEFF 100%);
    background-attachment: fixed;
    color-scheme: light;
}
.stApp, .stApp p, .stApp label, .stApp li, .stApp input, .stApp button,
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
}
[data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li {
    color: #1F2937;
    font-size: 1.05rem;
    line-height: 1.55;
}

/* Hide the default Streamlit chrome so it stops looking like Streamlit */
#MainMenu, footer, .stAppDeployButton,
[data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stStatusWidget"] {
    display: none !important;
}
[data-testid="stHeader"] {
    background: transparent !important;
}

/* Use the WHOLE screen instead of a narrow centered column */
.block-container,
[data-testid="stMainBlockContainer"] {
    max-width: 100% !important;
    padding: 1rem 2.5rem 3rem 2.5rem !important;
}

/* --------------------------------------------------------------- sidebar */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #312E81 0%, #5B21B6 55%, #9D174D 100%);
    border-right: none;
}
[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,
[data-testid="stSidebar"] label p {
    color: #FFFFFF !important;
    font-size: 1.02rem !important;
    font-weight: 600 !important;
}
.mt-side-title {
    font-family: 'Bricolage Grotesque', 'Inter', sans-serif;
    font-size: 1.6rem;
    font-weight: 800;
    color: #FFFFFF;
    margin: .2rem 0 .2rem 0;
}
.mt-side-sub {
    font-size: .95rem;
    line-height: 1.45;
    color: rgba(255, 255, 255, .92);
    margin-bottom: .8rem;
}
/* selected values in the multiselects */
span[data-baseweb="tag"] {
    background-color: #4F46E5 !important;
    border-radius: 8px !important;
}
span[data-baseweb="tag"],
span[data-baseweb="tag"] * {
    color: #FFFFFF !important;
    font-weight: 600 !important;
}

/* ---------------------------------------------------------- banner (top) */
.mt-banner {
    background: linear-gradient(115deg, #312E81 0%, #6D28D9 52%, #DB2777 100%);
    border-radius: 28px;
    padding: 1.9rem 2.3rem 1.7rem 2.3rem;
    margin-bottom: 2rem;
    box-shadow: 0 14px 34px rgba(109, 40, 217, .28);
}
.mt-banner-title {
    font-family: 'Bricolage Grotesque', 'Inter', sans-serif;
    font-size: 3rem;
    font-weight: 800;
    line-height: 1.1;
    color: #FFFFFF;
}
.mt-banner-sub {
    font-size: 1.2rem;
    line-height: 1.45;
    color: rgba(255, 255, 255, .94);
    margin-top: .5rem;
    max-width: 60rem;
}
.mt-banner-note {
    display: inline-block;
    margin-top: .9rem;
    padding: .35rem .7rem;
    border-radius: 999px;
    background: rgba(255, 255, 255, .16);
    color: rgba(255, 255, 255, .95);
    font-size: .82rem;
    letter-spacing: .01em;
}
.mt-pills {
    display: flex;
    flex-wrap: wrap;
    gap: .55rem;
    margin-top: 1.1rem;
}
.mt-pill {
    background: rgba(255, 255, 255, .20);
    border: 1px solid rgba(255, 255, 255, .45);
    color: #FFFFFF;
    padding: .32rem .9rem;
    border-radius: 999px;
    font-size: .95rem;
    font-weight: 600;
}

/* -------------------------------------------------------------- KPI cards */
.mt-kpi {
    border-radius: 22px;
    padding: 1.3rem 1.5rem;
    min-height: 235px;
    /* Streamlit trims 1rem off the bottom of every markdown block; give it back */
    margin-bottom: 1rem;
    box-shadow: 0 10px 26px rgba(17, 24, 39, .16);
}
.mt-kpi-label {
    color: #FFFFFF;
    font-size: 1.05rem;
    font-weight: 700;
}
.mt-kpi-value {
    font-family: 'Bricolage Grotesque', 'Inter', sans-serif;
    color: #FFFFFF;
    font-size: 2.7rem;
    font-weight: 800;
    line-height: 1.15;
    margin: .4rem 0 .45rem 0;
    font-variant-numeric: tabular-nums;
}
.mt-kpi--hero .mt-kpi-value { font-size: 4rem; }
.mt-kpi-sub {
    color: rgba(255, 255, 255, .96);
    font-size: .98rem;
    line-height: 1.45;
}
.mt-kpi--violet  { background: linear-gradient(135deg, #4338CA 0%, #7C3AED 100%); }
.mt-kpi--rose    { background: linear-gradient(135deg, #BE123C 0%, #E11D48 100%); }
.mt-kpi--teal    { background: linear-gradient(135deg, #0F766E 0%, #0E7490 100%); }
.mt-kpi--fuchsia { background: linear-gradient(135deg, #A21CAF 0%, #C026D3 100%); }

/* ------------------------------------------------------- section cards */
[class*="st-key-card"] {
    background: #FFFFFF;
    border-radius: 18px;
    border-top: 6px solid #7C3AED;
    padding: 1.4rem 1.7rem 1.3rem 1.7rem;
    box-shadow: 0 8px 22px rgba(49, 46, 129, .10);
}
[class*="st-key-card"][class*="whatif"]       { border-top-color: #7C3AED; background: linear-gradient(180deg, #F5F3FF 0%, #FFFFFF 38%); }
[class*="st-key-card"][class*="dept"]         { border-top-color: #EC4899; }
[class*="st-key-card"][class*="burn"]         { border-top-color: #F97316; }
[class*="st-key-card"][class*="offenders"]    { border-top-color: #E11D48; }
[class*="st-key-card"][class*="productivity"] { border-top-color: #06B6D4; }

.mt-title {
    font-family: 'Bricolage Grotesque', 'Inter', sans-serif;
    font-size: 1.65rem;
    font-weight: 700;
    color: #111827;
    display: flex;
    align-items: center;
    gap: .65rem;
    margin: 0 0 .25rem 0;
}
.mt-title-chip {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 2.4rem;
    height: 2.4rem;
    border-radius: 12px;
    font-size: 1.3rem;
}
.mt-intro {
    color: #374151;
    font-size: 1.05rem;
    line-height: 1.5;
    margin: 0 0 .9rem 0;
}

/* ------------------------------------------------------------ stat tiles */
.mt-tile {
    border-radius: 12px;
    border-left: 6px solid;
    padding: .9rem 1.15rem;
    min-height: 7.6rem;
    margin-bottom: 1rem;
}
.mt-stack {
    display: flex;
    flex-direction: column;
    gap: .8rem;
    margin-bottom: 1rem;
}
.mt-stack .mt-tile { margin-bottom: 0; }
.mt-tile-label { font-size: 1rem; font-weight: 600; color: #374151; }
.mt-tile-value {
    font-family: 'Bricolage Grotesque', 'Inter', sans-serif;
    font-size: 2.1rem;
    font-weight: 700;
    line-height: 1.2;
    color: #111827;
    font-variant-numeric: tabular-nums;
}
.mt-tile-sub { font-size: .92rem; color: #4B5563; margin-top: .1rem; }
.mt-tile--indigo { background: #EEF2FF; border-color: #4F46E5; }
.mt-tile--amber  { background: #FFFBEB; border-color: #F59E0B; }
.mt-tile--blue   { background: #EFF6FF; border-color: #2563EB; }
.mt-tile--rose   { background: #FFF1F2; border-color: #E11D48; }
.mt-tile--teal   { background: #F0FDFA; border-color: #0D9488; }
.mt-tile--green  { background: #ECFDF5; border-color: #059669; }
.mt-tile--solid-green {
    background: linear-gradient(135deg, #047857 0%, #059669 100%);
    border-color: #064E3B;
}
.mt-tile--solid-green .mt-tile-label,
.mt-tile--solid-green .mt-tile-value,
.mt-tile--solid-green .mt-tile-sub { color: #FFFFFF; }

/* --------------------------------------------------- plain-English callout */
.mt-insight {
    background: linear-gradient(90deg, #F5F3FF 0%, #FFF1F2 100%);
    border-left: 6px solid #7C3AED;
    border-radius: 12px;
    padding: 1rem 1.3rem;
    font-size: 1.25rem;
    line-height: 1.5;
    font-weight: 500;
    color: #1F2937;
    margin-bottom: 1rem;
}
.mt-insight b { color: #6D28D9; font-weight: 700; }

/* ---------------------------------------------------- worst offenders table */
.mt-table-wrap { overflow-x: auto; }
.mt-table {
    width: 100%;
    border-collapse: separate !important;
    border-spacing: 0 8px !important;
    border: none !important;
    font-size: 1.02rem;
}
.mt-table th {
    text-align: left;
    color: #4B5563 !important;
    font-size: .95rem;
    font-weight: 700;
    padding: .2rem .9rem;
    background: transparent !important;
    border: none !important;
}
.mt-table td {
    background: #FFF1F2 !important;
    color: #1F2937 !important;
    padding: .75rem .9rem;
    border: none !important;
    vertical-align: middle;
    font-variant-numeric: tabular-nums;
}
.mt-table td:first-child { border-radius: 12px 0 0 12px; }
.mt-table td:last-child  { border-radius: 0 12px 12px 0; }
.mt-rank {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 2rem;
    height: 2rem;
    border-radius: 50%;
    background: #E11D48;
    color: #FFFFFF;
    font-weight: 700;
}
.mt-dot {
    display: inline-block;
    width: .8rem;
    height: .8rem;
    border-radius: 50%;
    margin-right: .5rem;
    vertical-align: middle;
}
.mt-chip {
    display: inline-block;
    padding: .22rem .75rem;
    border-radius: 999px;
    font-size: .92rem;
    font-weight: 600;
    background: #EDE9FE;
    color: #5B21B6;
}
.mt-cost { font-weight: 700; color: #9F1239; }
.mt-costbar {
    height: 8px;
    border-radius: 999px;
    background: #FECDD3;
    margin-top: .35rem;
    min-width: 8rem;
}
.mt-costbar > span {
    display: block;
    height: 100%;
    border-radius: 999px;
    background: linear-gradient(90deg, #F97316, #E11D48);
}

/* --------------------------------------------------------------- widgets */
[data-testid="stExpander"] {
    border: 1px solid #E5E7EB !important;
    border-radius: 14px !important;
    background: #F9FAFB;
}
[data-testid="stExpander"] summary p {
    font-size: 1.02rem !important;
    font-weight: 600 !important;
    color: #1F2937 !important;
}
[data-testid="stSlider"] [data-testid="stWidgetLabel"] p {
    font-size: 1.1rem !important;
    font-weight: 600 !important;
    color: #1F2937 !important;
}
[data-testid="stCaptionContainer"] {
    opacity: 1 !important;
}
[data-testid="stCaptionContainer"] p {
    font-size: .98rem !important;
    color: #374151 !important;
}
</style>
"""


class DataValidationError(ValueError):
    """Raised when required data files or columns are not available/valid."""


# =============================================================================
# FORMATTING HELPERS
# =============================================================================
def format_currency_compact(value: float) -> str:
    """Format currency in compact form for dashboard readability."""
    abs_value = abs(value)
    if abs_value >= 1_000_000_000:
        return f"₹{value / 1_000_000_000:.1f}B"
    if abs_value >= 10_000_000:
        return f"₹{value / 1_000_000:.1f}M"
    if abs_value >= 1_000_000:
        return f"₹{value / 1_000_000:.2f}M"
    if abs_value >= 1_000:
        return f"₹{value / 1_000:.0f}K"
    return f"₹{value:,.0f}"


def format_currency_full(value: float) -> str:
    """Format Indian-rupee amounts with full separators."""
    return f"₹{value:,.0f}"


def format_p_value(p_value: float) -> str:
    """Format p-values for concise statistical reporting."""
    return "p < 0.001" if p_value < 0.001 else f"p = {p_value:.3f}"


def format_date_plain(d) -> str:
    """'Jan 5, 2024' — avoids strftime's platform-specific no-padding flags."""
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def interpret_correlation(r_value: float) -> str:
    """Return a concise interpretation based on Pearson's r."""
    strength = abs(r_value)
    if strength < 0.2:
        strength_text = "Very weak"
    elif strength < 0.4:
        strength_text = "Weak"
    elif strength < 0.6:
        strength_text = "Moderate"
    elif strength < 0.8:
        strength_text = "Strong"
    else:
        strength_text = "Very strong"

    if r_value > 0:
        direction = "positive"
    elif r_value < 0:
        direction = "negative"
    else:
        return "No linear association between meeting hours and self-reported productivity."
    return f"{strength_text} {direction} association between meeting hours and self-reported productivity."


def _validate_required_columns(df: pd.DataFrame, required_columns: set[str], dataset_name: str) -> None:
    missing_columns = required_columns - set(df.columns)
    if missing_columns:
        missing_str = ", ".join(sorted(missing_columns))
        raise DataValidationError(f"{dataset_name} is missing required columns: {missing_str}")


def _normalize_multiselect_selection(selected_values: list[str], all_values: list[str]) -> list[str]:
    """Resolve 'All' + specific choices into an intuitive effective selection."""
    if not all_values:
        return []
    if ALL_OPTION in selected_values and len(selected_values) > 1:
        selected_values = [value for value in selected_values if value != ALL_OPTION]
    if not selected_values or ALL_OPTION in selected_values:
        return all_values
    return selected_values


def build_department_colors(df: pd.DataFrame) -> dict[str, str]:
    """Stable department -> color map, built from the UNFILTERED data."""
    names = sorted(df["department_name"].dropna().unique())
    return {name: DEPARTMENT_PALETTE[i % len(DEPARTMENT_PALETTE)] for i, name in enumerate(names)}


# =============================================================================
# ALTAIR THEME — one shared look for every chart on the page
# (charts are drawn with theme=None so Streamlit's own theme doesn't
# override this and shrink/fade the labels)
# =============================================================================
@alt.theme.register("meeting_tax", enable=True)
def _meeting_tax_altair_theme() -> alt.theme.ThemeConfig:
    # Altair themes must wrap their settings in a top-level "config" key;
    # without it the settings are silently ignored.
    return alt.theme.ThemeConfig({
        "config": {
            "background": "transparent",
            "font": "Inter, sans-serif",
            "axis": {
                "labelFont": "Inter, sans-serif",
                "titleFont": "Inter, sans-serif",
                "labelColor": COLOR_INK,
                "titleColor": COLOR_INK,
                "labelFontSize": 14,
                "titleFontSize": 15,
                "titleFontWeight": 600,
                "titlePadding": 12,
                "gridColor": COLOR_RULE,
                "domainColor": "#9CA3AF",
                "tickColor": "#9CA3AF",
            },
            "legend": {
                "labelFont": "Inter, sans-serif",
                "titleFont": "Inter, sans-serif",
                "labelColor": COLOR_INK,
                "titleColor": COLOR_INK,
                "labelFontSize": 14,
            },
            "view": {"stroke": "transparent"},
        }
    })


# =============================================================================
# DATA LOADING
# =============================================================================
@st.cache_data
def load_data() -> pd.DataFrame:
    """Load and merge the two processed CSVs into one per-meeting dataframe."""
    missing_files = [
        str(path)
        for path in (MEETING_COSTS_CSV, MEETING_BURN_SCORES_CSV)
        if not path.exists()
    ]
    if missing_files:
        missing_str = ", ".join(missing_files)
        raise FileNotFoundError(f"Missing processed meeting data file(s): {missing_str}")

    costs = pd.read_csv(MEETING_COSTS_CSV)
    burn_scores = pd.read_csv(MEETING_BURN_SCORES_CSV)

    _validate_required_columns(costs, MEETING_COSTS_REQUIRED_COLUMNS, "meeting_costs.csv")
    _validate_required_columns(burn_scores, BURN_SCORES_REQUIRED_COLUMNS, "meeting_burn_scores.csv")

    costs["meeting_date"] = pd.to_datetime(costs["meeting_date"], errors="coerce")
    if costs["meeting_date"].isna().any():
        raise DataValidationError("meeting_costs.csv has invalid or missing values in meeting_date.")

    if burn_scores["meeting_id"].duplicated().any():
        raise DataValidationError("meeting_burn_scores.csv must contain unique meeting_id values.")
    if not costs["meeting_id"].isin(burn_scores["meeting_id"]).all() or len(costs) != len(burn_scores):
        raise DataValidationError("meeting_costs.csv and meeting_burn_scores.csv must match fully by meeting_id.")

    merged = costs.merge(burn_scores[BURN_ONLY_COLUMNS], on="meeting_id", how="left", validate="one_to_one")
    recurring = merged["is_recurring"].astype("string").str.strip().str.lower()
    if not recurring.isin({"true", "false", "1", "0"}).all():
        raise DataValidationError("meeting_costs.csv has invalid is_recurring values; expected true/false.")
    merged["is_recurring"] = recurring.isin({"true", "1"})
    merged["meeting_cost"] = pd.to_numeric(merged["meeting_cost"], errors="coerce")

    if merged["meeting_cost"].isna().any():
        raise DataValidationError("meeting_costs.csv has invalid or missing values in meeting_cost.")

    return merged


@st.cache_data
def load_pulse_data() -> pd.DataFrame:
    """Load the per-employee-per-week pulse survey data."""
    if not PULSE_CLEAN_CSV.exists():
        raise FileNotFoundError(f"Missing processed pulse data file: {PULSE_CLEAN_CSV}")

    pulse_df = pd.read_csv(PULSE_CLEAN_CSV)
    _validate_required_columns(pulse_df, PULSE_REQUIRED_COLUMNS, "pulse_clean.csv")
    pulse_df["week"] = pd.to_datetime(pulse_df["week"], errors="coerce")
    if pulse_df["week"].isna().any():
        raise DataValidationError("pulse_clean.csv has invalid or missing values in week.")
    if "seniority" not in pulse_df.columns:
        pulse_df["seniority"] = "Unknown"

    return pulse_df


def load_pulse_data_safely() -> tuple[pd.DataFrame, str | None]:
    """Load pulse data; on failure return an empty frame plus a readable reason."""
    try:
        return load_pulse_data(), None
    except FileNotFoundError as exc:
        return pd.DataFrame(), f"{exc}. The productivity section needs pulse_clean.csv."
    except (pd.errors.EmptyDataError, pd.errors.ParserError) as exc:
        return pd.DataFrame(), f"Unable to parse pulse_clean.csv: {exc}"
    except DataValidationError as exc:
        return pd.DataFrame(), str(exc)


# =============================================================================
# SIDEBAR FILTERS
# =============================================================================
def render_sidebar_filters(df: pd.DataFrame) -> dict:
    """Render the sidebar widgets and return the selected filter values.

    Kept separate from apply_filters() so the widget-rendering concern
    (what the user sees) is decoupled from the filtering logic (what
    happens to the data) — makes both easier to extend/test independently.
    """
    st.sidebar.markdown(
        '<div class="mt-side-title">🎛️ Filters</div>'
        '<div class="mt-side-sub">Pick a team, a meeting type or a date range. '
        "Meeting views respond to team, type and date. Productivity survey results respond to team and date, not meeting type.</div>",
        unsafe_allow_html=True,
    )

    departments = sorted(df["department_name"].dropna().unique())
    selected_departments_raw = st.sidebar.multiselect(
        "Department",
        options=[ALL_OPTION] + departments,
        default=[ALL_OPTION],
    )
    selected_departments = _normalize_multiselect_selection(selected_departments_raw, departments)

    meeting_types = sorted(df["meeting_type"].dropna().unique())
    selected_meeting_types_raw = st.sidebar.multiselect(
        "Meeting type",
        options=[ALL_OPTION] + meeting_types,
        default=[ALL_OPTION],
    )
    selected_meeting_types = _normalize_multiselect_selection(selected_meeting_types_raw, meeting_types)

    min_date = df["meeting_date"].min().date()
    max_date = df["meeting_date"].max().date()
    date_range = st.sidebar.date_input(
        "Date range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )

    # st.date_input returns a single date until the user has picked both
    # ends of the range — fall back to the full range in that transient case
    # so the app doesn't error out mid-selection.
    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_date, end_date = date_range
    else:
        start_date, end_date = min_date, max_date

    return {
        "departments": selected_departments,
        "meeting_types": selected_meeting_types,
        "start_date": start_date,
        "end_date": end_date,
    }


def build_filter_pills(filters: dict, df: pd.DataFrame) -> list[str]:
    """Short plain-English summary of what's currently being shown."""
    n_departments = df["department_name"].dropna().nunique()
    n_types = df["meeting_type"].dropna().nunique()

    if len(filters["departments"]) == n_departments:
        dept_text = "All departments"
    else:
        dept_text = f"{len(filters['departments'])} of {n_departments} departments"

    if len(filters["meeting_types"]) == n_types:
        type_text = "All meeting types"
    else:
        type_text = f"{len(filters['meeting_types'])} of {n_types} meeting types"

    date_text = f"{format_date_plain(filters['start_date'])} to {format_date_plain(filters['end_date'])}"
    return [date_text, dept_text, type_text]


# =============================================================================
# FILTERING
# =============================================================================
def apply_filters(df: pd.DataFrame, filters: dict) -> pd.DataFrame:
    """Apply the sidebar filter selections to the full dataframe."""
    mask = (
        df["department_name"].isin(filters["departments"])
        & df["meeting_type"].isin(filters["meeting_types"])
        & (df["meeting_date"].dt.date >= filters["start_date"])
        & (df["meeting_date"].dt.date <= filters["end_date"])
    )
    return df.loc[mask].copy()


def filter_pulse_data(pulse_df: pd.DataFrame, filters: dict) -> pd.DataFrame:
    """Apply the department + date-range sidebar filters to the pulse data.

    Pulse data has no meeting_type column (it's employee/week, not
    per-meeting), so only the department and date filters apply here.
    """
    mask = (
        pulse_df["department"].isin(filters["departments"])
        & (pulse_df["week"].dt.date >= filters["start_date"])
        & (pulse_df["week"].dt.date <= filters["end_date"])
    )
    return pulse_df.loc[mask].copy()


# =============================================================================
# KPIs
# =============================================================================
def _annualization_factor(df: pd.DataFrame) -> float:
    """Scale factor to project a date-range total up/down to a 365-day run-rate.

    Derives days_in_range from `df["meeting_date"]` itself — the exact data
    being summed — so the denominator can never disagree with the numerator,
    regardless of what filters produced `df`. Shared by compute_kpis() and
    compute_whatif_savings() so both use identical annualization logic.
    """
    days_in_range = (df["meeting_date"].max() - df["meeting_date"].min()).days + 1
    days_in_range = max(days_in_range, 1)
    return 365.25 / days_in_range


def _annualization_factor_for_range(filters: dict) -> float:
    days_in_range = (filters["end_date"] - filters["start_date"]).days + 1
    return 365.25 / max(days_in_range, 1)


def compute_kpis(df: pd.DataFrame, filters: dict) -> dict:
    """Compute headline KPI values from the (already filtered) dataframe.

    The date range picked in the sidebar can be shorter or longer than a
    full year, so the "annual projected spend" KPI is annualized: total
    cost observed in the selected window, scaled up/down to a 365-day
    run-rate.

    """
    total_cost = float(df["meeting_cost"].sum())
    annualization_factor = _annualization_factor_for_range(filters)
    annual_projected_spend = total_cost * annualization_factor

    high_burn_cost = float(df.loc[df["meeting_burn_score"] == HIGH_BURN_SCORE, "meeting_cost"].sum())
    annualized_high_burn_spend = high_burn_cost * annualization_factor
    pct_high_burn_spend = (high_burn_cost / total_cost * 100.0) if total_cost > 0 else 0.0

    meetings_in_view = int(len(df))
    return {
        "annual_projected_spend": annual_projected_spend,
        "annualized_high_burn_spend": annualized_high_burn_spend,
        "high_burn_spend": high_burn_cost,
        "pct_high_burn_spend": pct_high_burn_spend,
        "meetings_in_view": meetings_in_view,
        "avg_meeting_cost": (total_cost / meetings_in_view) if meetings_in_view else 0.0,
    }


# =============================================================================
# WHAT-IF: model reducing selected recurring meeting type
# =============================================================================
def compute_whatif_savings(
    df: pd.DataFrame, filters: dict, cut_percentage: float, meeting_type: str = WHATIF_TARGET_MEETING_TYPE
) -> dict:
    """Model cutting a selected recurring meeting type by cut_percentage.

    Uses the same annualization logic as
    compute_kpis() so the projected savings is directly comparable to the
    "Projected annual meeting spend" KPI.

    """
    target_mask = df["is_recurring"]
    if meeting_type != "any":
        target_mask &= df["meeting_type"] == meeting_type
    target_df = df.loc[target_mask]

    if target_df.empty:
        # No recurring status_update meetings in the current filter
        # selection — nothing to annualize. Guards _annualization_factor()
        # against calling .min()/.max() on an empty date column.
        return {
            "n_target_meetings": 0,
            "n_meetings_cut": 0,
            "annualized_target_cost": 0.0,
            "projected_annual_savings": 0.0,
        }

    # Annualize target_df's OWN date span, not df's — the denominator must
    # match the exact rows being summed (see _annualization_factor docstring).
    annualization_factor = _annualization_factor_for_range(filters)
    annualized_target_cost = float(target_df["meeting_cost"].sum()) * annualization_factor
    projected_annual_savings = annualized_target_cost * (cut_percentage / 100.0)
    n_target = int(len(target_df))

    return {
        "n_target_meetings": n_target,
        "n_meetings_cut": int(round(n_target * cut_percentage / 100.0)),
        "annualized_target_cost": annualized_target_cost,
        "projected_annual_savings": projected_annual_savings,
    }


# =============================================================================
# TOP OFFENDERS — recurring, highest Burn Index, ranked by cost
# =============================================================================
def compute_top_offenders(df: pd.DataFrame, n: int | None = None) -> pd.DataFrame:
    """Return the most expensive distinct recurring high-index patterns."""
    mask = df["is_recurring"] & (df["meeting_burn_score"] == HIGH_BURN_SCORE)
    grouped = (
        df.loc[mask]
        .groupby(["department_name", "meeting_type", "attendee_count", "duration_hours", "meeting_burn_score"], as_index=False)
        .agg(Occurrences=("meeting_id", "size"), **{"Total cost over period": ("meeting_cost", "sum")})
    )
    grouped["Cost per meeting"] = grouped["Total cost over period"] / grouped["Occurrences"]
    grouped["Capped outlier"] = grouped["duration_hours"] >= 4.0
    grouped = grouped.sort_values("Total cost over period", ascending=False)
    if n is not None:
        grouped = grouped.head(n)
    return grouped.rename(
        columns={"department_name": "Department", "meeting_type": "Meeting type", "attendee_count": "Attendees",
                 "duration_hours": "Hours", "meeting_burn_score": "Burn Index"}
    )


# =============================================================================
# PRODUCTIVITY — average score by weekly meeting load
# =============================================================================
def compute_productivity_by_load(pulse: pd.DataFrame) -> pd.DataFrame:
    """Group survey rows by weekly meeting hours; average productivity per group.

    Returns one row per meeting-load group that has at least MIN_BAND_SAMPLE
    responses, in light-to-heavy order.
    """
    banded = pulse.assign(
        load_band=pd.cut(
            pulse["hours_in_meetings"],
            bins=MEETING_LOAD_BINS,
            labels=MEETING_LOAD_LABELS,
            right=False,
        )
    )
    summary = (
        banded.groupby("load_band", observed=True)["self_reported_productivity"]
        .agg(avg_productivity="mean", responses="count")
        .reset_index()
    )
    summary["load_band"] = summary["load_band"].astype(str)
    summary = summary[summary["responses"] >= MIN_BAND_SAMPLE].reset_index(drop=True)
    summary["label"] = summary["avg_productivity"].map(lambda v: f"{v:.1f}")
    return summary


def build_productivity_takeaway(summary: pd.DataFrame) -> tuple[str, float]:
    """One plain-English sentence comparing lightest vs heaviest meeting load.

    Returns (html_sentence, gap) where gap = heaviest avg - lightest avg.
    """
    lightest = summary.iloc[0]
    heaviest = summary.iloc[-1]
    gap = float(heaviest["avg_productivity"] - lightest["avg_productivity"])
    light_band, heavy_band = lightest["load_band"], heaviest["load_band"]
    light_avg, heavy_avg = lightest["avg_productivity"], heaviest["avg_productivity"]

    if abs(gap) < 0.3:
        sentence = (
            f"Productivity is essentially the same across meeting-load bands "
            f"({light_avg:.1f} vs {heavy_avg:.1f} out of 10)."
        )
    else:
        direction = "lower" if gap < 0 else "higher"
        sentence = (
            f"People in meetings <b>{heavy_band}</b> a week rate their productivity "
            f"<b>{abs(gap):.1f} points {direction}</b> than people in meetings "
            f"<b>{light_band}</b> a week ({heavy_avg:.1f} vs {light_avg:.1f} out of 10)."
        )
    return sentence, gap


# =============================================================================
# RENDERING — small HTML helpers
# =============================================================================
def render_header(pills: list[str]) -> None:
    """Full-width gradient banner with the title and a filter summary."""
    pills_html = "".join(f'<span class="mt-pill">{html.escape(p)}</span>' for p in pills)
    st.markdown(
        '<div class="mt-banner">'
        '<div class="mt-banner-title">🧾 The Meeting Tax</div>'
        '<div class="mt-banner-sub">What this simulated organization spends on meetings, which ones are worth it, '
        "and what cutting the worst ones would save.</div>"
        '<div class="mt-banner-note">Synthetic data · all amounts in INR (₹) · not a real company</div>'
        f'<div class="mt-pills">{pills_html}</div>'
        "</div>",
        unsafe_allow_html=True,
    )


def render_section_title(icon: str, title: str, chip_bg: str, intro: str | None = None) -> None:
    intro_html = f'<div class="mt-intro">{intro}</div>' if intro else ""
    st.markdown(
        f'<div class="mt-title"><span class="mt-title-chip" style="background:{chip_bg};">{icon}</span>'
        f"{html.escape(title)}</div>{intro_html}",
        unsafe_allow_html=True,
    )


def render_kpi_html(label: str, value: str, sub: str, tone: str, hero: bool = False) -> str:
    hero_class = " mt-kpi--hero" if hero else ""
    return (
        f'<div class="mt-kpi mt-kpi--{tone}{hero_class}">'
        f'<div class="mt-kpi-label">{label}</div>'
        f'<div class="mt-kpi-value">{value}</div>'
        f'<div class="mt-kpi-sub">{sub}</div>'
        f"</div>"
    )


def render_tile_html(label: str, value: str, sub: str | None = None, tone: str = "indigo") -> str:
    sub_html = f'<div class="mt-tile-sub">{sub}</div>' if sub else ""
    return (
        f'<div class="mt-tile mt-tile--{tone}">'
        f'<div class="mt-tile-label">{label}</div>'
        f'<div class="mt-tile-value">{value}</div>'
        f"{sub_html}"
        f"</div>"
    )


def render_kpis(kpis: dict) -> None:
    """Four solid-color cards across the full width; the spend card is the hero."""
    col1, col2, col3, col4 = st.columns([1.6, 1, 1, 1], gap="medium")
    with col1:
        st.markdown(
            render_kpi_html(
                "Projected annual meeting spend (INR)",
                format_currency_compact(kpis["annual_projected_spend"]),
                "Yearly run-rate based on the meetings in view. "
                f"Unrounded projection: {format_currency_full(kpis['annual_projected_spend'])}",
                "violet",
                hero=True,
            ),
            unsafe_allow_html=True,
        )
    with col2:
        st.markdown(
            render_kpi_html(
                "Spend on the worst meetings",
                format_currency_compact(kpis["annualized_high_burn_spend"]),
                f"{kpis['pct_high_burn_spend']:.1f}% of all meeting spend "
                f"(Burn Index {HIGH_BURN_SCORE} meetings, per year)",
                "rose",
            ),
            unsafe_allow_html=True,
        )
    with col3:
        st.markdown(
            render_kpi_html(
                "Meetings in view",
                f"{kpis['meetings_in_view']:,}",
                "Matches the filters on the left",
                "teal",
            ),
            unsafe_allow_html=True,
        )
    with col4:
        st.markdown(
            render_kpi_html(
                "Average cost per meeting",
                format_currency_full(kpis["avg_meeting_cost"]),
                "Total cost divided by the number of meetings",
                "fuchsia",
            ),
            unsafe_allow_html=True,
        )


def render_whatif_slider(df: pd.DataFrame, filters: dict, kpis: dict) -> None:
    """Render the interactive what-if section."""
    with st.container(key="card_whatif"):
        choice_labels = {
            "status_update": "Recurring status updates",
            "all_hands": "Recurring all-hands",
            "any": "Any recurring type",
        }
        render_section_title(
            "✂️",
            "What if you cut recurring meetings?",
            "#EDE9FE",
            "Choose a recurring meeting type and model the gross savings from trimming it.",
        )
        target_type = st.selectbox(
            "Recurring meeting type",
            options=list(choice_labels),
            index=0,
            format_func=lambda value: choice_labels[value],
        )
        cut_percentage = st.slider(
            "Cut selected recurring meetings by",
            min_value=0,
            max_value=100,
            value=WHATIF_DEFAULT_CUT_PCT,
            step=5,
            format="%d%%",
        )

        whatif = compute_whatif_savings(df, filters, cut_percentage, target_type)
        target_description = {
            "status_update": "recurring status-update meetings",
            "all_hands": "recurring all-hands meetings",
            "any": "recurring meetings of any type",
        }[target_type]
        st.caption(f"Considering {whatif['n_target_meetings']:,} {target_description} in this filtered view.")
        if whatif["n_target_meetings"] == 0:
            st.info(f"No {target_description} match these filters, so the what-if savings are ₹0.")
        pct_of_annual_spend = (
            whatif["projected_annual_savings"] / kpis["annual_projected_spend"] * 100.0
            if kpis["annual_projected_spend"] > 0
            else 0.0
        )

        col1, col2, col3, col4 = st.columns([1, 1.5, 1, 1], gap="medium")
        with col1:
            st.markdown(render_tile_html("Cut by", f"{cut_percentage}%", tone="indigo"), unsafe_allow_html=True)
        with col2:
            st.markdown(
                render_tile_html(
                    "You would save each year",
                    format_currency_compact(whatif["projected_annual_savings"]),
                    format_currency_full(whatif["projected_annual_savings"]),
                    tone="solid-green",
                ),
                unsafe_allow_html=True,
            )
        with col3:
            st.markdown(
                render_tile_html("Share of total spend", f"{pct_of_annual_spend:.1f}%", tone="amber"),
                unsafe_allow_html=True,
            )
        with col4:
            st.markdown(
                render_tile_html(
                    "Meetings cut",
                    f"{whatif['n_meetings_cut']:,}",
                    f"of {whatif['n_target_meetings']:,} {target_description}",
                    tone="blue",
                ),
                unsafe_allow_html=True,
            )


def render_department_cost_chart(df: pd.DataFrame, dept_colors: dict[str, str], filters: dict) -> None:
    """Horizontal bars of annualized meeting cost by department."""
    with st.container(key="card_dept"):
        render_section_title(
            "🏢",
            "Annualized meeting spend by department",
            "#FCE7F3",
            "Yearly run-rate using the selected date window; bars add up to projected annual spend.",
        )
        dept_cost = (
            df.groupby("department_name", as_index=False)["meeting_cost"]
            .sum()
            .sort_values("meeting_cost", ascending=False)
        )
        dept_cost["meeting_cost"] *= _annualization_factor_for_range(filters)
        if dept_cost.empty:
            st.info("No department spend data for the selected filters.")
            return

        dept_cost["label"] = dept_cost["meeting_cost"].map(format_currency_compact)
        order = dept_cost["department_name"].tolist()
        colors = [dept_colors.get(name, DEPARTMENT_PALETTE[0]) for name in order]
        max_cost = max(float(dept_cost["meeting_cost"].max()), 1.0)
        bar_size = int(min(30, 300 / max(len(order), 1) * 0.7))

        x_enc = alt.X(
            "meeting_cost:Q",
            title=None,
            axis=None,
            scale=alt.Scale(domain=[0, max_cost * 1.25]),
        )
        y_enc = alt.Y(
            "department_name:N",
            sort=order,
            title=None,
            axis=alt.Axis(labelFontSize=15, labelFontWeight=600, labelLimit=220, ticks=False, domain=False),
        )
        bars = (
            alt.Chart(dept_cost)
            .mark_bar(cornerRadiusTopRight=8, cornerRadiusBottomRight=8, size=bar_size)
            .encode(
                x=x_enc,
                y=y_enc,
                color=alt.Color(
                    "department_name:N",
                    scale=alt.Scale(domain=order, range=colors),
                    legend=None,
                ),
                tooltip=[
                    alt.Tooltip("department_name:N", title="Department"),
                    alt.Tooltip("meeting_cost:Q", title="Cost (INR)", format=",.0f"),
                ],
            )
        )
        labels = (
            alt.Chart(dept_cost)
            .mark_text(align="left", dx=8, fontSize=15, fontWeight="bold", color=COLOR_INK)
            .encode(x=x_enc, y=y_enc, text="label:N")
        )
        st.altair_chart((bars + labels).properties(height=320), theme=None, use_container_width=True)


def render_burn_score_distribution(df: pd.DataFrame, filters: dict) -> None:
    """Bar chart of annualized cost by Burn Index bucket."""
    with st.container(key="card_burn"):
        render_section_title(
            "🔥",
            "Total cost by Burn Index (heuristic)",
            "#FFEDD5",
            "Higher index means status updates and all-hands with many attendees. The index is a relative heuristic.",
        )

        burn_cost = df.groupby("meeting_burn_score", as_index=False)["meeting_cost"].sum()
        burn_cost = burn_cost.set_index("meeting_burn_score").reindex([1, 2, 3, 4, 5], fill_value=0).reset_index()
        burn_cost["meeting_cost"] *= _annualization_factor_for_range(filters)
        burn_cost["label"] = burn_cost["meeting_cost"].map(format_currency_compact)
        max_cost = max(float(burn_cost["meeting_cost"].max()), 1.0)

        x_enc = alt.X(
            "meeting_burn_score:O",
            title="Burn Index (heuristic, 1–5)",
            axis=alt.Axis(labelAngle=0, labelFontSize=16, labelFontWeight=700, ticks=False),
        )
        y_enc = alt.Y(
            "meeting_cost:Q",
            title=None,
            axis=None,
            scale=alt.Scale(domain=[0, max_cost * 1.18]),
        )
        bars = (
            alt.Chart(burn_cost)
            .mark_bar(cornerRadiusTopLeft=8, cornerRadiusTopRight=8, size=64)
            .encode(
                x=x_enc,
                y=y_enc,
                color=alt.Color(
                    "meeting_burn_score:O",
                    scale=alt.Scale(domain=[1, 2, 3, 4, 5], range=BURN_SCORE_COLORS),
                    legend=None,
                ),
                tooltip=[
                    alt.Tooltip("meeting_burn_score:O", title="Burn Index (heuristic)"),
                    alt.Tooltip("meeting_cost:Q", title="Annualized cost (INR)", format=",.0f"),
                ],
            )
        )
        labels = (
            alt.Chart(burn_cost)
            .mark_text(dy=-12, fontSize=15, fontWeight="bold", color=COLOR_INK)
            .encode(x=x_enc, y=y_enc, text="label:N")
        )
        st.altair_chart((bars + labels).properties(height=320), theme=None, use_container_width=True)


def render_burn_score_help() -> None:
    """Full-width explainer, kept outside the cards so the two charts line up."""
    with st.expander("How is Burn Index (heuristic) calculated?"):
        st.markdown(
            "Each meeting gets a Burn Index from 1 to 5, built from three signals:\n\n"
            "- **Meeting type (40%)** — status updates and all-hands score high; "
            "one-on-ones and decisions score low, since they usually need to be live.\n"
            "- **Attendee bloat (35%)** — how oversized the meeting is compared to "
            "the typical headcount for its own type.\n"
            "- **Recurrence (25%)** — recurring meetings score higher, since the cost "
            "repeats every cycle.\n\n"
            "The index is computed once on the full dataset into five equal-sized groups. Filtering does not re-score, "
            "so a filtered view can have more or less than 20% at level 5. The 40/35/25 weights are judgment calls, not fitted."
        )


def render_top_offenders(df: pd.DataFrame, dept_colors: dict[str, str]) -> None:
    """The worst-offenders drill-down, as a colored ranked list."""
    with st.container(key="card_offenders"):
        render_section_title(
            "🚨",
            "The worst offenders",
            "#FFE4E6",
            "Meeting patterns that repeat most expensively. Candidates to cancel, shrink or make async.",
        )
        patterns = compute_top_offenders(df)
        if patterns.empty:
            st.info("No recurring, high-burn meetings match the current filters.")
            return
        offenders = patterns.head(TOP_OFFENDERS_COUNT)
        show_capped_note = bool(offenders["Capped outlier"].any())

        max_cost = max(float(offenders["Total cost over period"].max()), 1.0)
        rows = []
        for rank, row in enumerate(offenders.to_dict("records"), start=1):
            dept = str(row["Department"])
            dept_color = dept_colors.get(dept, DEPARTMENT_PALETTE[0])
            bar_pct = float(row["Total cost over period"]) / max_cost * 100.0
            capped = '<span class="mt-chip">Capped outlier</span>' if row["Capped outlier"] else ""
            note_cell = f"<td>{capped}</td>" if show_capped_note else ""
            total_cost = float(row["Total cost over period"])
            rows.append(
                "<tr>"
                f'<td><span class="mt-rank">{rank}</span></td>'
                f'<td><span class="mt-dot" style="background:{dept_color};"></span>{html.escape(dept)}</td>'
                f'<td><span class="mt-chip">{html.escape(str(row["Meeting type"]).replace("_", " ").title())}</span></td>'
                f"<td>{int(row['Attendees']):,}</td>"
                f"<td>{float(row['Hours']):.1f}</td>"
                f"<td>{int(row['Burn Index'])}</td>"
                f"<td>{int(row['Occurrences']):,}</td>"
                f"<td>{format_currency_full(float(row['Cost per meeting']))}</td>"
                f'<td title="₹{total_cost:,.2f}"><div class="mt-cost">{format_currency_compact(total_cost)}</div>'
                f'<div class="mt-costbar"><span style="width:{bar_pct:.1f}%;"></span></div></td>'
                f"{note_cell}"
                "</tr>"
            )

        header = (
            "<thead><tr><th>#</th><th>Department</th><th>Meeting type</th><th>Attendees</th><th>Hours</th>"
            "<th>Burn Index</th><th>Occurrences</th><th>Cost per meeting</th><th>Total cost over period</th>"
            + ("<th>Note</th>" if show_capped_note else "")
            + "</tr></thead>"
        )
        # Single unbroken HTML block (no blank lines) so markdown leaves it alone.
        st.markdown(
            f'<div class="mt-table-wrap"><table class="mt-table">{header}<tbody>{"".join(rows)}</tbody></table></div>',
            unsafe_allow_html=True,
        )
        st.download_button(
            "Download full pattern table (CSV)",
            patterns.to_csv(index=False).encode("utf-8"),
            file_name="meeting_patterns.csv",
            mime="text/csv",
        )


def render_productivity_section(pulse_df: pd.DataFrame, problem: str | None = None) -> None:
    """Average productivity by weekly meeting load, in plain English.

    Replaces the old scatter plot (thousands of overlapping dots on a 1-10
    scale) with one bar per meeting-load group, so the question "do people
    who sit in more meetings feel less productive?" can be answered at a
    glance. The Pearson r / p-value are still computed on every filtered
    row, but tucked into an expander for people who want the statistics.
    """
    with st.container(key="card_productivity"):
        render_section_title(
            "🧠",
            "Do more meetings mean less productive people?",
            "#CFFAFE",
            "Survey respondents are grouped by weekly meeting hours. Each bar shows how "
            "productive that group says it feels, out of 10.",
        )

        if problem:
            st.warning(problem)
            return
        if pulse_df.empty:
            st.info("No pulse-survey data matches the current filters.")
            return

        pulse_columns = ["hours_in_meetings", "self_reported_productivity"]
        if "seniority" in pulse_df.columns:
            pulse_columns.append("seniority")
        pulse = pulse_df[pulse_columns].dropna(subset=["hours_in_meetings", "self_reported_productivity"])
        if (
            len(pulse) < 3
            or pulse["hours_in_meetings"].nunique() < 2
            or pulse["self_reported_productivity"].nunique() < 2
        ):
            st.info("Not enough pulse-survey variation in the current filters to draw a conclusion.")
            return

        summary = compute_productivity_by_load(pulse)
        if len(summary) < 2:
            st.info(
                f"Not enough survey responses to compare meeting-load groups (each group needs "
                f"at least {MIN_BAND_SAMPLE}). Try widening the filters."
            )
            return

        takeaway, gap = build_productivity_takeaway(summary)
        st.markdown(f'<div class="mt-insight">{takeaway}</div>', unsafe_allow_html=True)

        present = summary["load_band"].tolist()
        color_by_band = dict(zip(MEETING_LOAD_LABELS, MEETING_LOAD_COLORS))
        colors = [color_by_band[b] for b in present]

        chart_col, tiles_col = st.columns([2.2, 1], gap="large")

        with chart_col:
            x_enc = alt.X(
                "load_band:N",
                sort=present,
                title="Hours spent in meetings per week",
                axis=alt.Axis(labelAngle=0, labelFontSize=15, labelFontWeight=700, ticks=False),
            )
            y_enc = alt.Y(
                "avg_productivity:Q",
                title="Average productivity (out of 10)",
                scale=alt.Scale(domain=[0, 10]),
                axis=alt.Axis(values=[0, 2, 4, 6, 8, 10]),
            )
            bars = (
                alt.Chart(summary)
                .mark_bar(cornerRadiusTopLeft=10, cornerRadiusTopRight=10, size=72)
                .encode(
                    x=x_enc,
                    y=y_enc,
                    color=alt.Color("load_band:N", scale=alt.Scale(domain=present, range=colors), legend=None),
                    tooltip=[
                        alt.Tooltip("load_band:N", title="Meetings per week"),
                        alt.Tooltip("avg_productivity:Q", title="Avg productivity", format=".2f"),
                        alt.Tooltip("responses:Q", title="Survey responses", format=","),
                    ],
                )
            )
            value_labels = (
                alt.Chart(summary)
                .mark_text(dy=-14, fontSize=20, fontWeight="bold", color=COLOR_INK)
                .encode(x=x_enc, y=y_enc, text="label:N")
            )
            st.altair_chart(
                (bars + value_labels).properties(height=380),
                theme=None,
                use_container_width=True,
            )
            banded = pd.cut(pulse["hours_in_meetings"], bins=MEETING_LOAD_BINS, labels=MEETING_LOAD_LABELS, right=False)
            counts = banded.value_counts().reindex(MEETING_LOAD_LABELS, fill_value=0)
            hidden = [
                f"{band}: no responses" if counts[band] == 0 else f"{band}: {int(counts[band])} (<{MIN_BAND_SAMPLE})"
                for band in MEETING_LOAD_LABELS if counts[band] < MIN_BAND_SAMPLE
            ]
            st.caption(f"Bars start at zero. Hidden bands: {'; '.join(hidden) if hidden else 'none'}.")

        with tiles_col:
            lightest, heaviest = summary.iloc[0], summary.iloc[-1]
            gap_text = f"{gap:+.1f}"
            gap_label = f"{gap_text} points (not meaningful)" if abs(gap) < 0.3 else f"{gap_text} points"
            gap_tone = "rose" if gap < -0.05 else ("green" if gap > 0.05 else "indigo")
            tiles = (
                render_tile_html(
                    f"Lightest load ({lightest['load_band']} a week)",
                    f"{lightest['avg_productivity']:.1f} / 10",
                    f"{int(lightest['responses']):,} survey responses",
                    tone="green",
                )
                + render_tile_html(
                    "Heaviest band shown",
                    f"{heaviest['avg_productivity']:.1f} / 10",
                    f"{int(heaviest['responses']):,} survey responses",
                    tone="rose",
                )
                + render_tile_html(
                    "Gap between the two",
                    gap_label,
                    "Heaviest minus lightest",
                    tone=gap_tone,
                )
            )
            st.markdown(f'<div class="mt-stack">{tiles}</div>', unsafe_allow_html=True)

        with st.expander("For the statistically curious"):
            r, p_value = pearsonr(pulse["hours_in_meetings"], pulse["self_reported_productivity"])
            rho = spearmanr(pulse["hours_in_meetings"], pulse["self_reported_productivity"]).statistic
            s1, s2, s3, s4 = st.columns(4, gap="medium")
            with s1:
                st.markdown(render_tile_html("Pearson r", f"{r:.3f}", tone="indigo"), unsafe_allow_html=True)
            with s2:
                st.markdown(render_tile_html("r²", f"{r*r*100:.2f}%", tone="indigo"), unsafe_allow_html=True)
            with s3:
                st.markdown(render_tile_html("n", f"{len(pulse):,}", tone="indigo"), unsafe_allow_html=True)
            with s4:
                st.markdown(render_tile_html("Spearman rho", f"{rho:.3f}", tone="indigo"), unsafe_allow_html=True)
            p_value_text = format_p_value(p_value)
            effect_note = " · significant only because n is large; the effect size is negligible" if p_value_text == "p < 0.001" and r*r < 0.01 else ""
            st.caption(f"In plain words: {interpret_correlation(r)} · {p_value_text}{effect_note}")
            if "seniority" in pulse.columns:
                seniority_rows = []
                for level, group in pulse.groupby("seniority"):
                    valid = len(group) >= 2 and group["hours_in_meetings"].nunique() > 1 and group["self_reported_productivity"].nunique() > 1
                    seniority_rows.append({
                        "Seniority": level,
                        "Responses": f"{len(group):,}",
                        "Pearson r": f"{pearsonr(group['hours_in_meetings'], group['self_reported_productivity']).statistic:.3f}" if valid else "N/A",
                    })
                st.markdown("**Correlation within each seniority level**")
                seniority_table = pd.DataFrame(seniority_rows).style.set_table_styles([
                    {"selector": "th", "props": [("font-size", "1rem"), ("font-weight", "700")]}
                ])
                st.dataframe(seniority_table, hide_index=True, use_container_width=True)
            st.caption(
                f"Computed on all {len(pulse):,} filtered pulse-survey records (not just the bars above). "
                "These are repeated weekly responses from the same employees, so p-values overstate the evidence. "
                "Treat the effect size as the main result. Correlation does not imply causation."
            )


# =============================================================================
# METHODOLOGY NOTES
# =============================================================================
@st.cache_data
def _duration_imputation_summary() -> str:
    if CLEANED_MEETINGS_CSV.exists():
        durations = pd.read_csv(CLEANED_MEETINGS_CSV, usecols=["meeting_id", "duration_was_imputed", "duration_outlier_flag"])
        durations = durations.drop_duplicates("meeting_id")
        was_imputed = durations["duration_was_imputed"].astype(str).str.lower().isin({"true", "1"})
        was_capped = durations["duration_outlier_flag"].astype(str).str.lower().isin({"true", "1"})
        return f"Duration rows: {was_imputed.mean():.1%} imputed and {was_capped.mean():.1%} capped at 4 hours (meeting-level flags)."
    return "Duration cleaning uses the duration_was_imputed and duration_outlier_flag columns; the cleaned meeting log is not present in this deployment."


def _imputation_methodology(pulse_df: pd.DataFrame | None) -> str:
    notes = [_duration_imputation_summary()]
    if pulse_df is not None:
        for column, label in (("productivity_was_imputed", "productivity"), ("burnout_was_imputed", "burnout")):
            if column in pulse_df.columns:
                flag = pulse_df[column].astype(str).str.lower().isin({"true", "1"})
                notes.append(f"Pulse {label} values: {flag.mean():.1%} imputed (flagged rows).")
            else:
                notes.append(f"Pulse {label} imputation flag is not available in the loaded data.")
    return " ".join(notes)


# =============================================================================
# MAIN
# =============================================================================
def main() -> None:
    st.set_page_config(
        page_title="The Meeting Tax",
        page_icon="🧾",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    try:
        df = load_data()
    except FileNotFoundError as exc:
        render_header([])
        st.error(str(exc))
        st.info("Please ensure the processed CSV files are present in data/processed.")
        return
    except (pd.errors.EmptyDataError, pd.errors.ParserError) as exc:
        render_header([])
        st.error(f"Unable to parse processed meeting data: {exc}")
        return
    except DataValidationError as exc:
        render_header([])
        st.error(str(exc))
        return

    filters = render_sidebar_filters(df)
    render_header(build_filter_pills(filters, df))
    pulse_df, pulse_problem = load_pulse_data_safely()
    with st.expander("Methodology & limitations"):
        st.markdown(
            "All records are synthetic and generated by a seeded script. Pulse meeting hours are aggregated from the meeting log. "
            "Recurring-series IDs are synthetic grouping keys, not real calendar series.\n\n"
            "Burn Index weights are arbitrary judgment calls and have not been validated. What-if savings are a gross linear estimate; "
            "they do not include the cost of replacing meetings with async work. Durations and pulse outcomes may be imputed; "
            f"{_imputation_methodology(pulse_df if pulse_problem is None else None)}\n\n"
            "Correlation is not causation. Employee-week records repeat across employees, so statistical significance can overstate evidence. "
            "Treat effect sizes as the main result. Currency is INR (₹)."
        )
    filtered_df = apply_filters(df, filters)

    if filtered_df.empty:
        st.warning("No meetings match the current filters. Try widening your selections.")
        return

    dept_colors = build_department_colors(df)
    kpis = compute_kpis(filtered_df, filters)
    if (filters["end_date"] - filters["start_date"]).days + 1 < 28:
        st.warning("The selected date window is under 28 days; annualized figures may be less representative.")

    render_kpis(kpis)
    st.write("")
    render_whatif_slider(filtered_df, filters, kpis)

    st.write("")
    chart_col1, chart_col2 = st.columns(2, gap="large")
    with chart_col1:
        render_department_cost_chart(filtered_df, dept_colors, filters)
    with chart_col2:
        render_burn_score_distribution(filtered_df, filters)
    render_burn_score_help()

    st.write("")
    render_top_offenders(filtered_df, dept_colors)

    st.write("")
    filtered_pulse_df = filter_pulse_data(pulse_df, filters) if pulse_problem is None else pulse_df
    render_productivity_section(filtered_pulse_df, pulse_problem)

if __name__ == "__main__":
    main()
