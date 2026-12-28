-- DataMind Star Schema (SQLite-adapted)
-- PostgreSQL equivalents: SERIAL/BIGSERIAL, NUMERIC(12,2), TIMESTAMPTZ.

PRAGMA foreign_keys = ON;

-- 1. Довідник професій (Dimension)
CREATE TABLE IF NOT EXISTS dim_occupation (
    occupation_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    occ_code        TEXT NOT NULL UNIQUE,
    occ_title       TEXT NOT NULL,
    soc_version     TEXT DEFAULT '2018'
);

-- 2. Довідник географії (Dimension)
CREATE TABLE IF NOT EXISTS dim_geography (
    geography_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    area_code       TEXT NOT NULL,
    state_code      TEXT,
    area_title      TEXT NOT NULL,
    area_type       INTEGER NOT NULL,
    UNIQUE (area_code, area_type)
);

-- 3. Календар (Dimension)
CREATE TABLE IF NOT EXISTS dim_date (
    date_id         INTEGER PRIMARY KEY,
    year            INTEGER NOT NULL UNIQUE,
    quarter         INTEGER,
    month           INTEGER,
    is_annual       INTEGER NOT NULL DEFAULT 1 CHECK (is_annual IN (0, 1))
);

-- 4. Джерела даних (Dimension)
CREATE TABLE IF NOT EXISTS dim_source (
    source_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    source_name     TEXT NOT NULL,
    dataset_code    TEXT NOT NULL,
    release_year    INTEGER,
    file_sha256     TEXT,
    loaded_at       TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (source_name, dataset_code)
);

-- 5. Факти: зарплати (Long format)
-- Grain: occupation_id × geography_id × date_id × source_id × measure
CREATE TABLE IF NOT EXISTS fact_salary (
    salary_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    occupation_id   INTEGER NOT NULL REFERENCES dim_occupation(occupation_id),
    geography_id    INTEGER NOT NULL REFERENCES dim_geography(geography_id),
    date_id         INTEGER NOT NULL REFERENCES dim_date(date_id),
    source_id       INTEGER NOT NULL REFERENCES dim_source(source_id),
    measure         TEXT NOT NULL CHECK (measure IN (
                        'a_median', 'a_mean', 'a_pct10', 'a_pct25', 'a_pct75', 'a_pct90'
                    )),
    estimate        REAL,
    value_status    TEXT NOT NULL CHECK (value_status IN ('ok', 'suppressed', 'top_coded')),
    raw_value       TEXT,
    loaded_at       TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (occupation_id, geography_id, date_id, source_id, measure)
);

-- 6. Факти: зайнятість
CREATE TABLE IF NOT EXISTS fact_employment (
    employment_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    occupation_id   INTEGER NOT NULL REFERENCES dim_occupation(occupation_id),
    geography_id    INTEGER NOT NULL REFERENCES dim_geography(geography_id),
    date_id         INTEGER NOT NULL REFERENCES dim_date(date_id),
    source_id       INTEGER NOT NULL REFERENCES dim_source(source_id),
    employment      INTEGER,
    value_status    TEXT NOT NULL CHECK (value_status IN ('ok', 'suppressed', 'top_coded')),
    raw_value       TEXT,
    loaded_at       TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (occupation_id, geography_id, date_id, source_id)
);

-- 7. Факти: CPI
CREATE TABLE IF NOT EXISTS fact_cpi (
    series_id       TEXT NOT NULL,
    date_id         INTEGER NOT NULL REFERENCES dim_date(date_id),
    cpi_value       REAL NOT NULL,
    base_period     TEXT DEFAULT '1982-84=100',
    PRIMARY KEY (series_id, date_id)
);

-- 8. Аудит походження даних (Lineage)
CREATE TABLE IF NOT EXISTS data_lineage (
    lineage_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id       INTEGER REFERENCES dim_source(source_id),
    transformation  TEXT NOT NULL,
    run_timestamp   TEXT DEFAULT CURRENT_TIMESTAMP,
    rows_affected   INTEGER,
    notes           TEXT
);

-- 9. Crosswalk між класифікаціями професій (SCD Type 2: valid_from / valid_to)
CREATE TABLE IF NOT EXISTS occupation_crosswalk (
    crosswalk_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    source_system            TEXT NOT NULL,
    source_occupation_code   TEXT NOT NULL,
    canonical_occupation_id  INTEGER NOT NULL REFERENCES dim_occupation(occupation_id),
    mapping_method           TEXT NOT NULL CHECK (mapping_method IN ('exact', 'broader_proxy')),
    mapping_confidence       REAL NOT NULL CHECK (mapping_confidence > 0 AND mapping_confidence <= 1),
    comparability_note       TEXT,
    valid_from               INTEGER NOT NULL,
    valid_to                 INTEGER,
    UNIQUE (source_system, source_occupation_code, valid_from)
);

