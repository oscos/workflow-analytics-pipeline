import os
import random
from datetime import datetime, timedelta, timezone

import pandas as pd
from sqlalchemy import create_engine, text

DB_URL = os.getenv("DB_URL")
if not DB_URL:
    raise SystemExit("DB_URL is not set")

engine = create_engine(DB_URL)

random.seed(42)

STAGES = ["INTAKE", "IN_REVIEW", "QA", "READY_FOR_CLOSEOUT", "COMPLETE"]
PRIORITIES = ["LOW", "MEDIUM", "HIGH"]
ITEM_TYPES = ["REBATE", "PERMIT", "INSPECTION", "INVOICE_REVIEW"]

def utc_now():
    return datetime.now(timezone.utc)

def gen_users(n=12):
    rows = []
    for i in range(1, n + 1):
        rows.append({
            "user_id": i,
            "full_name": f"User {i:02d}",
            "team": random.choice(["Ops", "QA", "Finance", "Programs"]),
        })
    return pd.DataFrame(rows)

def gen_work_items(n=1500):
    base = utc_now() - timedelta(days=120)
    rows = []
    for i in range(1, n + 1):
        created_at = base + timedelta(hours=random.randint(0, 120*24))
        rows.append({
            "work_item_id": i,
            "created_at": created_at,
            "priority": random.choices(PRIORITIES, weights=[55, 35, 10])[0],
            "item_type": random.choice(ITEM_TYPES),
            "sla_days": random.choice([10, 14, 21, 30]),
            "created_by": random.randint(1, 12),
        })
    return pd.DataFrame(rows)

def gen_events(work_items: pd.DataFrame):
    events = []
    for _, wi in work_items.iterrows():
        ts = wi["created_at"]

        # Always start at INTAKE
        actor = random.randint(1, 12)
        events.append((wi["work_item_id"], ts, "INTAKE", "ENTER_STAGE", actor, None))

        # Decide if this item completes
        completes = random.random() < 0.78

        # Simulate progression with occasional anomalies
        for stage in ["IN_REVIEW", "QA", "READY_FOR_CLOSEOUT"]:
            # Occasionally skip a stage (missing data)
            if random.random() < 0.04:
                continue

            ts += timedelta(hours=random.randint(6, 72))
            actor = random.randint(1, 12)
            events.append((wi["work_item_id"], ts, stage, "ENTER_STAGE", actor, None))

            # Rework anomaly: QA -> IN_REVIEW
            if stage == "QA" and random.random() < 0.12:
                ts += timedelta(hours=random.randint(2, 48))
                actor = random.randint(1, 12)
                events.append((wi["work_item_id"], ts, "IN_REVIEW", "REWORK", actor, "Sent back from QA"))

                # then back to QA
                ts += timedelta(hours=random.randint(2, 48))
                actor = random.randint(1, 12)
                events.append((wi["work_item_id"], ts, "QA", "REENTER_STAGE", actor, None))

        if completes:
            ts += timedelta(hours=random.randint(6, 96))
            actor = random.randint(1, 12)
            events.append((wi["work_item_id"], ts, "COMPLETE", "COMPLETE", actor, None))

        # Duplicate anomaly (exact duplicate row)
        if random.random() < 0.03 and len(events) > 2:
            events.append(events[-1])

        # Out-of-order anomaly (event timestamp slightly earlier)
        if random.random() < 0.02 and len(events) > 3:
            wi_id, ts2, stg, act, actor, notes = events[-2]
            events[-2] = (wi_id, ts2 - timedelta(hours=random.randint(1, 8)), stg, act, actor, notes)

    df = pd.DataFrame(events, columns=["work_item_id", "event_ts", "stage", "action", "actor_user_id", "notes"])
    return df

def upsert_df(df: pd.DataFrame, table_fullname: str, pk_cols=None):
    # Simplest approach for synthetic data: truncate and load fresh
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {table_fullname} RESTART IDENTITY CASCADE;"))
    df.to_sql(table_fullname.split(".")[1], engine, schema=table_fullname.split(".")[0], if_exists="append", index=False, method="multi")

def main():
    users = gen_users()
    work_items = gen_work_items()
    events = gen_events(work_items)

    print("Loading raw.users...")
    upsert_df(users, "raw.users")

    print("Loading raw.work_items...")
    upsert_df(work_items, "raw.work_items")

    print("Loading raw.workflow_events...")
    # workflow_events has bigserial event_id so we only insert other columns
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE raw.workflow_events RESTART IDENTITY CASCADE;"))
    events.to_sql("workflow_events", engine, schema="raw", if_exists="append", index=False, method="multi")

    print("Done. Try the Streamlit dashboard now.")

if __name__ == "__main__":
    main()