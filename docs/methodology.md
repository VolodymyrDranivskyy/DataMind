# DataMind Methodology & Key Decisions

## 1. Scope & Grain
- Occupation: **Data Scientists (SOC 15-2051)** at US state level (50 states + DC, `AREA_TYPE = 2`).
- Grain of `fact_salary`: `(occupation_id, geography_id, date_id, source_id, measure)`.
- Long format for salaries: `a_median`, `a_mean`, `a_pct10`, `a_pct25`, `a_pct75`, `a_pct90` stored as rows with explicit `value_status`.

## 2. BLS OEWS Methodological Break (Crosswalk / SCD Type 2)
- **2019–2020:** BLS published Data Scientists under the broader code **`15-2098`** (*Data Scientists and Mathematical Science Occupations, All Other*).
- **2021–2025:** dedicated code **`15-2051`** (*Data Scientists*).
- We do **not** naively concatenate different categories. Instead:
  - Canonical occupation is `15-2051` in `dim_occupation`.
  - `occupation_crosswalk` stores SCD Type 2 validity (`valid_from`, `valid_to`) with `mapping_method` (`broader_proxy` for 2019–2020, `exact` for 2021–2025) and `mapping_confidence` (0.6 vs 1.0).
  - `v_real_salary_by_state` uses a **temporal join**: `fs.date_id BETWEEN oc.valid_from AND COALESCE(oc.valid_to, 9999)`.
  - Streamlit UI has a toggle to exclude 2019–2020 for clean `exact`-only comparisons.

## 3. Real vs Nominal Wages
- Real wages are computed ex-post:
  \[
  \text{RealSalary}_t = \text{NominalSalary}_t \times \frac{\text{CPI}_{2025}}{\text{CPI}_t}
  \]
- CPI series: `CUUR0000SA0` (CPI-U, All items, U.S. city average, annual average `M13`).
- **Forecasting rule:** we forecast **nominal** wages only. Forecasting real wages would require forecasting future CPI, creating cascading forecast error.

## 4. Suppressed and Top-Coded Values
- `**` / `*` / `N/A` → stored as `estimate = NULL`, `value_status = 'suppressed'`.
- `#` → stored as `estimate = NULL`, `value_status = 'top_coded'` (none present in Data Scientists series).
- We never impute `0` or mean silently. Data Quality tab and SQL queries show suppressed share (~2% in years with hidden state blocks).

## 5. Idempotency & Lineage
- Every raw file has a SHA256 recorded in `dim_source.file_sha256` and staging metadata.
- All loads use `INSERT ... ON CONFLICT (...) DO UPDATE` (UPSERT), so re-running ETL is idempotent.
- `data_lineage` records transformation runs.

## 6. SQL Analytics
- `database/queries/` contains Window Function analyses:
  - `01_rank_dynamics.sql`: `RANK() OVER (PARTITION BY year)` + `LAG(rnk) OVER (PARTITION BY state_code ORDER BY year)`.
  - `02_rolling_employment.sql`: `AVG() OVER (... ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)` and `COUNT()` frame check.
  - `03_mean_median_gap.sql`: pivot via `MAX(CASE WHEN measure=... END)`; right-skew indicator.
  - `04_data_quality_report.sql`: conditional aggregation `SUM(CASE WHEN value_status='suppressed' THEN 1 ELSE 0 END)`.
  - `05_state_vs_national.sql`: employment-weighted national proxy via window `SUM(...) OVER (PARTITION BY year)` + `NULLIF`.
  - `06_trend_with_crosswalk.sql`: shows comparability flags across 2019–2025.

## 7. ML & Forecasting
- **Why not ARIMA:** only 5 exact annual points (2021–2025); ARIMA is unstable and ADF test underpowered.
- **National proxy model:** Damped Holt / Exponential Smoothing (no seasonality) with chronological walk-forward validation (train expanding window).
  - ETS WAPE (exact): **1.40%** vs Naive WAPE: **3.23%**.
- Forecast 2026: **$123,900** (95% PI: **$118.4k–$129.4k**; walk-forward RMSE-based with t-multiplier, t_crit=3.18, df≈3; in-sample residual PI ($600 wide) rejected as artificially narrow on 5 points).
- **Panel model:** Ridge regression on `year + OneHot(state_code) + lag_nominal + lag_employment`, walk-forward across states.
  - State-level WAPE is higher (~7.47% Ridge vs 7.00% Naive) due to idiosyncratic state shocks (e.g., WA jump in 2024) and small-sample volatility; aggregation smooths these.
- **Leakage controls:** chronological splits only; lags use prior years only; no future CPI in nominal forecast.

## 8. Tests
- `tests/test_datamind.py` (pytest): unit tests for status parsing and real wage formula; integration tests for staging crosswalk flags, DB constraints, grain uniqueness, temporal join, and ML artifact sanity.
## 9. O*NET AI Task Exposure (Experimental Proxy)

