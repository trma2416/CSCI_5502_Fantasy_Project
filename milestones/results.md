# Results

This section reports how the saved models perform on the held-out 2026 season, compares them with ESPN's projections and with simple baselines, and lists the figures and tables that support each claim. Unless noted, every number comes from `notebooks/analysis.ipynb`. Blocks 10–12 hold the matched test set and the overall comparison, and Block 13 holds the breakdowns, baselines, bootstrap intervals, paired t-tests and saved figures.

---

## 1. Evaluation Evidence

### 1.1 Test protocol

| Item | Value |
|---|---|
| Target | `target_next_week_fantasy`: the player's fantasy points in their next game played |
| Training data | 2024 + 2025 weeks 1–9 (validation: 2025 weeks 10–18, used for early stopping) |
| Final global model | Retrained on train + validation with 700 trees (`XGBOOST.ipynb`), saved as `models/xgb_global.json` |
| Cluster models | RB; QB + TE; WR + K. Same 97 features, trained only on their positions' rows (`XGBoost_cluster.ipynb`) |
| Test set | 2026, predicting weeks 2–10 |
| Matched rows | **3,028 player-games, 482 players** (WR 1,069; RB 720; TE 701; QB 304; K 234) |

All predictors are scored on exactly the same rows. Block 10 inner-joins the global and cluster rows on `(player_id, predicted week)`, keeps only rows with an ESPN projection, and asserts that the actual scores agree and that no key is duplicated. Block 11 reports zero prediction failures from unseen categories, so no rows were dropped.

Two naive baselines were added in Block 13. Both are known before kickoff and need no model:
- **Season average:** the player's season-to-date mean fantasy points (`fantasy_points_season_avg`).
- **Last-3 average:** the mean of the player's last three games (`fantasy_points_last3`).

### 1.2 Overall performance

**Table 1. Overall 2026 test performance (3,028 player-games; lower MAE/RMSE is better).**

| Predictor | MAE | RMSE | R² | Mean bias (pred − actual) |
|---|---|---|---|---|
| **ESPN projection** | **4.026** | **5.688** | **0.501** | +0.14 |
| Global XGBoost | 4.385 | 6.033 | 0.439 | +0.06 |
| Season average (naive) | 4.472 | 6.494 | 0.349 | −0.12 |
| Last-3 average (naive) | 4.598 | 6.699 | 0.308 | −0.06 |
| Cluster XGBoost (combined) | 4.640 | 6.250 | 0.397 | +0.05 |

- ESPN is the most accurate predictor on all three metrics.
- The global model is the best of our predictors. It is 0.36 points per game behind ESPN by MAE and explains 44% of the variance, compared with ESPN's 50%.
- The combined cluster models are the weakest by MAE, behind even the season-average baseline. Their RMSE and R² are better than both naive baselines, so they make fewer very large misses but more moderate ones.
- No predictor is meaningfully biased. Every mean error is within ±0.14 points.

### 1.3 Uncertainty in the comparisons

