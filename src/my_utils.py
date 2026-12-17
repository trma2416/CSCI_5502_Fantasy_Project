import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

def write_to_dict(df, name, data_path):
    '''Update dictionary csv files '''
    columns = df.columns.to_numpy()
    dict_ = pd.DataFrame(columns)
    try:
        dict_.to_csv(data_path/f"dicts/{name}_dictionary.csv")
    except Exception as e:
        print(f"failed to write dictionary with exception {e}")

def update_data(df, name, data_path):
    try:
        df.to_csv(data_path/f"{name}_final.csv")
    except Exception as e:
        print(f"failed to updata data: {e}")

def clean(X, y):
    m = y.notna() & np.isfinite(y)
    return X[m], y[m]


def get_data(x, irrelevant, target):
    x_train = x.loc[:, ~x.columns.isin(irrelevant)]
    y_train = x[target]

    x_train , y_train = clean(x_train, y_train)

    return x_train, y_train

# check results
def get_results(df, x_test, y_test, model) -> pd.DataFrame:
    test_results = df.loc[x_test.index].copy()
    test_results["model_prediction"] = model.predict(x_test)
    test_results["fantasy_points"] = y_test
    test_results["espn_projected"] = df["next_week_projected"]

    ## compute error statistics
    test_results["model_error"] = test_results["fantasy_points"] - test_results["model_prediction"]
    test_results["model_error_abs"] = test_results["model_error"].abs()
    test_results["espn_error"] = test_results["fantasy_points"] - test_results["espn_projected"]
    test_results["espn_error_abs"] = test_results["espn_error"].abs()

    cmp = test_results.dropna(subset=['espn_projected']).copy()

    cmp["winner"] = np.select([cmp["model_error_abs"] < cmp["espn_error_abs"],
                                cmp["model_error_abs"] > cmp["espn_error_abs"]],
                                ["Model", "espn"],
                                default="Tie"
    )
    for name, pred in [('Model', cmp['model_prediction']), ('ESPN', cmp['espn_projected'])]:
        print(f"{name}: MAE={mean_absolute_error(cmp['fantasy_points'], pred):.3f}  "
            f"RMSE={np.sqrt(mean_squared_error(cmp['fantasy_points'], pred)):.3f}  "
            f"R2={r2_score(cmp['fantasy_points'], pred):.3f}")
    return cmp


def model_input_features(df, drop_new_players=True):
    """Build next-week target and features for each player-game row.
    drop_new_players=False keeps players who only appear in 2026 (e.g. rookies), for prediction only."""
    df = df.drop(columns=["Unnamed: 0", "pro_team_id", "season_type"], errors="ignore")

    # order each player's games in time so shifts and running averages only look backward
    df = df.sort_values(["player_id", "season", "week"]).reset_index(drop=True)
    by_season = df.groupby(["player_id", "season"])
    by_career = df.groupby("player_id")

    # target and next game's context (grouped by season so week 18 doesn't pull next year's week 1)
    df["target_next_week_fantasy"] = by_season["fantasy_points"].shift(-1)
    df["next_week_projected"] = by_season["projected_points"].shift(-1)  # ESPN baseline only, not a feature
    for col in ["opponent", "atVs", "roof", "surface", "temp", "wind", "location"]:
        df[f"next_week_{col}"] = by_season[col].shift(-1)

    # career and season-to-date averages up to and including this week
    stats = [
        "fantasy_points", "receptions", "receivingTargets", "receivingYards",
        "receivingTouchdowns", "rushingAttempts", "rushingYards", "rushingTouchdowns",
        "completions", "passingAttempts", "passingYards", "passingTouchdowns",
        "interceptions", "fumblesLost",
    ]
    expanding_mean = lambda s: s.expanding().mean()
    for col in stats:
        df[f"{col}_cum_career_avg"] = by_career[col].transform(expanding_mean)
        df[f"{col}_season_avg"] = by_season[col].transform(expanding_mean)

    # last-3-game averages for usage stats
    for col in ["fantasy_points", "receivingTargets", "rushingAttempts", "passingAttempts"]:
        df[f"{col}_last3"] = by_season[col].transform(lambda s: s.rolling(3, min_periods=1).mean())

    # categoricals (cast on the full frame so train/val/test share the same categories)
    for col in ["player", "position", "next_week_opponent", "next_week_atVs",
                "next_week_surface", "next_week_roof", "next_week_location"]:
        df[col] = df[col].astype("category")

    # keep only players the model sees before 2026
    if not drop_new_players:
        return df
    seen_players = df.loc[df["season"] != 2026, "player"].unique()
    return df[df["player"].isin(seen_players)]

