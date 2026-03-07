# KPI Definitions (Workflow Analytics Pipeline)

This project simulates a workflow-based operational system where work items move through stages (INTAKE → IN_REVIEW → QA → READY_FOR_CLOSEOUT → COMPLETE).
KPIs are computed from the `mart` layer in PostgreSQL.

## Data Model Notes

- A **work item** is a unit of work tracked end-to-end.
- A **workflow event** records a stage or action change with a timestamp.
- Current state is derived in `mart.work_item_current`.

---

## KPI: Throughput (Weekly Completions)

**Question:** How many work items are completed per week?

**Definition:** Count of work items with `completed_at` in each week.

**Grain:** Week

**Source:** `mart.work_item_current`

---

## KPI: Average Cycle Time (Days)

**Question:** How long does it take to complete a work item?

**Definition:** `completed_at - created_at` (in days), averaged across completed work items.

**Grain:** Overall (can be sliced by type/priority later)

**Source:** `mart.work_item_current.cycle_time_days`

---

## KPI: SLA Compliance (%)

**Question:** What percentage of completed work items were completed within the SLA?

**Definition:** `completed_at <= created_at + sla_days`, expressed as a percentage across completed items.

**Source:** `mart.work_item_current.is_sla_met`

---

## KPI: Backlog (Open Items by Stage)

**Question:** What is the current backlog, and where is it sitting?

**Definition:** Count of work items where `completed_at IS NULL`, grouped by `current_stage`.

**Source:** `mart.work_item_current`

---

## KPI: Rework Rate (%)

**Question:** How often do items move backward in the workflow (rework)?

**Definition:** A work item is considered **reworked** if it contains any stage regression event:
where stage order decreases (e.g., QA → IN_REVIEW).

**Metric:** `rework_items / total_items * 100`

**Source:** `mart.kpi_rework_rate`

---

## KPI: Stage Lead Time (Hours)

**Question:** How long do work items spend in each stage?

**Definition:** For each work item, compute `hours_in_stage` as the time between an event entering a stage and the next event timestamp.
Aggregate average + median hours per stage. Terminal stage `COMPLETE` is excluded.

**Source:** `mart.stage_lead_time`

---

## Data Quality Checks (Logged)

Results are written into `mart.data_quality_log`.

### DQ Rule: DUPLICATE_EVENT (WARN)
Detects duplicates on `(work_item_id, event_ts, stage, action)`.

### DQ Rule: STAGE_REGRESSION_PRESENT (INFO)
Logs work items that regress in stage ordering (rework).