A single test season gives one number per predictor. To check whether the gaps are reliable, Block 13d runs a **paired bootstrap over players** (2,000 resamples of the 482 players, keeping each player's games together because they are correlated).

**Table 2. MAE differences with 95% bootstrap confidence intervals (positive = first predictor has higher error).**

| Comparison | MAE difference | 95% CI |
|---|---|---|
| Global XGBoost − ESPN | +0.359 | [+0.256, +0.462] |
| Cluster XGBoost − Global XGBoost | +0.255 | [+0.186, +0.326] |
| Global XGBoost − Season average | −0.087 | [−0.215, +0.045] |

- **ESPN beats the global model, and the global model beats the cluster models.** Both intervals exclude zero.
- **The global model's lead over the season average is not statistically reliable.** The interval includes zero. The model improves R² over the naive baseline (0.439 vs 0.349) and RMSE (6.03 vs 6.49), so it reduces large errors. On typical absolute error, however, it is not clearly better than the player's own season average.

Block 13d also runs **two-sided paired t-tests** on the same comparisons at a significance level of α = 0.05 (H₀: the mean difference in absolute error is 0). The game-level test pairs the two predictors' absolute errors on each of the 3,028 player-games, which treats games as independent. The player-level test pairs each player's MAE under the two predictors (482 pairs), which accounts for a player's games being correlated, as the bootstrap does.

We reject H₀ when |t| exceeds the two-sided critical value t<sub>α/2, n−1</sub>. That value is **1.961** at the game level (df = 3,027) and **1.965** at the player level (df = 481).

**Table 2b. Paired t-tests on absolute error (α = 0.05, two-sided).**

| Comparison | Game-level t | Game t<sub>crit</sub> | Game-level p | Player-level t | Player t<sub>crit</sub> | Player-level p | Reject H₀? |
|---|---|---|---|---|---|---|---|
| Global XGBoost − ESPN | 8.17 | ±1.961 | < 0.001 | 6.43 | ±1.965 | < 0.001 | Yes |
| Cluster XGBoost − Global XGBoost | 9.77 | ±1.961 | < 0.001 | 6.93 | ±1.965 | < 0.001 | Yes |
| Global XGBoost − Season average | −1.50 | ±1.961 | 0.135 | 0.81 | ±1.965 | 0.421 | No |

- For the first two comparisons, |t| is three to five times the critical value. For the season-average comparison, |t| is below the critical value at both levels.
- The t-tests agree with the bootstrap intervals. ESPN's lead over the global model and the global model's lead over the cluster models are significant at both levels (p < 0.001), so we reject H₀ for both.
- We fail to reject H₀ for the global model vs. the season average at either level (p = 0.135 and p = 0.421). The sign also flips between the two tests. Weighted by games, the model has slightly lower error, but averaged across players with each player counted equally, it has slightly higher error. This difference cannot be distinguished from zero.

### 1.4 Stability across weeks

**Figure 1.** `figures/results_mae_by_week.png`: MAE by predicted week for the global model, the cluster models and ESPN.

![MAE by week](../figures/results_mae_by_week.png)

**Table 3. MAE by predicted week, 2026.**

| Week | Games | ESPN | Global | Cluster | Season avg | Last-3 avg |
|---|---|---|---|---|---|---|
| 2 | 357 | **4.176** | 4.529 | 4.644 | 5.439 | 5.439 |
| 3 | 373 | **4.116** | 4.298 | 4.558 | 4.567 | 4.567 |
| 4 | 370 | **4.130** | 4.450 | 4.740 | 4.396 | 4.396 |
| 5 | 341 | **4.121** | 4.594 | 4.832 | 4.759 | 4.922 |
| 6 | 318 | **3.912** | 4.367 | 4.529 | 4.223 | 4.313 |
| 7 | 308 | **3.839** | 4.006 | 4.367 | 4.139 | 4.206 |
| 8 | 317 | **3.969** | 4.426 | 4.746 | 4.234 | 4.382 |
| 9 | 329 | **3.910** | 4.129 | 4.459 | 3.934 | 4.323 |
| 10 | 315 | **4.002** | 4.636 | 4.869 | 4.422 | 4.748 |

- ESPN has the lowest MAE in **every** week, and the global model beats the cluster models in **every** week. The ranking in Table 1 is therefore not caused by one unusual week.
- The global model's advantage over the season average is concentrated early in the season. In week 2 the season average is based on a single game, and the model is 0.91 points better. From week 4 on, the season average is better in five of seven weeks (4, 6, 8, 9 and 10). This matches the confidence interval in Table 2: the model's edge comes from the weeks where a player's 2026 history is short, and it fades as that history grows.

---

## 2. Model and Pattern Comparisons

### 2.1 Global vs. clustered XGBoost, by position

**Figure 2.** `figures/results_mae_by_position.png`: MAE by position for the global model, the cluster models and ESPN.

![MAE by position](../figures/results_mae_by_position.png)

**Table 4. MAE by position (2026 test set).**

| Position | Games | ESPN | Global | Cluster | Season avg | Last-3 avg |
|---|---|---|---|---|---|---|
| QB | 304 | **5.437** | 6.297 | 6.682 | 6.318 | 6.565 |
| RB | 720 | **3.991** | 4.324 | 4.499 | 4.339 | 4.398 |
| WR | 1,069 | **4.231** | 4.556 | 4.881 | 4.629 | 4.737 |
| TE | 701 | **3.225** | 3.544 | 3.841 | 3.688 | 3.854 |
| K | 234 | 3.766 | 3.827 | **3.715** | 4.118 | 4.258 |

**Table 5. R² by position.**

| Position | ESPN | Global | Cluster | Season avg | Last-3 avg |
|---|---|---|---|---|---|
| QB | **0.421** | 0.327 | 0.243 | 0.190 | 0.137 |
| RB | **0.526** | 0.444 | 0.429 | 0.402 | 0.377 |
| WR | **0.455** | 0.392 | 0.337 | 0.300 | 0.259 |
| TE | **0.410** | 0.363 | 0.312 | 0.209 | 0.127 |
| K | 0.004 | 0.015 | **0.036** | −0.220 | −0.326 |

- **The global model beats the cluster models at four of five positions** (QB, RB, WR, TE). The cluster models' only win is kicker, where the WR + K model has the lowest MAE of any predictor (3.715, slightly ahead of ESPN's 3.766). With 234 kicker games this is a small edge.
- **QB is the hardest position for our models.** The gap to ESPN is largest there (0.86 points for the global model), and the global model is no better than the QB's season average (6.297 vs 6.318).
- **Kicker scoring is essentially unpredictable for everyone.** No predictor explains more than 4% of the variance (Table 5), and both naive baselines have negative R², meaning they do worse than predicting the overall mean.

