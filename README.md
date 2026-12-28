# DataMind вЂ” US Data Scientists Labor Market, Real Wage & AI Exposure Analytics

рџ”— **Live Demo:** https://datamind-analytics.streamlit.app

An end-to-end, reproducible analytics platform that combines open US labor data (BLS OEWS, BLS CPI-U) and O*NET task data into a normalized Star Schema (SQLite), runs advanced SQL analytics, walk-forward forecasts and an experimental AI Task Exposure analysis, and exposes an interactive 6-tab Streamlit dashboard deployed on Streamlit Community Cloud.

## Business Value / USP
Most salary comparisons stop at nominal figures. **DataMind adjusts wages for inflation (base 2025 USD), documents BLS classification breaks (SOC crosswalk), explicitly tracks suppressed values, separates nominal forecasting from real wage history, and evaluates which Data Scientist tasks are potentially exposed to AI using a transparent rule-based baseline with sensitivity analysis.**

Key insights (2025, real 2025 USD):
- **Real wage plateau (2021вЂ“2025):** nominal employment-weighted proxy rose from ~$104k (2021) to $120,395 (2025), but after CPI adjustment real wages stayed roughly flat (~$119kвЂ“$124k) вЂ” nominal growth mostly matched inflation.
- **Top states (2025 real median):** Washington **$163,350** (+35.7% vs national proxy), California $141,590 (+17.6%), Maryland $136,370 (+13.3%), New Jersey $135,280 (+12.4%), Massachusetts $131,750 (+9.4%).
- **National proxy 2025:** **$120,395** (employment-weighted across published state medians; proxy, not official BLS US total).
- **ETS 2026 forecast (nominal proxy):** **$123,900** (95% PI **$118.4k–$129.4k**; walk-forward RMSE-based with t-multiplier, t_crit=3.18, df≈3), walk-forward WAPE **1.40%** vs Naive **3.23%**.
- **Peer AI Exposure Benchmark (v2.1):** using the same rule-based scoring across 11 tech/quant occupations, Data Scientists rank **2/11** by mean base exposure (**0.436**), behind only Statisticians (0.510) and ahead of Operations Research Analysts (0.425), Information Security Analysts (0.423) and Software Developers (0.363). Lowest exposure: Actuaries (0.208) and Web/Digital Interface Designers (0.216).
- **AI Task Exposure (O*NET, 54 tasks for 15-2051):** mean base exposure **0.44**; 15 high-exposure tasks (base в‰Ґ 0.60), 15 medium, 24 low. Top exposed tasks: data analysis/manipulation, model comparison/validation, data cleaning; least exposed: customer/stakeholder communication, cross-functional coordination. *Experimental proxy, not a prediction of job disappearance.*
- **Test-Retest Reliability (v2.7):** human intra-rater reliability of AI exposure judgment on 30 O*NET tasks: Spearman ρ = 0.326 (p = 0.079), ICC(2,1) = 0.145 — poor reliability. This supports our design choice of a deterministic rule-based lexical baseline (reproducible by construction) over subjective human annotation.
- **Education Context (v2.2):** Pearson correlation between state-level Bachelor's+ share (Census ACS 2023) and Data Scientists' 2025 real median wage is **0.661** (Master's+ share: **0.574**); n=49 states. Highest Bachelor's+ shares: DC (0.636), MA (0.466), CO (0.447) — see the Education Context tab in the live demo.
- **Engineering Occupations Benchmark (v2.5):** using the same rule-based scoring across 22 engineering occupations (884 O*NET tasks), all 22 fall below Data Scientists (0.436). Top: Aerospace Engineers 0.429, Computer Hardware Engineers 0.350; Civil Engineers 0.291 (rank 6/22); lowest: Agricultural Engineers 0.129. Central for infrastructure use cases (Civil).
- **Test-Retest Reliability (v2.7):** human intra-rater reliability on 30 O*NET Data Scientist tasks: Spearman ρ = **0.326** (p = 0.079), ICC(2,1) = **0.145** — poor reliability. This supports our design choice of a deterministic rule-based lexical baseline (reproducible by construction) over subjective human annotation.

## 📸 Screenshots

### Trend & Overview — Real vs Nominal wage (2021–2025)
![Trend and Overview](docs/figures/01_trend.png)

### State Comparison — Top 20 states by real median wage (2025)
![State Comparison](docs/figures/02_state_comparison.png)

### SQL Analytics — Market structure: Employment vs Real Median wage
![SQL Analytics Scatter](docs/figures/03_sql_scatter.png)

### Forecast & ML — ETS 2026 forecast with 95% prediction interval
![Forecast and ML](docs/figures/04_forecast_band.png)

### AI Task Exposure — Peer Professions Benchmark (Data Scientists rank 2/11)
![AI Task Exposure Peer Benchmark](docs/figures/05_ai_exposure.png)

### Education Context — Bachelor's+ share vs Real Median wage (r = 0.661)
![Education Context](docs/figures/06_education.png)

---

## Architecture
See [docs/architecture_diagram.md](docs/architecture_diagram.md) for the Mermaid data flow diagram.

Pipeline:
1. `ingestion/fetch_cpi.py` вЂ” downloads CPI-U (`CUUR0000SA0`) via BLS API v2.
2. `ingestion/clean_data.py` вЂ” parses 2019вЂ“2025 OEWS State XLSX, handles header/case differences, maps 2019вЂ“2020 `15-2098` в†’ canonical `15-2051` (`broader_proxy`), computes real wages (2025 base), records SHA256.
3. `ingestion/parse_onet.py` вЂ” parses O*NET Task Statements for Data Scientists (`15-2051`, 54 tasks: 51 Core, 3 Supplemental).
4. `machine_learning/ai_exposure.py` вЂ” rule-based lexical baseline (digital, routine, cognitive, human dimensions) + Sensitivity Analysis (`exposure_low/base/high`).
4b. `ingestion/parse_onet_peers.py` + `machine_learning/ai_exposure_peers.py` — peer-profession AI exposure benchmark across 11 tech/quant occupations (Data Scientists rank 2/11, mean base 0.436).
5. `machine_learning/reliability.py` вЂ” generates 30-task manual review sample and computes Test-Retest Reliability (Spearman ПЃ, approx ICC).
5b. `ingestion/fetch_census_education.py` — Census ACS 5-year 2023 table B15003 (51 jurisdictions, Bachelor's+/Master's+ share); stored in `fact_education`.
6. `ingestion/load_to_db.py` вЂ” idempotent UPSERT into SQLite Star Schema (`dim_*`, `fact_salary` long format, `fact_employment`, `fact_cpi`, `occupation_crosswalk` SCD Type 2, `onet_task`, `data_lineage`) and creates `v_real_salary_by_state`.
7. `database/run_queries.py` вЂ” executes analytical SQL in `database/queries/` (Window Functions: rank dynamics, rolling averages, mean-median gap, DQ report, national proxy, crosswalk trend).
8. `machine_learning/preprocessing.py` в†’ `forecast_ets.py` + `panel_ridge.py` вЂ” builds national proxy and state panel with lags; chronological walk-forward validation.
9. `application/app.py` вЂ” Streamlit dashboard with 6 tabs: Trend & Overview, State Comparison, SQL Analytics, Forecast & ML, AI Task Exposure, Data Quality. Includes automatic cloud bootstrap (`ensure_db`) and cache invalidation via DB signature.

## Methodology
See [docs/methodology.md](docs/methodology.md).

## Tech Stack
Python 3.12+ (local 3.14 / Streamlit Cloud 3.12), pandas, requests, python-dotenv, openpyxl, SQLite, statsmodels, scikit-learn, scipy, Streamlit, pytest.

## Quick Start (local Windows)
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # add your BLS_API_KEY
# Download OEWS State XLSX files 2019-2025 into data/raw/ as state_MYYYY_dl.xlsx
# Download O*NET Task Statements.xlsx into data/raw/onet/
python ingestion\fetch_cpi.py
python ingestion\clean_data.py
python ingestion\parse_onet.py
python machine_learning\ai_exposure.py
python ingestion\parse_onet_peers.py
python machine_learning\ai_exposure_peers.py
python machine_learning\reliability.py
python ingestion\fetch_census_education.py
python ingestion\load_to_db.py
python database\run_queries.py
python machine_learning\preprocessing.py
python machine_learning\forecast_ets.py
python machine_learning\panel_ridge.py
python -m pytest -v
streamlit run application\app.py