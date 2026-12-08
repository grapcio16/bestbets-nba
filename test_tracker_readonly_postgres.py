"""Real PostgreSQL regression: tracker readers must not bootstrap or backfill."""
import os
import unittest

import psycopg
import tracker_postgres as tracker


@unittest.skipUnless(os.environ.get("HOOPZARO_TRACKER_QA_WRITER"), "isolated PostgreSQL only")
class TrackerReadOnlyTest(unittest.TestCase):
    def test_readers_do_not_mutate_archive(self):
        writer = os.environ["HOOPZARO_TRACKER_QA_WRITER"]
        reader = os.environ["HOOPZARO_TRACKER_QA_READER"]
        season = "2099-00"
        with tracker.connect(writer) as conn:
            tracker.init_remote(conn)
            conn.execute("""INSERT INTO bestbets_forecasts
                (game_id,season,forecast_time_utc,start_utc,away,home,
                 away_points,home_points,away_win_pct,home_win_pct,total_points,source)
                VALUES ('legacy-only',%s,'2099-01-01 00:00+00','2099-01-02 00:00+00',
                'BOS','ATL',110,112,48,52,222,'synthetic')""", (season,))
            conn.execute("""INSERT INTO bestbets_forecasts_by_model
                (game_id,model_id,season,forecast_time_utc,start_utc,away,home,
                 away_points,home_points,away_win_pct,home_win_pct,total_points,source)
                VALUES ('model-only','test',%s,'2099-01-01 00:00+00','2099-01-02 00:00+00',
                'BOS','ATL',110,112,48,52,222,'synthetic')""", (season,))
            conn.execute("""INSERT INTO bestbets_player_forecasts
                (game_id,model_id,player_id,season,forecast_time_utc,start_utc,team,
                 player_name,pts_pred,reb_pred,ast_pred,fg3m_pred,minutes_pred,sample_games,source)
                VALUES ('model-only','test','p1',%s,'2099-01-01 00:00+00','2099-01-02 00:00+00',
                'BOS','Synthetic Player',20,5,4,2,30,10,'synthetic')""", (season,))
            conn.execute("""INSERT INTO bestbets_quarter_forecasts
                (game_id,model_id,quarter,season,forecast_time_utc,start_utc,away,home,
                 away_points,home_points,away_win_pct,home_win_pct,tie_pct,away_sample,home_sample,source)
                VALUES ('model-only','test',1,%s,'2099-01-01 00:00+00','2099-01-02 00:00+00',
                'BOS','ATL',27,28,47,50,3,10,10,'synthetic')""", (season,))
            conn.execute("CREATE ROLE qa_tracker_reader LOGIN PASSWORD 'reader_test_only'")
            conn.execute("GRANT USAGE ON SCHEMA public TO qa_tracker_reader")
            conn.execute("GRANT SELECT ON ALL TABLES IN SCHEMA public TO qa_tracker_reader")
        with tracker.connect(reader) as conn:
            self.assertFalse(conn.execute("SELECT has_schema_privilege(current_user,'public','CREATE')").fetchone()[0])
            self.assertFalse(conn.execute("SELECT has_table_privilege(current_user,'bestbets_forecasts_by_model','INSERT')").fetchone()[0])
        self.assertEqual(list(tracker.remote_read(reader, season).game_id), ["model-only"])
        self.assertEqual(list(tracker.remote_read_players(reader, season).player_id), ["p1"])
        self.assertEqual(list(tracker.remote_read_quarters(reader, season).quarter), [1])
        status = tracker.remote_tracker_status(reader, season)
        self.assertEqual(status["team"]["saved"], 1)
        self.assertEqual(status["players"]["saved"], 1)
        # Even the privileged writer credential must not cause a backfill on read.
        self.assertEqual(list(tracker.remote_read(writer, season).game_id), ["model-only"])
        with tracker.connect(writer) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM bestbets_forecasts_by_model").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT count(*) FROM bestbets_forecasts").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