**Table 6. Head-to-head wins: share of player-games where the model was strictly closer than ESPN.**

| Position | Games | Global wins | Global win % | Cluster wins | Cluster win % |
|---|---|---|---|---|---|
| QB | 304 | 118 | 38.8% | 105 | 34.5% |
| RB | 720 | 291 | 40.4% | 302 | 41.9% |
| WR | 1,069 | 462 | 43.2% | 416 | 38.9% |
| TE | 701 | 278 | 39.7% | 259 | 36.9% |
| K | 234 | 120 | 51.3% | 125 | 53.4% |
| **All** | **3,028** | **1,269** | **41.9%** | **1,207** | **39.9%** |

Even though ESPN has the lower average error, our models are closer on about 4 in 10 player-games. Kicker is the only position where either model wins more often than ESPN. The cluster model also has a slightly higher win rate than the global model for RB, although its RB MAE is higher, so its RB wins are narrower and its losses larger.

**Selected learned model: Global XGBoost.** It has lower error than the clustered approach overall (Table 2, with a confidence interval that excludes zero), in every week (Table 3) and at four of five positions (Table 4). It is also simpler: one model and one feature pipeline instead of three models plus a routing table.

### 2.2 Comparison with the linear baseline

`MLR_baseline.ipynb` fits an ordinary least-squares regression on the same 97 features (one-hot encoded, missing values set to 0) and reaches **MAE = 4.561** on the 2026 test rows. This is worse than the global model (4.385) and close to the naive season average (4.472). It is not directly comparable to Table 1: it was scored on 3,099 test rows from `data/model_data/xtest_final.csv`, which include rows without an ESPN projection, rather than on the 3,028 matched rows.

### 2.3 Patterns found before modeling (`Modeling_data_prep.ipynb`)

These analyses use only the training split (2024 + 2025 weeks 1–9) of the same modeling frame and were used to choose the position groups for the cluster models.

**Cross-position co-scoring (team totals per game, R²).** QB–WR is the strongest pair (R² = 0.30), followed by QB–TE (0.06). Every other pair is at most 0.03. Teammates' scoring is linked through the passing game. RB and K scoring are almost unrelated to the other positions.

**Context vs. recent form for RBs (validation RMSE, 2025 weeks 10–18).**

| RB regression | Train R² | Adjusted R² | Validation RMSE |
|---|---|---|---|
| Predict the training mean | n/a | n/a | 8.10 |
| Next-game context only (opponent, home/away, roof, surface, temperature, wind, week) | 0.018 | 0.001 | 8.18 |
| Context + recent form (season, career and last-3 averages, recent workload) | 0.497 | 0.487 | 6.05 |

Next-game context alone does no better than predicting the mean, and adding the player's recent form cuts the error by about 25%. The same pattern appears in the tree models (Section 2.4).

**Position clusters (cosine similarity of standardized per-position MLR coefficients, average-linkage hierarchical clustering).**

| Group | Positions | Cosine similarity | Spearman rank agreement |
|---|---|---|---|
| 1 | QB, TE | 0.76 | 0.65 |
| 2 | WR, K | 0.52 | 0.21 (WR–QB is higher at 0.66) |
| 3 | RB | ≤ −0.02 with every other position | −0.07 to 0.16 |

