"""Strict name-to-ID evidence adapter for normalized NBA report rows.

No fuzzy matching, cross-provider ID inference, live HTTP or PDF parsing.
The caller supplies independently verified complete team roster evidence.
Names are resolved only within that team's captured roster, with exact
Unicode-normalized name or explicit verified alias and unique identity.
"""
from collections import defaultdict
import re
import unicodedata
from player_intelligence.nba_boxscore import TEAMS, _player_id, utc
from player_intelligence.nba_roster_page import confirm_pregame_fixture
from player_intelligence.rotation import MAX_STATUS_AGE, STATUSES
from simulation_official_nba_injuries import US_EAST, latest_report_url


def _name(value):
    if not isinstance(value,str) or not value.strip():
        raise ValueError("explicit player name required")
    value=" ".join(unicodedata.normalize("NFC",value).casefold().split())
    if "," in value:
        parts=value.split(",")
        if len(parts)!=2 or not all(p.strip() for p in parts):
            raise ValueError("ambiguous comma name")
        value=parts[1].strip()+" "+parts[0].strip()
    return value


def roster_index(roster):
    """Return exact normalized name candidates, never select among collisions."""
    team=roster.get("team")
    if team not in TEAMS or roster.get("complete_verified") is not True:
        raise ValueError("verified roster required")
    if utc(roster["published_at"])>utc(roster["captured_at"]):
        raise ValueError("roster published after capture")
    index=defaultdict(set)
    ids=set()
    for p in roster["players"]:
        if p.get("team")!=team or p.get("identity_verified") is not True:
            raise ValueError("unverified roster player")
        pid=_player_id(p["nba_person_id"])
        if pid in ids:
            raise ValueError("duplicate roster ID")
        ids.add(pid)
        index[_name(p["name"])].add(pid)
        for a in p.get("verified_aliases",()):
            if a.get("verified") is not True or not a.get("evidence_ref"):
                raise ValueError("unverified name alias")
            index[_name(a["name"])].add(pid)
    return index


def resolve_report(*, report, roster):
    """Normalize a whole verified team report or reject atomically.

    This adapter cannot prove completeness of an upstream PDF extractor.
    Evidence that the whole team section was extracted is mandatory.
    Output is compatible with build_snapshot.
    """
    if (report.get("verified") is not True or
            report.get("section_complete_verified") is not True or
            report.get("team")!=roster.get("team")):
        raise ValueError("verified complete matching team section required")
    report_pub,report_seen=utc(report["published_at"]),utc(report["captured_at"])
    if report_pub>report_seen or utc(roster["captured_at"])>report_seen:
        raise ValueError("invalid point-in-time identity evidence")
    index=roster_index(roster)
    submission=report.get("submission")
    if submission not in ("submitted","not_submitted"):
        raise ValueError("unknown submission status")
    raw=report["players"]
    if submission=="not_submitted" and raw:
        raise ValueError("not-submitted report contains players")
    result=[]
    seen=set()
    for row in raw:
        if row.get("team")!=report["team"]:
            raise ValueError("report player team mismatch")
        candidates=index.get(_name(row["player_name"]),set())
        if len(candidates)!=1:
            raise ValueError("unresolved or ambiguous report player")
        pid=next(iter(candidates))
        if pid in seen:
            raise ValueError("duplicate report player")
        seen.add(pid)
        status=row.get("status")
        if not isinstance(status,str) or status.strip().lower() not in STATUSES:
            raise ValueError("unknown report availability status")
        result.append({"nba_person_id":pid.removeprefix("nba:"),"team":report["team"],
                       "identity_verified":True,"status":status.strip().lower()})
    return {**{k:report[k] for k in ("game_id","home","away","start_utc","team",
             "published_at","captured_at","evidence_ref","submission")},
            "verified":True,"players":result}


