-- Read-only. Export with psql -X -qAt -f rotation_input.sql > local.jsonl
-- Never commit local.jsonl. IDs are local to one export.
with base as (select p.game_id,p.team,p.player_id,extract(epoch
from p.forecast_time_utc)::bigint f,extract(epoch
from p.start_utc)::bigint t,p.minutes_pred m,p.minutes_actual y,extract(epoch
from case when p.minutes_actual>0 then p.settled_at_utc else d.verified_at_utc end)::bigint s,d.player_id is not null dnp
from bestbets_player_forecasts p
left join bestbets_player_dnp_evidence d using(season,game_id,player_id,team,start_utc)
where p.model_id='auto_player_minutes_v76' and p.season='2026-27' and p.forecast_time_utc<p.start_utc),
numbered as (select dense_rank() over(order by game_id,team) g,dense_rank() over(order by team,player_id) i,*
from base) select json_build_object('g',g::text,'v',json_agg(json_build_array(i,f,t,m,y,s,dnp)
order by i))
from numbered
group by g
order by g;
