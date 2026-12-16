-- One row per upcoming V7.5 game. First pre-tip artifact wins across runs.
WITH source AS (
 SELECT game_id, season, home, away, forecast_time_utc AS predicted,
        start_utc, settled_at_utc AS settled,
        (start_utc AT TIME ZONE 'America/New_York')::date AS day,
        home_points-away_points AS margin, home_score-away_score AS actual,
        model_id, home_win_pct
 FROM bestbets_forecasts_by_model
 WHERE forecast_time_utc < start_utc AND forecast_time_utc <= statement_timestamp()
)
SELECT 'v79' AS version, statement_timestamp() AS captured, g.game_id, g.season,
       g.home,g.away,g.predicted,g.start_utc,g.margin,g.home_win_pct AS base_pct,
       h.n,h.bias,g.margin-h.bias AS revised_margin,
       EXISTS (SELECT FROM source x WHERE x.season=g.season AND x.day=g.day-1
               AND x.predicted<=g.predicted AND g.home IN (x.home,x.away)) AS home_previous_day_listed,
       EXISTS (SELECT FROM source x WHERE x.season=g.season AND x.day=g.day-1
               AND x.predicted<=g.predicted AND g.away IN (x.home,x.away)) AS away_previous_day_listed
FROM source g
CROSS JOIN LATERAL (
 SELECT count(*) AS n, avg(t.margin-t.actual) AS bias FROM source t
 WHERE t.model_id=g.model_id AND t.season=g.season AND t.day<g.day
   AND t.settled>t.start_utc AND t.settled<g.predicted AND t.actual IS NOT NULL
) h
WHERE g.model_id='auto_context_full_v75' AND g.start_utc>statement_timestamp()
  AND h.n>=30
ORDER BY g.start_utc,g.game_id;
