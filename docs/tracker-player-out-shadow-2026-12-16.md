# Player V7.7 OUT — prospective shadow research (proposed)

This is a distinct research ID auto_player_form_out_v77, not a change to
the existing V7.4 and V7.6 controls or to public projections. It measures
the isolated effect of removing verified unavailable players on the same
5,000-draw V7.4 team baseline. No model is retrospectively rebuilt.

- A fresh live ESPN injury snapshot (not official NBA clearance; age <=20
  minutes, before tipoff), fetched once per cycle for eligible player research.
- Only a consistent explicit OUT record can cause exclusion, matched by ESPN
  athlete ID, latest observed team and unambiguous normalized name.
- Stale, contradictory, absent, questionable or mismatched records never imply
  OUT or availability. A roster must retain at least five eligible players.
- Archive a distinct candidate only if the change affects the baseline
  cohort; the storage path requires the same frozen game/time control.
  A later OUT report cannot overwrite or silently compete with an earlier control.
- The existing forecast/actual rows and team / quarter models are untouched.

Workflow switch HOOPZARO_PLAYER_OUT_SHADOW_ENABLED allows activation separately;
the proposed PR enables research collection after owner approval. No customer UI.
