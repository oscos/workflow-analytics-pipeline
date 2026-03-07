-- KPI 1: Rework rate
CREATE OR REPLACE VIEW mart.kpi_rework_rate AS
WITH stage_order AS (
  SELECT * FROM (VALUES
    ('INTAKE', 1),
    ('IN_REVIEW', 2),
    ('QA', 3),
    ('READY_FOR_CLOSEOUT', 4),
    ('COMPLETE', 5)
  ) AS t(stage, ord)
),
events_ranked AS (
  SELECT
    e.work_item_id,
    e.event_ts,
    e.event_id,
    e.stage,
    so.ord,
    LAG(so.ord) OVER (PARTITION BY e.work_item_id ORDER BY e.event_ts, e.event_id) AS prev_ord
  FROM raw.workflow_events e
  JOIN stage_order so ON so.stage = e.stage
),
rework_items AS (
  SELECT DISTINCT work_item_id
  FROM events_ranked
  WHERE prev_ord IS NOT NULL AND ord < prev_ord
)
SELECT
  COUNT(*) AS total_items,
  COUNT(*) FILTER (WHERE r.work_item_id IS NOT NULL) AS rework_items,
  ROUND(
    (COUNT(*) FILTER (WHERE r.work_item_id IS NOT NULL))::numeric
    / NULLIF(COUNT(*), 0) * 100, 1
  ) AS rework_rate_pct
FROM raw.work_items wi
LEFT JOIN rework_items r ON r.work_item_id = wi.work_item_id;


-- KPI 2: Stage lead time (exclude COMPLETE from duration calc)
CREATE OR REPLACE VIEW mart.stage_lead_time AS
WITH stage_order AS (
  SELECT * FROM (VALUES
    ('INTAKE', 1),
    ('IN_REVIEW', 2),
    ('QA', 3),
    ('READY_FOR_CLOSEOUT', 4),
    ('COMPLETE', 5)
  ) AS t(stage, ord)
),
ordered_events AS (
  SELECT
    e.work_item_id,
    e.event_id,
    e.event_ts,
    e.stage,
    LEAD(e.event_ts) OVER (PARTITION BY e.work_item_id ORDER BY e.event_ts, e.event_id) AS next_event_ts
  FROM raw.workflow_events e
  JOIN stage_order so ON so.stage = e.stage
),
durations AS (
  SELECT
    work_item_id,
    stage,
    EXTRACT(EPOCH FROM (next_event_ts - event_ts)) / 3600.0 AS hours_in_stage
  FROM ordered_events
  WHERE next_event_ts IS NOT NULL
    AND stage <> 'COMPLETE'          -- COMPLETE is terminal; don't compute "time spent in COMPLETE"
)
SELECT
  stage,
  ROUND(AVG(hours_in_stage)::numeric, 2) AS avg_hours_in_stage,
  ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY hours_in_stage)::numeric, 2) AS median_hours_in_stage,
  COUNT(*) AS stage_transitions
FROM durations
WHERE hours_in_stage >= 0 AND hours_in_stage <= 24*60
GROUP BY stage
ORDER BY
  CASE stage
    WHEN 'INTAKE' THEN 1
    WHEN 'IN_REVIEW' THEN 2
    WHEN 'QA' THEN 3
    WHEN 'READY_FOR_CLOSEOUT' THEN 4
    ELSE 99
  END;