The context-only regressions behind these clusters explain very little (R² ≤ 0.04 for every position), so the clusters compare weak, noisy effects. The test results agree with this caution. Grouping positions by context response did not help (Section 2.1). Because the global model already has `position` as a feature, it can learn position-specific patterns while still sharing data across positions.

> The saved PNGs `figures/Correlation_plot.png`, `figures/Corr_pregame_RB.png`, `figures/position_similarity_MLR.png` and `figures/position_similarity_clust.png` were produced by an earlier version of `Modeling_data_prep.ipynb` that used same-week targets and all seasons. The numbers above come from the current version. Uncomment the `savefig` lines in that notebook and re-run it to update the figures.

### 2.4 What the global model relies on

**Figure 3.** `figures/shap_top_features_global.png`: top 15 features by mean |SHAP| on 2026 rows (TreeSHAP, in fantasy points).

![SHAP global](../figures/shap_top_features_global.png)

| Rank | Feature | Mean \|SHAP\| (points) |
|---|---|---|
| 1 | `player` | 1.94 |
| 2 | `fantasy_points_season_avg` | 1.51 |
| 3 | `fantasy_points_last3` | 0.65 |
| 4 | `fantasy_points_cum_career_avg` | 0.40 |
| 5 | `next_week_opponent` | 0.38 |
| 6 | `next_week_location` | 0.18 |
| 7 | `receivingTargets_last3` | 0.14 |

The model mostly relies on **who the player is and how they have been scoring**. The first four features are player identity and three averages of past fantasy points. The opponent and game location are the only context features in the top 15. This matches the pre-modeling result that context alone explains almost nothing. It also explains why the model is only slightly better than the season-average baseline (Table 2): most of its information is a smoothed version of that same average. SHAP values describe what the model uses, not what causes scoring. `player` and `next_week_location` are high-cardinality categorical features, and part of their importance may come from memorizing player and venue averages.

`figures/shap_top_features_clustered.png` shows the same view for the three cluster models.

### 2.5 Where the models fail: boom and bust games

**Figure 4.** `figures/results_calibration.png`: mean actual points against mean prediction, by bins of predicted points.

![Calibration](../figures/results_calibration.png)

**Table 7. Calibration by predicted-points bin.**

| Predicted bin | Global: games | Global: mean pred | Global: mean actual | ESPN: games | ESPN: mean pred | ESPN: mean actual |
|---|---|---|---|---|---|---|
| < 5 | 1,168 | 2.28 | 2.13 | 1,211 | 1.60 | 1.84 |
| 5–10 | 994 | 7.48 | 7.43 | 873 | 7.70 | 7.45 |
| 10–15 | 549 | 12.17 | 12.43 | 510 | 12.21 | 11.67 |
| 15–20 | 261 | 17.20 | 16.73 | 345 | 17.10 | 16.32 |
| 20+ | 56 | 22.00 | 22.43 | 89 | 21.84 | 22.51 |

**Table 8. Spread of predictions and error in boom games.**

| | Std. dev. of predictions | Max prediction | MAE when actual ≥ 25 (123 games) | MAE when actual < 25 |
|---|---|---|---|---|
| Actual scores | 8.05 | 46.30 | n/a | n/a |
| ESPN | 6.03 | 27.00 | 13.85 | 3.61 |
| Global XGBoost | 5.32 | 26.96 | 15.18 | 3.93 |
| Cluster XGBoost | 4.60 | 24.51 | 16.83 | 4.12 |
| Season average | 6.88 | 38.24 | 14.04 | 4.07 |

- **Within each bin the model is well calibrated.** When it predicts 10–15 points, players score 12.4 on average. It is as well calibrated as ESPN.
- **The predictions are too narrow.** The global model's predictions have a standard deviation of 5.3 points against 8.1 for actual scores. It puts only 56 player-games in the 20+ bin, compared with ESPN's 89. The cluster models are narrower still (4.6).
- **Boom games drive the error.** The 123 games where a player scored 25 or more points (4% of rows) have an MAE of 15.2 for the global model. Every predictor misses these games badly, but ESPN and even the season average miss them by less.

This is the expected behavior of a squared-error model on a noisy, right-skewed target: shrinking toward the player's average minimizes average error but under-predicts big weeks. For start/sit decisions this is the most costly failure, because the boom weeks are the ones that win matchups.

**Player examples (Blocks 4–9).** These illustrate the pattern and are not evidence of which model is better (6–9 games each).

