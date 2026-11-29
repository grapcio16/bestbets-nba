"""Research-only availability calibration on genuine pregame captures.

No status is fabricated from missing reports. DNP measures actual appearance
rather than injury cause. Calibration observations must be independently
validated; this module does not consume retrospective PDF name matches.
"""
from collections import defaultdict
from math import sqrt
import pandas as pd

from player_intelligence.rotation import _time, LEAD, MAX_STATUS_AGE, STATUSES

MIN_CASES = 50
MIN_GAMES = 20


def _wilson(success,n):
    p=success/n
    z=1.959963984540054
    d=1+z*z/n
    center=(p+z*z/(2*n))/d
    half=z*sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [max(0.,center-half),min(1.,center+half)]


def _verified_observations(observations, cutoff):
    seen=set()
    fixture_tips={}
    samples=[]
    rejected=defaultdict(int)
    for r in observations:
        if r.get("evidence_mode")!="prospective" or r.get("verified") is not True:
            rejected["unverified_or_replay"]+=1
            continue
        gid,pid=r.get("game_id"),r.get("player_id")
        if not isinstance(gid,str) or not gid.startswith("nba:") or not isinstance(pid,str) or not pid.startswith("nba:"):
            raise ValueError("verified NBA identity required")
        tip,clock,pub,capture,final=(_time(r[k]) for k in
             ("start_utc","forecast_asof","published_at","captured_at","final_observed_at"))
        if not clock-MAX_STATUS_AGE<=pub<=capture<=clock<tip-LEAD or not tip+pd.Timedelta(hours=4)<=final<=cutoff:
            rejected["invalid_or_unavailable_clock"]+=1
            continue
        status=r.get("status")
        if status not in STATUSES or status=="unknown" or type(r.get("played")) is not bool:
            rejected["unresolved_status_or_outcome"]+=1
            continue
        key=(gid,pid)
        if key in seen:
            raise ValueError("duplicate availability observation")
        seen.add(key)
        if fixture_tips.setdefault(gid, tip)!=tip:
            raise ValueError("conflicting tipoff for availability observations")
        samples.append({"game_id":gid,"status":status,"played":r["played"],
                        "tipoff":tip,"forecast_asof":clock,"final_observed_at":final})
    return samples,dict(rejected)


def _appearance_groups(samples):
    counts=defaultdict(lambda: [0,0,set()])
    for sample in samples:
        status=sample["status"]
        cell=counts[status]
        cell[0]+=1
        cell[1]+=int(sample["played"])
        cell[2].add(sample["game_id"])
    result={}
    for status in sorted(STATUSES-{"unknown"}):
        n,k,games=counts[status]
        adequate=n>=MIN_CASES and len(games)>=MIN_GAMES
        result[status]={"n":n,"played":k,"distinct_games":len(games),
            "historical_play_rate":k/n if adequate else None,
            "wilson_95_descriptive":_wilson(k,n) if adequate else None,
            "status":"research_estimate" if adequate else "insufficient_evidence"}
    return result


def calibrate_availability(*, observations, asof):
    """Estimate historical appearance frequency, not a live probability model.

    Input rows must have verified NBA IDs and explicit pregame status,
    forecast cutoff, publication/capture clocks, final explicit played flag
    and final observation timestamp. One predeclared case per player/game.
    """
    cutoff=_time(asof)
    samples,rejected=_verified_observations(observations,cutoff)
    return {"asof":cutoff.isoformat(),"groups":_appearance_groups(samples),"rejected":rejected,
            "apply_to_live_model":False,
            "limitations":"Unadjusted historical frequencies; Wilson intervals assume independent rows and do not account for game/player clustering. Require held-out prospective calibration before use."}


def evaluate_availability_calibration(*, observations, train_before, asof):
    """Compare historical status rates with a pooled rate on the same holdout.

    The caller fixes the split before inspecting holdout outcomes. Training
    outcomes must have been observed by that split. Both estimates are scored
    only for statuses with sufficient training evidence.
    """
    split,cutoff=_time(train_before),_time(asof)
    if split>=cutoff:
        raise ValueError("holdout cutoff must follow the training split")
    samples,rejected=_verified_observations(observations,cutoff)
    earlier=[r for r in samples if r["tipoff"]<split]
    training=[r for r in earlier if r["final_observed_at"]<=split]
    holdout=[r for r in samples if r["forecast_asof"]>=split]
    groups=_appearance_groups(training)
    pooled=sum(r["played"] for r in training)/len(training) if training else None
    outcomes=defaultdict(list)
    for row in holdout:
        outcomes[row["status"]].append(row["played"])

    per_status={}
    paired_n=0
    status_error=pooled_error=0.
    for status,truth in sorted(outcomes.items()):
        rate=groups[status]["historical_play_rate"]
        n=len(truth)
        status_brier=pooled_brier=None
        if rate is not None:
            status_sum=sum((rate-played)**2 for played in truth)
            pooled_sum=sum((pooled-played)**2 for played in truth)
            status_brier,pooled_brier=status_sum/n,pooled_sum/n
            status_error+=status_sum
            pooled_error+=pooled_sum
            paired_n+=n
        per_status[status]={"holdout_n":n,"scored_n":n if rate is not None else 0,
                            "predicted_rate":rate,"observed_rate":sum(truth)/n,
                            "status_brier":status_brier,"pooled_brier":pooled_brier}
    return {"train_before":split.isoformat(),"asof":cutoff.isoformat(),
            "training_n":len(training),"training_outcomes_after_split":len(earlier)-len(training),
            "holdout_n":len(holdout),"paired_n":paired_n,
            "holdout_forecasts_before_split":len(samples)-len(earlier)-len(holdout),
            "training_pooled_rate":pooled,"training_groups":groups,"holdout_groups":per_status,
            "status_brier":status_error/paired_n if paired_n else None,
            "pooled_brier":pooled_error/paired_n if paired_n else None,
            "rejected":rejected,"apply_to_live_model":False}