def split(d):
    train = d[(d['season'] == 2024) | ((d['season'] == 2025) & (d['week'] < 10))]
    val = d[(d['season'] == 2025) & (d['week'].between(10, 18))]
    test = d[(d['season'] == 2026) & (d['week'] < 11)]
    return train, val, test

TARGET = "target_next_week_fantasy"

# columns the model shouldn't see: ids, raw text, this week's results (leak the target), and the ESPN baseline
IRRELEVANT = [
    "player_id", "team", "opponent", "date", "eventId", "game_id", "gameday", "gametime",
    "stadium", "result", "score", "fantasy_points", TARGET, "espn", "_set", "season",
    "med_proj_pts", "projected_points", "atVs", "roof", "surface", "temp", "wind", "location",
    "opp_def_rank", "team_pass_rank", "team_rush_rank", "next_week_projected",
]

# redundant columns found in the MLR collinearity check, keeping one main stat per group
COLLINEAR_DROP = [
    # kicking: totalKickingPoints already sums these
    "fieldGoalsMade1_19", "fieldGoalAttempts1_19", "fieldGoalsMade20_29", "fieldGoalAttempts20_29",
    "fieldGoalsMade30_39", "fieldGoalAttempts30_39", "fieldGoalsMade40_49", "fieldGoalAttempts40_49",
    "fieldGoalsMade50", "fieldGoalAttempts50", "fieldGoalsMade", "fieldGoalAttempts",
    "extraPointsMade", "extraPointAttempts", "longFieldGoalMade", "fieldGoalsMadeYardsAverage",
    # passing: keep yards, touchdowns, interceptions
    "completions", "passingAttempts", "completionPct", "yardsPerPassAttempt", "longPassing", "QBRating", "adjQBR",
    "completions_season_avg", "passingAttempts_season_avg", "passingAttempts_last3",
    # receiving: targets track receptions
    "receptions", "receptions_season_avg", "yardsPerReception", "longReception",
    # rushing: per-carry and long runs track yards
    "yardsPerRushAttempt", "longRushing",
    # defensive / special teams stats offensive players barely record
    "fumblesForced", "kicksBlocked",
]

# features each per-position model uses: shared context plus only the stats that score for that position
# (player is left out: too few games per player within a position, so it overfits)
_shared = ["week", "fantasy_points_season_avg", "fantasy_points_last3", "next_week_opponent", "next_week_atVs",
           "next_week_roof", "next_week_surface", "next_week_temp", "next_week_wind", "next_week_location"]
_passing = ["passingYards", "passingTouchdowns", "interceptions", "sacks",
            "passingYards_season_avg", "passingTouchdowns_season_avg", "interceptions_season_avg"]
_rushing = ["rushingAttempts", "rushingYards", "rushingTouchdowns", "rushingAttempts_season_avg",
            "rushingYards_season_avg", "rushingTouchdowns_season_avg", "rushingAttempts_last3"]
_receiving = ["receivingTargets", "receivingYards", "receivingTouchdowns", "receivingTargets_season_avg",
              "receivingYards_season_avg", "receivingTouchdowns_season_avg", "receivingTargets_last3"]