-- 10. O*NET Tasks & AI Task Exposure (experimental)
CREATE TABLE IF NOT EXISTS onet_task (
    task_id              TEXT PRIMARY KEY,
    occ_code             TEXT NOT NULL,
    task_text            TEXT NOT NULL,
    task_type            TEXT,
    digital_score        REAL,
    routine_score        REAL,
    cognitive_score      REAL,
    human_score          REAL,
    exposure_low         REAL,
    exposure_base        REAL,
    exposure_high        REAL,
    exposure_category    TEXT
);

-- 11. O*NET AI Task Exposure — Peer occupations benchmark (v2.1)
CREATE TABLE IF NOT EXISTS onet_task_peers (
    task_uid             TEXT PRIMARY KEY,   -- "occ_code:task_id"
    occ_code             TEXT NOT NULL,
    occ_title            TEXT NOT NULL,
    task_id              TEXT NOT NULL,
    task_text            TEXT NOT NULL,
    task_type            TEXT,
    digital_score        REAL,
    routine_score        REAL,
    cognitive_score      REAL,
    human_score          REAL,
    exposure_low         REAL,
    exposure_base        REAL,
    exposure_high        REAL,
    exposure_category    TEXT
);

-- 12. Census Education Context (v2.2)
CREATE TABLE IF NOT EXISTS fact_education (
    education_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    geography_id        INTEGER NOT NULL REFERENCES dim_geography(geography_id),
    date_id             INTEGER NOT NULL REFERENCES dim_date(date_id),
    total_pop_25plus    INTEGER,
    bachelor_share      REAL,
    master_plus_share   REAL,
    bachelor_plus_share REAL,
    loaded_at           TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (geography_id, date_id)
);

-- 13. O*NET AI Task Exposure — Engineering occupations benchmark (v2.5)
CREATE TABLE IF NOT EXISTS onet_task_engineering (
    task_uid             TEXT PRIMARY KEY,
    occ_code             TEXT NOT NULL,
    occ_title            TEXT NOT NULL,
    task_id              TEXT NOT NULL,
    task_text            TEXT NOT NULL,
    task_type            TEXT,
    digital_score        REAL,
    routine_score        REAL,
    cognitive_score      REAL,
    human_score          REAL,
    exposure_low         REAL,
    exposure_base        REAL,
    exposure_high        REAL,
    exposure_category    TEXT
);
-- 14. Multi-occupation salary view (Sprint 4 — Compare Professions, v2.8)
-- Used for cross-occupation comparison (salary + employment by state × year).
-- Excludes the 15-2051 crosswalk (only needed for Data Scientists).
CREATE VIEW IF NOT EXISTS v_salary_by_occupation AS
SELECT
    fs.date_id AS year,
    do.occ_code,
    do.occ_title,
    dg.state_code,
    dg.area_title,
    fs.measure,
    fs.estimate AS nominal_estimate,
    ROUND(fs.estimate * (cpi_base.cpi_value / cpi_cur.cpi_value), 2) AS real_estimate_2025,
    fs.value_status
FROM fact_salary fs
JOIN dim_occupation do ON fs.occupation_id = do.occupation_id
JOIN dim_geography dg ON fs.geography_id = dg.geography_id
JOIN fact_cpi cpi_cur
  ON fs.date_id = cpi_cur.date_id
 AND cpi_cur.series_id = 'CUUR0000SA0'
CROSS JOIN (
    SELECT cpi_value FROM fact_cpi
    WHERE date_id = 2025 AND series_id = 'CUUR0000SA0'
) cpi_base
WHERE fs.measure IN ('a_median', 'a_mean', 'a_pct10', 'a_pct25', 'a_pct75', 'a_pct90');

-- 15. O*NET AI Task Exposure — Popular professions benchmark (Sprint 4.4, v2.8)
CREATE TABLE IF NOT EXISTS onet_task_popular (
    task_uid             TEXT PRIMARY KEY,
    occ_code             TEXT NOT NULL,
    occ_title            TEXT NOT NULL,
    task_id              TEXT NOT NULL,
    task_text            TEXT NOT NULL,
    task_type            TEXT,
    digital_score        REAL,
    routine_score        REAL,
    cognitive_score      REAL,
    human_score          REAL,
    exposure_low         REAL,
    exposure_base        REAL,
    exposure_high        REAL,
    exposure_category    TEXT
);