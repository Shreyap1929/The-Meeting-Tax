-- The Meeting Tax: deterministic Burn Index view.
-- Requires meeting_costs from sql/meeting_cost_rollup.sql.
-- Amounts are INR. This is a heuristic, not a validated measure.

DROP VIEW IF EXISTS meeting_burn_scores;

CREATE VIEW meeting_burn_scores AS
WITH type_norms AS (
    SELECT meeting_type, AVG(attendee_count) AS avg_attendees_for_type
    FROM meeting_costs
    GROUP BY meeting_type
), signal_points AS (
    SELECT
        mc.meeting_id,
        mc.meeting_date,
        mc.department_id,
        mc.department_name,
        mc.meeting_type,
        mc.organizer_seniority,
        mc.is_recurring,
        mc.recurring_series_id,
        mc.duration_hours,
        mc.attendee_count,
        mc.meeting_cost,
        CASE mc.meeting_type
            WHEN 'status_update' THEN 5
            WHEN 'all_hands' THEN 4
            WHEN 'brainstorm' THEN 2
            WHEN 'decision_making' THEN 2
            WHEN 'one_on_one' THEN 1
            ELSE 3
        END AS type_points,
        mc.attendee_count * 1.0 / tn.avg_attendees_for_type AS attendee_bloat_ratio,
        CASE WHEN mc.is_recurring THEN 5 ELSE 1 END AS recurring_points
    FROM meeting_costs mc
    JOIN type_norms tn ON tn.meeting_type = mc.meeting_type
), bucketed AS (
    SELECT
        sp.*,
        NTILE(5) OVER (ORDER BY attendee_bloat_ratio, meeting_id) AS attendee_bloat_points
    FROM signal_points sp
), weighted_scores AS (
    SELECT
        bucketed.*,
        (type_points * 0.40) + (attendee_bloat_points * 0.35) + (recurring_points * 0.25) AS raw_burn_points
    FROM bucketed
)
SELECT
    meeting_id,
    meeting_date,
    department_id,
    department_name,
    meeting_type,
    organizer_seniority,
    is_recurring,
    recurring_series_id,
    duration_hours,
    attendee_count,
    meeting_cost,
    type_points,
    attendee_bloat_ratio,
    attendee_bloat_points,
    recurring_points,
    raw_burn_points,
    NTILE(5) OVER (ORDER BY raw_burn_points, meeting_id) AS meeting_burn_score
FROM weighted_scores;

-- Headline query for exploratory use. Export CSVs with scripts/export_marts.py.
SELECT *
FROM meeting_burn_scores
WHERE is_recurring = TRUE AND meeting_burn_score = 5
ORDER BY meeting_cost DESC, meeting_id
LIMIT 10;

-- The supported cross-dialect export path (do not paste this file into read_sql).
-- Run: python scripts/export_marts.py --out <temporary-folder>
