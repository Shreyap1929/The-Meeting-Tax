"""Filter-independent quick meeting cost calculator."""

from __future__ import annotations

import html

import numpy as np
import pandas as pd
import streamlit as st


RECURRENCE_PER_YEAR = {
    "One-time": 1,
    "Weekly": 52,
    "Biweekly": 26,
    "Monthly": 12,
}

PRESETS = {
    "Daily standup": (8, 15),
    "Weekly sync": (10, 45),
    "All-hands": (30, 60),
    "Client call": (5, 60),
}


def _compact_inr(value: float) -> str:
    if abs(value) >= 1_000_000:
        return f"₹{value / 1_000_000:.2f}M"
    if abs(value) >= 10_000:
        return f"₹{value / 1_000:.1f}K"
    return f"₹{value:,.0f}"


def _average_hourly_cost_per_attendee(df: pd.DataFrame) -> float:
    valid = df.loc[
        (df["attendee_count"] > 0) & (df["duration_hours"] > 0),
        ["meeting_cost", "attendee_count", "duration_hours"],
    ]
    if valid.empty:
        return 0.0
    rates = valid["meeting_cost"] / (valid["attendee_count"] * valid["duration_hours"])
    return float(rates.replace([np.inf, -np.inf], np.nan).dropna().mean())


def calculator_reference_metrics(df: pd.DataFrame) -> dict:
    """Precompute dataset-wide reference values once for the shared page metrics."""
    observed_costs = pd.to_numeric(df["meeting_cost"], errors="coerce").dropna()
    percentiles = np.percentile(observed_costs, [50, 85, 95]) if not observed_costs.empty else [0.0, 0.0, 0.0]
    return {
        "dataset_hourly_average": _average_hourly_cost_per_attendee(df),
        "meeting_cost_p50": float(percentiles[0]),
        "meeting_cost_p85": float(percentiles[1]),
        "meeting_cost_p95": float(percentiles[2]),
        "meeting_costs_available": not observed_costs.empty,
    }


