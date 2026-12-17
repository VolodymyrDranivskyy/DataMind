-- DataMind Star Schema (SQLite-adapted for MVP 0.3)
-- У PostgreSQL: SERIAL/BIGSERIAL замість INTEGER PRIMARY KEY AUTOINCREMENT,
-- NUMERIC(12,2) замість REAL, TIMESTAMPTZ замість TEXT для дат.

PRAGMA foreign_keys = ON;

-- 1. Довідник професій (Dimension)
CREATE TABLE IF NOT EXISTS dim_occupation (
    occupation_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    occ_code        TEXT NOT NULL UNIQUE,     -- натуральний ключ SOC, напр. '15-2051'
    occ_title       TEXT NOT NULL,
    soc_version     TEXT DEFAULT '2018'
);

-- 2. Довідник географії (Dimension)
CREATE TABLE IF NOT EXISTS dim_geography (
    geography_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    area_code       TEXT NOT NULL,            -- код BLS AREA, напр. '53'
    state_code      TEXT,                     -- двобуквений код, напр. 'WA'
    area_title      TEXT NOT NULL,            -- 'Washington'
    area_type       INTEGER NOT NULL,         -- 2 = штат+DC, 3 = територія
    UNIQUE (area_code, area_type)
);

-- 3. Календар (Dimension)
-- Для річних даних date_id = year. Поля quarter/month залишені під майбутні місячні дані CPI/OEWS.
CREATE TABLE IF NOT EXISTS dim_date (
    date_id         INTEGER PRIMARY KEY,      -- напр. 2025
    year            INTEGER NOT NULL UNIQUE,
    quarter         INTEGER,
    month           INTEGER,
    is_annual       INTEGER NOT NULL DEFAULT 1 CHECK (is_annual IN (0, 1))
);

-- 4. Джерела даних (Dimension)
-- Один рядок = один завантажений файл/серія (для SHA256 та lineage).
CREATE TABLE IF NOT EXISTS dim_source (
    source_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    source_name     TEXT NOT NULL,            -- 'BLS OEWS', 'BLS CPI-U'
    dataset_code    TEXT NOT NULL,            -- 'state_M2023_dl.xlsx' або 'CUUR0000SA0'
    release_year    INTEGER,
    file_sha256     TEXT,
    loaded_at       TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (source_name, dataset_code)
);

-- 5. Факти: зарплати (Long format!)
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
    estimate        REAL,                     -- NULL, якщо suppressed
    value_status    TEXT NOT NULL CHECK (value_status IN ('ok', 'suppressed', 'top_coded')),
    raw_value       TEXT,                     -- оригінальний маркер ('**', '#') за потреби
    loaded_at       TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (occupation_id, geography_id, date_id, source_id, measure)
);

-- 6. Факти: зайнятість
-- Grain: occupation_id × geography_id × date_id × source_id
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
    series_id       TEXT NOT NULL,            -- 'CUUR0000SA0'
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