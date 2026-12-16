"""Export pregame research snapshots without modifying Tracker storage."""
import json
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


def export():
    sql = Path(__file__).with_name("v79_snapshot.sql").read_text(encoding="utf-8")
    with psycopg.connect(os.environ["TRACKER_DATABASE_URL"], connect_timeout=10,
                         row_factory=dict_row) as db:
        db.read_only = True
        db.execute("SET LOCAL statement_timeout = '30s'")
        rows = db.execute(sql).fetchall()
    print(f"V7.9 upcoming eligible games: {len(rows)}")
    if rows:
        Path("v79.json").write_text(json.dumps(rows, default=str, allow_nan=False),
                                    encoding="utf-8")


if __name__ == "__main__":
    export()
