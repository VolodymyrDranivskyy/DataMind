# DataMind — US Data Scientists Labor Market & Real Wage Analytics

🔗 **Live Demo:** [datamind.streamlit.app](https://datamind-ivclh8kqmeaknjpjyunecz.streamlit.app)

An end-to-end, reproducible analytics platform that combines open US labor data (BLS OEWS, BLS CPI-U) into a normalized Star Schema (SQLite), runs advanced SQL analytics and walk-forward forecasts, and exposes an interactive English-language Streamlit dashboard.

## Business Value / USP
Most salary comparisons stop at nominal figures. **DataMind adjusts wages for inflation (base 2025 USD), documents BLS classification breaks (SOC crosswalk), explicitly tracks suppressed values, and separates nominal forecasting from real wage history** to avoid cascading CPI forecast errors.

Key insights (2025, real 2025 USD):
- **Real wage plateau (2021–2025):** nominal employment-weighted proxy rose from ~$104k (2021) to $120,395 (2025), but after CPI adjustment real wages stayed roughly flat (~$119k–$124k) — nominal growth mostly matched inflation.
- **Top states (2025 real median):** Washington **$163,350** (+35.7% vs national proxy), California $141,590 (+17.6%), Maryland $136,370 (+13.3%), New Jersey $135,280 (+12.4%), Massachusetts $131,750 (+9.4%).
- **National proxy 2025:** **$120,395** (employment-weighted across published state medians; proxy, not official BLS US total).
- **ETS 2026 forecast (nominal proxy):** **$123,900** (95% PI $123,591–$124,192), walk-forward WAPE **1.40%** vs Naive **3.23%**.
- **Mean–median gap:** highest in Idaho (23.3%), Hawaii (16.5%), Mississippi (14.1%) — right-skewed distributions / small samples.

## Architecture
See [docs/architecture_diagram.md](docs/architecture_diagram.md) for the Mermaid data flow diagram.

Pipeline:
1. `ingestion/fetch_cpi.py` — downloads CPI-U (`CUUR0000SA0`) via BLS API v2.
2. `ingestion/clean_data.py` — parses 2019–2025 OEWS State XLSX, handles header/case differences, maps 2019–2020 `15-2098` → canonical `15-2051` (`broader_proxy`), computes real wages (2025 base), records SHA256.
3. `ingestion/load_to_db.py` — idempotent UPSERT into SQLite Star Schema (`dim_*`, `fact_salary` long format, `fact_employment`, `fact_cpi`, `occupation_crosswalk` SCD Type 2, `data_lineage`) and creates `v_real_salary_by_state`.
4. `database/run_queries.py` — executes analytical SQL in `database/queries/` (Window Functions: rank dynamics, rolling averages, mean-median gap, DQ report, national proxy, crosswalk trend).
5. `machine_learning/preprocessing.py` → `forecast_ets.py` + `panel_ridge.py` — builds national proxy and state panel with lags; walk-forward validation.
6. `application/app.py` — Streamlit dashboard with 5 tabs: Trend & Overview, State Comparison, SQL Analytics, Forecast & ML, Data Quality.

## Methodology
See [docs/methodology.md](docs/methodology.md).

## Tech Stack
Python 3.14 (local) / 3.12 (Docker), pandas, requests, python-dotenv, openpyxl, SQLite, statsmodels, scikit-learn, Streamlit, pytest.

## Quick Start (local Windows)
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # add your BLS_API_KEY
# Download OEWS State XLSX files 2019-2025 into data/raw/ as state_MYYYY_dl.xlsx
python ingestion\fetch_cpi.py
python ingestion\clean_data.py
python ingestion\load_to_db.py
python database\run_queries.py
python machine_learning\preprocessing.py
python machine_learning\forecast_ets.py
python machine_learning\panel_ridge.py
python -m pytest -v
streamlit run application\app.py