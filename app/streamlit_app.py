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
from recommendations import generate_recommendations, render_recommendations
from data_upload import MEETING_REQUIRED_COLUMNS, sample_csv_template, validate_uploaded_csv
from quick_calculator import calculator_reference_metrics, render_quick_meeting_calculator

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
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h1,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h2,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h3,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {
    color: #FFFFFF !important;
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
def load_data(uploaded_csv: bytes | None = None) -> pd.DataFrame:
    """Load and merge the two processed CSVs into one per-meeting dataframe."""
    if uploaded_csv is not None:
        try:
            uploaded_df, uploaded_pulse, upload_notes = validate_uploaded_csv(uploaded_csv)
        except ValueError as exc:
            raise DataValidationError(str(exc)) from exc
        st.session_state.pop("uploaded_data_error", None)
        st.session_state["uploaded_pulse_df"] = uploaded_pulse
        st.session_state["uploaded_data_notes"] = upload_notes
        return uploaded_df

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
    """Scale a date-range total up or down to a one-year estimate.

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
    full year, so the yearly meeting cost card estimates a full year's cost from the total
    cost observed in the selected window, scaled up/down to a 365-day
    period.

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
    "Yearly meeting cost" card.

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
def render_header(pills: list[str], data_label: str = "Synthetic data") -> None:
    """Full-width gradient banner with the title and a filter summary."""
    pills_html = "".join(f'<span class="mt-pill">{html.escape(p)}</span>' for p in pills)
    subtitle = (
        "Explore meeting costs, identify recurring meeting types to review, and see where changes may help."
        if data_label == "Your data"
        else "What this simulated organization spends on meetings, which ones are worth it, and what cutting the worst ones would save."
    )
    note = (
        "Your data · all amounts in INR (₹)"
        if data_label == "Your data"
        else "Synthetic data · all amounts in INR (₹) · not a real company"
    )
    st.markdown(
        '<div class="mt-banner">'
        '<div class="mt-banner-title">🧾 The Meeting Tax</div>'
        f'<div class="mt-banner-sub">{html.escape(subtitle)}</div>'
        f'<div class="mt-banner-note">{html.escape(note)}</div>'
        f'<div class="mt-pills">{pills_html}</div>'
        "</div>",
        unsafe_allow_html=True,
    )


def _reset_uploaded_data() -> None:
    """Clear uploaded CSV bytes and related widget state from the session."""
    for key in ("uploaded_meetings_bytes", "uploaded_pulse_df", "uploaded_data_notes", "uploaded_data_error", "meetings_csv_uploader"):
        st.session_state.pop(key, None)


def _capture_uploaded_meetings() -> None:
    """Copy the selected upload into session memory before the app reloads data."""
    uploaded_file = st.session_state.get("meetings_csv_uploader")
    if uploaded_file is not None:
        st.session_state["uploaded_meetings_bytes"] = uploaded_file.getvalue()
        st.session_state.pop("uploaded_data_error", None)


def render_data_source_hint() -> None:
    """Point users to the Try It tab for the optional CSV upload."""
    st.sidebar.caption("Use your own data? Open ‘4 · Try It’ and choose ‘Bring your own meetings’.")


def render_data_upload_card(metrics: dict, uploaded_source: bool) -> None:
    """Render the in-memory CSV uploader and its validation/template controls."""
    st.markdown("""
    <style>
    [class*="st-key-upload_meetings_card"] [data-testid="stFileUploaderDropzone"]{background:#F8FAFC!important;border:1px dashed #94A3B8!important}
    [class*="st-key-upload_meetings_card"] [data-testid="stFileUploader"] button{background:#F8FAFC!important;color:#111827!important;border:1px solid #94A3B8!important;font-size:.95rem!important;font-weight:750!important}
    .upload-columns{display:flex;flex-wrap:wrap;gap:.4rem;margin:.6rem 0}
    .upload-column-chip{display:inline-block;background:#EEF2FF;color:#312E81;border:1px solid #C7D2FE;border-radius:999px;padding:.3rem .6rem;font-size:.84rem;font-weight:700}
    .upload-explain{font-size:.96rem;line-height:1.45;color:#374151}
    </style>
    """, unsafe_allow_html=True)
    with st.container(key="upload_meetings_card", border=True):
        st.markdown('<div class="mt-title"><span class="mt-title-chip" style="background:#EDE9FE;">📄</span>Bring your own meetings</div>', unsafe_allow_html=True)
        st.markdown('<div class="upload-explain">Upload a CSV and every chart, number and action in this app updates to your data.</div>', unsafe_allow_html=True)
        st.file_uploader(
            "Choose a meetings CSV",
            type=["csv"],
            key="meetings_csv_uploader",
            on_change=_capture_uploaded_meetings,
            help="The file is processed in memory and is not saved to disk.",
        )
        st.download_button(
            "Download sample CSV template",
            data=sample_csv_template(),
            file_name="meeting_tax_template.csv",
            mime="text/csv",
            use_container_width=False,
        )
        st.markdown(
            '<div class="upload-columns">' + "".join(
                f'<span class="upload-column-chip">{html.escape(column)}</span>' for column in MEETING_REQUIRED_COLUMNS
            ) + '</div>',
            unsafe_allow_html=True,
        )
        upload_error = st.session_state.get("uploaded_data_error")
        if upload_error:
            st.error(upload_error)
        elif uploaded_source:
            st.success(f"Using uploaded data ({len(metrics['full_df']):,} rows)")
        for note in st.session_state.get("uploaded_data_notes", []):
            st.caption(note)
        st.button("Reset to demo data", key="reset_uploaded_data_card", on_click=_reset_uploaded_data, type="secondary")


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
                "Yearly meeting cost (INR)",
                format_currency_compact(kpis["annual_projected_spend"]),
                "Estimated for one year using the dates you selected. "
                f"Exact estimate: {format_currency_full(kpis['annual_projected_spend'])}",
                "violet",
                hero=True,
            ),
            unsafe_allow_html=True,
        )
    with col2:
        st.markdown(
            render_kpi_html(
                "Most wasteful meetings",
                format_currency_compact(kpis["annualized_high_burn_spend"]),
                f"{kpis['pct_high_burn_spend']:.1f}% of all meeting spend "
                "(Waste Score 5, per year)",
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


def render_whatif_slider(metrics: dict) -> None:
    """Render the interactive what-if section."""
    df = metrics["filtered_df"]
    filters = metrics["filters"]
    kpis = metrics["kpis"]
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
            "Choose a recurring meeting type and estimate the savings from reducing it.",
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


def render_department_cost_chart(df: pd.DataFrame, dept_colors: dict[str, str], filters: dict, metrics: dict) -> None:
    """Horizontal bars of yearly meeting cost by department."""
    with st.container(key="card_dept"):
        render_section_title(
            "🏢",
            "Yearly meeting cost by department",
            "#FCE7F3",
            "Look for the department with the highest yearly meeting cost.",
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
        colors = [COLOR_ROSE if name == metrics["top_department"] else "#CBD5E1" for name in order]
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
        st.markdown(
            f'<div class="mt-insight"><b>{html.escape(metrics["top_department"])}</b> alone = '
            f'{metrics["top_department_pct"]:.1f}% of all meeting cost.</div>',
            unsafe_allow_html=True,
        )


def render_burn_score_distribution(df: pd.DataFrame, filters: dict, metrics: dict) -> None:
    """Bar chart of yearly cost by Waste Score."""
    with st.container(key="card_burn"):
        render_section_title(
            "🔥",
            "Yearly meeting cost by Waste Score",
            "#FFEDD5",
            "Look at the red bar to see how much yearly cost comes from the most wasteful meetings.",
        )

        burn_cost = df.groupby("meeting_burn_score", as_index=False)["meeting_cost"].sum()
        burn_cost = burn_cost.set_index("meeting_burn_score").reindex([1, 2, 3, 4, 5], fill_value=0).reset_index()
        burn_cost["meeting_cost"] *= _annualization_factor_for_range(filters)
        burn_cost["label"] = burn_cost["meeting_cost"].map(format_currency_compact)
        max_cost = max(float(burn_cost["meeting_cost"].max()), 1.0)

        x_enc = alt.X(
            "meeting_burn_score:O",
            title="Waste Score (1 = lean, 5 = very wasteful)",
            axis=alt.Axis(labelAngle=0, labelFontSize=16, labelFontWeight=700, ticks=False),
        )
        y_enc = alt.Y(
            "meeting_cost:Q",
            title=None,
            axis=None,
            scale=alt.Scale(domain=[0, max_cost * 1.5]),
        )
        bars = (
            alt.Chart(burn_cost)
            .mark_bar(cornerRadiusTopLeft=8, cornerRadiusTopRight=8, size=64)
            .encode(
                x=x_enc,
                y=y_enc,
                color=alt.Color(
                    "meeting_burn_score:O",
                    scale=alt.Scale(domain=[1, 2, 3, 4, 5], range=["#CBD5E1", "#CBD5E1", "#CBD5E1", "#F59E0B", "#E11D48"]),
                    legend=None,
                ),
                tooltip=[
                    alt.Tooltip("meeting_burn_score:O", title="Waste Score"),
                    alt.Tooltip("meeting_cost:Q", title="Yearly cost (INR)", format=",.0f"),
                ],
            )
        )
        labels = (
            alt.Chart(burn_cost)
            .mark_text(dy=-12, fontSize=15, fontWeight="bold", color=COLOR_INK)
            .encode(x=x_enc, y=y_enc, text="label:N")
        )
        callout_text = (
            f'{metrics["n_patterns"]} meeting types = ₹{metrics["worst_meeting_spend"] / 1_000_000:.1f}M '
            f'({metrics["kpis"]["pct_high_burn_spend"]:.1f}%)'
        )
        callout = (
            alt.Chart(burn_cost)
            .transform_filter(alt.datum.meeting_burn_score == 5)
            .mark_text(align="right", dx=-8, dy=-42, fontSize=14, fontWeight="bold", color="#9F1239")
            .encode(x=x_enc, y=y_enc, text=alt.value(callout_text))
        )
        st.altair_chart((bars + labels + callout).properties(height=320), theme=None, use_container_width=True)


def render_burn_score_help() -> None:
    """Plain-language explanation of the Waste Score."""
    with st.expander("How is the Waste Score calculated?"):
        st.markdown(
            "The Waste Score ranks meetings from **1 = lean** to **5 = very wasteful**. "
            "It considers the meeting type, how many people attend, and whether it repeats. "
            "A score of 5 marks the most wasteful meetings in the full dataset."
        )


def render_productivity_section(metrics: dict) -> None:
    """Render the Proof tab's chart, action bridge, cards, and supporting statistics."""
    with st.container(key="card_productivity"):
        if metrics["pulse_problem"]:
            st.info("Survey information is not available for the current data.")
            return
        if metrics["productivity_status"] == "empty":
            st.info("No survey responses match the current filters.")
            return
        if metrics["productivity_status"] == "variation":
            st.info("There are not enough different survey answers to compare productivity.")
            return
        if metrics["productivity_status"] == "bands":
            st.info(f"There are not enough responses in each group; groups need at least {MIN_BAND_SAMPLE} answers.")
            return

        summary = metrics["productivity_summary"]
        lightest, heaviest = summary.iloc[0], summary.iloc[-1]
        gap = float(metrics["productivity_gap"])
        gap_abs = abs(gap)
        meaningful = gap_abs >= 0.3
        light = float(lightest["avg_productivity"])
        heavy = float(heaviest["avg_productivity"])
        response_count = int(len(metrics["productivity_data"]))
        r_value = float(metrics["correlation_r"])

        st.markdown("""
        <style>
        .proof-hero{display:grid;grid-template-columns:3fr 2fr;gap:1rem;align-items:center;background:linear-gradient(115deg,#1E1B4B,#312E81 50%,#0F766E);border-radius:24px;padding:1.3rem 1.6rem;margin:.1rem 0 1rem;color:#fff;box-shadow:0 12px 28px rgba(30,27,75,.22)}
        .proof-hero-title{font-family:'Bricolage Grotesque','Inter',sans-serif;font-size:2.2rem;font-weight:850;line-height:1.15;color:#fff}.proof-hero-sub{font-size:1.05rem;line-height:1.45;color:#E5E7EB;margin-top:.55rem}
        .proof-hero-stat{text-align:center;border-left:1px solid rgba(255,255,255,.24);padding-left:1rem}.proof-hero-gap{font-family:'Bricolage Grotesque','Inter',sans-serif;font-size:3.6rem;font-weight:850;line-height:1}.proof-hero-caption{font-size:.95rem;font-weight:700;color:#E0E7FF;margin-top:.45rem}.proof-hero-n{font-size:.9rem;color:#D1D5DB;margin-top:.55rem}
        .proof-section-title{font-family:'Bricolage Grotesque','Inter',sans-serif;font-size:1.6rem;font-weight:800;color:#111827;margin:1rem 0 .2rem}.proof-section-sub{font-size:1rem;line-height:1.45;color:#374151;margin:0 0 .5rem}
        .proof-annotation{border-left:4px solid #0E7490;background:#ECFEFF;color:#164E63;border-radius:9px;padding:.45rem .7rem;font-size:.92rem;font-weight:800;display:inline-block;margin:.2rem 0 .4rem}
        .proof-bridge{display:grid;grid-template-columns:4fr 1fr;gap:1rem;align-items:center;background:linear-gradient(110deg,#EFF6FF,#ECFEFF);border:1px solid #BAE6FD;border-left:5px solid #0E7490;border-radius:17px;padding:1rem 1.2rem;margin:1rem 0}.proof-bridge-title{font-size:1.2rem;font-weight:850;color:#0F172A}.proof-bridge-copy{font-size:.96rem;line-height:1.45;color:#1F2937;margin-top:.25rem}.proof-bridge-note{font-size:.9rem;font-weight:700;color:#155E75;margin-top:.3rem}
        .proof-stat{background:#fff;border:1px solid #D1D5DB;border-top:4px solid #64748B;border-radius:15px;padding:.85rem .95rem;min-height:115px;box-shadow:0 6px 16px rgba(17,24,39,.07)}.proof-stat-label{font-size:.92rem;font-weight:750;color:#334155;line-height:1.3}.proof-stat-value{font-size:1.45rem;font-weight:900;color:#1E293B;line-height:1.2;margin-top:.3rem}.proof-stat-caption{font-size:.9rem;font-weight:600;color:#475569;line-height:1.3;margin-top:.25rem}
        .proof-limits{border:1px solid #CBD5E1;background:#F8FAFC;border-radius:14px;padding:.8rem 1rem;margin:.9rem 0;color:#334155;font-size:.9rem;line-height:1.45}.proof-limits-title{font-size:1rem;font-weight:850;color:#1E293B;margin-bottom:.25rem}.proof-limits ul{margin:.25rem 0 0 1.25rem;padding:0}.proof-limits li{font-size:.9rem;margin:.15rem 0}
        .proof-next button{background:linear-gradient(100deg,#312E81,#DB2777)!important;color:#fff!important;border:0!important;border-radius:14px!important;font-size:1.05rem!important;font-weight:850!important;padding:.75rem 1.25rem!important;box-shadow:0 8px 20px rgba(109,40,217,.24)!important}
        @media(max-width:850px){.proof-hero{grid-template-columns:1fr}.proof-hero-stat{border-left:0;border-top:1px solid rgba(255,255,255,.24);padding:.8rem 0 0;text-align:left}.proof-hero-gap{font-size:3rem}.proof-bridge{grid-template-columns:1fr}}
        </style>
        """, unsafe_allow_html=True)

        st.markdown(
            '<div class="proof-hero"><div>'
            '<div class="proof-hero-title">Meetings barely affect productivity, so cutting the wasteful ones is low-risk.</div>'
            f'<div class="proof-hero-sub">People in the lightest and heaviest meeting groups rate their productivity almost the same ({light:.1f} vs {heavy:.1f} out of 10).</div>'
            f'<div class="proof-hero-sub">The measured link is r = {r_value:+.2f}.</div></div>'
            f'<div class="proof-hero-stat"><div class="proof-hero-gap">{gap:+.1f} points</div>'
            '<div class="proof-hero-caption">difference in productivity between the lightest and heaviest meeting loads</div>'
            f'<div class="proof-hero-n">Based on {response_count:,} survey responses</div></div></div>',
            unsafe_allow_html=True,
        )

        st.markdown(
            '<div class="proof-section-title">Do people with more meetings feel less productive?</div>'
            '<div class="proof-section-sub">Each bar is one group of employees, grouped by how many hours a week they spend in meetings. Taller means they feel more productive.</div>',
            unsafe_allow_html=True,
        )
        st.markdown('<div class="proof-annotation">↘ Almost no difference</div>', unsafe_allow_html=True)

        display_bands = {
            "0–5 hrs": "0-5 hrs/week",
            "5–10 hrs": "5-10 hrs/week",
            "10–15 hrs": "10-15 hrs/week",
            "15–20 hrs": "15-20 hrs/week",
            "20+ hrs": "20+ hrs/week",
        }
        chart_summary = summary.copy()
        chart_summary["load_band"] = chart_summary["load_band"].map(lambda value: display_bands.get(value, value))
        present = chart_summary["load_band"].tolist()
        calm_blue = "#0E7490"
        x_enc = alt.X(
            "load_band:N",
            sort=present,
            title="Hours a week in meetings",
            axis=alt.Axis(labelAngle=0, labelFontSize=14, labelFontWeight=700, ticks=False, labelLimit=170),
        )
        y_enc = alt.Y(
            "avg_productivity:Q",
            title="Average productivity (out of 10)",
            scale=alt.Scale(domain=[0, 10]),
            axis=alt.Axis(values=[0, 2, 4, 6, 8, 10], labelFontSize=14, labelFontWeight=700),
        )
        bars = (
            alt.Chart(chart_summary)
            .mark_bar(cornerRadiusTopLeft=10, cornerRadiusTopRight=10, size=72, color=calm_blue)
            .encode(
                x=x_enc,
                y=y_enc,
                tooltip=[
                    alt.Tooltip("load_band:N", title="Hours a week"),
                    alt.Tooltip("avg_productivity:Q", title="Average productivity", format=".2f"),
                    alt.Tooltip("responses:Q", title="Responses", format=","),
                ],
            )
        )
        value_labels = (
            alt.Chart(chart_summary)
            .mark_text(dy=-14, fontSize=16, fontWeight="bold", color=COLOR_INK)
            .encode(x=x_enc, y=y_enc, text="label:N")
        )
        st.altair_chart(
            (bars + value_labels).properties(height=380),
            theme=None,
            use_container_width=True,
        )

        counts = metrics["meeting_load_counts"]
        responses_above_15 = int(counts.get("15–20 hrs", 0) + counts.get("20+ hrs", 0))
        if responses_above_15 == 0:
            hidden_note = "Groups with fewer than 100 responses are hidden, and there are no responses above 15 hours/week."
        else:
            hidden_note = (
                f"Groups with fewer than 100 responses are hidden; {responses_above_15:,} responses are above "
                "15 hours/week, all in the 15-20 hours/week group."
            )
        st.caption(hidden_note)

        gap_label = "No real difference" if gap_abs < 0.3 else f"{gap:+.1f} points"
        neutral = not meaningful
        lightest_band = display_bands.get(str(lightest["load_band"]), str(lightest["load_band"]))
        heaviest_band = display_bands.get(str(heaviest["load_band"]), str(heaviest["load_band"]))
        light_tone = "neutral" if neutral else ("green" if gap > 0 else "red")
        heavy_tone = "neutral" if neutral else ("red" if gap > 0 else "green")
        difference_tone = "neutral" if neutral else ("red" if gap < 0 else "green")
        tone_styles = {
            "neutral": ("#F1F5F9", "#475569", "#334155"),
            "green": ("#DCFCE7", "#15803D", "#14532D"),
            "red": ("#FFE4E6", "#BE123C", "#881337"),
        }
        st.markdown(
            '<div class="proof-bridge"><div><div class="proof-bridge-title">What this means for the plan</div>'
            f'<div class="proof-bridge-copy">Because meeting hours don\'t predict productivity, the ₹{metrics["plan_total"] / 1_000_000:.1f}M of savings in the action plan doesn\'t come at the cost of output. Start with the easy wins.</div>'
            f'<div class="proof-bridge-note">That is {metrics["plan_pct"]:.1f}% of yearly meeting spend; the measured link is r = {r_value:+.2f}.</div></div>'
            '</div>',
            unsafe_allow_html=True,
        )
        _, bridge_button = st.columns([4, 1])
        with bridge_button:
            st.button("Back to the action plan", key="proof-back-to-fix", type="primary", on_click=_switch_to_fix_tab, use_container_width=True)

        stat_cols = st.columns(3, gap="medium")
        stat_data = [
            (f"Lightest meeting load ({lightest_band})", f"{light:.1f}/10", f"{int(lightest['responses']):,} responses", light_tone),
            (f"Heaviest meeting load shown ({heaviest_band})", f"{heavy:.1f}/10", f"{int(heaviest['responses']):,} responses", heavy_tone),
            ("Difference", gap_label, f"{gap:+.1f} points out of 10", difference_tone),
        ]
        for col, (label, value, caption, tone) in zip(stat_cols, stat_data):
            bg, accent, ink = tone_styles[tone]
            with col:
                st.markdown(
                    f'<div class="proof-stat" style="background:{bg};border-top-color:{accent}">'
                    f'<div class="proof-stat-label">{label}</div><div class="proof-stat-value" style="color:{ink}">{value}</div>'
                    f'<div class="proof-stat-caption">{caption}</div></div>',
                    unsafe_allow_html=True,
                )

        st.markdown(
            '<div class="proof-limits"><div class="proof-limits-title">ℹ️ How far can you trust this?</div><ul>'
            '<li>This is a demo dataset (synthetic data), so treat it as an example of the method, not a real-world finding.</li>'
            '<li>It only covers 0-15 meeting hours a week.</li>'
            '<li>A link between two things doesn\'t prove one causes the other.</li>'
            '<li>Repeated weekly answers from the same people can make results look stronger than they are.</li>'
            '</ul></div>',
            unsafe_allow_html=True,
        )

        with st.expander("For the statistically curious"):
            r = metrics["correlation_r"]
            p_value = metrics["correlation_p"]
            rho = metrics["correlation_rho"]
            r_squared_pct = r * r * 100
            stat_cols = st.columns(4, gap="medium")
            technical_stats = [
                ("Strength of link (Pearson r)", f"{r:.3f}", "Close to 0 means almost no link."),
                ("Share of productivity explained by meetings (r²)", f"{r_squared_pct:.2f}%", "Near 0% means meetings explain almost none of the difference."),
                ("Survey responses (n)", f"{response_count:,}", "Complete survey answers used in this comparison."),
                ("Rank-based check (Spearman rho)", f"{rho:.3f}", "Close to 0 means almost no ranked link."),
            ]
            for col, (label, value, caption) in zip(stat_cols, technical_stats):
                with col:
                    st.markdown(
                        f'<div class="proof-stat" style="min-height:130px"><div class="proof-stat-label">{label}</div>'
                        f'<div class="proof-stat-value">{value}</div><div class="proof-stat-caption">{caption}</div></div>',
                        unsafe_allow_html=True,
                    )
            p_value_text = format_p_value(p_value)
            effect_note = " · significant only because n is large; the effect size is negligible" if p_value_text == "p < 0.001" and r * r < 0.01 else ""
            st.caption(f"In plain words: {interpret_correlation(r)} · {p_value_text}{effect_note}")
            if metrics["seniority_correlations"]:
                st.markdown("**Correlation within each seniority level**")
                seniority_table = pd.DataFrame(metrics["seniority_correlations"]).rename(columns={
                    "Seniority": "Seniority level",
                    "Pearson r": "Strength of link",
                }).style.set_table_styles([
                    {"selector": "th", "props": [("font-size", "14px"), ("font-weight", "700")]},
                    {"selector": "td", "props": [("font-size", "14px")]},
                ])
                st.dataframe(seniority_table, hide_index=True, use_container_width=True)
            st.caption(
                f"Computed on all {response_count:,} filtered survey responses, not just the bars above. "
                "These weekly answers can come from the same people, so the statistical result can look stronger than it is. "
                "A relationship does not prove cause and effect."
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


def compute_page_metrics(
    full_df: pd.DataFrame,
    filtered_df: pd.DataFrame,
    filters: dict,
    pulse_df: pd.DataFrame | None,
    pulse_problem: str | None,
) -> dict:
    """Compute shared page values once so tabs and summaries stay consistent."""
    kpis = compute_kpis(filtered_df, filters)
    annualization_factor = _annualization_factor_for_range(filters)
    recommendations = generate_recommendations(filtered_df, annualization_factor)
    plan_total = float(recommendations["Est. annual savings"].sum())
    annual_spend = float(kpis["annual_projected_spend"])
    plan_pct = plan_total / annual_spend * 100.0 if annual_spend else 0.0
    easy_actions = recommendations.loc[recommendations["Effort"] == "Easy"]
    easy_total = float(easy_actions["Est. annual savings"].sum())
    high_burn = filtered_df.loc[filtered_df["meeting_burn_score"] == HIGH_BURN_SCORE]
    n_patterns = int(high_burn[["department_name", "meeting_type"]].drop_duplicates().shape[0])
    department_costs = filtered_df.groupby("department_name")["meeting_cost"].sum().sort_values(ascending=False)
    total_meeting_cost = float(filtered_df["meeting_cost"].sum())
    top_department = str(department_costs.index[0]) if not department_costs.empty else "No department data"
    top_department_pct = float(department_costs.iloc[0] / total_meeting_cost * 100) if total_meeting_cost else 0.0
    wasteful_type_costs = high_burn.groupby("meeting_type")["meeting_cost"].sum().sort_values(ascending=False)
    most_wasteful_type = str(wasteful_type_costs.index[0]).replace("_", " ").title() if not wasteful_type_costs.empty else "No wasteful types"
    selected_keys = {}
    for row in recommendations.to_dict("records"):
        rank = int(row["Rank"])
        key = f"ra_selected_{row['Rank']}_{row['Department']}_{row['Meeting']}"
        selected_keys[rank] = key
        if key not in st.session_state:
            st.session_state[key] = True
    st.session_state["action_plan_selection_keys"] = list(selected_keys.values())
    selected_rows = recommendations.loc[
        recommendations["Rank"].map(lambda rank: st.session_state.get(selected_keys[int(rank)], True))
    ] if not recommendations.empty else recommendations
    selected_total = float(selected_rows["Est. annual savings"].sum())
    selected_pct = selected_total / annual_spend * 100.0 if annual_spend else 0.0
    chart_data = recommendations.sort_values("Est. annual savings", ascending=False).copy()
    chart_data["Label"] = chart_data["Department"].astype(str) + " · " + chart_data["Meeting"].astype(str)
    chart_data["Cumulative savings"] = chart_data["Est. annual savings"].cumsum()
    csv_columns = [
        "Department", "Meeting", "Action", "Effort", "Why", "Current annual cost",
        "Projected annual cost", "Est. annual savings",
    ]
    action_plan_csv = recommendations[csv_columns].copy()
    action_plan_csv["Selected"] = recommendations["Rank"].map(
        lambda rank: "yes" if st.session_state.get(selected_keys[int(rank)], True) else "no"
    ) if not recommendations.empty else pd.Series(dtype="object")
    action_plan_csv = action_plan_csv.rename(columns={
        "Department": "department",
        "Meeting": "meeting type",
        "Action": "action",
        "Effort": "effort",
        "Why": "why",
        "Current annual cost": "current cost",
        "Projected annual cost": "projected cost",
        "Est. annual savings": "annual savings",
        "Selected": "selected",
    })
    action_detail_table = recommendations[[
        "Department", "Meeting", "Attendees", "Hours", "Times held per year", "Cost per meeting", "Current annual cost",
    ]].rename(columns={
        "Meeting": "Meeting type",
        "Current annual cost": "Yearly cost",
    }).copy()
    action_detail_table["Attendees"] = action_detail_table["Attendees"].round().astype(int)
    action_detail_table["Hours"] = action_detail_table["Hours"].round(2)
    action_detail_table["Times held per year"] = action_detail_table["Times held per year"].round(1)
    action_detail_table["Cost per meeting"] = action_detail_table["Cost per meeting"].map(format_currency_full)
    action_detail_table["Yearly cost"] = action_detail_table["Yearly cost"].map(lambda value: f"₹{value / 1_000_000:.1f}M")
    option_totals = {
        "All": (len(recommendations), plan_total),
        "Easy": (len(easy_actions), easy_total),
        "Medium": (int((recommendations["Effort"] == "Medium").sum()), float(recommendations.loc[recommendations["Effort"] == "Medium", "Est. annual savings"].sum())),
    }
    effort_filter_options = [
        f"{name} · {count} · ₹{amount / 1_000_000:.1f}M" for name, (count, amount) in option_totals.items()
    ]

    if pulse_df is None:
        filtered_pulse_df = pd.DataFrame()
    elif pulse_problem:
        filtered_pulse_df = pulse_df
    else:
        filtered_pulse_df = filter_pulse_data(pulse_df, filters)

    productivity_data = pd.DataFrame()
    productivity_summary = pd.DataFrame()
    productivity_status = "empty" if filtered_pulse_df.empty else "variation"
    productivity_takeaway, productivity_gap = "", 0.0
    correlation_r = correlation_p = correlation_rho = None
    meeting_load_counts = pd.Series(0, index=MEETING_LOAD_LABELS, dtype="int64")
    seniority_correlations = []
    if not filtered_pulse_df.empty:
        pulse_columns = ["hours_in_meetings", "self_reported_productivity"]
        if "seniority" in filtered_pulse_df.columns:
            pulse_columns.append("seniority")
        productivity_data = filtered_pulse_df[pulse_columns].dropna(
            subset=["hours_in_meetings", "self_reported_productivity"]
        )
        enough_variation = (
            len(productivity_data) >= 3
            and productivity_data["hours_in_meetings"].nunique() >= 2
            and productivity_data["self_reported_productivity"].nunique() >= 2
        )
        if enough_variation:
            productivity_summary = compute_productivity_by_load(productivity_data)
            productivity_status = "ready" if len(productivity_summary) >= 2 else "bands"
            if productivity_status == "ready":
                productivity_takeaway, productivity_gap = build_productivity_takeaway(productivity_summary)
                correlation_r, correlation_p = pearsonr(
                    productivity_data["hours_in_meetings"], productivity_data["self_reported_productivity"]
                )
                correlation_rho = spearmanr(
                    productivity_data["hours_in_meetings"], productivity_data["self_reported_productivity"]
                ).statistic
                banded = pd.cut(
                    productivity_data["hours_in_meetings"],
                    bins=MEETING_LOAD_BINS,
                    labels=MEETING_LOAD_LABELS,
                    right=False,
                )
                meeting_load_counts = banded.value_counts().reindex(MEETING_LOAD_LABELS, fill_value=0)
                if "seniority" in productivity_data.columns:
                    for level, group in productivity_data.groupby("seniority"):
                        valid = (
                            len(group) >= 2
                            and group["hours_in_meetings"].nunique() > 1
                            and group["self_reported_productivity"].nunique() > 1
                        )
                        seniority_correlations.append({
                            "Seniority": level,
                            "Responses": f"{len(group):,}",
                            "Pearson r": f"{pearsonr(group['hours_in_meetings'], group['self_reported_productivity']).statistic:.3f}" if valid else "N/A",
                        })

    calculator_metrics = calculator_reference_metrics(full_df)
    average_annual_salary = calculator_metrics["dataset_hourly_average"] * 1_920
    salary_equivalent = float(kpis["annualized_high_burn_spend"]) / average_annual_salary if average_annual_salary > 0 else 0.0
    return {
        "annualization_factor": annualization_factor,
        "filters": filters,
        "full_df": full_df,
        "filtered_df": filtered_df,
        "filtered_pulse_df": filtered_pulse_df,
        "pulse_df": pulse_df,
        "pulse_problem": pulse_problem,
        "show_productivity": pulse_df is not None or pulse_problem is not None,
        "kpis": kpis,
        "annual_projected_spend": annual_spend,
        "worst_meeting_spend": float(kpis["annualized_high_burn_spend"]),
        "plan_total": plan_total,
        "plan_pct": plan_pct,
        "n_patterns": n_patterns,
        "top_department": top_department,
        "top_department_pct": top_department_pct,
        "most_wasteful_type": most_wasteful_type,
        "average_annual_salary": average_annual_salary,
        "salary_equivalent": salary_equivalent,
        "recommendations": recommendations,
        "n_actions": len(recommendations),
        "quick_wins": len(easy_actions),
        "easy_total": easy_total,
        "selected_action_count": len(selected_rows),
        "selected_plan_total": selected_total,
        "selected_plan_pct": selected_pct,
        "selected_action_keys": selected_keys,
        "effort_filter_options": effort_filter_options,
        "savings_chart_data": chart_data,
        "action_plan_csv": action_plan_csv,
        "action_detail_table": action_detail_table,
        "productivity_data": productivity_data,
        "productivity_summary": productivity_summary,
        "productivity_status": productivity_status,
        "productivity_takeaway": productivity_takeaway,
        "productivity_gap": productivity_gap,
        "correlation_r": correlation_r,
        "correlation_p": correlation_p,
        "correlation_rho": correlation_rho,
        "meeting_load_counts": meeting_load_counts,
        "seniority_correlations": seniority_correlations,
        **calculator_metrics,
    }


def _render_tab_story(step: int, headline: str, takeaway: str) -> None:
    st.markdown(
        """<style>
        .mt-story{border-left:5px solid #7C3AED;background:linear-gradient(100deg,#EEF2FF,#F0FDFA);padding:.8rem 1.05rem;border-radius:0 14px 14px 0;margin:.3rem 0 1.2rem}
        .mt-story-step{font-size:.82rem;font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:#6D28D9}
        .mt-story-head{font-size:1.14rem;font-weight:800;color:#111827;line-height:1.35;margin:.15rem 0}
        .mt-story-takeaway{font-size:.94rem;font-weight:600;color:#374151;line-height:1.35}
        .mt-story-next{font-size:.9rem;color:#6B7280;margin-top:1rem}
        [data-baseweb="tab"]{padding:1rem 1.25rem!important;font-size:1rem!important;font-weight:750!important}
        [data-baseweb="tab"][aria-selected="true"]{border-bottom:4px solid transparent!important;border-image:linear-gradient(90deg,#312E81,#DB2777) 1!important;color:#4F46E5!important}
        [data-baseweb="tab-highlight"]{height:4px!important;background:linear-gradient(90deg,#312E81,#DB2777)!important}
        </style>""",
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="mt-story"><div class="mt-story-step">Step {step} of 4</div>'
        f'<div class="mt-story-head">{html.escape(headline)}</div>'
        f'<div class="mt-story-takeaway">{html.escape(takeaway)}</div></div>',
        unsafe_allow_html=True,
    )


def _render_next_tab(label: str) -> None:
    st.markdown(f'<div class="mt-story-next">Next: open \'{html.escape(label)}\' →</div>', unsafe_allow_html=True)


DASHBOARD_TABS = [
    "①  1 · The Problem",
    "②  2 · The Fix",
    "③  3 · The Proof",
    "④  4 · Try It",
]


def _switch_to_fix_tab() -> None:
    st.session_state["active_dashboard_tab"] = DASHBOARD_TABS[1]


def _switch_to_proof_tab() -> None:
    st.session_state["active_dashboard_tab"] = DASHBOARD_TABS[2]


def _switch_to_try_tab() -> None:
    st.session_state["active_dashboard_tab"] = DASHBOARD_TABS[3]


def _switch_to_start_tab() -> None:
    st.session_state["active_dashboard_tab"] = DASHBOARD_TABS[0]


def _render_impact_hero(metrics: dict) -> None:
    worst_spend_m = metrics["worst_meeting_spend"] / 1_000_000
    plan_total_m = metrics["plan_total"] / 1_000_000
    salary = metrics["average_annual_salary"]
    salary_compare = (
        f"about {metrics['salary_equivalent']:.0f} full-time salaries at {format_currency_full(salary)}/yr"
        if salary > 0
        else "salary comparison unavailable because the dataset has no hourly-rate estimate"
    )
    st.markdown("""
    <style>
    .mt-impact-hero{display:grid;grid-template-columns:3fr 2fr;gap:1.2rem;align-items:center;background:linear-gradient(115deg,#1E1B4B 0%,#312E81 48%,#0F766E 100%);border-radius:26px;padding:1.6rem 1.9rem;margin:.5rem 0 1.2rem;box-shadow:0 14px 34px rgba(30,27,75,.25);color:#fff}
    .mt-impact-label{font-size:.88rem;font-weight:800;letter-spacing:.12em;color:#C4B5FD}
    .mt-impact-headline{font-family:'Bricolage Grotesque','Inter',sans-serif;font-size:2.4rem;font-weight:850;line-height:1.12;color:#fff;margin:.35rem 0 .65rem}
    .mt-impact-subline{font-size:1.12rem;line-height:1.45;color:rgba(255,255,255,.94);font-weight:550}
    .mt-impact-number{text-align:center;border-left:1px solid rgba(255,255,255,.24);padding-left:1rem}
    .mt-impact-value{font-family:'Bricolage Grotesque','Inter',sans-serif;font-size:4.5rem;font-weight:850;line-height:1;color:#fff;white-space:nowrap}
    .mt-impact-caption{font-size:1.1rem;font-weight:800;color:#A7F3D0;margin-top:.35rem}
    .mt-impact-salary{font-size:.94rem;font-weight:650;color:#F3F4F6;margin-top:.75rem;line-height:1.35}
    .mt-impact-assumption{font-size:.84rem;color:#D1D5DB;margin-top:.2rem;line-height:1.35}
    @media(max-width:850px){.mt-impact-hero{grid-template-columns:1fr}.mt-impact-headline{font-size:2rem}.mt-impact-number{text-align:left;border-left:0;border-top:1px solid rgba(255,255,255,.24);padding:1rem 0 0}.mt-impact-value{font-size:3.5rem}}
    [data-testid="stRadio"] [role="radiogroup"]{display:flex;gap:.35rem;background:#EEF2FF;padding:.35rem;border-radius:14px;flex-wrap:wrap}
    [data-testid="stRadio"] [role="radiogroup"] label{border-radius:11px;padding:.65rem 1rem;font-size:1.12rem;font-weight:800;background:transparent}
    [data-testid="stRadio"] [role="radiogroup"] label:has(input:checked){background:linear-gradient(110deg,#312E81,#DB2777);color:#fff;box-shadow:0 4px 12px rgba(49,46,129,.22)}
    [data-testid="stRadio"] [role="radiogroup"] input[type="radio"],[data-testid="stRadio"] [role="radiogroup"] [data-baseweb="radio"]>div:first-of-type{display:none!important}
    .st-key-problem-next button{background:linear-gradient(100deg,#312E81,#DB2777)!important;color:#fff!important;border:0!important;border-radius:14px!important;font-size:1.05rem!important;font-weight:800!important;padding:.7rem 1.2rem!important;box-shadow:0 8px 20px rgba(109,40,217,.24)!important}
    .mt-takeaway-tile{background:#fff;border:1px solid #E5E7EB;border-top:4px solid #7C3AED;border-radius:16px;padding:1rem 1.1rem;min-height:120px;box-shadow:0 7px 18px rgba(17,24,39,.08)}
    .mt-takeaway-label{font-size:.95rem;font-weight:700;color:#4B5563}
    .mt-takeaway-value{font-size:1.35rem;font-weight:850;color:#111827;line-height:1.3;margin-top:.3rem}
    </style>
    """, unsafe_allow_html=True)
    st.markdown(
        '<div class="mt-impact-hero"><div><div class="mt-impact-label">THE MEETING TAX</div>'
        f'<div class="mt-impact-headline">This company wastes ₹{worst_spend_m:.1f}M a year on meetings that don\'t need to happen.</div>'
        f'<div class="mt-impact-subline">Cutting the worst {metrics["n_patterns"]} recurring meeting types would recover '
        f'₹{plan_total_m:.1f}M per year ({metrics["plan_pct"]:.1f}% of all meeting spend). The data says it\'s safe.</div></div>'
        f'<div class="mt-impact-number"><div class="mt-impact-value">₹{worst_spend_m:.1f}M</div>'
        f'<div class="mt-impact-caption">wasted per year</div><div class="mt-impact-salary">{html.escape(salary_compare)}</div>'
        '<div class="mt-impact-assumption">Assumption: average attendee hourly cost × 1,920 work hours per year.</div></div></div>',
        unsafe_allow_html=True,
    )


def _render_problem_takeaways(metrics: dict) -> None:
    tiles = [
        ("Biggest spender", metrics["top_department"]),
        ("Most wasteful type", metrics["most_wasteful_type"]),
        ("Meetings analysed", f"{metrics['kpis']['meetings_in_view']:,}"),
    ]
    cols = st.columns(3, gap="medium")
    for col, (label, value) in zip(cols, tiles):
        with col:
            st.markdown(
                f'<div class="mt-takeaway-tile"><div class="mt-takeaway-label">{label}</div>'
                f'<div class="mt-takeaway-value">{html.escape(str(value))}</div></div>',
                unsafe_allow_html=True,
            )


def _render_project_closing_card() -> None:
    st.markdown("""
    <style>
    .mt-project-close-title{font-size:1.05rem;font-weight:850;color:#1E1B4B}.mt-project-close-copy{font-size:.92rem;line-height:1.4;color:#334155;margin-top:.25rem}
    .st-key-back-to-start button{border:1px solid #7C3AED!important;color:#4C1D95!important;background:#fff!important;font-size:.95rem!important;font-weight:800!important;border-radius:12px!important}
    </style>
    """, unsafe_allow_html=True)
    with st.container(border=True):
        left, right = st.columns([4, 1], vertical_alignment="center")
        with left:
            st.markdown(
                '<div class="mt-project-close-title">About this project</div>'
                '<div class="mt-project-close-copy">The Meeting Tax estimates meeting costs and highlights recurring meeting types worth reviewing.<br>'
                'It is a demonstration of a practical way to explore time and cost, not a real company report.</div>'
                '<div class="mt-project-close-copy"><b>Synthetic data for demonstration</b> · <a href="#">GitHub</a> · '
                '<a href="#">LinkedIn</a></div>',
                unsafe_allow_html=True,
            )
        with right:
            with st.container(key="back-to-start"):
                st.button("Back to the start", on_click=_switch_to_start_tab)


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

    render_data_source_hint()
    uploaded_csv = st.session_state.get("uploaded_meetings_bytes")
    uploaded_source = uploaded_csv is not None
    try:
        df = load_data(uploaded_csv)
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
        if uploaded_csv is None:
            render_header([])
            st.error(str(exc))
            return
        st.session_state["uploaded_data_error"] = str(exc)
        st.session_state["uploaded_data_notes"] = []
        st.session_state["uploaded_pulse_df"] = None
        uploaded_csv = None
        uploaded_source = False
        df = load_data()

    filters = render_sidebar_filters(df)
    render_header(build_filter_pills(filters, df), "Your data" if uploaded_source else "Synthetic data")
    if uploaded_source:
        st.success(f"Using uploaded data ({len(df):,} rows)")
        pulse_df = st.session_state.get("uploaded_pulse_df")
        pulse_problem = None
        upload_notes = st.session_state.get("uploaded_data_notes", [])
        for note in upload_notes:
            st.caption(note)
    else:
        pulse_df, pulse_problem = load_pulse_data_safely()
    filtered_df = apply_filters(df, filters)
    if filtered_df.empty:
        st.warning("No meetings match the current filters. Try widening your selections.")
        return

    metrics = compute_page_metrics(df, filtered_df, filters, pulse_df, pulse_problem)
    if (filters["end_date"] - filters["start_date"]).days + 1 < 28:
        st.warning("Your selected date range is under 28 days, so yearly cost estimates may be less representative.")

    _render_impact_hero(metrics)
    render_kpis(metrics["kpis"])
    active_tab = st.radio(
        "Dashboard section",
        DASHBOARD_TABS,
        horizontal=True,
        key="active_dashboard_tab",
        label_visibility="collapsed",
    )
    dept_colors = build_department_colors(metrics["full_df"])

    if active_tab == DASHBOARD_TABS[0]:
        chart_col1, chart_col2 = st.columns(2, gap="large")
        with chart_col1:
            render_department_cost_chart(metrics["filtered_df"], dept_colors, metrics["filters"], metrics)
        with chart_col2:
            render_burn_score_distribution(metrics["filtered_df"], metrics["filters"], metrics)
        _render_problem_takeaways(metrics)
        render_burn_score_help()
        _, next_col = st.columns([3, 1])
        with next_col:
            with st.container(key="problem-next"):
                st.button("See what we can do about it →", type="primary", on_click=_switch_to_fix_tab)

    elif active_tab == DASHBOARD_TABS[1]:
        _render_tab_story(
            2,
            f"Fixing the recommended recurring meeting types recovers ₹{metrics['plan_total'] / 1_000_000:.1f}M a year, starting with {metrics['quick_wins']} easy wins.",
            "Model a targeted cut, review the worst offenders, and select the actions to implement.",
        )
        render_recommendations(metrics)
        _, next_col = st.columns([3, 1])
        with next_col:
            with st.container(key="fix-next"):
                st.button("Is it safe to cut? See the proof →", type="primary", on_click=_switch_to_proof_tab)

    elif active_tab == DASHBOARD_TABS[2]:
        if metrics["show_productivity"]:
            render_productivity_section(metrics)
        else:
            st.info("Survey data is not included with this upload, so the productivity comparison is hidden.")
        with st.expander("Methodology & limitations"):
            st.markdown(
                "The demo uses generated sample records. Weekly meeting hours are added up from the meeting log. "
                "Recurring meeting IDs are sample grouping labels.\n\n"
                "The Waste Score follows simple rules and is not a proven measure of meeting quality. Savings are straight-line estimates; "
                "they do not include the cost of replacing meetings with other work. Some durations and survey answers may be filled in; "
                f"{_imputation_methodology(metrics['pulse_df'] if metrics['pulse_problem'] is None else None)}\n\n"
                "A relationship in the data does not prove one thing caused another. Weekly answers can come from the same people, "
                "so treat the size of the relationship as a guide. Currency is INR (₹)."
            )
        _, next_col = st.columns([3, 1])
        with next_col:
            with st.container(key="proof-next"):
                st.button("Now try it yourself ->", type="primary", on_click=_switch_to_try_tab)

    elif active_tab == DASHBOARD_TABS[3]:
        _render_tab_story(4, "Test your own meeting or model your own cuts.", "The calculator uses the full dataset as a reference and is independent of sidebar filters.")
        render_whatif_slider(metrics)
        render_quick_meeting_calculator(metrics)
        render_data_upload_card(metrics, uploaded_source)
        _render_project_closing_card()

if __name__ == "__main__":
    main()
