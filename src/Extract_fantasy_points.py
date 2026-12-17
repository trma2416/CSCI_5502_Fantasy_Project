## Pull each player's weekly fantasy points and ESPN projected points for one or more seasons.
## Weeks kept per season: every played week plus the single next week (projection only).
## A finished season keeps all 18 weeks.
##
## usage: called from data_pipeline.py -> Extract_fantasy_points.main([2024, 2025, 2026])

import json
import requests
import pandas as pd

WEEKS = range(1, 19)  # full regular season; unreached weeks are trimmed below

# ESPN's default-league endpoint (no league ID or login needed)
URL = (
    "https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{season}"
    "/segments/0/leaguedefaults/3"
)
POSITIONS = {1: "QB", 2: "RB", 3: "WR", 4: "TE", 5: "K"}

# ask for up to 2000 players, most-rostered first
HEADERS = {
    "X-Fantasy-Filter": json.dumps(
        {"players": {"limit": 2000, "sortPercOwned": {"sortPriority": 1, "sortAsc": False}}}
    )
}


def fetch_season(season):
    """Every player-week with an actual and/or projected score."""
    rows = []
    for week in WEEKS:
        resp = requests.get(URL.format(season=season),
                            params={"view": "kona_player_info", "scoringPeriodId": week},
                            headers=HEADERS, timeout=30)
        resp.raise_for_status()

        for entry in resp.json().get("players", []):
            p = entry.get("player", {})
            # statSourceId 0 = actual, 1 = projection; statSplitTypeId 1 = single week
            pts = {
                s["statSourceId"]: s.get("appliedTotal")
                for s in p.get("stats", [])
                if s.get("seasonId") == season and s.get("scoringPeriodId") == week
                and s.get("statSourceId") in (0, 1) and s.get("statSplitTypeId") == 1
            }
            if pts:
                rows.append({
                    "season": season,
                    "player_id": p.get("id"),
                    "player": p.get("fullName"),
                    "position": POSITIONS.get(p.get("defaultPositionId"), p.get("defaultPositionId")),
                    "week": week,
                    "fantasy_points": pts.get(0),
                    "projected_points": pts.get(1),
                })
    return pd.DataFrame(rows)


def trim_to_next_week(df):
    """Keep weeks up to (latest played week + 1).
    A week counts as played when at least one player has a non-zero actual score."""
    if df.empty:
        return df
    played = df.groupby("week")["fantasy_points"].apply(lambda s: s.fillna(0).ne(0).any())
    last_played = int(played[played].index.max()) if played.any() else 0
    return df[df["week"] <= min(last_played + 1, max(WEEKS))]


def main(seasons):
    """Weekly fantasy and projected points for all seasons in one table."""
    print(f"Extracting fantasy points for seasons: {', '.join(map(str, seasons))}")
    # trim per season so a finished season isn't cut short by an in-progress one
    return pd.concat([trim_to_next_week(fetch_season(s)) for s in seasons], ignore_index=True)
