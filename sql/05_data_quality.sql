CREATE TABLE IF NOT EXISTS mart.data_quality_log (
  run_ts       TIMESTAMPTZ NOT NULL DEFAULT now(),
  rule_name    TEXT NOT NULL,
  severity     TEXT NOT NULL DEFAULT 'WARN',
  work_item_id BIGINT,
  event_id     BIGINT,
  detail       TEXT
);

-- Optional during development
TRUNCATE TABLE mart.data_quality_log;

-- ===============================
-- RULE 1: Duplicate Events
-- ===============================
WITH dup_events AS (
  SELECT
    work_item_id,
    event_ts,
    stage,
    action,
    MIN(event_id) AS sample_event_id,
    COUNT(*) AS dup_count
  FROM raw.workflow_events
  GROUP BY work_item_id, event_ts, stage, action
  HAVING COUNT(*) > 1
)
INSERT INTO mart.data_quality_log (run_ts, rule_name, severity, work_item_id, event_id, detail)
SELECT
  now(),
  'DUPLICATE_EVENT',
  'WARN',
  work_item_id,
  sample_event_id,
  'Duplicate count=' || dup_count || ', stage=' || stage || ', action=' || action
FROM dup_events;

-- ===============================
-- RULE 2: Out-of-Order Timestamps
-- ===============================
WITH ordered AS (
  SELECT
    e.work_item_id,
    e.event_id,
    e.event_ts,
    LAG(e.event_ts) OVER (PARTITION BY e.work_item_id ORDER BY e.event_ts, e.event_id) AS prev_ts
  FROM raw.workflow_events e
)
INSERT INTO mart.data_quality_log (run_ts, rule_name, severity, work_item_id, event_id, detail)
SELECT
  now(),
  'OUT_OF_ORDER_TIMESTAMP',
  'WARN',
  work_item_id,
  event_id,
  'event_ts=' || event_ts || ' prev_ts=' || prev_ts
FROM ordered
WHERE prev_ts IS NOT NULL
  AND event_ts < prev_ts;

-- ===============================
-- RULE 3: Missing INTAKE Stage
-- ===============================
WITH missing_intake AS (
  SELECT wi.work_item_id
  FROM raw.work_items wi
  LEFT JOIN raw.workflow_events e
    ON e.work_item_id = wi.work_item_id
   AND e.stage = 'INTAKE'
  GROUP BY wi.work_item_id
  HAVING COUNT(e.event_id) = 0
)
INSERT INTO mart.data_quality_log (run_ts, rule_name, severity, work_item_id, event_id, detail)
SELECT
  now(),
  'MISSING_INTAKE_STAGE',
  'ERROR',
  work_item_id,
  NULL::bigint,
  'Work item has no INTAKE stage event'
FROM missing_intake;

-- ===============================
-- RULE 4: Stage Regression (Rework)
-- ===============================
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
    e.event_id,
    so.ord,
    LAG(so.ord) OVER (PARTITION BY e.work_item_id ORDER BY e.event_ts, e.event_id) AS prev_ord
  FROM raw.workflow_events e
  JOIN stage_order so ON so.stage = e.stage
)
INSERT INTO mart.data_quality_log (run_ts, rule_name, severity, work_item_id, event_id, detail)
SELECT DISTINCT
  now(),
  'STAGE_REGRESSION_PRESENT',
  'INFO',
  work_item_id,
  NULL::bigint,
  'Work item regressed to earlier stage at least once'
FROM events_ranked
WHERE prev_ord IS NOT NULL
  AND ord < prev_ord;
