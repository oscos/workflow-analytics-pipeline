import os
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

st.set_page_config(page_title="Workflow KPIs", layout="wide")

DB_URL = os.getenv("DB_URL")
if not DB_URL:
    st.error("DB_URL is not set. Check your .env file.")
    st.stop()

engine = create_engine(DB_URL)

st.title("Workflow Analytics Pipeline (Postgres + Streamlit)")

# --- SQL (reads from mart objects) ---
SQL_TILES = """
SELECT
  COUNT(*) FILTER (WHERE completed_at IS NOT NULL) AS completed_total,
  COUNT(*) FILTER (WHERE completed_at IS NULL)     AS open_total,
  ROUND(AVG(cycle_time_days)::numeric, 2)          AS avg_cycle_time_days,
  ROUND(AVG(CASE WHEN is_sla_met THEN 1 ELSE 0 END)::numeric * 100, 1) AS sla_pct
FROM mart.work_item_current;
"""

SQL_THROUGHPUT_WEEKLY = """
SELECT
  date_trunc('week', completed_at)::date AS week_start,
  COUNT(*) AS completed_count
FROM mart.work_item_current
WHERE completed_at IS NOT NULL
GROUP BY 1
ORDER BY 1;
"""

SQL_BACKLOG_BY_STAGE = """
SELECT
  COALESCE(current_stage, 'UNKNOWN') AS stage,
  COUNT(*) AS open_count
FROM mart.work_item_current
WHERE completed_at IS NULL
GROUP BY 1
ORDER BY 2 DESC, 1;
"""

SQL_OLDEST_OPEN = """
SELECT
  work_item_id,
  COALESCE(current_stage, 'UNKNOWN') AS current_stage,
  created_at,
  last_event_ts,
  ROUND((EXTRACT(EPOCH FROM (now() - created_at)) / 86400.0)::numeric, 1) AS age_days
FROM mart.work_item_current
WHERE completed_at IS NULL
ORDER BY created_at
LIMIT 20;
"""

SQL_DQ_COUNTS = """
SELECT rule_name, severity, COUNT(*) AS issue_count
FROM mart.data_quality_log
GROUP BY 1,2
ORDER BY severity, rule_name;
"""

SQL_DQ_RECENT = """
SELECT run_ts, rule_name, severity, work_item_id, event_id, detail
FROM mart.data_quality_log
ORDER BY run_ts DESC, rule_name
LIMIT 200;
"""

SQL_REWORK_RATE = "SELECT * FROM mart.kpi_rework_rate;"
SQL_STAGE_LEAD_TIME = "SELECT * FROM mart.stage_lead_time;"


def safe_read_sql(sql: str) -> pd.DataFrame:
    """Read SQL into a DataFrame with a friendly error."""
    try:
        with engine.begin() as conn:
            return pd.read_sql(text(sql), conn)
    except Exception as e:
        st.error("Query failed:")
        st.code(sql)
        st.code(str(e))
        return pd.DataFrame()


# --- Tabs layout (easy win, no routing needed) ---
tab_snapshot, tab_backlog, tab_dq = st.tabs(["📊 KPI Snapshot", "🧭 Backlog & Flow", "🧪 Data Quality"])

with tab_snapshot:
    df_tiles = safe_read_sql(SQL_TILES)
    df_rework = safe_read_sql(SQL_REWORK_RATE)
    df_lead = safe_read_sql(SQL_STAGE_LEAD_TIME)

    if not df_tiles.empty:
        t = df_tiles.iloc[0].to_dict()
        c1, c2, c3, c4, c5 = st.columns(5)

        c1.metric("Completed (total)", int(t.get("completed_total") or 0))
        c2.metric("Open (total)", int(t.get("open_total") or 0))
        c3.metric("Avg cycle time (days)", float(t.get("avg_cycle_time_days") or 0))
        c4.metric("SLA met (%)", float(t.get("sla_pct") or 0))

        # Rework rate metric
        if not df_rework.empty:
            r = df_rework.iloc[0].to_dict()
            c5.metric("Rework rate (%)", float(r.get("rework_rate_pct") or 0))
        else:
            c5.metric("Rework rate (%)", 0.0)

    st.divider()

    st.subheader("Stage lead time (hours)")
    if not df_lead.empty:
        st.dataframe(df_lead, use_container_width=True)
    else:
        st.info("No stage lead time data yet (or view not created).")

    st.subheader("Weekly throughput")
    df_thr = safe_read_sql(SQL_THROUGHPUT_WEEKLY)
    if not df_thr.empty:
        st.line_chart(df_thr.set_index("week_start")["completed_count"])
    else:
        st.info("No completed items yet (load data first).")


with tab_backlog:
    st.subheader("Open backlog by stage")
    df_backlog = safe_read_sql(SQL_BACKLOG_BY_STAGE)
    if not df_backlog.empty:
        st.dataframe(df_backlog, use_container_width=True)
    else:
        st.info("Backlog is empty (or no data loaded).")

    st.subheader("Oldest open work items")
    df_oldest = safe_read_sql(SQL_OLDEST_OPEN)
    if not df_oldest.empty:
        st.dataframe(df_oldest, use_container_width=True)
    else:
        st.info("No open work items found.")


with tab_dq:
    st.subheader("Data Quality checks")

    df_counts = safe_read_sql(SQL_DQ_COUNTS)
    df_recent = safe_read_sql(SQL_DQ_RECENT)

    if df_counts.empty:
        st.info("No DQ results yet. Run sql/05_data_quality.sql to populate mart.data_quality_log.")
    else:
        # Quick KPIs across all DQ issues
        total_issues = int(df_counts["issue_count"].sum())
        st.metric("Total DQ issues logged", total_issues)

        st.subheader("Issue counts by rule")
        st.dataframe(df_counts, use_container_width=True)

        st.subheader("Most recent issues")
        st.dataframe(df_recent, use_container_width=True)