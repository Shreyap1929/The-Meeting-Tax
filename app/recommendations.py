"""Action plan generation and presentation for the Fix tab."""

from __future__ import annotations

import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots


ADOPTION_FACTOR = 0.5
EFFORT_COLORS = {"Easy": ("#D1FAE5", "#065F46"), "Medium": ("#FEF3C7", "#92400E")}
ACTION_ICONS = {
    "Replace with a written async update": "📝",
    "Shorten to 30 minutes with a set agenda": "⏱️",
    "Invite only 6 people; send notes to the rest": "👥",
    "Hold it every two weeks instead of weekly": "🔁",
}


def generate_recommendations(df: pd.DataFrame, annualization_factor: float) -> pd.DataFrame:
    """Build one recommendation per department and meeting type."""
    columns = [
        "Rank", "Department", "Meeting", "Action", "Effort", "Why", "Attendees", "Hours",
        "Occurrences", "Times held per year", "Cost per meeting", "Current annual cost",
        "Projected annual cost", "Est. annual savings", "Savings %", "Reduction factor",
    ]
    if df.empty:
        return pd.DataFrame(columns=columns)

    grouped = (
        df.groupby(["department_name", "meeting_type"], as_index=False)
        .agg(
            Attendees=("attendee_count", "mean"),
            Hours=("duration_hours", "mean"),
            PeriodCost=("meeting_cost", "sum"),
            Occurrences=("meeting_id", "size"),
        )
    )

    actions = []
    for row in grouped.to_dict("records"):
        meeting_type = str(row["meeting_type"])
        normalized_type = meeting_type.strip().lower().replace("_", " ")
        attendees = float(row["Attendees"])
        hours = float(row["Hours"])
        if normalized_type == "status update" and attendees <= 8:
            action = "Replace with a written async update"
            reduction = 0.80
            effort = "Easy"
        elif hours > 0.75:
            action = "Shorten to 30 minutes with a set agenda"
            reduction = (hours - 0.5) / hours
            effort = "Easy"
        elif attendees > 8:
            action = "Invite only 6 people; send notes to the rest"
            reduction = (attendees - 6) / attendees
            effort = "Medium"
        else:
            action = "Hold it every two weeks instead of weekly"
            reduction = 0.50
            effort = "Medium"

        current_cost = float(row["PeriodCost"]) * annualization_factor
        effective_reduction = reduction * ADOPTION_FACTOR
        savings = round(current_cost * effective_reduction, 2)
        projected_cost = round(current_cost - savings, 2)
        runs_per_year = float(row["Occurrences"]) * annualization_factor
        duration_minutes = hours * 60
        actions.append({
            "Department": str(row["department_name"]),
            "Meeting": meeting_type.replace("_", " ").title(),
            "Action": action,
            "Effort": effort,
            "Why": f"{attendees:.0f} people attend a {duration_minutes:.0f}-minute meeting that happens {runs_per_year:.1f} times per year.",
            "Attendees": attendees,
            "Hours": hours,
            "Occurrences": int(row["Occurrences"]),
            "Times held per year": runs_per_year,
            "Cost per meeting": float(row["PeriodCost"]) / max(int(row["Occurrences"]), 1),
            "Current annual cost": current_cost,
            "Projected annual cost": projected_cost,
            "Est. annual savings": savings,
            "Savings %": effective_reduction * 100,
            "Reduction factor": effective_reduction,
        })

    result = pd.DataFrame(actions).sort_values("Est. annual savings", ascending=False).reset_index(drop=True)
    result.insert(0, "Rank", range(1, len(result) + 1))
    return result[columns]


@st.cache_data
def _department_color_map() -> dict[str, str]:
    """Mirror the dashboard's stable unfiltered alphabetical color assignment."""
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / "data" / "processed" / "meeting_costs.csv"
    if not path.exists():
        return {}
    names = sorted(pd.read_csv(path, usecols=["department_name"])["department_name"].dropna().unique())
    palette = ["#4F46E5", "#EC4899", "#F59E0B", "#10B981", "#06B6D4", "#8B5CF6", "#EF4444", "#84CC16", "#F97316", "#14B8A6"]
    return {str(name): palette[i % len(palette)] for i, name in enumerate(names)}


def _select_all() -> None:
    for key in st.session_state.get("action_plan_selection_keys", []):
        st.session_state[key] = True