_fumbles = ["fumbles", "fumblesLost", "fumblesLost_season_avg"]
POSITION_COLS = {
    "QB": _shared + _passing + _rushing + _fumbles,
    "RB": _shared + _rushing + _receiving + _fumbles,
    "WR": _shared + _receiving + _rushing + _fumbles,
    "TE": _shared + _receiving + _fumbles,
    "K":  _shared + ["fieldGoalPct", "totalKickingPoints"],
}


def prepare_model_data(df, drop_collinear=True):
    """Features, split, fill and drop steps shared by the MLR and XGBoost notebooks.
    Returns X_train, y_train, X_val, y_val, X_test, y_test."""
    df = model_input_features(df)
    train, val, test = split(df)
    X_train, y_train = get_data(train, IRRELEVANT, TARGET)
    X_val, y_val = get_data(val, IRRELEVANT, TARGET)
    X_test, y_test = get_data(test, IRRELEVANT, TARGET)

    # columns empty in training carry no signal; optionally drop the collinear ones too
    drop = X_train.columns[X_train.isna().all()].tolist() + (COLLINEAR_DROP if drop_collinear else [])
    drop += [c for c in X_train.columns if c.endswith("_cum_career_avg")] if drop_collinear else []

    # remaining numeric gaps are stats a position doesn't record (e.g. a WR's passing yards), so 0
    Xs = []
    for X in (X_train, X_val, X_test):
        X = X.drop(columns=drop, errors="ignore")
        num = X.select_dtypes("number").columns
        X[num] = X[num].fillna(0)
        Xs.append(X)
    return Xs[0], y_train, Xs[1], y_val, Xs[2], y_test


def paired_bootstrap_ci(y, pred_a, pred_b, groups, n_boot=5000, alpha=0.05, seed=12):
    """Confidence intervals and two-sided p-values for MAE(a) - MAE(b) and RMSE(a) - RMSE(b) on the same rows.
    Resamples whole groups (players) since a player's games are related to each other.
    Negative differences mean model a has lower error."""
    d = pd.DataFrame({"g": np.asarray(groups),
                      "abs_a": np.abs(np.asarray(y) - pred_a), "abs_b": np.abs(np.asarray(y) - pred_b)})
    d["sq_a"], d["sq_b"] = d["abs_a"] ** 2, d["abs_b"] ** 2

    # per-player totals, so each resample is just a weighted sum over players
    per = d.groupby("g").agg(n=("abs_a", "size"), abs_a=("abs_a", "sum"), abs_b=("abs_b", "sum"),
                             sq_a=("sq_a", "sum"), sq_b=("sq_b", "sum"))
    rng = np.random.default_rng(seed)
    # how many times each player is drawn in each resample
    counts = rng.multinomial(len(per), np.full(len(per), 1 / len(per)), size=n_boot)

    totals = {c: counts @ per[c].to_numpy() for c in per.columns}
    mae_diff = (totals["abs_a"] - totals["abs_b"]) / totals["n"]
    rmse_diff = np.sqrt(totals["sq_a"] / totals["n"]) - np.sqrt(totals["sq_b"] / totals["n"])

    # observed differences
    obs_mae = d["abs_a"].mean() - d["abs_b"].mean()
    obs_rmse = np.sqrt(d["sq_a"].mean()) - np.sqrt(d["sq_b"].mean())

    # two-sided test of H0: no difference in error. Shifting the bootstrap differences to center on 0
    # shows how often a gap this large shows up by chance alone
    p_value = lambda boot, obs: np.mean(np.abs(boot - obs) >= np.abs(obs))

    q = [100 * alpha / 2, 100 * (1 - alpha / 2)]
    out = pd.DataFrame({"difference": [obs_mae, obs_rmse],
                        "ci_low": [np.percentile(mae_diff, q[0]), np.percentile(rmse_diff, q[0])],
                        "ci_high": [np.percentile(mae_diff, q[1]), np.percentile(rmse_diff, q[1])],
                        "p_value": [p_value(mae_diff, obs_mae), p_value(rmse_diff, obs_rmse)]},
                       index=["MAE", "RMSE"])
    out["reject_H0"] = out["p_value"] < alpha
    return out
