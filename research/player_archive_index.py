"""Read the latest validated V8 final game keys. Credentials stay in this step."""
import json
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


def recent():
    with psycopg.connect(os.environ["TRACKER_DATABASE_URL"], connect_timeout=10,
                         row_factory=dict_row) as db:
        db.read_only = True
        db.execute("SET LOCAL statement_timeout = '20s'")
        rows = db.execute("""
            SELECT game_id,season,home,away,home_score,away_score,start_utc,3 AS status_code
            FROM hoopzaro_v8_boxscores
            WHERE collected_utc >= now()-interval '48 hours'
              AND collected_utc <= now() AND start_utc < collected_utc
            ORDER BY collected_utc,game_id LIMIT 101
        """).fetchall()
    if len(rows) > 100:
        raise RuntimeError("Scope exceeds daily batch limit. Check V8 backfill.")
    Path("games.json").write_text(json.dumps(rows, default=str), encoding="utf-8")
    print("Validated game IDs", len(rows))


if __name__ == "__main__":
    recent()
