## Pull per-game stat lines (game logs) for every QB/RB/WR/TE/K from ESPN for one or more seasons.
## For a season still in progress, ONE extra unplayed week (the next one) is appended so
## next-week features (opponent, home/away, weather) exist. Finished seasons get no extra rows.
##
## usage: called from data_pipeline.py -> Extract_stats.main([2024, 2025, 2026])

import json
import time
import requests
import pandas as pd
from concurrent.futures import ThreadPoolExecutor

POSITIONS = {1: "QB", 2: "RB", 3: "WR", 4: "TE", 5: "K"}  # D/ST has no player gamelog
MAX_WORKERS = 8  # concurrent gamelog requests
LAST_REG_SEASON_WEEK = 18

# Per-season override for mid-week runs while that week's games are still being played,
# e.g. {2026: 10}. Only the latest played week or the one after it is accepted.
UPCOMING_WEEK_OVERRIDE = {}

# ESPN API endpoints
HEADERS = {"User-Agent": "Mozilla/5.0"}
PLAYERS_URL = (
    "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{season}"
    "/segments/0/leaguedefaults/3"
)
GAMELOG_URL = "https://site.web.api.espn.com/apis/common/v3/sports/football/nfl/athletes/{pid}/gamelog"
SCOREBOARD_URL = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"

# Gamelog columns that are game info rather than stats
META_COLS = [
    "player_id", "player", "position", "team", "season", "season_type", "week",
    "eventId", "date", "opponent", "atVs", "result", "score",
]


def get_players(season):
    """Every QB/RB/WR/TE/K who recorded actual stats in the season."""
    filt = {"players": {"limit": 3000, "sortPercOwned": {"sortPriority": 1, "sortAsc": False}}}
    r = requests.get(
        PLAYERS_URL.format(season=season),
        params={"view": "kona_player_info"},
        headers={**HEADERS, "X-Fantasy-Filter": json.dumps(filt)},
        timeout=60,
    )
    r.raise_for_status()

    players = []
    for entry in r.json().get("players", []):
        p = entry.get("player", {})
        pos = POSITIONS.get(p.get("defaultPositionId"))
        # statSourceId 0 = actual stats, so this keeps only players who played this season
        played = any(s.get("seasonId") == season and s.get("statSourceId") == 0 for s in p.get("stats", []))
        if pos and played:
            players.append({"player_id": p["id"], "player": p.get("fullName"), "position": pos})
    return pd.DataFrame(players)


def get_gamelog(player_id, season, retries=3):
    """One player's game logs for a season (one row per game)."""
    for attempt in range(retries):
        r = requests.get(GAMELOG_URL.format(pid=player_id), headers=HEADERS,
                         params={"season": season}, timeout=30)
        # ESPN sometimes answers 202 with an empty body when hit too fast, so wait and retry
        if r.status_code == 200 and r.content:
            break
        time.sleep(2 ** attempt)
    else:
        return pd.DataFrame()
    data = r.json()

    names = data.get("names", [])         # unique stat keys (display labels repeat YDS/AVG/TD)
    events_info = data.get("events", {})  # game details keyed by eventId
    rows = []
    for st in data.get("seasonTypes", []):
        for cat in st.get("categories", []):
            for ev in cat.get("events", []):
                info = events_info.get(ev["eventId"], {})
                row = dict(zip(names, ev["stats"]))
                row.update({
                    "player_id": player_id,
                    "team": info.get("team", {}).get("abbreviation"),
                    "season": season,
                    "season_type": st.get("displayName"),
                    "week": info.get("week"),
                    "eventId": ev["eventId"],
                    "date": info.get("gameDate"),
                    "opponent": info.get("opponent", {}).get("abbreviation"),
                    "atVs": info.get("atVs"),
                    "result": info.get("gameResult"),
                    "score": info.get("score"),
                })
                rows.append(row)
    return pd.DataFrame(rows)


