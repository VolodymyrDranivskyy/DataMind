# DataMind — US Labor Market Research & Analytics Platform

🔗 **Live Demo:** https://datamind-analytics.streamlit.app · 💻 **GitHub:** https://github.com/VolodymyrDranivskyy/DataMind

An end-to-end, cloud-deployed analytics platform that combines open US labor data (BLS OEWS, BLS CPI-U, O*NET, Census ACS) into a normalized SQLite Star Schema, runs advanced SQL analytics, walk-forward forecasts, AI Task Exposure analysis, and exposes an interactive 9-tab Streamlit dashboard + PDF report generator.

## Business Value / USP

Most salary comparisons stop at nominal figures. DataMind adjusts wages for inflation (base 2025 USD), documents BLS classification breaks (SOC crosswalk), explicitly tracks suppressed values, separates nominal forecasting from real wage history, and evaluates which Data Scientist tasks are potentially exposed to AI using a transparent rule-based baseline with sensitivity analysis.

### Key Insights (2025, real 2025 USD)

- **Real wage plateau (2021–2025):** nominal employment-weighted proxy rose from ~$104k (2021) to $120,395 (2025), but after CPI adjustment real wages stayed roughly flat (≈$119k–$124k). **Peak real wage: $123,610 (2021).** Growth mostly matched inflation.
- **Top states (2025 real median):** Washington **$163,350** (+35.7% vs national proxy), California $141,590 (+17.6%), Maryland $136,370 (+13.3%), New Jersey $135,280 (+12.4%), Massachusetts $131,750 (+9.4%).
- **National proxy 2025:** **$120,395** (employment-weighted across published state medians; proxy, not official BLS US total).
- **ETS 2026 forecast (nominal proxy):** **$123,900** (95% PI **$118.4k–$129.4k**; walk-forward RMSE-based with t-multiplier, t_crit=3.18, df≈3), walk-forward WAPE **1.40%** vs Naive **3.23%**.
- **AI Task Exposure (O\*NET, 54 Data Scientist tasks):** mean base **0.44**; 15 high-exposure (base ≥ 0.60), 15 medium, 24 low.
- **Peer AI Exposure Benchmark (v2.1):** Data Scientists rank **2/11** among tech/quant professions (mean base **0.436**); Statisticians #1 (0.510), Actuaries #11 (0.208).
- **Engineering Occupations Benchmark (v2.5):** all 22 engineering professions fall below Data Scientists. Top: Aerospace Engineers 0.429, Computer Hardware Engineers 0.350; **Civil Engineers 0.291 (rank 6/22)**; lowest: Agricultural Engineers 0.129.
- **Education Context (v2.2):** Pearson r = **0.661** (Bachelor's+ share vs real median wage), r = **0.574** (Master's+), n = 49 states. Associational, not causal.
- **Test-Retest Reliability (v2.7):** human intra-rater reliability on 30 O\*NET tasks: Spearman ρ = **0.326** (p = 0.079), ICC(2,1) = **0.145** — poor reliability. Supports our deterministic rule-based baseline over subjective annotation.
- **Compare Professions (v2.8):** 62 occupations across 10 categories (11 tech/quant + 22 engineering + 29 popular — healthcare, education, business, legal, trades, sales, admin, food service).

## Screenshots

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

## Features (9 tabs)

| Tab | What |
|---|---|
| **Trend & Overview** | Real vs Nominal wage 2021–2025 with Peak real wage annotation |
| **State Comparison** | Horizontal barh Top-20 states by real median (2025) |
| **Compare States** | 2 states side-by-side: median, mean, employment, YoY, CSV |
| **Compare Professions** | 3 professions from 62 (10 categories): national proxy, trajectory, AI exposure, CSV |
| **SQL Analytics** | Employment vs Wage scatter (log X) + histogram + mean–median gaps |
| **Forecast & ML** | ETS 2026 $123,900 (95% PI $118.4k–$129.4k, WAPE 1.40% vs Naive 3.23%) |
| **AI Task Exposure** | 54 DS tasks + Peer (11) + Engineering (22) + Popular (29) benchmarks |
| **Education Context** | Census ACS 2023 vs wages (Pearson r = 0.661), scatter + regression |
| **Data Quality** | Suppressed cells, SHA256 lineage, sources |

**Sidebar:** `📄 Download PDF Report` — 7-page PDF with 5 Matplotlib charts (ReportLab + DejaVuSans).

**Compare Professions scope:** 11 tech/quant + 22 engineering + 29 popular = **62 occupations** across 50 states × 5 years.

## Pipeline

