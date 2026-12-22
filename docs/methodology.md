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
  - Forecast 2026: **$123,900** (95% PI: $123,591–$124,192; note that on 5 points in-sample residual PI is optimistic).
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