def get_all_gamelogs(players, season):
    """Regular-season game logs for every player, stacked into one table with numeric stats."""
    with ThreadPoolExecutor(MAX_WORKERS) as ex:
        frames = list(ex.map(lambda pid: get_gamelog(pid, season), players["player_id"]))

    df = pd.concat([f for f in frames if not f.empty], ignore_index=True)
    df = df[df["season_type"].str.contains("Regular", na=False)]  # drop preseason/playoffs
    df = df.drop_duplicates(["player_id", "eventId"])
    df = df.merge(players, on="player_id", how="left")

    # kicking stats come as "made-attempts" (e.g. "1-2"); split them into two columns
    paired = [c for c in df.columns if c not in META_COLS and "-" in c]
    splits = []
    for col in paired:
        split = df[col].str.split("-", expand=True).reindex(columns=[0, 1])
        split.columns = col.split("-")
        splits.append(split)
    df = pd.concat([df.drop(columns=paired)] + splits, axis=1)

    stat_cols = [c for c in df.columns if c not in META_COLS]
    stats = df[stat_cols].apply(pd.to_numeric, errors="coerce")  # "-" -> NaN
    return pd.concat([df[META_COLS], stats], axis=1)


def get_upcoming_games(week, season):
    """One row per team for every game scheduled in `week` (home and away views)."""
    # dates=<season> is required, otherwise ESPN silently returns last season's schedule
    r = requests.get(SCOREBOARD_URL, headers=HEADERS,
                     params={"dates": season, "seasontype": 2, "week": week, "limit": 1000}, timeout=30)
    r.raise_for_status()
    data = r.json()

    # guard against ESPN answering with a different season/week than we asked for
    got_year = (data.get("season") or {}).get("year")
    got_week = (data.get("week") or {}).get("number")
    if (got_year not in (None, season)) or (got_week not in (None, week)):
        print(f"WARNING: scoreboard returned season={got_year} week={got_week}, "
              f"expected {season} week {week}; skipping upcoming rows")
        return pd.DataFrame()

    rows = []
    for ev in data.get("events", []):
        comps = ev.get("competitions", [{}])[0].get("competitors", [])
        sides = {c["homeAway"]: c["team"]["abbreviation"] for c in comps}
        if "home" not in sides or "away" not in sides:
            continue
        # same "vs" (home) / "@" (away) labels the gamelog endpoint uses
        for side, other, at_vs in (("home", "away", "vs"), ("away", "home", "@")):
            rows.append({"team": sides[side], "opponent": sides[other], "atVs": at_vs,
                         "eventId": ev["id"], "date": ev.get("date"), "week": week})
    return pd.DataFrame(rows)


def pick_upcoming_week(gamelogs, season):
    """The single week to add as unplayed rows, or None if the season is finished."""
    last_played = int(gamelogs["week"].max())
    if season in UPCOMING_WEEK_OVERRIDE:
        week = UPCOMING_WEEK_OVERRIDE[season]
        if week not in (last_played, last_played + 1):
            raise ValueError(f"UPCOMING_WEEK_OVERRIDE[{season}]={week} but latest played week is {last_played}")
        return week
    week = last_played + 1
    return week if week <= LAST_REG_SEASON_WEEK else None


def build_upcoming_rows(gamelogs, week, season):
    """Unplayed rows (player x upcoming game) with empty stats.
    Each player is placed on the team of their most recent game; teams on a bye get no row."""
    games = get_upcoming_games(week, season)
    if games.empty:
        return pd.DataFrame()

    roster = gamelogs.sort_values("date").groupby("player_id").tail(1)[["player_id", "player", "position", "team"]]
    upcoming = roster.merge(games, on="team", how="inner")

    # never add a second row for a (player, week) that was already played
    played = set(zip(gamelogs["player_id"], gamelogs["week"]))
    upcoming = upcoming[[(p, w) not in played for p, w in zip(upcoming["player_id"], upcoming["week"])]]

    print(f"Upcoming week {week}: {len(upcoming)} player rows across {upcoming['team'].nunique()} teams")
    return upcoming.assign(season=season, season_type="Regular Season")


def run_season(season):
    """Game logs for one season, plus next week's unplayed rows if the season isn't over."""
    print(f"\n=== Season {season} ===")
    players = get_players(season)
    print(f"Found {len(players)} players with {season} stats")
    gamelogs = get_all_gamelogs(players, season)

    week = pick_upcoming_week(gamelogs, season)
    if week is not None:
        gamelogs = pd.concat([gamelogs, build_upcoming_rows(gamelogs, week, season)], ignore_index=True)
    return gamelogs


def main(seasons):
    """Game logs for all seasons in one table."""
    print(f"Extracting stats for seasons: {', '.join(map(str, seasons))}")
    return pd.concat([run_season(s) for s in seasons], ignore_index=True)