1. `ingestion/fetch_cpi.py` — CPI-U via BLS API v2
2. `ingestion/clean_data.py` — OEWS 15-2051 + SOC crosswalk (15-2098 → 15-2051)
3. `ingestion/clean_data_multi.py` — 62 occupations
4. `ingestion/parse_onet.py` — 54 DS tasks (CLI: `--occ-code --title --stem`)
5. `ingestion/parse_onet_peers.py` — 11 tech/quant
6. `ingestion/parse_onet_engineering.py` — 22 engineering
7. `ingestion/parse_onet_popular.py` — 29 popular
8. `machine_learning/ai_exposure.py` — rule-based scoring (4 dimensions + 3-scenario sensitivity)
9. `machine_learning/ai_exposure_peers.py`, `ai_exposure_engineering.py`, `ai_exposure_popular.py`
10. `ingestion/fetch_census_education.py` — Census ACS B15003
11. `machine_learning/reliability.py` — Test-Retest Reliability
12. `ingestion/load_to_db.py` — idempotent UPSERT into SQLite Star Schema (15 tables/views)
13. `database/run_queries.py` — 7 analytical SQL Window Function queries
14. `machine_learning/preprocessing.py` → `forecast_ets.py` + `panel_ridge.py`
15. `reporting/charts.py` + `pdf_report.py` — 7-page PDF with 5 charts
16. `application/app.py` — 9-tab Streamlit dashboard

## Architecture

See [docs/architecture_diagram.md](docs/architecture_diagram.md) for the Mermaid data flow diagram.

## Methodology

See [docs/methodology.md](docs/methodology.md) — 16 sections covering real vs nominal wages, SCD Type 2 crosswalk, walk-forward validation, AI Task Exposure, Compare States/Professions, PDF Report, Limitations.

## Limitations & Research Validation

See [docs/limitations.md](docs/limitations.md) for full details. Key caveats:

- **AI Task Exposure** — experimental rule-based proxy, NOT a prediction of job disappearance. Test-Retest Reliability: ρ=0.326, ICC=0.145 (poor per Koo & Li) — reported honestly; supports deterministic rule-based baseline over subjective annotation.
- **Forecasting** — 5-year exact series (2021–2025); Damped Holt ETS chosen over ARIMA; walk-forward RMSE-based 95% PI ($118.4k–$129.4k), not in-sample residual PI.
- **Correlation ≠ causation** — Education r=0.661 is associational.
- **Suppressed values** — stored as NULL with `value_status='suppressed'`; never imputed to 0 or mean (~1.48% of cells).

## Tech Stack

Python 3.14 (local) / 3.12 (Streamlit Cloud), pandas, SQLite, statsmodels, scikit-learn, scipy, Streamlit, Altair, Matplotlib, ReportLab, pytest, GitHub Actions CI, Docker.

## Quick Start (local Windows)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` — add your `BLS_API_KEY` (free at https://data.bls.gov/registrationEngine/).

Download raw files into `data/raw/`:
- BLS OEWS State XLSX 2019–2025 → `state_MYYYY_dl.xlsx`
- O\*NET Task Statements.xlsx → `data/raw/onet/`

Then run:

```powershell
python ingestion\fetch_cpi.py
python ingestion\clean_data.py
python ingestion\parse_onet.py
python machine_learning\ai_exposure.py
python ingestion\parse_onet_peers.py
python machine_learning\ai_exposure_peers.py
python ingestion\parse_onet_engineering.py
python machine_learning\ai_exposure_engineering.py
python ingestion\parse_onet_popular.py
python machine_learning\ai_exposure_popular.py
python ingestion\fetch_census_education.py
python ingestion\clean_data_multi.py
python ingestion\load_to_db.py
python database\run_queries.py
python machine_learning\preprocessing.py
python machine_learning\forecast_ets.py
python machine_learning\panel_ridge.py
python -m pytest -v
streamlit run application\app.py
```

## Docker

```powershell
docker compose up --build
```

Dashboard: http://localhost:8501

## Project Structure

```
DataMind/
├── ingestion/          # fetch_cpi, clean_data, clean_data_multi, parse_onet*, fetch_census, load_to_db
├── database/           # schema.sql, queries/*.sql, run_queries.py
├── machine_learning/   # preprocessing, ETS, Ridge, ai_exposure*, reliability
├── reporting/          # charts.py (Matplotlib), pdf_report.py (ReportLab + DejaVuSans)
├── application/        # Streamlit app (9 tabs + sidebar)
├── tests/              # 20 pytest (unit + integration)
├── docs/               # architecture (Mermaid), methodology (16 sections), limitations, adding_new_occupation
├── data/raw, staging, analytics (gitignored; demo CSV committed)
├── reporting/charts_cache/  # gitignored, regenerated on PDF
├── requirements.txt, Dockerfile, docker-compose.yml
├── streamlit_app.py    # root entrypoint for Streamlit Cloud
└── README.md
```

## Tests & CI

- **20 pytest tests**: unit (numeric/status, real wage formula, ETS invariants) + integration (crosswalk, DB constraints, grain uniqueness, temporal join, O\*NET exposure invariants, PDF import)
- **GitHub Actions workflow** runs pytest on every push