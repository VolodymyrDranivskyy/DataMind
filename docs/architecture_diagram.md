# DataMind Architecture & Data Flow

```mermaid
flowchart TD
    subgraph Sources["External Data Sources"]
        BLS_API["BLS Public Data API v2<br/>CUUR0000SA0 (CPI-U)"]
        BLS_OEWS["BLS OEWS State XLSX<br/>2019-2025 (raw archives)"]
        ONET["O*NET Task Statements<br/>SOC 15-2051 + 10 peer occupations"]
    end

    subgraph Raw["RAW Layer (immutable)"]
        RAW_CPI["data/raw/cpi_2019_2026.json"]
        RAW_OEWS["data/raw/state_MYYYY_dl.xlsx<br/>(+ SHA256 in meta)"]
        RAW_ONET["data/raw/onet/Task Statements.xlsx"]
    end

    subgraph Ingestion["Ingestion & ETL (Python)"]
        FETCH["ingestion/fetch_cpi.py"]
        CLEAN["ingestion/clean_data.py<br/>- auto-detect header<br/>- uppercase columns<br/>- status: ok/suppressed/top_coded<br/>- real wages (CPI base 2025)<br/>- crosswalk 15-2098 vs 15-2051"]
        PARSE_ONET["ingestion/parse_onet.py<br/>54 Data Scientists tasks"]
        PARSE_PEERS["ingestion/parse_onet_peers.py<br/>308 tasks across 11 tech/quant SOCs"]
        LOAD["ingestion/load_to_db.py<br/>- Star Schema UPSERT (ON CONFLICT)<br/>- temporal join for crosswalk<br/>- VIEW v_real_salary_by_state"]
    end

    subgraph Staging["STAGING Layer (CSV/JSON)"]
        STG_CPI["data/staging/cpi_annual.csv"]
        STG_TRENDS["data/staging/ds_state_trends.csv<br/>+ ds_state_trends_meta.json"]
        STG_ONET["data/staging/onet_tasks_15-2051.csv<br/>+ onet_tasks_peers.csv"]
    end

    subgraph DB["ANALYTICS Layer (SQLite Star Schema)"]
        DIMS["dim_occupation, dim_geography,<br/>dim_date, dim_source,<br/>occupation_crosswalk (SCD Type 2)"]
        FACTS["fact_salary (long: measure, estimate, value_status),<br/>fact_employment, fact_cpi, data_lineage"]
        ONET_TBL["onet_task (54 Data Scientists tasks)<br/>onet_task_peers (308 tasks, 11 occupations)"]
        VIEWS["v_real_salary_by_state<br/>+ database/queries/*.sql (Window Functions)"]
    end

    subgraph ML["ML, Forecasting & AI Exposure (Python)"]
        PREP["machine_learning/preprocessing.py<br/>- national employment-weighted proxy<br/>- panel dataset with lags"]
        ETS["forecast_ets.py<br/>- Damped Holt / ETS<br/>- walk-forward (chronological)"]
        RIDGE["panel_ridge.py<br/>- Ridge + OneHot(state) + lags<br/>- walk-forward state-level"]
        AIEXP["ai_exposure.py<br/>- rule-based lexical baseline<br/>- 4 dimensions + 3-scenario sensitivity"]
        AIPEERS["ai_exposure_peers.py<br/>- same scoring across 11 peer professions<br/>- Data Scientists rank 2/11"]
        RELIAB["reliability.py<br/>- Test-Retest Reliability (Spearman + ICC)"]
    end

    subgraph App["Product Layer (Streamlit — 6 tabs)"]
        DASH["application/app.py<br/>Trend & Overview · State Comparison<br/>SQL Analytics · Forecast & ML<br/>AI Task Exposure · Data Quality"]
    end

    BLS_API --> FETCH --> RAW_CPI --> STG_CPI
    BLS_OEWS --> RAW_OEWS --> CLEAN --> STG_TRENDS
    ONET --> RAW_ONET
    RAW_ONET --> PARSE_ONET --> STG_ONET
    RAW_ONET --> PARSE_PEERS --> STG_ONET
    STG_TRENDS --> LOAD
    STG_CPI --> CLEAN
    STG_CPI --> LOAD
    STG_ONET --> AIEXP
    STG_ONET --> AIPEERS
    AIEXP --> LOAD
    AIPEERS --> LOAD
    LOAD --> DIMS
    LOAD --> FACTS
    LOAD --> ONET_TBL
    DIMS --> VIEWS
    FACTS --> VIEWS
    VIEWS --> PREP
    PREP --> ETS
    PREP --> RIDGE
    VIEWS --> DASH
    ETS --> DASH
    RIDGE --> DASH
    ONET_TBL --> DASH
    AIEXP -.-> RELIAB
```