def _clear_all() -> None:
    for key in st.session_state.get("action_plan_selection_keys", []):
        st.session_state[key] = False


def render_recommendations(metrics: dict) -> None:
    """Render actions using only the precomputed shared page metrics."""
    recommendations = metrics["recommendations"]
    total_actions = metrics["n_actions"]

    st.markdown("""
    <style>
    .ra-hero{display:grid;grid-template-columns:3fr 2fr;gap:1rem;align-items:center;background:linear-gradient(115deg,#1E1B4B,#312E81 50%,#0F766E);border-radius:24px;padding:1.2rem 1.5rem;margin:.4rem 0 1rem;color:#fff;box-shadow:0 12px 28px rgba(30,27,75,.22)}
    .ra-hero-title{font-family:'Bricolage Grotesque','Inter',sans-serif;font-size:2.2rem;font-weight:850;line-height:1.15}.ra-hero-sub{font-size:1rem;line-height:1.45;color:#E5E7EB;margin-top:.55rem}
    .ra-stat-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.5rem}.ra-stat{background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.18);border-radius:14px;padding:.7rem .75rem}.ra-stat-value{font-size:1.75rem;font-weight:850;line-height:1.1}.ra-stat-label{font-size:.88rem;font-weight:650;color:#E5E7EB;margin-top:.25rem}
    .ra-card{background:#fff;border:1px solid #E5E7EB;border-radius:18px;padding:1rem 1.05rem;margin:.3rem 0 .8rem;box-shadow:0 7px 18px rgba(17,24,39,.08);color:#111827}
    .ra-card-head{display:flex;align-items:center;gap:.5rem;min-height:2rem}.ra-rank{background:#EEF2FF;color:#4338CA;border-radius:9px;padding:.22rem .5rem;font-weight:850;font-size:.95rem}.ra-dot{width:11px;height:11px;border-radius:50%;display:inline-block;flex:none}.ra-dept{font-size:.95rem;font-weight:750;color:#111827}.ra-meeting{background:#F3F4F6;border-radius:999px;padding:.22rem .6rem;color:#374151;font-size:.88rem;font-weight:700;margin-left:.15rem}
    .ra-action{font-size:1.125rem;font-weight:850;line-height:1.3;margin:.55rem 0 .35rem}.ra-why{font-size:.9rem;line-height:1.4;color:#374151;margin-bottom:.55rem}.ra-cost-labels{display:flex;justify-content:space-between;gap:.5rem;font-size:.9rem;font-weight:700;color:#1F2937}.ra-track{height:10px;background:#E5E7EB;border-radius:999px;overflow:hidden;margin:.35rem 0 .6rem}.ra-saved{height:100%;background:linear-gradient(90deg,#34D399,#059669);border-radius:999px}.ra-saving{font-size:1.75rem;font-weight:900;color:#047857;line-height:1.1}.ra-caption{font-size:.88rem;font-weight:650;color:#374151;margin-top:.2rem}.ra-effort{display:inline-block;border-radius:999px;padding:.32rem .65rem;font-size:.9rem;font-weight:800}
    .ra-assumptions{border-left:4px solid #0E7490;background:#ECFEFF;border-radius:10px;padding:.7rem .85rem;color:#164E63;font-size:.9rem;font-weight:600;line-height:1.4;margin:.8rem 0}
    .st-key-plan-summary{position:sticky;bottom:.4rem;z-index:100;background:linear-gradient(100deg,#312E81,#DB2777);border-radius:15px;padding:.6rem .9rem;margin:.65rem 0;box-shadow:0 8px 24px rgba(17,24,39,.22)}
    .st-key-fix-next button{background:linear-gradient(100deg,#312E81,#DB2777)!important;color:#fff!important;border:0!important;border-radius:14px!important;font-size:1.05rem!important;font-weight:850!important;padding:.75rem 1.25rem!important;box-shadow:0 8px 20px rgba(109,40,217,.24)!important}
    [data-testid="stRadio"] [role="radiogroup"]{display:flex;gap:.3rem;background:#EEF2FF;padding:.3rem;border-radius:13px;flex-wrap:wrap}
    [data-testid="stRadio"] [role="radiogroup"] label{border-radius:10px;padding:.55rem .75rem;font-size:.93rem;font-weight:800;background:transparent}
    [data-testid="stRadio"] [role="radiogroup"] label:has(input:checked){background:linear-gradient(110deg,#312E81,#DB2777);color:#fff}
    [data-testid="stRadio"] [role="radiogroup"] input[type="radio"],[data-testid="stRadio"] [role="radiogroup"] [data-baseweb="radio"]>div:first-of-type{display:none!important}
    [data-testid="stCheckbox"]{margin:0!important}
    @media(max-width:850px){.ra-hero{grid-template-columns:1fr}.ra-stat-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
    </style>
    """, unsafe_allow_html=True)

    st.markdown('<div class="mt-title"><span class="mt-title-chip" style="background:#D1FAE5;">✓</span>Recommended Actions</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="ra-hero"><div>'
        f'<div class="ra-hero-title">Fixing {total_actions} meeting types recovers ₹{metrics["plan_total"] / 1_000_000:.1f}M a year.</div>'
        f'<div class="ra-hero-sub">That\'s {metrics["plan_pct"]:.1f}% of all meeting spend, and {metrics["quick_wins"]} of the actions are quick wins you can start this week.</div>'
        '</div><div class="ra-stat-grid">'
        f'<div class="ra-stat"><div class="ra-stat-value">₹{metrics["plan_total"] / 1_000_000:.1f}M</div><div class="ra-stat-label">recoverable per year</div></div>'
        f'<div class="ra-stat"><div class="ra-stat-value">{total_actions}</div><div class="ra-stat-label">actions</div></div>'
        f'<div class="ra-stat"><div class="ra-stat-value">{metrics["quick_wins"]}</div><div class="ra-stat-label">quick wins · ₹{metrics["easy_total"] / 1_000_000:.1f}M</div></div>'
        '</div></div>',
        unsafe_allow_html=True,
    )

    st.radio("Effort", metrics["effort_filter_options"], horizontal=True, key="ra_effort_filter", label_visibility="collapsed")
    effort_mode = st.session_state.get("ra_effort_mode", "All")
    mode_labels = dict(zip(metrics["effort_filter_options"], ["All", "Easy", "Medium"]))
    effort_widget_value = st.session_state.get("ra_effort_filter", metrics["effort_filter_options"][0])
    effort_mode = mode_labels.get(effort_widget_value, "All")
    shown_all = bool(st.session_state.get("ra_show_all", False))
    filtered = recommendations if effort_mode == "All" else recommendations.loc[recommendations["Effort"] == effort_mode]
    if total_actions > 8:
        st.checkbox(f"Show all {len(filtered)}", key="ra_show_all", value=False)
        shown_all = bool(st.session_state.get("ra_show_all", False))
    shown = filtered if shown_all else filtered.head(8)

    palette = _department_color_map()
    selection_keys = metrics["selected_action_keys"]
    card_cols = st.columns(2, gap="medium")
    for index, (_, row) in enumerate(shown.iterrows()):
        key = selection_keys[int(row["Rank"])]
        with card_cols[index % 2]:
            with st.container(border=True):
                head, select_col = st.columns([5, 1], vertical_alignment="center")
                with head:
                    color = palette.get(row["Department"], "#4F46E5")
                    st.markdown(
                        f'<div class="ra-card-head"><span class="ra-rank">#{int(row["Rank"])}</span>'
                        f'<span class="ra-dot" style="background:{color}"></span>'
                        f'<span class="ra-dept">{html.escape(str(row["Department"]))}</span>'
                        f'<span class="ra-meeting">{html.escape(str(row["Meeting"]))}</span></div>',
                        unsafe_allow_html=True,
                    )
                with select_col:
                    st.checkbox("Select action", key=key, label_visibility="collapsed")

                effort_bg, effort_fg = EFFORT_COLORS[row["Effort"]]
                icon = ACTION_ICONS[row["Action"]]
                savings_pct = float(row["Savings %"])
                bar_width = min(100.0, max(0.0, savings_pct))
                current_cost = float(row["Current annual cost"])
                projected_cost = float(row["Projected annual cost"])
                savings = float(row["Est. annual savings"])
                st.markdown(
                    f'<div class="ra-action">{icon} {html.escape(str(row["Action"]))}</div>'
                    f'<div class="ra-why"><b>Why:</b> {html.escape(str(row["Why"]))}</div>'
                    f'<div class="ra-cost-labels"><span title="Exact: ₹{current_cost:,.2f}">Costs ₹{current_cost / 1_000_000:.1f}M a year now</span>'
                    f'<span title="Exact: ₹{projected_cost:,.2f}">₹{projected_cost / 1_000_000:.1f}M after the change</span></div>'
                    f'<div class="ra-track"><div class="ra-saved" style="width:{bar_width:.1f}%"></div></div>'
                    f'<div class="ra-saving" title="Exact: ₹{savings:,.2f}">Saves ₹{savings / 1_000_000:.2f}M a year</div>'
                    f'<div class="ra-caption">{savings_pct:.1f}% of this meeting type\'s cost</div>'
                    f'<div style="margin-top:.55rem"><span class="ra-effort" style="background:{effort_bg};color:{effort_fg}">{row["Effort"]}</span></div>',
                    unsafe_allow_html=True,
                )

    with st.container(key="plan-summary"):
        summary, select_all_col, clear_col = st.columns([5, 1, 1], vertical_alignment="center")
        with summary:
            st.markdown(
                f'<div style="color:#fff;font-size:1rem;font-weight:800">You picked {metrics["selected_action_count"]} of {total_actions} actions: '
                f'saves ₹{metrics["selected_plan_total"] / 1_000_000:.1f}M a year ({metrics["selected_plan_pct"]:.1f}% of spend)</div>',
                unsafe_allow_html=True,
            )
        with select_all_col:
            st.button("Select all", key="ra_select_all", on_click=_select_all)
        with clear_col:
            st.button("Clear", key="ra_clear_all", on_click=_clear_all)

    chart = metrics["savings_chart_data"]
    chart_labels = chart["Label"].tolist()
    chart_savings_m = (chart["Est. annual savings"] / 1_000_000).tolist()
    cumulative_m = chart["Cumulative savings"] / 1_000_000
    bar_colors = ["#10B981" if effort == "Easy" else "#F59E0B" for effort in chart["Effort"]]
    figure = make_subplots(rows=1, cols=2, shared_yaxes=True, column_widths=[0.73, 0.27], horizontal_spacing=.04)
    figure.add_trace(
        go.Bar(
            y=chart_labels,
            x=chart_savings_m,
            orientation="h",
            marker_color=bar_colors,
            text=[f"₹{value:.2f}M" for value in chart_savings_m],
            textposition="outside",
            cliponaxis=False,
            name="Action savings",
            customdata=chart["Est. annual savings"],
            hovertemplate="%{y}<br>₹%{customdata:,.0f} per year<extra></extra>",
        ),
        row=1,
        col=1,
    )
    figure.add_trace(
        go.Scatter(
            y=chart_labels,
            x=cumulative_m,
            mode="lines+markers",
            line={"color": "#7C3AED", "width": 3},
            marker={"size": 7},
            name="Cumulative",
            hovertemplate="%{y}<br>Cumulative ₹%{x:.2f}M<extra></extra>",
        ),
        row=1,
        col=2,
    )
    figure.update_layout(
        title="Where the savings come from",
        height=max(430, 46 * len(chart_labels)),
        margin={"l": 260, "r": 55, "t": 60, "b": 55},
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(255,255,255,.72)",
        font={"family": "Inter, sans-serif", "size": 14, "color": "#111827"},
        showlegend=False,
        yaxis={"autorange": "reversed", "automargin": True, "tickfont": {"size": 14}},
        title_font={"size": 18, "family": "Bricolage Grotesque, Inter, sans-serif"},
        xaxis={"title": "Annual savings (₹M)", "tickformat": ".1f", "range": [0, max(chart_savings_m) * 1.35], "automargin": True, "gridcolor": "#E5E7EB"},
        xaxis2={"title": "Cumulative (₹M)", "tickformat": ".1f", "automargin": True, "gridcolor": "#E5E7EB"},
    )
    st.plotly_chart(figure, use_container_width=True, config={"displayModeBar": False})

    st.markdown(
        '<div class="ra-assumptions">Estimates assume people adopt 50% of each change. They are not guaranteed savings and don\'t include the effort of replacing meetings with async updates.</div>',
        unsafe_allow_html=True,
    )
    st.download_button(
        "Download action plan (CSV)",
        metrics["action_plan_csv"].to_csv(index=False).encode("utf-8"),
        file_name="recommended_actions.csv",
        mime="text/csv",
    )

    with st.expander("See the meetings behind these actions", expanded=False):
        st.dataframe(metrics["action_detail_table"], hide_index=True, use_container_width=True)
