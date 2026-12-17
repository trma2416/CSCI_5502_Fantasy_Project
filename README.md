# CSCI 5502 Fantasy Football Prediction

## Introduction

Can we use machine learning to beat ESPN predictions and use these predictions to form a weekly lineup?

This project forecasts each NFL player's fantasy points for their next game. We pull three seasons of game stats, weekly fantasy points and ESPN projections (2024, 2025 and 2026), add weather and stadium info, and train linear regression and XGBoost models. The models are compared against ESPN's projections on the same games. The best model is then used to pick a starting lineup for the upcoming week.

## Project layout

```
data/        cached raw pulls (weekly.pkl, gamelogs.pkl) and the cleaned table df_final.csv
notebooks/   step-by-step cleaning, EDA, modeling and analysis
src/         extraction scripts, the one-line data pipeline, and shared helpers (my_utils.py)
models/      saved XGBoost models
figures/     saved plots
```

## 1. Set up the environment

The project was built with Python 3.14. From the repository root:

macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows (PowerShell)

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 2. Build the dataset

CSV files are not stored in the repository, so `data/df_final.csv` has to be built first. There are two ways to do it, and both give the same table.

Quick start (one command). Run from `src/`:

```bash
cd src
python3 data_pipeline.py            # seasons 2024, 2025, 2026 using the cached pulls in data/
python3 data_pipeline.py --refresh  # pull fresh data from ESPN instead of the cache
cd ..
```

On Windows, use `python` instead of `python3`. You can also list seasons, for example `python3 data_pipeline.py 2024 2025`, but the notebooks expect all three.

Step by step. Open `notebooks/data_cleaning.ipynb` and run every cell. It walks through the same steps with an explanation for each one.

What the cleaning does:

1. Loads weekly fantasy and projected points (`src/Extract_fantasy_points.py`) and per-game stat lines (`src/Extract_stats.py`). Both come from ESPN's public API, so no login is needed. Results are cached in `data/weekly.pkl` and `data/gamelogs.pkl`.
2. Merges the points onto each game by player, season and week. A player plays at most one game per week, so each week's points match exactly one game.
3. Adds stadium and weather info from `nflreadpy` schedules.
4. Cleans game info: domes are set to 70 degrees with no wind, missing outdoor weather uses that city's average, missing surfaces use the stadium's usual surface, and home/away labels and stadium city are added.
5. Fills missing fantasy points with the player's season average so far, and missing projections with that week's fantasy points.
6. Ranks each team's passing and rushing yards per game using only earlier weeks, so no future info leaks in.
7. Saves the result to `data/df_final.csv`, with one row per player per game.

## 3. Run the notebooks

Open the notebooks from the `notebooks/` folder (Jupyter and VS Code do this by default) and run them in this order:

1. `data_cleaning.ipynb` builds `df_final.csv` (skip it if you used the pipeline).
2. `EDA.ipynb` explores scoring and ESPN projection error.
3. `MLR_baseline.ipynb` fits the linear regression baseline, both one model for all positions and one per position.
4. `XGBOOST.ipynb` tunes and trains the XGBoost models, tests per-position models against one global model, and saves the models to `models/` and the data splits to `data/model_data/`.
5. `analysis.ipynb` compares the final global model with ESPN projections on the 2026 test games (MAE, RMSE, confidence intervals, boom/bust rates), checks both against our weekly lineup, and shows which features drive the model (SHAP).

All modeling notebooks use the same features and splits from `src/my_utils.py`:

- Train: all of 2024 and 2025 weeks 1 to 9
- Validation: 2025 weeks 10 to 18
- Test: 2026 weeks 1 to 10

## Notes

- For the season still being played (2026), the data keeps every played week plus the next unplayed week. That week has the opponent, home/away and weather but no stats yet, and it is the week the lineup is picked for.
- If you run the extraction while a week's games are still being played, set `UPCOMING_WEEK_OVERRIDE` in `src/Extract_stats.py` (for example `{2026: 14}`) to choose which week counts as upcoming.
- A fresh pull (`--refresh`) makes one request per player, so it takes a few minutes per season. ESPN updates the current season every week, so a fresh pull adds newer 2026 games and model results will shift slightly.
