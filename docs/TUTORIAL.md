# DataMind: Reproduce From Scratch — Complete Tutorial

> **For whom:** Junior analysts / students who want to reproduce the
> **DataMind v2.3** analytics platform end-to-end, from an empty folder to a
> live public Streamlit dashboard.
>
> **Reference implementation:** https://github.com/VolodymyrDranivskyy/DataMind
> **Live Demo:** https://datamind-analytics.streamlit.app
>
> **Time at 2h/day × 5 days/week:** ~20 weeks (≈ 4.5 months) from zero
> Python. Faster if you already know Python/SQL.

---

## 📖 Table of Contents

1. [What You Will Build](#what-you-will-build)
2. [Prerequisites & Accounts](#prerequisites--accounts)
3. [Phase 0 — Project Setup (1 day)](#phase-0--project-setup)
4. [Phase 1 — Python Foundations (3 weeks)](#phase-1--python-foundations)
5. [Phase 2 — Pandas & Data Cleaning (2 weeks)](#phase-2--pandas--data-cleaning)
6. [Phase 3 — SQL & SQLite Star Schema (3 weeks)](#phase-3--sql--sqlite-star-schema)
7. [Phase 4 — SQL Analytics & Statistics (1 week)](#phase-4--sql-analytics--statistics)
8. [Phase 5 — Streamlit Dashboard (2 weeks)](#phase-5--streamlit-dashboard)
9. [Phase 6 — ML Forecasting (2 weeks)](#phase-6--ml-forecasting)
10. [Phase 7 — O*NET AI Task Exposure (2 weeks)](#phase-7--onet-ai-task-exposure)
11. [Phase 8 — Peer Benchmark & Census Context (2 weeks)](#phase-8--peer-benchmark--census-context)
12. [Phase 9 — Tests, CI, Docker, Deploy (2 weeks)](#phase-9--tests-ci-docker-deploy)
13. [Phase 10 — Portfolio Polish (1 week)](#phase-10--portfolio-polish)
14. [Common Pitfalls & Fixes](#common-pitfalls--fixes)
15. [Interview Question Bank](#interview-question-bank)

---

## What You Will Build

**DataMind** — an end-to-end, cloud-deployed analytics platform answering:

1. How did the **real** purchasing power of US Data Scientists change 2019–2025?
2. Which states pay the most (after inflation)?
3. Which Data Scientist tasks are most **exposed to AI**?
4. How do Data Scientists compare to peer occupations (Statisticians, Software Devs...)?
5. Is state-level higher-education share correlated with wages?
6. What is the 2026 nominal forecast + 95% PI?

**Final deliverables:**

- **Live Streamlit app** with 7 tabs (Trend, State Comparison, SQL Analytics, Forecast & ML, AI Task Exposure, Education Context, Data Quality).
- **SQLite Star Schema** with 11 tables/views + idempotent ETL.
- **12 pytest tests**, **GitHub Actions CI**, **Dockerfile** + **docker-compose**.
- **README.md**, **docs/methodology.md** (12 sections), **docs/architecture_diagram.md** (Mermaid).
- **Reproducible deploy** on Streamlit Community Cloud (free).

**Data sources (all free & public):**

| Source | What | URL |
|---|---|---|
| BLS OEWS State XLSX | Wage + employment 2019–2025 | https://www.bls.gov/oes/tables.htm |
| BLS Public Data API v2 | CPI-U (`CUUR0000SA0`) | https://data.bls.gov/registrationEngine/ |
| O*NET Task Statements | Task text per occupation | https://www.onetcenter.org/database.html |
| Census ACS 5-year | Educational attainment (B15003) | https://api.census.gov/data/key_signup.html |

---

## Prerequisites & Accounts

**Tools you will install (all free):**

- Python 3.12+ (Windows: from python.org; Mac: homebrew).
- VS Code (or any editor).
- Git.
- GitHub account.
- Streamlit Community Cloud account (login with GitHub).
- *Optional:* DB Browser for SQLite (for visual DB inspection).

**Accounts you will register (all free):**

1. **BLS Public Data API key** — https://data.bls.gov/registrationEngine/ → arrives by email in ~1 min.
2. **Census API key** — https://api.census.gov/data/key_signup.html (optional — works without key at low volume).
3. **Streamlit Cloud** — sign in with GitHub at https://share.streamlit.io.

**Raw files you will manually download (BLS blocks automated scraping):**

- `state_M2019_dl.xlsx` … `state_M2025_dl.xlsx` → into `data/raw/`.
- `Task Statements.xlsx` → into `data/raw/onet/`.

---

## Phase 0 — Project Setup (≈ 1 day)

**Goal:** empty repo, working Python env, first commit.

**Steps:**

```powershell
mkdir DataMind
cd DataMind
git init
python -m venv venv
.\venv\Scripts\Activate.ps1
```

Create `requirements.txt`:

```text
pandas
requests
streamlit
python-dotenv
openpyxl
statsmodels
scikit-learn
scipy
pytest
altair
```

Install:

```powershell
pip install -r requirements.txt
```

Create `.gitignore` (important — you will add more exceptions later):

```text
venv/
__pycache__/
*.pyc
.env
data/raw/*
data/staging/*
data/analytics/*
!data/raw/.gitkeep
!data/staging/.gitkeep
!data/analytics/.gitkeep
.DS_Store
*.db
```

Create `.env.example`:

```text
BLS_API_KEY=your_bls_api_key_here
CENSUS_API_KEY=
```

Copy to `.env` and paste your real BLS key.

Create folder skeleton:

```powershell
New-Item -ItemType Directory -Force ingestion,database,database\queries,machine_learning,application,tests,docs,data\raw,data\staging,data\analytics,data\raw\onet
New-Item -ItemType File data\raw\.gitkeep,data\staging\.gitkeep,data\analytics\.gitkeep
```

First commit:

```powershell
git add .
git commit -m "chore: initial project structure"
```

**✅ Done if:** `git status` clean, `pip list` shows all packages, `.env` has BLS key.

---

## Phase 1 — Python Foundations (3 weeks, if new to Python)

**Goal:** comfortable writing small CLI scripts with files, functions, and error handling.

**Topics (only these — don't over-study):**

- Variables, types (`int`, `float`, `str`, `bool`), f-strings.
- `if / elif / else`, `for`, `while`, `break / continue`.
- `list`, `dict`, `tuple`, `set` — and when to use each.
- Functions: `def`, `return`, `*args`, `**kwargs`, `if __name__ == "__main__":`.
- Files: `open()`, `with open()`, `.txt`, `.csv`, `.json`, `encoding="utf-8"`.
- Exceptions: `try / except / finally`, `FileNotFoundError`, `ValueError`.
- Imports: `import`, `from x import y`.

**Practice tasks (must do):**

1. CLI calculator.
2. Word frequency counter for a text file.
3. CSV reader that prints row count, columns, missing cells count.
4. JSON parser that reads a config file.

**Reference files in this repo to inspect after you can read Python:**

- `ingestion/fetch_cpi.py` (about 70 lines — perfect first read).

**✅ Done if:** you can write a function that reads CSV, computes the average of a numeric column, and handles missing values — **without Googling** each line.

---

## Phase 2 — Pandas & Data Cleaning (2 weeks)

**Goal:** read a "dirty" Excel file from a government source, filter it, save clean CSV.

**Topics:**

- `pd.read_excel(path, header=?, dtype=...)` — auto-detect header row.
- `df.info()`, `df.describe()`, `df.head()`.
- Filtering: `df[df["col"] == "x"]`, `df[df["col"].str.startswith(...)]`.
- `pd.to_numeric(..., errors="coerce")` — convert `**`, `#`, `N/A` to `NaN`.
- `groupby().agg()`, `sort_values()`, `merge()`.
- `fillna()`, `dropna()`, `astype()`.
- `apply()` — when necessary; vectorized ops preferred.

**Data you'll download:**

- `state_M2023_dl.xlsx` from https://www.bls.gov/oes/tables.htm → May 2023 → State (XLSX) → save to `data/raw/`.

**BLS OEWS domain concepts:**

- **SOC code**: `15-2051` = Data Scientists.
- **AREA_TYPE**: `2` = state + DC, `3` = territory (Puerto Rico, etc.).
- **Suppressed values (`**`)**: BLS hides cells with small sample / confidentiality.
- **Top-coded (`#`)**: value > threshold.
- **Columns**: `OCC_CODE`, `OCC_TITLE`, `AREA_TITLE`, `TOT_EMP`, `A_MEDIAN`, `A_MEAN`, `A_PCT10..A_PCT90`.

**Reference file:** `ingestion/clean_data.py`.

**Key excerpt to write yourself first:**

```python
def read_bls_excel(path):
    preview = pd.read_excel(path, header=None, nrows=6)
    for i in range(len(preview)):
        row_vals = [str(v).strip().upper() for v in preview.iloc[i].tolist()]
        if "OCC_CODE" in row_vals:
            header_row = i
            break
    df = pd.read_excel(path, header=header_row, dtype=str)
    df.columns = [str(c).strip().upper() for c in df.columns]
    return df
```

**✅ Done if:** you produce a CSV with ~50 rows of Data Scientists (51 states minus one suppressed), columns `area_title`, `a_median`, `tot_emp`, and no error.

---

## Phase 3 — SQL & SQLite Star Schema (3 weeks)

**Goal:** model the data as a normalized Star Schema with proper grain, idempotent UPSERT.

**Install:** DB Browser for SQLite (for visual inspection).

**Core SQL concepts (in order):**

1. `SELECT`, `WHERE`, `ORDER BY`, `LIMIT`, `DISTINCT`.
2. `CREATE TABLE`, `PRIMARY KEY`, `NOT NULL`, `UNIQUE`, `CHECK`, `FOREIGN KEY`.
3. `JOIN` (INNER, LEFT, CROSS).
4. `GROUP BY`, `HAVING`, `COUNT / SUM / AVG`.
5. `WITH` (CTE) — **the single most useful SQL construct for analytics**.
6. `CASE WHEN ... THEN ... ELSE ... END`.
7. `ON CONFLICT (...) DO UPDATE` (UPSERT, SQLite syntax).

**Key modeling concept — Star Schema:**

- **Fact tables** — events/measures (salary, employment, CPI): each row = one observation.
- **Dimension tables** — entities (occupation, geography, date, source): each row = one entity.
- **Grain** — answer to "what does one row of fact_salary mean?" Our grain:
  `(occupation_id, geography_id, date_id, source_id, measure)`.

**Why long format for salary?**
Instead of 6 columns (`a_median`, `a_mean`, `a_pct10`, ...) + 6 status columns,
store each measure as a **row**: `(measure='a_median', estimate=133690, value_status='ok')`.
Easier to add new measures, cleaner status handling.

**Why UNIQUE + UPSERT?**
Re-running the ETL script does NOT duplicate rows. Idempotent pipeline is a
production-grade signal.

**Reference files:**

- `database/schema.sql` — full Star Schema.
- `ingestion/load_to_db.py` — UPSERT logic + VIEW.

**Key excerpt to understand:**

```sql
INSERT INTO fact_salary (occupation_id, geography_id, date_id, source_id, measure, estimate, value_status)
VALUES (?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (occupation_id, geography_id, date_id, source_id, measure) DO UPDATE SET
    estimate = excluded.estimate,
    value_status = excluded.value_status;
```

**SOC Crosswalk (SCD Type 2) — important:**

BLS OEWS used SOC `15-2098` (broader) for Data Scientists in 2019–2020, then
`15-2051` from 2021. Do NOT concatenate them naively — they measure different
categories. Introduce `occupation_crosswalk` with `valid_from` / `valid_to` and
`mapping_method` (`exact` vs `broader_proxy`). Then join fact_salary with
crosswalk via `BETWEEN valid_from AND COALESCE(valid_to, 9999)`.

**✅ Done if:** `python ingestion/load_to_db.py` shows `fact_salary : ~2028`, `occupation_crosswalk : 2`, and re-running it does NOT change row counts (idempotency).

---

## Phase 4 — SQL Analytics & Statistics (1 week)

**Goal:** write 7 analytical queries using Window Functions.

**Window Functions concepts:**

- `ROW_NUMBER()`, `RANK()`, `DENSE_RANK()` — difference:
  - `ROW_NUMBER` → 1, 2, 3 always unique.
  - `RANK` → 1, 1, 3 (skips after tie).
  - `DENSE_RANK` → 1, 1, 2 (no gap).
- `LAG(col) OVER (PARTITION BY ... ORDER BY ...)` — previous row value. For YoY % change.
- `AVG(col) OVER (ORDER BY year ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)` — 3-year rolling average.
- `SUM(col) OVER (PARTITION BY year)` — window aggregate without GROUP BY collapse.
- `COUNT(*)` vs `COUNT(col)` — `COUNT(col)` ignores NULL.

**Pitfalls to know:**

- `WHERE` runs BEFORE `SELECT`, so you CANNOT use `RANK() OVER (...)` in `WHERE`. Wrap in CTE first.
- `AVG() OVER (ORDER BY year)` without explicit ROWS defaults to `RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW` — that's **cumulative** average, not rolling 3-year.
- `NULLIF(x, 0)` — safe division guard.

**Build these 7 queries** (reference: `database/queries/`):

1. `01_rank_dynamics.sql` — state rank change 2024→2025.
2. `02_rolling_employment.sql` — 3-year rolling average employment for WA, CA, NY, TX.
3. `03_mean_median_gap.sql` — pivot via `MAX(CASE WHEN measure=... END)`, top 10 gaps.
4. `04_data_quality_report.sql` — `SUM(CASE WHEN value_status='suppressed'...)` per year.
5. `05_state_vs_national.sql` — employment-weighted national proxy.
6. `06_trend_with_crosswalk.sql` — comparability flags across 2019–2025.
7. `07_education_correlation.sql` — education vs wage (after Phase 8).

**✅ Done if:** `python database/run_queries.py` prints all queries with non-empty results.

---

## Phase 5 — Streamlit Dashboard (2 weeks)

**Goal:** interactive dashboard reading from SQLite (not CSV!).

**Core concepts:**

- `st.tabs`, `st.sidebar`, `st.metric`, `st.selectbox`, `st.radio`, `st.slider`, `st.expander`, `st.line_chart`, `st.bar_chart`, `st.dataframe`, `st.caption`.
- `@st.cache_data(ttl=3600)` — cache loaders; **but** remember to pass a `db_sig = (mtime_ns, size)` as an argument to auto-invalidate cache after DB rebuild.
- `st.altair_chart` — for fine-grained charts (e.g. band + line).
- `pd.read_sql_query(sql, conn)` — read into DataFrame.

**First iteration — the "Vertical Slice" (do this first, before full dashboard):**

1. Load ONE table via `pd.read_sql_query`.
2. Build ONE `st.bar_chart`.
3. Verify in browser.
4. Then add more tabs.

**Cloud bootstrap (critical for Streamlit Cloud):**

Streamlit Cloud does NOT have your local `datamind.db` (it's in `.gitignore`).
Solution — `ensure_db()` function:

```python
def ensure_db():
    if DB_PATH.exists():
        return
    # If missing any required table — rebuild from committed CSVs
    from ingestion.load_to_db import main as load_main
    load_main()
```

Call `ensure_db()` before loading any data.

**✅ Done if:** dashboard works locally, reads from SQLite, 4+ tabs.

---

## Phase 6 — ML Forecasting (2 weeks)

**Goal:** forecast 2026 nominal median with honest prediction intervals.

**Why NOT ARIMA on 5 points:**
- 5 points is too few to identify ARIMA parameters.
- ADF test is statistically underpowered.
- Use **Damped Holt / ETS** with trend, no seasonality: only 2 parameters.

**Why forecast nominal, not real:**
- Real forecast requires future CPI → cascading error.
- Rule: forecast nominal, show real only historically.

**Walk-forward validation (correct for time series):**

- `train_test_split(shuffle=True)` is **data leakage** for time series.
- Use chronological splits: train 2021–2023 → test 2024; train 2021–2024 → test 2025.
- Compute MAE, RMSE, MAPE, WAPE.

**Prediction Interval — honest version:**

- In-sample residual std → way too narrow (~$600) on 5 points.
- Use **walk-forward RMSE** (out-of-sample) with **t-multiplier for short series** (df≈3, t₀.₉₇₅ ≈ 3.18).
- PI = forecast ± t_crit × RMSE_wf → ~$118.4k–$129.4k.

**Reference files:**

- `machine_learning/preprocessing.py` — builds national proxy + panel.
- `machine_learning/forecast_ets.py` — ETS + walk-forward + 2026 forecast.
- `machine_learning/panel_ridge.py` — Ridge on `year + OneHot(state) + lag_nominal`.

**Results to expect:** ETS WAPE ≈ 1.4%, Naive WAPE ≈ 3.2%. Ridge on states ≈ 7% (higher than ETS because state-level idiosyncrasies).

**✅ Done if:** `forecast_ets.json` contains 2026 forecast and PI. Dashboard "Forecast & ML" tab shows band.

---

## Phase 7 — O*NET AI Task Exposure (2 weeks)

**Goal:** score each Data Scientist task by potential AI exposure.

**Download:** `Task Statements.xlsx` from https://www.onetcenter.org/database.html → into `data/raw/onet/`.

**Key concepts:**

- **Task**, not occupation, is the unit. Occupations don't disappear; individual tasks get automated.
- **4 dimensions** (rule-based lexical): `digital`, `routine`, `cognitive`, `human`.
- **Sensitivity Analysis:** 3 weight scenarios:
  - Optimistic (high exposure): digital 0.50, routine 0.25, cognitive 0.30, human −0.10.
  - Base: 0.40 / 0.20 / 0.30 / −0.20.
  - Pessimistic: 0.25 / 0.15 / 0.20 / −0.35.
  - Scale ×1.25, clip [0, 1].

**Why rule-based, not LLM-based:**

- Reproducible.
- Free.
- Transparent (every score can be traced to keywords).
- Methodologically honest: "experimental proxy, not a prediction of job disappearance".

**Reference files:**

- `ingestion/parse_onet.py` — 54 Data Scientist tasks → `onet_tasks_15-2051.csv`.
- `machine_learning/ai_exposure.py` — rule-based scoring + sensitivity.

**Results to expect:** 54 tasks; mean base exposure 0.44; 15 high / 15 medium / 24 low. Top: data manipulation/cleaning/model comparison. Bottom: stakeholder communication, mentoring.

**✅ Done if:** 6th tab `AI Task Exposure` in dashboard shows top-15, bottom-10, distribution chart.

---

## Phase 8 — Peer Benchmark & Census Context (2 weeks)

### 8a. Peer Benchmark (v2.1)

Extend O*NET parsing to **11 tech/quant occupations** around Data Scientists:
Statisticians (`15-2041`), Operations Research Analysts (`15-2031`), Information
Security Analysts (`15-1212`), Software Developers (`15-1252`), etc.

**Key concept:** composite primary key `task_uid = occ_code:task_id` for global uniqueness across occupations.

**Results to expect:** Data Scientists rank **2/11** (0.436); Statisticians #1 (0.510); Actuaries #11 (0.208).

**Reference files:**

- `ingestion/parse_onet_peers.py`
- `machine_learning/ai_exposure_peers.py`
- `database/schema.sql` — table `onet_task_peers`.

### 8b. Census Education Context (v2.2)

**Download:** Census API — ACS 5-year 2023, table **B15003** (educational attainment).

**Variables used:**

- `B15003_001E` — total population 25+.
- `B15003_022E` — Bachelor's.
- `B15003_023E` — Master's.
- `B15003_024E` — Professional.
- `B15003_025E` — Doctorate.

**Key concept:** shares are proportions, not raw counts. `bachelor_plus_share = (Bachelor + Master + Professional + Doctorate) / Total 25+`.

**Results to expect:** Pearson r = **0.661** (Bachelor's+ vs 2025 real median); r = 0.574 (Master's+), n=49 states (one suppressed in BLS 2025).

**Methodological caveat — important on interview:** correlation is **associational**, not causal. Data Scientists are part of the educated population; tech hubs concentrate both education and wages.

**Reference files:**

- `ingestion/fetch_census_education.py`
- `database/schema.sql` — table `fact_education`.

**✅ Done if:** tab `Education Context` shows correlation + scatter + top-10 states.

---

## Phase 9 — Tests, CI, Docker, Deploy (2 weeks)

### 9a. pytest (12 tests)

Create `tests/test_datamind.py`:

- **Unit tests:** `numeric_and_status` (parses `**`, `#`), `real_wage_formula`.
- **Integration:** staging crosswalk flags (2019–2020 broader_proxy), DB grain uniqueness, no negative salary, temporal join correctness, ETS artifact invariants, O*NET exposure invariants, `onet_task` row count, `onet_task_peers` uniqueness, `fact_education` shares in [0, 1].

Run: `python -m pytest -v` → 12 passed.

### 9b. pytest.ini + __init__.py

```ini
[pytest]
pythonpath = .
testpaths = tests
```

Create `ingestion/__init__.py` and `tests/__init__.py`.

### 9c. GitHub Actions CI

`.github/workflows/tests.yml`:

```yaml
name: tests
on: [push, pull_request]
jobs:
  pytest:
    runs-on: ubuntu-latest
    env:
      PYTHONPATH: ${{ github.workspace }}
      PYTEST_DISABLE_PLUGIN_AUTOLOAD: "true"
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt
      - run: python -m pytest -v
```

### 9d. Docker

`Dockerfile` (python:3.12-slim, install deps, run streamlit).
`docker-compose.yml` (build + volume mount data/database).

### 9e. Streamlit Cloud deploy

1. Push to GitHub (public repo).
2. `share.streamlit.io` → New app → Repository/Branch/Main file = `streamlit_app.py`.
3. Create `streamlit_app.py` at repo root (Streamlit Cloud requires a root entrypoint):

```python
import runpy
from pathlib import Path
runpy.run_path(str(Path(__file__).resolve().parent / "application" / "app.py"), run_name="__main__")
```

4. In-app Settings → Python version = **3.12**.
5. App URL → `datamind-analytics`.

**✅ Done if:** green CI badge, live URL works for a third party.

---

## Phase 10 — Portfolio Polish (1 week)

**Files to finalize:**

- `README.md` — Quick Start, Key Insights, Pipeline, Architecture, Tech Stack, Tests.
- `docs/methodology.md` — 12 sections (real vs nominal, suppressed, crosswalk, walk-forward, sensitivity, reliability, education).
- `docs/architecture_diagram.md` — Mermaid data flow diagram.
- `.gitattributes` — normalize LF.
- GitHub About → Topics: `python`, `sql`, `sqlite`, `streamlit`, `data-engineering`, `data-science`, `forecasting`, `bls-oews`, `o-net`, `ai-exposure`, `census-acs`, `pytest`, `github-actions`.

**Test-Retest Reliability (v2.3, ~2-week task):**

- Round 1 (today): mark `rater_round1` for 30 random tasks (scale 0–3, hide `exposure_base`).
- Round 2 (+7 days): mark `rater_round2` without looking at round 1.
- Compute Spearman ρ and ICC(2,1) via `machine_learning/reliability.py --evaluate`.

**✅ Done if:**

- Live Demo URL in GitHub About Website.
- README has Key Insights with concrete numbers.
- You can explain project in 30s **aloud** without notes.

---

## Common Pitfalls & Fixes

| Symptom | Cause | Fix |
|---|---|---|
| `KeyError: 'OCC_CODE'` on read_excel | wrong `header=` | Preview with `header=None, nrows=6`, find row containing "OCC_CODE", pass as `header=i` |
| Columns lowercase in 2019–2021 but uppercase 2023+ | BLS file format change | `df.columns = [c.upper().strip() for c in df.columns]` |
| `KeyError: 'PRIM_STATE'` on 2019–2020 | column introduced later | map `area_title` → state abbrev via dict |
| `KeyError: 'digital'` on exposure | added `_score` suffix | use `row['digital_score']`, not `row['digital']` |
| `ValueError: No supported index` in ETS | Series index is plain `int` | `pd.PeriodIndex([str(y) for y in years], freq="Y")` |
| Dashboard "No education data loaded" | cached empty result from before DB was built | pass `db_sig = (mtime_ns, size)` to cached loaders; call `st.cache_data.clear()` after `ensure_db()` |
| `IndentationError` when pasting into Notepad | Tabs / spaces mixed | write via script (`Set-Content`) instead of manual paste, or use VS Code |
| pytest fails in CI but passes locally | `ingestion/test_*.py` picked up as test file | rename to `check_*.py`, add `testpaths = tests` in `pytest.ini` |
| `anyio` plugin error in CI | incompatible plugin | `PYTEST_DISABLE_PLUGIN_AUTOLOAD: "true"` |
| Docker on Windows not recognized | Docker Desktop not installed | install Docker Desktop; or skip Docker for portfolio and rely on Streamlit Cloud |
| `sqlite3.OperationalError: unable to open database file` on Cloud | rare read-only FS in container | fallback to `/tmp/datamind.db` |

---

## Interview Question Bank

After building DataMind, you should be able to answer these **without Google**:

**Python / Pandas:**
1. What is `if __name__ == "__main__"` for?
2. Difference between `list`, `set`, `dict`?
3. What does `pd.to_numeric(errors="coerce")` do?
4. Why `dtype={"OCC_CODE": str}` when reading?
5. What is the difference between `apply` and vectorized ops?

**SQL:**
6. What is the logical order of query execution (`FROM` → `SELECT` → ...)?
7. Why can't `WHERE` use a window function? How to filter after?
8. `RANK` vs `DENSE_RANK` vs `ROW_NUMBER`?
9. `COUNT(*)` vs `COUNT(col)`?
10. What is the grain of a fact table? Why care?
11. What is SCD Type 2? Why use it for occupation_crosswalk?
12. What is `ON CONFLICT DO UPDATE`? Why does it matter?
13. Difference between `ROWS BETWEEN` and `RANGE BETWEEN`?
14. What is the default window frame when only `ORDER BY` is given?

**Stats / ML:**
15. Why forecast nominal, not real?
16. Why walk-forward validation instead of random split?
17. Why Damped Holt over ARIMA on 5 points?
18. What is the difference between confidence interval and prediction interval?
19. Why is in-sample residual-based PI too optimistic?
20. Why WAPE over MAPE?
21. Correlation is not causation — how does it apply to our education finding?

**Product / Engineering:**
22. What does `@st.cache_data` do? When should you pass a `db_sig` argument?
23. What does `ensure_db()` do in the cloud?
24. Why SQLite for the portfolio? When would you switch to Postgres?
25. Why is the `suppressed` value stored as `NULL` with a `value_status` column, not 0?
26. Why do we NOT commit `.db` to Git?

**Methodology / Honesty:**
27. Why is the AI Task Exposure index an "experimental proxy" and not a prediction?
28. What is sensitivity analysis? Why include 3 scenarios?
29. Why Test-Retest Reliability for solo project, not Cohen's Kappa?
30. What would you do differently if given 2× more time?

---

## After You Finish

1. **Update your CV / LinkedIn Projects / Featured.**
2. **Write a LinkedIn post** with 3 key insights + live link.
3. **Add topics** to GitHub About so recruiters can find it.
4. **Present at a local meetup** or write a blog post (Medium/Dev.to).
5. **Start next iteration** (v2.4: engineering occupations, or v3.0: metro + USAspending infrastructure forecast).

---

> **Remember:** a portfolio project is judged not by how fancy the model is,
> but by **honesty of methodology, reproducibility of results, and clear
> documentation**. DataMind is built around that principle.