# CSCI 5502 Fantasy Football Prediction

This README covers how to set up the project and rebuild the modeling dataset, `data/df_main_final.csv`, from scratch. One script, `src/data_pipeline.py`, pulls the raw data from ESPN, cleans it, and merges every season into that file.

> **A note on commands:** The examples below use `python3`, which works on macOS and Linux. **On Windows, use `python` or `py`.** Where other parts of a command differ by operating system, each version is shown separately. Forward slashes in paths (for example `src/data_pipeline.py`) work in Windows PowerShell and Command Prompt too.

## 1. Environment setup

The project was developed with Python 3.14. From the repository root, create and activate a virtual environment.

**macOS / Linux (bash, zsh)**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows (PowerShell)**

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

> If PowerShell blocks the activation script, first run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

**Windows (Command Prompt)**

```bat
py -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
```

After the environment is activated, `python` points to the venv's interpreter on every OS.

Packages the data steps rely on: `requests`, `pandas`, `numpy`, and `nflreadpy` (weather and stadium data). The modeling notebooks also need `xgboost`, `scikit-learn`, `statsmodels`, `matplotlib` and `seaborn`.

## 2. Build the dataset with `data_pipeline.py`

`src/data_pipeline.py` runs the whole data build in one command. For each season it:

1. **Extracts player game logs and season summaries** (`Extract_stats.py`), including the opponent defense rank.
2. **Extracts weekly fantasy points and ESPN projections** (`Extract_fantasy_points.py`).
3. **Cleans and builds features** (`clean_data()`, described in section 3).
4. **Merges all seasons** into `data/df_main_final.csv` and writes its column list to `data/dicts/df_main_dictionary.csv`.
5. **Deletes the intermediate raw files** (`player_weeks_*`, `player_gamelogs_*`, `player_summary_*`), so only the merged file is left.

The data comes from ESPN's public API endpoints, so no login or league ID is needed.

> **Run it from inside `src/`.** All the scripts read and write `../data`, relative to the current directory, so running them from anywhere else puts the files in the wrong place.

**macOS / Linux**

```bash
cd src
python3 data_pipeline.py
cd ..
```

**Windows (PowerShell or Command Prompt)**

```powershell
cd src
python data_pipeline.py
cd ..
```

With no arguments it builds the seasons used in the project, `2024 2025 2026`. These are the seasons the notebooks expect: they train on 2024 and 2025 and test on 2026.

### Choosing seasons

`data_pipeline.py` accepts the options below. The arguments are the same on every OS; only `python3` vs `python` changes.

| Command (macOS / Linux) | Command (Windows) | Seasons built |
|---|---|---|
| `python3 data_pipeline.py` | `python data_pipeline.py` | Default: 2024, 2025, 2026 |
| `python3 data_pipeline.py 2024 2026` | `python data_pipeline.py 2024 2026` | The listed seasons |
| `python3 data_pipeline.py --season 2025` | `python data_pipeline.py --season 2025` | One season (flag can repeat) |
| `python3 data_pipeline.py --start 2020 --end 2023` | `python data_pipeline.py --start 2020 --end 2023` | Inclusive range |
| `python3 data_pipeline.py -h` | `python data_pipeline.py -h` | Show help |

`df_main_final.csv` only contains the seasons from the latest run, and each run overwrites it. To reproduce the project's results, always build all three seasons together.

### Notes on in-progress seasons

- **Weeks kept:** for a season still being played (2026), the extract keeps every played week plus the **next** unplayed week. That week has opponent, home/away and projection data but no actual stats yet, and the notebooks use it to predict the upcoming week. A finished season keeps weeks 1–18.
- **Running mid-week:** if games for a week are still in progress, set `UPCOMING_WEEK_OVERRIDE` at the top of `src/Extract_stats.py` (for example `{2026: 10}`) to choose which week counts as upcoming. Turn off upcoming rows entirely with `ADD_UPCOMING_WEEK = False`.
- **Runtime:** `Extract_stats.py` makes one request per player (8 concurrent workers, with retries), so the pipeline takes a few minutes per season.
- **Results will change:** ESPN updates the current season every week, so a fresh build includes more 2026 games than the committed data. The model metrics in the notebooks will move a little after you rebuild and retrain.