- Source: O*NET Task Statements for 15-2051 (54 tasks: 51 Core, 3 Supplemental).
- Unit of analysis: task (not occupation).
- Dimensions: digital, routine, cognitive, human (rule-based lexical baseline).
- Sensitivity Analysis (3 weight scenarios):
  - Optimistic (high exposure): digital 0.50, routine 0.25, cognitive 0.30, human -0.10
  - Base: digital 0.40, routine 0.20, cognitive 0.30, human -0.20
  - Pessimistic (low exposure): digital 0.25, routine 0.15, cognitive 0.20, human -0.35
- Scaling x1.25, clipped to [0, 1].
- Results: mean base exposure 0.436; categories low=24, medium=15, high=15.
- Test-Retest Reliability: machine_learning/reliability.py (30-task sample, Spearman rho + approx ICC(2,1)).
- Disclaimer: experimental proxy inspired by Felten et al. (2021) / Eloundou et al. (2023); not a prediction of job disappearance.

## 10. Peer Professions AI Exposure Benchmark (v2.1)

- Source: same O*NET Task Statements file, extended to 11 peer tech/quant SOC codes.
- Ranked by mean base exposure (highest first):
  1. Statisticians (15-2041) — 0.510 (44 tasks)
  2. Data Scientists (15-2051) — 0.436 (54 tasks)
  3. Operations Research Analysts (15-2031) — 0.425 (17)
  4. Information Security Analysts (15-1212) — 0.423 (11)
  5. Software QA Analysts and Testers (15-1253) — 0.389 (30)
  6. Mathematicians (15-2021) — 0.383 (12)
  7. Software Developers (15-1252) — 0.363 (17)
  8. Computer Systems Analysts (15-1211) — 0.338 (39)
  9. Computer and Information Research Scientists (15-1221) — 0.335 (15)
  10. Web and Digital Interface Designers (15-1255) — 0.216 (54)
  11. Actuaries (15-2011) — 0.208 (15)
- Same rule-based scoring (digital/routine/cognitive/human + 3-scenario sensitivity) applied per task.
- Composite primary key task_uid = occ_code:task_id for global uniqueness.
- Stored in SQLite table onet_task_peers; shown in Streamlit AI Task Exposure tab as bar chart + ranked table.

- Results: n=49 states (1 state suppressed in 2025 BLS OEWS); Pearson r = 0.661 (Bachelor's+ share vs real median 2025), r = 0.574 (Master's+ share vs real median 2025).
- Caveat: correlation is associational, not causal (Data Scientists are themselves part of the educated population; agglomeration effects).

## 11. Census Education Context (v2.2)

