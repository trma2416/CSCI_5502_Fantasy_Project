## Full data pipeline: pull ESPN fantasy points and game logs, add weather, clean, add team ranks,
## and save one row per player per game to data/df_final.csv.
##
## usage in terminal (from src/):
##   python3 data_pipeline.py                 -> default SEASONS, reuse cached pulls if present
##   python3 data_pipeline.py 2024 2025       -> specific seasons
##   python3 data_pipeline.py --refresh       -> re-pull from ESPN even if a cache exists

import argparse
from pathlib import Path

import pandas as pd
import nflreadpy as nfl

import Extract_fantasy_points
import Extract_stats

SEASONS = [2024, 2025, 2026]
DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# city each stadium is in (nflreadpy stadium names)
STADIUM_LOCATIONS = {
    'Soldier Field': 'Chicago,IL',
    'U.S. Bank Stadium': 'Minneapolis,MN',
    'Ford Field': 'Detroit,MI',
    'SoFi Stadium': 'Inglewood,CA',
    'Lincoln Financial Field': 'Philadelphia,PA',
    'FedExField': 'Landover,MD',
    'GEHA Field at Arrowhead Stadium': 'Kansas City,MO',
    'Paycor Stadium': 'Cincinnati,OH',
    'M&T Bank Stadium': 'Baltimore,MD',
    'Lambeau Field': 'Green Bay,WI',
    "Levi's Stadium": 'Santa Clara,CA',
    'Lucas Oil Stadium': 'Indianapolis,IN',
    'FirstEnergy Stadium': 'Cleveland,OH',
    'State Farm Stadium': 'Glendale,AZ',
    'MetLife Stadium': 'East Rutherford,NJ',
    'NRG Stadium': 'Houston,TX',
    'Raymond James Stadium': 'Tampa,FL',
    'Mercedes-Benz Superdome': 'New Orleans,LA',
    'Lumen Field': 'Seattle,WA',
    'Hard Rock Stadium': 'Miami Gardens,FL',
    'New Era Field': 'Orchard Park,NY',
    'Acrisure Stadium': 'Pittsburgh,PA',
    'Empower Field at Mile High': 'Denver,CO',
    'Mercedes-Benz Stadium': 'Atlanta,GA',
    'Bank of America Stadium': 'Charlotte,NC',
    'Nissan Stadium': 'Nashville,TN',
    'Gillette Stadium': 'Foxborough,MA',
    'AT&T Stadium': 'Arlington,TX',
    'Allegiant Stadium': 'Paradise,NV',
    'TIAA Bank Stadium': 'Jacksonville,FL',
    # renamed stadiums
    'EverBank Stadium': 'Jacksonville,FL',
    'Huntington Bank Field': 'Cleveland,OH',
    'Northwest Stadium': 'Landover,MD',
    'Highmark Stadium': 'Orchard Park,NY',
    'Reliant Stadium': 'Houston,TX',
    'Caesars Superdome': 'New Orleans,LA',
    # international games
    'Tottenham Hotspur Stadium': 'London,UK',
    'Tottenham Stadium': 'London,UK',
    'Wembley Stadium': 'London,UK',
    'Melbourne Cricket Ground': 'Melbourne,AU',
    'Estadio Banorte': 'Mexico City,MX',
    'FC Bayern Munich Stadium': 'Munich,DE',
    'Allianz Arena': 'Munich,DE',
    'Stade de France': 'Paris,FR',
    'Bernabeu': 'Madrid,ES',
    'Maracana Stadium': 'Rio de Janeiro,BR',
    'Arena Corinthians': 'Sao Paulo,BR',
}


def cached(path, pull, refresh=False):
    """Load a table from its pickle cache, or pull it and cache it."""
    if path.exists() and not refresh:
        return pd.read_pickle(path)
    df = pull()
    df.to_pickle(path)
    return df


def load_raw(seasons, data_dir=DATA_DIR, refresh=False):
    """Weekly fantasy/projected points and per-game stat lines (cached in data/)."""
    weekly = cached(data_dir / "weekly.pkl", lambda: Extract_fantasy_points.main(seasons), refresh)
    gamelogs = cached(data_dir / "gamelogs.pkl", lambda: Extract_stats.main(seasons), refresh)
    return weekly, gamelogs


def merge_points(gamelogs, weekly):
    """Attach weekly fantasy/projected points to each game (a player plays at most once a week)."""
    key_cols = ["player_id", "season", "week"]
    points = weekly[key_cols + ["fantasy_points", "projected_points"]]
    df = gamelogs.drop(columns=["season_type"]).merge(points, on=key_cols, how="left")

    # one row per player per week, so the weekly points line up with exactly one game
    assert not df.duplicated(key_cols).any(), "more than one game per player-week"
    return df


def add_weather(df, seasons):
    """Match each game's ESPN event id to the nflreadpy schedule for stadium and weather info."""
    weather = nfl.load_schedules(seasons=seasons).select([
        "espn", "game_id", "gameday", "gametime", "stadium", "roof", "surface", "temp", "wind",
    ]).to_pandas()
    df["eventId"] = df["eventId"].astype(str)
    return df.merge(weather, left_on="eventId", right_on="espn", how="left")