## 3. What the cleaning step does

`clean_data()` in `src/data_pipeline.py` reads the three raw files for each season and:

1. Filters weekly projections to players in the summary, and fills missing projected points with the player's median projection.
2. Merges game logs with weekly fantasy points and projections.
3. Joins game weather and stadium info from `nflreadpy` schedules (on the ESPN event ID):
   - domes and closed roofs are set to 70°F with no wind
   - missing outdoor wind is filled with the mean outdoor wind
4. Maps `@`/`vs` to `away`/`home` and adds the stadium's city as `location`.
5. Adds `team_pass_rank` and `team_rush_rank`. These use **prior weeks only**, so there is no leakage.
6. Concatenates the seasons and writes `data/df_main_final.csv`.

### Running the steps separately

To re-clean without downloading again, keep the raw files and call `clean_data` yourself. The raw files are deleted at the end of a full `data_pipeline.py` run, so first run the two extract scripts on their own, from `src/`. They accept the same season options as `data_pipeline.py`.

**macOS / Linux**

```bash
cd src
python3 Extract_stats.py
python3 Extract_fantasy_points.py
python3 -c "from data_pipeline import clean_data; clean_data([2024, 2025, 2026])"
cd ..
```

**Windows (PowerShell or Command Prompt)**

```powershell
cd src
python Extract_stats.py
python Extract_fantasy_points.py
python -c "from data_pipeline import clean_data; clean_data([2024, 2025, 2026])"
cd ..
```

| `clean_data` argument | Meaning |
|---|---|
| `seasons` | An int or a list of ints, e.g. `2025` or `[2024, 2025, 2026]` |
| `data_dir` | Folder holding the raw files (default `../data`, relative to the current directory) |
| `write` | `True` (default) writes `df_main_final.csv` and its dictionary; `False` only returns the DataFrame |

It returns the merged DataFrame for all requested seasons.

## 4. Output

After a full run, `data/` contains:

```
data/
├── df_main_final.csv           # all seasons, one row per player per game
└── dicts/
    ├── df_main_dictionary.csv               # column list of df_main_final.csv
    ├── player_logs_{SEASON}_dictionary.csv  # column list of the raw game logs
    └── player_sum_{SEASON}_dictionary.csv   # column list of the raw summaries
```

`df_main_final.csv` is the file every analysis and modeling notebook loads.

## 5. Reproduce the models

The notebooks in `notebooks/` read `../data/df_main_final.csv`, so open them from that folder (Jupyter and VS Code do this by default). The modeling notebooks share one feature-building step, `model_input_features()` in `src/utils.py`. It creates the next-week target and context, the career, season and last-3-game averages, and the categorical columns, and it removes players who only appear in 2026.

Run them in this order:

1. `XGBOOST.ipynb`: trains the global model and saves `models/xgb_global.json` and the train/validation/test splits in `data/model_data/`.
2. `XGBoost_cluster.ipynb`: trains the RB, QB + TE and WR + K models and saves them to `models/`.
3. `MLR_baseline.ipynb`: the linear regression baseline. It reads the splits saved by `XGBOOST.ipynb`, so run that notebook first.
4. `analysis.ipynb` and `test_global.ipynb`: load the saved models, compare them with ESPN projections, and predict upcoming weeks.

## Quick start

Run these from the repository root.

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd src
python3 data_pipeline.py
cd ..
```

**Windows (PowerShell)**

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd src
python data_pipeline.py
cd ..
```

**Windows (Command Prompt)**

```bat
py -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
cd src
python data_pipeline.py
cd ..
```

Then run the notebooks as described in section 5.
