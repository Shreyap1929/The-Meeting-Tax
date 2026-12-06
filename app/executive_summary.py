"""Executive outcome banner for the filtered Meeting Tax dashboard."""

from __future__ import annotations

import html

import pandas as pd
import streamlit as st


def render_executive_summary(filtered_df: pd.DataFrame, kpis: dict | None) -> None:
    """Render a concise, filter-aware summary using the existing KPI values."""
    st.markdown(
        """
        <style>
        .mt-exec-summary {
            background: linear-gradient(115deg, #ECFDF5 0%, #CCFBF1 100%);
            border: 1px solid #A7F3D0;
            border-radius: 22px;
            padding: 1.25rem 1.6rem;
            margin: 0 0 1.1rem 0;
            box-shadow: 0 8px 22px rgba(15, 118, 110, .10);
        }
        .mt-exec-title { color: #065F46; font-size: .86rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; }
        .mt-exec-sentence { color: #134E4A; font-size: 1.16rem; font-weight: 700; line-height: 1.5; margin: .3rem 0 .85rem; }
        .mt-exec-chips { display: flex; flex-wrap: wrap; gap: .5rem; }
        .mt-exec-chip { background: rgba(255,255,255,.72); border: 1px solid rgba(13,148,136,.22); border-radius: 999px; color: #115E59; padding: .38rem .75rem; font-size: .88rem; font-weight: 600; }
        </style>
        """,
        unsafe_allow_html=True,
    )

    if filtered_df.empty or kpis is None:
        st.markdown(
            '<div class="mt-exec-summary"><div class="mt-exec-title">Executive Summary</div>'
            '<div class="mt-exec-sentence">No meetings match the current filters.</div></div>',
            unsafe_allow_html=True,
        )
        return

    high_burn = filtered_df.loc[filtered_df["meeting_burn_score"] == 5]
    pattern_count = int(high_burn[["department_name", "meeting_type"]].drop_duplicates().shape[0])
    if high_burn.empty:
        biggest_department = "None"
        top_meeting_type = "None"
    else:
        biggest_department = str(high_burn.groupby("department_name")["meeting_cost"].sum().idxmax())
        top_meeting_type = str(high_burn.groupby("meeting_type")["meeting_cost"].sum().idxmax())

    annual_high_burn = kpis["annualized_high_burn_spend"]
    pct_high_burn = kpis["pct_high_burn_spend"]
    annual_spend_m = kpis["annual_projected_spend"] / 1_000_000
    sentence = (
        f"This organization can recover up to ₹{annual_high_burn / 1_000_000:.2f}M per year "
        f"({pct_high_burn:.1f}% of meeting spend) by fixing {pattern_count} high-burn meeting patterns."
    )
    chips = (
        f'<span class="mt-exec-chip">Biggest cost driver: {html.escape(biggest_department)}</span>'
        f'<span class="mt-exec-chip">Top offender: {html.escape(top_meeting_type)}</span>'
        f'<span class="mt-exec-chip">Projected annual spend: ₹{annual_spend_m:.2f}M</span>'
    )
    st.markdown(
        '<div class="mt-exec-summary"><div class="mt-exec-title">Executive Summary</div>'
        f'<div class="mt-exec-sentence">{html.escape(sentence)}</div>'
        f'<div class="mt-exec-chips">{chips}</div></div>',
        unsafe_allow_html=True,
    )
