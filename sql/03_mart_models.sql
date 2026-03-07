-- Current state per work item (latest event wins)
CREATE OR REPLACE VIEW mart.work_item_current AS
WITH last_event AS (
  SELECT DISTINCT ON (work_item_id)
    work_item_id,
    event_ts AS last_event_ts,
    stage    AS current_stage,
    actor_user_id AS last_actor_user_id
  FROM raw.workflow_events
  ORDER BY work_item_id, event_ts DESC, event_id DESC
),
completed AS (
  SELECT
    work_item_id,
    MIN(event_ts) FILTER (WHERE stage = 'INTAKE') AS intake_at,
    MIN(event_ts) FILTER (WHERE stage = 'COMPLETE') AS completed_at
  FROM raw.workflow_events
  GROUP BY work_item_id
)
SELECT
  wi.work_item_id,
  wi.created_at,
  wi.priority,
  wi.item_type,
  wi.sla_days,
  le.current_stage,
  le.last_event_ts,
  c.intake_at,
  c.completed_at,
  CASE
    WHEN c.completed_at IS NULL THEN NULL
    ELSE EXTRACT(EPOCH FROM (c.completed_at - wi.created_at)) / 86400.0
  END AS cycle_time_days,
  CASE
    WHEN c.completed_at IS NULL THEN NULL
    ELSE (c.completed_at <= wi.created_at + (wi.sla_days || ' days')::interval)
  END AS is_sla_met
FROM raw.work_items wi
LEFT JOIN last_event le ON le.work_item_id = wi.work_item_id
LEFT JOIN completed c ON c.work_item_id = wi.work_item_id;