"""Offline observations from saved official NBA team roster pages."""
from dataclasses import dataclass
from hashlib import sha256
from html.parser import HTMLParser
import json

from player_intelligence.nba_boxscore import TEAMS, _game_id, _player_id, utc
from player_intelligence.rotation import LEAD, MAX_ROSTER_AGE


class _PageData(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.reading = False

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("id") == "__NEXT_DATA__":
            self.scripts.append([])
            self.reading = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.reading = False

    def handle_data(self, data):
        if self.reading:
            self.scripts[-1].append(data)


def _page_payload(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 5_000_000:
        raise ValueError("invalid NBA page capture")
    parser = _PageData()
    parser.feed(raw.decode("utf-8"))
    parser.close()
    if len(parser.scripts) != 1:
        raise ValueError("one NBA page data block required")
    return json.loads("".join(parser.scripts[0]))


@dataclass(frozen=True)
class RosterObservation:
    team: str
    team_id: int
    observed_at: str
    source_ref: str
    # Membership in the published listing does not establish game eligibility.
    players: tuple[tuple[str, str], ...]
    game_id: str
    start_utc: str
    away: tuple[str, int]
    home: tuple[str, int]


def observe_team_page(raw, *, team, team_id, game_id, observed_at):
    """Bind a captured listing and one scheduled fixture to official NBA IDs.

    The trusted capture caller supplies the real receipt time. The pages do
    not establish roster publication time or game-day eligibility, so this
    observation is deliberately distinct from a verified snapshot roster.
    """
    gid = _game_id(game_id)
    observed = utc(observed_at)
    year = 2000 + int(gid[3:5])
    season = f"{year}-{(year + 1) % 100:02d}"
    if team not in TEAMS or type(team_id) is not int or team_id <= 0:
        raise ValueError("invalid NBA team")
    payload = _page_payload(raw)
    try:
        page = payload["props"]["pageProps"]["team"]
        query_team, slug, section = payload["query"]["props"]
        info = page["info"]
        identity = (query_team, str(page["id"]), info["TEAM_ID"], info["TEAM_ABBREVIATION"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("NBA team page identity missing") from exc
    if (payload.get("page") != "/team/[...props]" or section != "roster" or slug != page.get("slug")
            or identity != (str(team_id), str(team_id), team_id, team)
            or page.get("scheduleSeason") != season or info.get("SEASON_YEAR") != season):
        raise ValueError("NBA team page identity or season mismatch")

    players = {}
    for row in page["roster"]:
        if (row.get("TeamID"), row.get("SEASON"), row.get("LeagueID")) != (team_id, str(year), "00"):
            raise ValueError("NBA roster row identity or season mismatch")
        pid = _player_id(row.get("PLAYER_ID"))
        name = row.get("PLAYER")
        if pid in players or not isinstance(name, str) or not name.strip():
            raise ValueError("duplicate NBA roster ID or missing name")
        players[pid] = name.strip()
    if not 5 <= len(players) <= 25:
        raise ValueError("NBA roster listing size outside expected range")

    games = [game for game in page["schedule"] if game.get("gameId") == gid]
    if len(games) != 1:
        raise ValueError("one matching NBA fixture required")
    game = games[0]
    start = utc(game["gameDateTimeUTC"])
    necessary = game.get("ifNecessary")
    if (type(game.get("gameStatus")) is not int or game["gameStatus"] != 1
            or game.get("postponedStatus") != "N" or not (necessary is False or necessary == "false")
            or start <= observed):
        raise ValueError("NBA fixture is not scheduled before tipoff")
    away, home = [(game[side]["teamTricode"], game[side]["teamId"]) for side in ("awayTeam", "homeTeam")]
    if (away[0] == home[0] or away[1] == home[1] or (team, team_id) not in (away, home)
            or any(code not in TEAMS or type(tid) is not int or tid <= 0 for code, tid in (away, home))):
        raise ValueError("NBA fixture team mismatch")

    ref = f"nba_team_roster:{team_id}#sha256={sha256(raw).hexdigest()}"
    return RosterObservation(team, team_id, observed.isoformat(), ref, tuple(sorted(players.items())),
                             gid, start.isoformat(), away, home)


def confirm_pregame_fixture(first, second, *, asof):
    """Require both sides to agree on fixture identity before the same cutoff."""
    if ((first.game_id, first.start_utc, first.away, first.home)
            != (second.game_id, second.start_utc, second.away, second.home)
            or {(first.team, first.team_id), (second.team, second.team_id)} != {first.away, first.home}):
        raise ValueError("NBA team pages disagree on the fixture")
    cutoff = utc(asof)
    if cutoff + LEAD >= utc(first.start_utc):
        raise ValueError("pregame cutoff expired")
    if any(not cutoff - MAX_ROSTER_AGE <= utc(obs.observed_at) <= cutoff for obs in (first, second)):
        raise ValueError("NBA team page observation is stale or after cutoff")
    if {pid for pid, _ in first.players} & {pid for pid, _ in second.players}:
        raise ValueError("NBA roster listing contains a player on both teams")
    return {
        "provider": "nba", "verified": True, "game_id": first.game_id,
        "start_utc": first.start_utc, "away": first.away[0], "home": first.home[0],
        "schedule_evidence": {obs.team: {"observed_at": obs.observed_at, "ref": obs.source_ref}
                              for obs in (first, second)},
    }
