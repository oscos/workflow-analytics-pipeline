CREATE TABLE IF NOT EXISTS raw.users (
  user_id        INTEGER PRIMARY KEY,
  full_name      TEXT NOT NULL,
  team           TEXT,
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS raw.work_items (
  work_item_id   BIGINT PRIMARY KEY,
  created_at     TIMESTAMPTZ NOT NULL,
  priority       TEXT NOT NULL,
  item_type      TEXT NOT NULL,
  sla_days       INTEGER NOT NULL,
  created_by     INTEGER REFERENCES raw.users(user_id)
);

CREATE TABLE IF NOT EXISTS raw.workflow_events (
  event_id       BIGSERIAL PRIMARY KEY,
  work_item_id   BIGINT NOT NULL REFERENCES raw.work_items(work_item_id),
  event_ts       TIMESTAMPTZ NOT NULL,
  stage          TEXT NOT NULL,        -- e.g. INTAKE, IN_REVIEW, QA, READY_FOR_CLOSEOUT, COMPLETE
  action         TEXT NOT NULL,        -- e.g. ENTER_STAGE, EXIT_STAGE, COMPLETE
  actor_user_id  INTEGER REFERENCES raw.users(user_id),
  notes          TEXT
);

CREATE INDEX IF NOT EXISTS ix_workflow_events_item_ts ON raw.workflow_events(work_item_id, event_ts);
CREATE INDEX IF NOT EXISTS ix_workflow_events_stage_ts ON raw.workflow_events(stage, event_ts);