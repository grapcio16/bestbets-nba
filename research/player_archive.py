"""Private research archive. Never backdate collected_at or treat missing as DNP."""
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from v8_shadow.data import parse_espn_summary, _team_code, SUMMARY_URL


def number(value):
    if not re.fullmatch(r"[0-9]{1,3}", str(value)):
        raise ValueError("invalid numeric field")
    return int(value)


def shooting(value):
    made, attempted = map(number, value.split("-"))
    if made > attempted:
        raise ValueError("makes exceed attempts")
    return made, attempted


def extract(payload, game):
    box = parse_espn_summary(payload, game)
    match = payload["header"]["competitions"][0]
    if match["status"]["type"].get("completed") is not True:
        raise ValueError("not final")
    if any(len(side.get("linescores", [])) != 4 for side in match["competitors"]):
        raise ValueError("requires four periods")
    rows, seen, teams = [], set(), set()
    for block in payload["boxscore"]["players"]:
        team = _team_code(block["team"]["abbreviation"])
        if team in teams or team not in (box["home"], box["away"]):
            raise ValueError("team identity")
        teams.add(team)
        side = "home" if team == box["home"] else "away"
        played = []
        for group in block["statistics"]:
            labels = group["labels"]
            if len(set(labels)) != len(labels):
                raise ValueError("duplicate columns")
            for player in group["athletes"]:
                pid = str(player["athlete"]["id"])
                if not pid.isdecimal() or pid in seen:
                    raise ValueError("player identity")
                seen.add(pid)
                base = dict(team=team, player_id=pid)
                if player.get("didNotPlay") is True:
                    if player.get("stats"):
                        raise ValueError("DNP conflict")
                    rows.append(dict(base, status="DNP"))
                    continue
                stats = dict(zip(labels, player["stats"], strict=True))
                fg, fga = shooting(stats["FG"])
                three, threes = shooting(stats["3PT"])
                ft, fta = shooting(stats["FT"])
                pts = number(stats["PTS"])
                if three > fg or threes-three > fga-fg or pts != 2*fg+three+ft:
                    raise ValueError("scoring identity")
                if stats["MIN"] == "--":
                    if any((pts, fga, threes, fta, number(stats["TO"]), number(stats["REB"]),
                            number(stats["AST"]), number(stats["STL"]), number(stats["BLK"]),
                            number(stats["PF"]), number(stats["OREB"]), number(stats["DREB"]))) or stats["+/-"] != "0":
                        raise ValueError("unresolved minutes with recorded activity")
                    rows.append(dict(base, status="unresolved", minutes=None))
                    continue
                minutes = number(stats["MIN"])
                if minutes > 48:
                    raise ValueError("invalid minutes")
                played.append(dict(base, status="played", minutes=minutes,
                                   pts=pts, fgm=fg, fga=fga, fg3m=three, fg3a=threes,
                                   ftm=ft, fta=fta, tov=number(stats["TO"]),
                                   reb=number(stats["REB"]), ast=number(stats["AST"])))
        for key, field in (("pts","score"), ("fga","fga"), ("fta","fta")):
            if sum(row[key] for row in played) != box[side+"_"+field]:
                raise ValueError("team mismatch "+key)
        if abs(sum(row["minutes"] for row in played)-240) > 6:
            raise ValueError("minute coverage")
        rows.extend(played)
    if len(teams) != 2:
        raise ValueError("missing team")
    return dict(game_id=box["game_id"], season=box["season"], start_utc=box["start_utc"],
                collected_at=datetime.now(timezone.utc).isoformat(),
                source="ESPN summary", players=rows)


def run(games):
    out = Path("player_archive")
    out.mkdir(exist_ok=True)
    failed = []
    for game in games:
        gid = str(game["game_id"])
        if not re.fullmatch(r"[0-9]{1,20}", gid):
            raise ValueError("invalid event")
        try:
            response = requests.get(SUMMARY_URL, params={"event": gid}, timeout=15)
            response.raise_for_status()
            record = extract(response.json(), game)
            with (out / (gid + ".json")).open("x", encoding="utf-8") as file:
                json.dump(record, file, allow_nan=False)
            print("ACCEPT", gid, len(record["players"]))
        except (requests.RequestException, KeyError, ValueError, TypeError, IndexError, AttributeError) as exc:
            failed.append(gid)
            print("REJECT", gid, type(exc).__name__, str(exc)[:90])
        time.sleep(0.5)
    print("COVERAGE", len(games)-len(failed), len(games))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    run(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