- Source: Census ACS 5-year 2023, table B15003 (Educational Attainment for the Population 25+).
- Variables: B15003_001E (total 25+), B15003_022E (Bachelor's), B15003_023E (Master's), B15003_024E (Professional), B15003_025E (Doctorate).
- Metrics per state: bachelor_share, master_plus_share, bachelor_plus_share, total_pop_25plus.
- Stored in SQLite table fact_education (geography_id, date_id) with idempotent UPSERT.
- Streamlit Education Context tab shows Pearson correlation (Bachelor's+ share vs 2025 real median wage) and scatter plot.
- Results: n=49 states (1 state suppressed in 2025 BLS OEWS); Pearson r = 0.661 (Bachelor's+ share vs real median 2025), r = 0.574 (Master's+ share vs real median 2025).
- Caveat: correlation is associational, not causal (Data Scientists are themselves part of the educated population; agglomeration effects).

## 12. Test-Retest Reliability of AI Exposure Judgment (v2.7)

- **Method:** solo-researcher intra-rater reliability via repeated measurement (alternative to Cohen's Kappa for single annotator).
- **Sample:** 30 O*NET Data Scientist tasks (random seed=42).
- **Procedure:** `rater_round1` marked on day 0; `rater_round2` marked after 7-day interval without seeing round1 or `exposure_base`.
- **Metrics:** Spearman rank correlation and ICC(2,1).
- **Results:** Spearman ρ = **0.326** (p = 0.079), ICC(2,1) = **0.145** — **poor** reliability per Koo & Li (2016).
- **Interpretation:** Human subjective judgment of AI task exposure shows weak intra-rater reliability — the same annotator gives substantially different scores after 7 days. This result supports using a **deterministic rule-based lexical baseline** (reproducible by construction: same input → same output) rather than subjective human annotation for the exposure scoring.
- **Implication for future work:** (1) anchored rubric with explicit examples per score level; (2) inter-rater reliability with 2+ annotators; (3) combining rule-based + LLM-assisted annotation.

## 13. Engineering Occupations AI Exposure Benchmark (v2.5)

- Source: same O*NET Task Statements file, extended to 22 engineering SOC codes (18 professional engineers + 4 engineering technician categories).
- Total engineering tasks: 884.
- Ranked by mean base exposure (highest first): Aerospace 0.429, Computer Hardware 0.350, Chemical 0.314, Nuclear 0.310, Electrical 0.293, Civil 0.291 (70 tasks, rank 6/22), Bioengineers 0.290, Electronics 0.284, Engineers All Other 0.274, Mechanical 0.266, ..., Marine 0.229, Health & Safety 0.204, Materials 0.196, Engineering Technicians All Other 0.173, Environmental 0.154, Agricultural 0.129.
- All 22 engineering occupations fall below Data Scientists (0.436).
- Same rule-based scoring as ai_exposure.py: 4 dimensions (digital/routine/cognitive/human) + 3-scenario sensitivity analysis.
- Stored in SQLite table onet_task_engineering; shown in Streamlit AI Task Exposure tab with a dashed red reference line at Data Scientists 0.436.
- Student guide: docs/adding_new_occupation.md.

## 14. Compare States & Compare Professions (v2.6–v2.8)

- **Compare States (v2.6):** two side-by-side states — Real Median, Real Mean, Employment, YoY change (first → last year), CSV export. Data: `v_real_salary_by_state` VIEW.
- **Compare Professions (v2.8):** three side-by-side professions — employment-weighted national proxy, Real Median trajectory 2021–2025, AI Task Exposure mean base, CSV export.
- **Scope:** 62 occupations — 11 tech/quant + 22 engineering + 29 popular (healthcare, education, business, legal, trades, sales, admin, food).
- **Category filter:** 10 categories by SOC major group prefix (`15-` Tech & Quant, `17-` Engineering, `29-` Healthcare, `25-` Education, `13-`/`11-` Business & Finance, `23-` Legal, `33-` Protective Service, `47-` Construction & Trades, `41-` Sales, `43-` Office & Admin, `35-` Food Service).
- **Salary data:** `v_salary_by_occupation` VIEW — no crosswalk (2021–2025 exact period, SOC 2018 stable for all 62 professions).
- **AI exposure:** union of `onet_task_peers` (11) + `onet_task_engineering` (22) + `onet_task_popular` (29) via `UNION ALL`.


## 15. PDF Report (v2.7)

- **Generator:** ReportLab Platypus (`reporting/pdf_report.py`) — 7-page PDF: cover, executive summary (KPI table + key insights), market overview, forecast + AI exposure + education charts, methodology (8 sections), sources.
- **Charts:** Matplotlib (`reporting/charts.py`, `Agg` backend, 180 DPI):
  - Trend — Real vs Nominal + Peak real wage annotation
  - State comparison — horizontal barh Top-15
  - Forecast — ETS 2026 with 95% PI band
  - AI Exposure — two-panel: Peer (11) + Engineering (22), dashed red reference at DS 0.436
  - Education — scatter + linear regression line (r = 0.661)
- **Font:** DejaVuSans via `matplotlib` bundle — full Unicode (`≠`, `→`, `×`, `≈`). Default Helvetica would drop those glyphs.
- **Streamlit integration:** sidebar `📄 Download PDF Report` — selectbox (state) → `Generate PDF Report` button → `@st.cache_data` on bytes → `st.download_button`.
- **Why Matplotlib for PDF (not Altair):** Altair → PNG requires `vl-convert` (unstable on Windows); Matplotlib is already in stack, `Agg` backend has no GUI dependencies.
- **CLI entry:** `python reporting/pdf_report.py --output report.pdf --state "Washington"`.




## 16. Limitations & Research Validation

Full consolidated limitations: `docs/limitations.md`. Summary:

- **AI Task Exposure (experimental proxy):** rule-based lexical baseline; Test-Retest Reliability ρ=0.326, ICC(2,1)=0.145 — poor per Koo & Li. Supports deterministic rule-based baseline over subjective human annotation.
- **Forecasting (5-year series):** Damped Holt ETS chosen over ARIMA (would overfit 5 points); walk-forward validation folds 2024–2025; WAPE 1.40% vs Naive 3.23%; 95% PI = $118.4k–$129.4k (walk-forward RMSE-based with t_crit=3.18, df≈3; in-sample residual PI rejected as artificially narrow).
- **Correlation vs causation:** Education r=0.661 is associational, not causal.
- **Data limitations:** suppressed values (never imputed); SOC crosswalk (15-2098 → 15-2051 for 2019–2020); 49 vs 51 states in 2025; national proxy is employment-weighted across state medians.
- **What we would do next:** anchored rubric, inter-rater reliability (2+ annotators), LLM-assisted annotation, BLS Employment Projections (Sprint 5.1–5.4), Metro + USAspending (v3.0).