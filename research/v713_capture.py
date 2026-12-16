"""Append paired pregame predictions only. Never settle or update baseline data."""
import os
import psycopg

with psycopg.connect(os.environ["TRACKER_DATABASE_URL"], connect_timeout=10) as db:
    db.execute("SET LOCAL statement_timeout = '30s'")
    db.execute("""CREATE TABLE IF NOT EXISTS public.hoopzaro_v713_pregame (
 game_id text NOT NULL, player_id text NOT NULL, team text NOT NULL, season text NOT NULL,
 start_utc timestamptz NOT NULL, baseline_at timestamptz NOT NULL, captured_at timestamptz NOT NULL,
 minutes_pred double precision NOT NULL, v76_pts double precision NOT NULL, v713_pts double precision NOT NULL,
 eligible boolean NOT NULL, appearances int, history_minutes int, latest_source timestamptz, usage_est numeric,
 PRIMARY KEY(game_id,player_id), CHECK (baseline_at<=captured_at AND captured_at<start_utc),
 CHECK(latest_source IS NULL OR latest_source<baseline_at)
)""")
    saved = db.execute("""INSERT INTO public.hoopzaro_v713_pregame
(game_id,player_id,team,season,start_utc,baseline_at,captured_at,minutes_pred,
 v76_pts,v713_pts,eligible,appearances,history_minutes,latest_source,usage_est)
-- V7.13 pregame research only. Only use information known before each V7.6 forecast.
-- Exclude DNPs, unresolved records, changing teams and zero-minute appearances.
WITH targets AS (
 SELECT game_id,team,player_id,season,start_utc,forecast_time_utc AS cutoff,minutes_pred,pts_pred
 FROM bestbets_player_forecasts
 WHERE model_id='auto_player_minutes_v76' AND forecast_time_utc<start_utc
 AND forecast_time_utc<=statement_timestamp() AND start_utc>statement_timestamp()
 AND pts_actual IS NULL AND settled_at_utc IS NULL
), versions AS (
 SELECT DISTINCT ON(t.cutoff,h.game_id) t.cutoff,h.game_id,h.payload,h.collected_at
 FROM (SELECT DISTINCT cutoff FROM targets) t
 JOIN hoopzaro_research_player_snapshots h ON h.collected_at<t.cutoff AND h.archived_at<t.cutoff
 ORDER BY t.cutoff,h.game_id,h.collected_at DESC
), players AS (
 SELECT v.cutoff,v.game_id,v.payload->>'season' AS season,
 (v.payload->>'start_utc')::timestamptz AS tip,v.collected_at,p.*
 FROM versions v CROSS JOIN LATERAL jsonb_to_recordset(v.payload->'players')
 p(player_id text,team text,status text,minutes int,fgm int,fga int,fg3m int,fg3a int,ftm int,fta int,tov int)
 WHERE status='played'
), stats AS (
 SELECT *,sum(fga+0.44*fta+tov) OVER w AS team_used,sum(minutes) OVER w AS team_minutes
 FROM players WINDOW w AS (PARTITION BY cutoff,game_id,team)
), recent AS (
 SELECT *,row_number() OVER(PARTITION BY cutoff,season,team,player_id ORDER BY tip DESC,game_id) AS rn
 FROM stats WHERE minutes>0
), form AS (
 SELECT cutoff,season,team,player_id,count(*) AS appearances,sum(minutes) AS mins,
 max(collected_at) AS latest_source,
 sum(fga-fg3a) AS twos,sum(fgm-fg3m) AS twom,sum(fg3a) AS threes,sum(fg3m) AS threem,
 sum(fta) AS frees,sum(ftm) AS freem,
 100*sum(fga+0.44*fta+tov)/nullif(sum(5.0*minutes*team_used/team_minutes),0) AS usage_est
 FROM recent WHERE rn<=7 GROUP BY 1,2,3,4
), estimate AS (
 SELECT t.*,f.appearances,f.mins,f.latest_source,f.usage_est,
 -- Fixed exploratory shooting priors, no fitting on December outcomes.
 t.minutes_pred/nullif(f.mins,0) * (
 2*f.twos*(f.twom+10.4)/(f.twos+20) +
 3*f.threes*(f.threem+7.2)/(f.threes+20) +
 f.frees*(f.freem+7.8)/(f.frees+10)) AS shot_pts
 FROM targets t LEFT JOIN form f USING(cutoff,season,team,player_id)
)
 , predictions AS (SELECT *,CASE WHEN appearances>=3 AND mins>=60 THEN 0.5*pts_pred+0.5*shot_pts
 ELSE pts_pred END AS v713_pts,
 coalesce(appearances>=3 AND mins>=60,false) AS eligible
FROM estimate)
SELECT game_id,player_id,team,season,start_utc,cutoff,clock_timestamp() AS captured_at,
       minutes_pred,pts_pred,v713_pts,eligible,appearances,mins,latest_source,usage_est
FROM predictions WHERE start_utc>clock_timestamp() AND (latest_source IS NULL OR latest_source<cutoff)
ON CONFLICT (game_id,player_id) DO NOTHING""").rowcount
print("V7.13 pregame rows added:", saved)