def render_quick_meeting_calculator(metrics: dict) -> None:
    """Render calculator controls using dataset-wide references from metrics."""
    default_hourly_rate = metrics["dataset_hourly_average"]
    p50 = metrics["meeting_cost_p50"]
    p85 = metrics["meeting_cost_p85"]
    p95 = metrics["meeting_cost_p95"]

    st.markdown("""
    <style>
    .qmc-wrap{background:rgba(255,255,255,.55);border:1px solid #E5E7EB;border-radius:24px;padding:1.25rem;margin:.2rem 0 1.2rem;box-shadow:0 8px 24px rgba(17,24,39,.08)}
    .qmc-heading{font-family:'Bricolage Grotesque','Inter',sans-serif;font-size:1.65rem;font-weight:800;color:#111827;line-height:1.2}
    .qmc-subtitle{font-size:1rem;line-height:1.45;color:#374151;margin:.25rem 0 1rem}
    .qmc-panel{background:#fff;border:1px solid #E5E7EB;border-radius:20px;padding:1.2rem 1.25rem;min-height:100%;box-shadow:0 8px 22px rgba(17,24,39,.08)}
    .qmc-input-title{font-size:1.02rem;font-weight:800;color:#111827;margin:0 0 .45rem}
    .qmc-badge{display:inline-block;background:#EDE9FE;color:#4C1D95;border-radius:999px;padding:.22rem .7rem;font-size:1rem;font-weight:800;white-space:nowrap}
    .qmc-field-head{display:flex;align-items:center;justify-content:space-between;gap:.5rem;margin:.6rem 0 .15rem}
    .qmc-helper{color:#374151;font-size:.92rem;font-weight:600;margin:-.3rem 0 .5rem}
    .qmc-hero{border-radius:22px;padding:1.3rem 1.45rem;color:#fff;box-shadow:0 12px 26px rgba(17,24,39,.16);min-height:350px;display:flex;flex-direction:column}
    .qmc-reasonable{background:linear-gradient(135deg,#047857,#10B981)}
    .qmc-review{background:linear-gradient(135deg,#B45309,#F59E0B)}
    .qmc-expensive{background:linear-gradient(135deg,#BE123C,#E11D48)}
    .qmc-verdict{font-size:1.55rem;font-weight:850;line-height:1.2}
    .qmc-reason{font-size:.98rem;line-height:1.4;color:rgba(255,255,255,.96);margin:.35rem 0 1rem}
    .qmc-big-label{font-size:.96rem;font-weight:700;color:rgba(255,255,255,.92);margin-top:.5rem}
    .qmc-big{font-family:'Bricolage Grotesque','Inter',sans-serif;font-size:2.6rem;font-weight:850;line-height:1.15;font-variant-numeric:tabular-nums}
    .qmc-annual{font-size:1.13rem;font-weight:750;line-height:1.4;margin:.45rem 0 .85rem}
    .qmc-gauge-label{font-size:.92rem;font-weight:700;color:rgba(255,255,255,.95);margin:.85rem 0 .3rem}
    .qmc-gauge{position:relative;height:12px;border-radius:999px;background:rgba(255,255,255,.28);margin:.45rem 0 .35rem}
    .qmc-marker{position:absolute;top:-3px;height:18px;width:2px;background:#fff;border-radius:3px}
    .qmc-dot{position:absolute;top:50%;width:16px;height:16px;transform:translate(-50%,-50%);border-radius:50%;background:#111827;border:3px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.25)}
    .qmc-legend{display:flex;flex-wrap:wrap;gap:.45rem 1rem;align-items:center;margin-top:.35rem;font-size:.9rem;font-weight:700;color:#fff}
    .qmc-advice{margin-top:auto;padding-top:1rem;font-size:.95rem;font-weight:650;line-height:1.4;color:rgba(255,255,255,.98)}
    .qmc-tiles{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.7rem;margin-top:.8rem}
    .qmc-tile{background:#fff;border:1px solid #E5E7EB;border-radius:15px;padding:.8rem .9rem;box-shadow:0 6px 16px rgba(17,24,39,.07);min-height:104px}
    .qmc-tile-label{font-size:.9rem;font-weight:700;color:#374151;line-height:1.3}
    .qmc-tile-value{font-size:1.12rem;font-weight:850;color:#111827;margin-top:.25rem;line-height:1.3}
    .qmc-tile-sub{font-size:.88rem;color:#374151;line-height:1.35;margin-top:.2rem}
    [data-testid="stRadio"] [role="radiogroup"]{display:flex;gap:.25rem;background:#F3F4F6;padding:.3rem;border-radius:12px}
    [data-testid="stRadio"] [role="radiogroup"] label{border-radius:9px;padding:.25rem .45rem;font-weight:650;background:transparent}
    [data-testid="stRadio"] [role="radiogroup"] label:has(input:checked){background:#4F46E5;color:#fff}
    [data-testid="stRadio"] [role="radiogroup"] input[type="radio"],
    [data-testid="stRadio"] [role="radiogroup"] [data-baseweb="radio"] > div:first-of-type{display:none!important}
    [class*="st-key-qmc_attendees_control"] [data-testid="stThumbValue"],
    [class*="st-key-qmc_duration_control"] [data-testid="stThumbValue"],
    [class*="st-key-qmc_attendees_control"] [data-testid="stSliderThumbValue"],
    [class*="st-key-qmc_duration_control"] [data-testid="stSliderThumbValue"]{display:none!important}
    @media(max-width:800px){.qmc-tiles{grid-template-columns:1fr}.qmc-hero{min-height:0}.qmc-wrap{padding:.8rem}}
    </style>
    """, unsafe_allow_html=True)

    with st.container(key="quick_meeting_calculator"):
        st.markdown(
            '<div class="qmc-heading">What does this meeting really cost?</div>'
            '<div class="qmc-subtitle">Plug in any meeting and see what it costs the company.</div>',
            unsafe_allow_html=True,
        )
        input_panel, result_panel = st.columns([2, 3], gap="large")

        with input_panel:
            with st.container(border=True):
                st.markdown('<div class="qmc-input-title">Meeting details</div>', unsafe_allow_html=True)
                preset_cols = st.columns(4, gap="small")
                for column, (preset_name, (preset_attendees, preset_duration)) in zip(preset_cols, PRESETS.items()):
                    with column:
                        if st.button(preset_name, key=f"qmc_preset_{preset_name}", use_container_width=True):
                            st.session_state["qmc_attendees"] = preset_attendees
                            st.session_state["qmc_duration"] = preset_duration

                attendees_now = st.session_state.get("qmc_attendees", 8)
                st.markdown(
                    f'<div class="qmc-field-head"><span class="qmc-input-title">Attendees</span>'
                    f'<span class="qmc-badge">{attendees_now} people</span></div>', unsafe_allow_html=True,
                )
                with st.container(key="qmc_attendees_control"):
                    attendees = st.slider("Attendees", 2, 50, 8, key="qmc_attendees", label_visibility="collapsed")

                duration_now = st.session_state.get("qmc_duration", 60)
                duration_label = f"{duration_now // 60} hr" if duration_now % 60 == 0 else f"{duration_now} min"
                st.markdown(
                    f'<div class="qmc-field-head"><span class="qmc-input-title">Duration</span>'
                    f'<span class="qmc-badge">{duration_label}</span></div>', unsafe_allow_html=True,
                )
                with st.container(key="qmc_duration_control"):
                    duration_minutes = st.slider("Duration", 15, 240, 60, step=15, key="qmc_duration", label_visibility="collapsed")

                hourly_rate = st.number_input(
                    "Hourly cost per attendee (₹)", min_value=0.0, value=default_hourly_rate,
                    step=50.0, key="qmc_hourly_rate", format="%.2f",
                )
                st.markdown(
                    f'<div class="qmc-helper">Dataset average: ₹{default_hourly_rate:,.2f}. Change it to match your team.</div>',
                    unsafe_allow_html=True,
                )
                st.markdown('<div class="qmc-input-title">Recurrence</div>', unsafe_allow_html=True)
                recurrence = st.radio(
                    "Recurrence", list(RECURRENCE_PER_YEAR), horizontal=True, key="qmc_recurrence",
                    label_visibility="collapsed",
                )

        # Preserve the dashboard's shared meeting-cost formula: duration × attendee hourly costs.
        meeting_cost = attendees * (duration_minutes / 60.0) * hourly_rate
        annual_cost = meeting_cost * RECURRENCE_PER_YEAR[recurrence]
        annual_days = (annual_cost / hourly_rate / 8.0) if hourly_rate > 0 else 0.0
        cost_per_minute = attendees * hourly_rate / 60.0
        cut_minutes = min(30, duration_minutes)
        cut_savings_occurrence = attendees * hourly_rate * cut_minutes / 60.0
        cut_savings_year = cut_savings_occurrence * RECURRENCE_PER_YEAR[recurrence]

        if not metrics["meeting_costs_available"]:
            verdict, verdict_class, reason = "Review it", "qmc-review", "The dataset has no meeting costs available for comparison."
        elif meeting_cost <= p50:
            verdict, verdict_class, reason = "Reasonable", "qmc-reasonable", "It costs no more than the median meeting in your dataset."
        elif meeting_cost <= p85:
            verdict, verdict_class, reason = "Review it", "qmc-review", "It costs more than half of meetings, but no more than 85% of your dataset."
        else:
            verdict, verdict_class, reason = "Expensive", "qmc-expensive", "It costs more than 85% of meetings in your dataset."
        headline = {
            "Reasonable": "This meeting is reasonable",
            "Review it": "This meeting needs review",
            "Expensive": "This meeting is expensive",
        }[verdict]
        advice = {
            "Reasonable": "This meeting is within the typical range. Keep the attendee list focused and the agenda clear.",
            "Review it": "Consider trimming the attendee list or shortening the agenda to move closer to the median.",
            "Expensive": "Try cutting attendees to 6 or shortening to 60 min to bring this under the 85th percentile.",
        }[verdict]

        gauge_max = p95 if p95 > 0 else max(meeting_cost, 1.0)
        gauge_scale = 92.0
        gauge_start = 4.0
        meeting_pos = gauge_start + min(100.0, max(0.0, meeting_cost / gauge_max * 100)) / 100 * gauge_scale
        median_pos = gauge_start + min(100.0, max(0.0, p50 / gauge_max * 100)) / 100 * gauge_scale
        p85_pos = gauge_start + min(100.0, max(0.0, p85 / gauge_max * 100)) / 100 * gauge_scale

        with result_panel:
            annual_html = ""
            if recurrence != "One-time":
                meetings_label = "meeting" if RECURRENCE_PER_YEAR[recurrence] == 1 else "meetings"
                annual_html = (
                    f'<div class="qmc-annual" title="Exact annual cost: ₹{annual_cost:,.2f}">'
                    f'Over a year: ₹{annual_cost:,.0f} across {RECURRENCE_PER_YEAR[recurrence]} {meetings_label}</div>'
                )
            st.markdown(
                f'<div class="qmc-hero {verdict_class}">'
                f'<div class="qmc-verdict">{headline}</div>'
                f'<div class="qmc-reason">{html.escape(reason)}</div>'
                '<div class="qmc-big-label">Cost per occurrence</div>'
                f'<div class="qmc-big" title="Exact: ₹{meeting_cost:,.2f}">₹{meeting_cost:,.0f}</div>'
                f'{annual_html}'
                '<div class="qmc-gauge-label">Where this meeting sits versus the dataset</div>'
                f'<div class="qmc-gauge"><span class="qmc-marker" style="left:{median_pos:.2f}%"></span>'
                f'<span class="qmc-marker" style="left:{p85_pos:.2f}%"></span>'
                f'<span class="qmc-dot" style="left:{meeting_pos:.2f}%"></span></div>'
                '<div class="qmc-legend">'
                f'<span>│ Median ₹{p50:,.0f}</span>'
                f'<span>│ 85th percentile ₹{p85:,.0f}</span>'
                f'<span>● This meeting ₹{meeting_cost:,.0f}</span></div>'
                f'<div class="qmc-advice">{html.escape(advice)}</div></div>',
                unsafe_allow_html=True,
            )

        cut_label = f"Cut {cut_minutes} min"
        st.markdown(
            '<div class="qmc-tiles">'
            f'<div class="qmc-tile"><div class="qmc-tile-label">Employee workdays equivalent</div>'
            f'<div class="qmc-tile-value">{annual_days:.1f} workdays of one employee per year</div>'
            f'<div class="qmc-tile-sub">Total time spent in this meeting by all attendees</div></div>'
            f'<div class="qmc-tile"><div class="qmc-tile-label">Cost per minute</div>'
            f'<div class="qmc-tile-value">₹{cost_per_minute:,.0f} every minute</div>'
            f'<div class="qmc-tile-sub" title="Exact: ₹{cost_per_minute:,.2f}">Across all attendees</div></div>'
            f'<div class="qmc-tile"><div class="qmc-tile-label">Make it real</div>'
            f'<div class="qmc-tile-label" style="margin-top:.25rem">{cut_label}</div>'
            f'<div class="qmc-tile-value">Saves ₹{cut_savings_occurrence:,.0f} per meeting<br>₹{cut_savings_year:,.0f} per year</div></div>'
            '</div>',
            unsafe_allow_html=True,
        )