def audit_status_observations(*, first, second, report, asof):
    """Join explicit parsed NBA report rows to prior observed team listings.

    The caller supplies the archived official PDF receipt, SHA-256 and its
    parsed rows. An observation cannot certify an eligible roster or a
    complete report. Players omitted by either source remain unresolved.
    """
    fixture = confirm_pregame_fixture(first, second, asof=asof)
    cutoff = utc(asof)
    published = utc(report["published_at"])
    captured = utc(report["captured_at"])
    url = report["url"]
    digest = report["sha256"]
    if (not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or latest_report_url(url, now=published) != (published, url)):
        raise ValueError("invalid official NBA report reference or publication")
    if not cutoff - MAX_STATUS_AGE <= published <= captured <= cutoff:
        raise ValueError("NBA injury report is stale or after cutoff")
    if any(utc(obs.observed_at) > published for obs in (first, second)):
        raise ValueError("NBA roster listing was observed after report publication")
    rows = report["rows"]
    if not isinstance(rows, (list, tuple)):
        raise ValueError("parsed NBA report rows required")

    by_team = {obs.team: obs for obs in (first, second)}
    names = {}
    for team, obs in by_team.items():
        names[team] = defaultdict(set)
        for pid, name in obs.players:
            names[team][_name(name)].add(pid)
    matchup = f'{fixture["away"]}@{fixture["home"]}'
    day = utc(fixture["start_utc"]).tz_convert(US_EAST).strftime("%m/%d/%Y")

    matches = defaultdict(list)
    unresolved = []
    for number, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise ValueError("invalid parsed NBA report row")
        if row.get("matchup") != matchup or row.get("game_date") != day:
            continue
        team = row.get("team")
        status = row.get("status")
        if team not in by_team or not isinstance(status, str) or status.strip().lower() not in STATUSES - {"unknown"}:
            unresolved.append({"row": number, "reason": "invalid_team_or_status"})
            continue
        try:
            candidates = names[team].get(_name(row.get("player")), set())
        except ValueError:
            candidates = set()
        if len(candidates) != 1:
            reason = "ambiguous_name" if candidates else "name_not_matched"
            unresolved.append({"row": number, "team": team, "reason": reason})
            continue
        pid = next(iter(candidates))
        matches[pid].append((number, team, status.strip().lower()))

    statuses = []
    for pid, candidates in sorted(matches.items()):
        if len(candidates) != 1:
            unresolved.extend({"row": number, "team": team, "reason": "duplicate_player"}
                              for number, team, _ in candidates)
            continue
        _, team, status = candidates[0]
        statuses.append({"player_id": pid, "team": team, "status": status})
    matched = {row["player_id"] for row in statuses}
    return {
        "fixture": fixture,
        "asof": cutoff.isoformat(),
        "report": {"published_at": published.isoformat(), "captured_at": captured.isoformat(),
                   "evidence_ref": f"{url}#sha256={digest}"},
        "status_observations": statuses,
        "unresolved_report_rows": sorted(unresolved, key=lambda row: row["row"]),
        "unobserved_player_ids": {team: [pid for pid, _ in obs.players if pid not in matched]
                                  for team, obs in by_team.items()},
        "ready_for_snapshot": False,
    }


def latest_status_observations(*, first, second, reports, asof):
    """Audit the latest publication actually captured by a single cutoff.

    A newer report supersedes older reports in full, even when a named row
    is omitted. Re-capturing identical bytes does not refresh their age or
    change when those facts were first observed.
    """
    cutoff = utc(asof)
    known = []
    for report in reports:
        captured = utc(report["captured_at"])
        if captured > cutoff:
            continue
        published = utc(report["published_at"])
        if published > captured:
            raise ValueError("NBA report publication after capture")
        known.append((published, captured, report))

    if not known:
        fixture = confirm_pregame_fixture(first, second, asof=cutoff)
        return {"state": "no_report_at_cutoff", "asof": cutoff.isoformat(), "fixture": fixture, "audit": None}

    newest = max(row[0] for row in known)
    current = [row for row in known if row[0] == newest]
    _, _, selected = min(current, key=lambda row: row[1])
    if any(any(report[key] != selected[key] for key in ("url", "sha256", "rows")) for _, _, report in current):
        raise ValueError("conflicting captures for the same NBA report publication")
    if newest < cutoff - MAX_STATUS_AGE:
        fixture = confirm_pregame_fixture(first, second, asof=cutoff)
        return {"state": "stale_report", "asof": cutoff.isoformat(), "fixture": fixture, "audit": None}

    audit = audit_status_observations(first=first, second=second, report=selected, asof=cutoff)
    return {"state": "observed", "asof": cutoff.isoformat(), "fixture": audit["fixture"], "audit": audit}