| Player | Position | Games | Global MAE | Cluster MAE | ESPN MAE | Note |
|---|---|---|---|---|---|---|
| Jahmyr Gibbs | RB | 8 | 10.403 | 10.857 | **9.807** | Scored 41.4, 37.7 and 44.2 in weeks 3, 5 and 10; both models predicted 16.7–22.1 every week |
| Patrick Mahomes | QB | 8 | **7.493** | 7.539 | 7.977 | Actual range 6.0–35.4; model predictions 15–20 |
| Justin Jefferson | WR | 7 | 5.168 | **4.804** | 6.942 | ESPN kept projecting about 18 while his output fell; the models adjusted faster |
| Travis Kelce | TE | 8 | **5.117** | 5.268 | 5.447 | Missed his 25.1-point week 2 |
| Brandon Aubrey | K | 9 | 3.973 | 3.976 | **3.676** | Actual range 1–17; model predictions about 7–11 |

---

## 3. Key Figures and Tables

| # | Item | File / location | What it shows |
|---|---|---|---|
| Table 1 | Overall performance | `analysis.ipynb` Blocks 12, 13a | ESPN > Global > naive baselines > Cluster on MAE |
| Tables 2, 2b | Bootstrap CIs and paired t-tests | `analysis.ipynb` Block 13d | Global–ESPN and Cluster–Global gaps are significant (\|t\| ≥ 6.4 > t<sub>crit</sub> ≈ 1.96, p < 0.001); Global–season-average gap is not (\|t\| ≤ 1.50, p ≥ 0.13) |
| Table 3 / Fig. 1 | MAE by week | `figures/results_mae_by_week.png`, Block 13c | Rankings hold in every week; model's edge over naive is early-season |
| Tables 4–6 / Fig. 2 | By-position MAE, R², win rates | `figures/results_mae_by_position.png`, Block 13b | Global beats Cluster except K; QB hardest; K unpredictable |
| Fig. 3 | Global SHAP importance | `figures/shap_top_features_global.png` | Player identity and past scoring dominate |
| Tables 7–8 / Fig. 4 | Calibration and spread | `figures/results_calibration.png`, Block 13e | Calibrated on average but compressed; boom games missed |
| Section 2.3 | Pre-modeling patterns | `Modeling_data_prep.ipynb` | Context explains little; recent form explains a lot; position clusters |
| Section 2.2 | Linear baseline | `MLR_baseline.ipynb` | MLR MAE 4.561, worse than Global XGBoost |
| — | Overall MAE bar chart and per-player plots | `analysis.ipynb` Blocks 6–12 (inline) | Player-level illustrations |

---

## 4. Summary and Limitations

**Summary.**
1. **ESPN remains the best predictor** (MAE 4.03 vs 4.39 for our best model). The gap is reliable (95% CI 0.26–0.46 points; paired t-test p < 0.001), and ESPN wins in every week and at every position except kicker.
2. **One global model is better than position-group models** (MAE gap 0.26, CI 0.19–0.33; paired t-test p < 0.001). Grouping positions by how they respond to game context did not help, consistent with the weak context effects found before modeling.
3. **Most of the model's skill comes from the player's own history.** It reduces large errors compared with the season-average baseline (R² 0.44 vs 0.35), but its MAE advantage over that baseline is not statistically significant (bootstrap CI includes 0; paired t-test p = 0.135 by game, 0.421 by player).
4. **The models under-predict boom games.** Predictions are calibrated on average but much narrower than actual scores, and the 4% of games with 25+ points have errors of about 15 points.

**Limitations.**
- **One test window.** Results come from one season segment (2026 weeks 2–10), one random seed and one hyperparameter setting. The bootstrap intervals cover sampling variability across players, not variability from retraining.
- **Players who did not play are excluded.** The target is the next game a player *appeared in*, so injuries and inactive weeks, where a manager who starts the player gets 0, never enter the evaluation. Real start/sit error would be higher for every predictor, and ESPN, which can see injury reports, would likely gain the most.
- **Rows depend on ESPN coverage.** Only player-games with an ESPN projection are scored, so players ESPN does not project are not represented.
- **Ranking quality was not measured.** Start/sit is a ranking decision within a position and week. MAE and R² measure point accuracy, and a ranking metric (for example Spearman correlation within position-week) was not computed.