def clean_columns(df):
    """Fix roof types, dome weather, missing surface, home/away labels, location and game date."""
    # treat closed roofs as domes; domes sit around 70 degrees with no wind
    df["roof"] = df["roof"].replace("closed", "dome")
    dome = df["roof"] == "dome"
    df.loc[dome, "temp"] = 70
    df.loc[dome & df["wind"].isna(), "wind"] = 0

    # SoFi Stadium is missing its surface type; other gaps take the stadium's usual surface
    df.loc[df["stadium"] == "SoFi Stadium", "surface"] = "matrixturf"
    usual = df.dropna(subset=["surface"]).groupby("stadium")["surface"].agg(lambda s: s.mode()[0])
    df["surface"] = df["surface"].fillna(df["stadium"].map(usual))

    df["atVs"] = df["atVs"].map({"@": "away", "vs": "home"})
    df["location"] = df["stadium"].map(STADIUM_LOCATIONS)

    # fill missing outdoor temp/wind ("open" = retractable roof left open) with that location's
    # outdoor average, falling back to the overall outdoor average
    outdoor = df["roof"].isin(["outdoors", "open"])
    for col in ["temp", "wind"]:
        loc_avg = df[outdoor].groupby("location")[col].mean()
        missing = outdoor & df[col].isna()
        df.loc[missing, col] = df.loc[missing, "location"].map(loc_avg)
        df.loc[missing & df[col].isna(), col] = df.loc[outdoor, col].mean()

    # keep only the game date (Eastern time so night games keep the right day)
    df["date"] = pd.to_datetime(df["date"], format="ISO8601", utc=True).dt.tz_convert("US/Eastern").dt.date
    return df


def impute_points(df):
    """Fill missing fantasy points with the player's season-to-date average,
    then missing projections with that week's fantasy points."""
    # order each player's games so the running average only uses earlier weeks
    df = df.sort_values(["player_id", "season", "week"]).reset_index(drop=True)
    season_avg = df.groupby(["player_id", "season"])["fantasy_points"].transform(lambda s: s.expanding().mean())
    df["fantasy_points"] = df["fantasy_points"].fillna(season_avg)
    df["projected_points"] = df["projected_points"].fillna(df["fantasy_points"])
    return df


def add_team_ranks(df):
    """Rank each team's passing and rushing yards per game using only earlier weeks (no future info)."""
    # 1. team totals per week (summed over that team's players)
    team_week = (
        df.groupby(["season", "team", "week"], as_index=False)
          .agg(pass_yds=("passingYards", "sum"), rush_yds=("rushingYards", "sum"))
    )
    team_week["played"] = 1

    # 2. full season x team x week grid, so bye weeks show up as 0 yards / 0 games
    keys = ["season", "team"]
    grid_idx = pd.MultiIndex.from_product(
        [team_week["season"].unique(), team_week["team"].unique(), range(1, int(df["week"].max()) + 1)],
        names=["season", "team", "week"],
    )
    grid = team_week.set_index(["season", "team", "week"]).reindex(grid_idx).fillna(0)

    # 3. running totals, shifted one week so each row only sees PRIOR games
    prior = grid.groupby(level=keys).cumsum().groupby(level=keys).shift(1)

    # 4. yards per game played (fair across bye weeks), then rank all teams within each week
    games = prior["played"].where(prior["played"] > 0)
    by_week = (prior[["pass_yds", "rush_yds"]].div(games, axis=0)).groupby(level=["season", "week"])
    ranks = pd.DataFrame({
        "team_pass_rank": by_week["pass_yds"].rank(ascending=False, method="min"),
        "team_rush_rank": by_week["rush_yds"].rank(ascending=False, method="min"),
    })

    # 5. attach to the player rows
    row_keys = pd.MultiIndex.from_frame(df[["season", "team", "week"]])
    for col in ranks:
        df[col] = ranks[col].reindex(row_keys).to_numpy()
    return df


def build_dataset(seasons=SEASONS, data_dir=DATA_DIR, refresh=False, save=True):
    """Run every step and return (and optionally save) the final table."""
    weekly, gamelogs = load_raw(seasons, data_dir, refresh)
    df = merge_points(gamelogs, weekly)
    df = add_weather(df, seasons)
    df = clean_columns(df)
    df = impute_points(df)
    df = add_team_ranks(df)
    if save:
        df.to_csv(data_dir / "df_final.csv")
        print(f"Saved {len(df)} rows to {data_dir / 'df_final.csv'}")
    return df


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build data/df_final.csv from ESPN and nflreadpy data.")
    parser.add_argument("seasons", nargs="*", type=int, help="season years, e.g. 2024 2025")
    parser.add_argument("--refresh", action="store_true", help="re-pull from ESPN instead of using the cache")
    args = parser.parse_args()
    build_dataset(sorted(set(args.seasons)) or SEASONS, refresh=args.refresh)
