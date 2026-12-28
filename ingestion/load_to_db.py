import json
import sqlite3
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "database" / "datamind.db"
SCHEMA_PATH = ROOT / "database" / "schema.sql"
STAGING_CSV = ROOT / "data" / "staging" / "ds_state_trends.csv"
CPI_CSV = ROOT / "data" / "staging" / "cpi_annual.csv"
META_JSON = ROOT / "data" / "staging" / "ds_state_trends_meta.json"
ONET_EXPOSURE_CSV = ROOT / "data" / "analytics" / "onet_exposure.csv"
ONET_PEERS_CSV = ROOT / "data" / "analytics" / "onet_exposure_peers.csv"

BASE_YEAR = 2025
OCC_CODE = "15-2051"
OCC_TITLE = "Data Scientists"
SALARY_MEASURES = ["a_median", "a_mean", "a_pct10", "a_pct25", "a_pct75", "a_pct90"]


def upsert_geography(conn, area_code, state_code, area_title, area_type):
    conn.execute(
        """
        INSERT INTO dim_geography (area_code, state_code, area_title, area_type)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (area_code, area_type) DO UPDATE SET
            state_code = excluded.state_code,
            area_title = excluded.area_title
        """,
        (str(area_code), str(state_code), str(area_title), int(area_type)),
    )
    cur = conn.execute(
        "SELECT geography_id FROM dim_geography WHERE area_code = ? AND area_type = ?",
        (str(area_code), int(area_type)),
    )
    return cur.fetchone()[0]


def upsert_source(conn, source_name, dataset_code, release_year, file_sha256):
    conn.execute(
        """
        INSERT INTO dim_source (source_name, dataset_code, release_year, file_sha256)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (source_name, dataset_code) DO UPDATE SET
            release_year = excluded.release_year,
            file_sha256 = excluded.file_sha256,
            loaded_at = CURRENT_TIMESTAMP
        """,
        (source_name, dataset_code, release_year, file_sha256),
    )
    cur = conn.execute(
        "SELECT source_id FROM dim_source WHERE source_name = ? AND dataset_code = ?",
        (source_name, dataset_code),
    )
    return cur.fetchone()[0]


def main() -> None:
    if not STAGING_CSV.exists():
        raise FileNotFoundError(f"Staging CSV not found: {STAGING_CSV}")
    if not CPI_CSV.exists():
        raise FileNotFoundError(f"CPI CSV not found: {CPI_CSV}")
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Schema SQL not found: {SCHEMA_PATH}")

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(schema_sql)
    conn.commit()

    df = pd.read_csv(
        STAGING_CSV,
        dtype={"area": str, "prim_state": str, "occ_code": str, "source_occ_code": str},
    )
    cpi_df = pd.read_csv(CPI_CSV)
    meta = json.loads(META_JSON.read_text(encoding="utf-8")) if META_JSON.exists() else {}
    raw_files_meta = meta.get("raw_files", {})

    all_years = sorted(
        set(df["year"].dropna().astype(int)).union(
            set(cpi_df["year"].dropna().astype(int))
        )
    )
    for y in all_years:
        conn.execute(
            "INSERT OR IGNORE INTO dim_date (date_id, year, is_annual) VALUES (?, ?, 1)",
            (int(y), int(y)),
        )

    conn.execute(
        """
        INSERT INTO dim_occupation (occ_code, occ_title, soc_version)
        VALUES (?, ?, '2018')
        ON CONFLICT (occ_code) DO UPDATE SET
            occ_title = excluded.occ_title
        """,
        (OCC_CODE, OCC_TITLE),
    )
    occ_id = conn.execute(
        "SELECT occupation_id FROM dim_occupation WHERE occ_code = ?", (OCC_CODE,)
    ).fetchone()[0]

    # --- occupation_crosswalk (SCD Type 2) ---
    crosswalks = [
        (
            "BLS OEWS SOC", "15-2098", occ_id, "broader_proxy", 0.6,
            "Includes Data Scientists and Mathematical Science Occupations, All Other",
            2019, 2020,
        ),
        (
            "BLS OEWS SOC", "15-2051", occ_id, "exact", 1.0,
            "Dedicated SOC code for Data Scientists",
            2021, None,
        ),
    ]
    for cw in crosswalks:
        conn.execute(
            """
            INSERT INTO occupation_crosswalk
                (source_system, source_occupation_code, canonical_occupation_id,
                 mapping_method, mapping_confidence, comparability_note, valid_from, valid_to)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (source_system, source_occupation_code, valid_from) DO UPDATE SET
                canonical_occupation_id = excluded.canonical_occupation_id,
                mapping_method = excluded.mapping_method,
                mapping_confidence = excluded.mapping_confidence,
                comparability_note = excluded.comparability_note,
                valid_to = excluded.valid_to
            """,
            cw,
        )

    sal_rows_inserted = 0
    emp_rows_inserted = 0

    for _, row in df.iterrows():
        year = int(row["year"])
        area_code = str(row["area"])
        state_code = str(row["prim_state"])
        area_title = str(row["area_title"])

        geo_id = upsert_geography(conn, area_code, state_code, area_title, 2)

        file_meta = raw_files_meta.get(str(year), {})
        dataset_code = file_meta.get("file", f"state_M{year}_dl.xlsx")
        sha = file_meta.get("sha256")
        source_id = upsert_source(conn, "BLS OEWS", dataset_code, year, sha)

        tot_emp_raw = row.get("tot_emp")
        tot_emp_status = str(row.get("tot_emp_status") or "ok")
        tot_emp_val = None if pd.isna(tot_emp_raw) else int(float(tot_emp_raw))

        conn.execute(
            """
            INSERT INTO fact_employment
                (occupation_id, geography_id, date_id, source_id, employment, value_status, raw_value)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (occupation_id, geography_id, date_id, source_id) DO UPDATE SET
                employment = excluded.employment,
                value_status = excluded.value_status,
                loaded_at = CURRENT_TIMESTAMP
            """,
            (
                occ_id, geo_id, year, source_id,
                tot_emp_val, tot_emp_status,
                "**" if tot_emp_status == "suppressed" else None,
            ),
        )
        emp_rows_inserted += 1

        for measure in SALARY_MEASURES:
            val = row.get(measure)
            if measure == "a_median":
                status = str(row.get("median_status") or "ok")
            elif measure == "a_mean":
                status = str(row.get("mean_status") or "ok")
            else:
                status = "ok" if pd.notna(val) else "suppressed"

            estimate = None if pd.isna(val) else float(val)
            raw_marker = (
                "**" if status == "suppressed"
                else ("#" if status == "top_coded" else None)
            )

            conn.execute(
                """
                INSERT INTO fact_salary
                    (occupation_id, geography_id, date_id, source_id, measure, estimate, value_status, raw_value)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (occupation_id, geography_id, date_id, source_id, measure) DO UPDATE SET
                    estimate = excluded.estimate,
                    value_status = excluded.value_status,
                    raw_value = excluded.raw_value,
                    loaded_at = CURRENT_TIMESTAMP
                """,
                (
                    occ_id, geo_id, year, source_id,
                    measure, estimate, status, raw_marker,
                ),
            )
            sal_rows_inserted += 1

    cpi_source_id = upsert_source(conn, "BLS CPI-U", "CUUR0000SA0", 2026, None)
    for _, crow in cpi_df.iterrows():
        yr = int(crow["year"])
        conn.execute(
            """
            INSERT INTO fact_cpi (series_id, date_id, cpi_value, base_period)
            VALUES ('CUUR0000SA0', ?, ?, '1982-84=100')
            ON CONFLICT (series_id, date_id) DO UPDATE SET
                cpi_value = excluded.cpi_value
            """,
            (yr, float(crow["cpi_value"])),
        )
    # --- Multi-occupation salary/employment (Sprint 4.1, v2.8) ---
    MULTI_OCC_CSV = ROOT / "data" / "staging" / "multi_occupation_trends.csv"
    multi_occ_loaded = 0
    if MULTI_OCC_CSV.exists():
        multi_df = pd.read_csv(
            MULTI_OCC_CSV,
            dtype={"area": str, "prim_state": str, "occ_code": str},
        )
        for occ_code_m, occ_title_m in multi_df[["occ_code", "occ_title"]].drop_duplicates().values:
            conn.execute(
                """
                INSERT INTO dim_occupation (occ_code, occ_title, soc_version)
                VALUES (?, ?, '2018')
                ON CONFLICT (occ_code) DO UPDATE SET
                    occ_title = excluded.occ_title
                """,
                (str(occ_code_m), str(occ_title_m)),
            )

        for _, row in multi_df.iterrows():
            occ_code_m = str(row["occ_code"]).strip()
            occ_id_m = conn.execute(
                "SELECT occupation_id FROM dim_occupation WHERE occ_code = ?",
                (occ_code_m,),
            ).fetchone()[0]

            year = int(row["year"])
            area_code = str(row["area"])
            state_code = str(row["prim_state"])
            area_title = str(row["area_title"])

            geo_id = upsert_geography(conn, area_code, state_code, area_title, 2)

            # Source: one per year (same as main)
            file_meta = raw_files_meta.get(str(year), {})
            dataset_code = file_meta.get("file", f"state_M{year}_dl.xlsx")
            sha = file_meta.get("sha256")
            source_id = upsert_source(conn, "BLS OEWS", dataset_code, year, sha)

            # Employment
            tot_emp_raw = row.get("tot_emp")
            tot_emp_status = str(row.get("tot_emp_status") or "ok")
            tot_emp_val = None if pd.isna(tot_emp_raw) else int(float(tot_emp_raw))

            conn.execute(
                """
                INSERT INTO fact_employment
                    (occupation_id, geography_id, date_id, source_id, employment, value_status, raw_value)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (occupation_id, geography_id, date_id, source_id) DO UPDATE SET
                    employment = excluded.employment,
                    value_status = excluded.value_status,
                    loaded_at = CURRENT_TIMESTAMP
                """,
                (
                    occ_id_m, geo_id, year, source_id,
                    tot_emp_val, tot_emp_status,
                    "**" if tot_emp_status == "suppressed" else None,
                ),
            )

            # Salaries (long format)
            for measure in SALARY_MEASURES:
                val = row.get(measure)
                if measure == "a_median":
                    status = str(row.get("median_status") or "ok")
                elif measure == "a_mean":
                    status = str(row.get("mean_status") or "ok")
                else:
                    status = "ok" if pd.notna(val) else "suppressed"

                estimate = None if pd.isna(val) else float(val)
                raw_marker = "**" if status == "suppressed" else ("#" if status == "top_coded" else None)

                conn.execute(
                    """
                    INSERT INTO fact_salary
                        (occupation_id, geography_id, date_id, source_id, measure, estimate, value_status, raw_value)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (occupation_id, geography_id, date_id, source_id, measure) DO UPDATE SET
                        estimate = excluded.estimate,
                        value_status = excluded.value_status,
                        raw_value = excluded.raw_value,
                        loaded_at = CURRENT_TIMESTAMP
                    """,
                    (
                        occ_id_m, geo_id, year, source_id,
                        measure, estimate, status, raw_marker,
                    ),
                )
            multi_occ_loaded += 1


    # --- O*NET AI Task Exposure (Data Scientists only, v2.0) ---
    onet_loaded = 0
    if ONET_EXPOSURE_CSV.exists():
        onet_df = pd.read_csv(ONET_EXPOSURE_CSV)
        for _, r in onet_df.iterrows():
            conn.execute(
                """
                INSERT INTO onet_task
                    (task_id, occ_code, task_text, task_type,
                     digital_score, routine_score, cognitive_score, human_score,
                     exposure_low, exposure_base, exposure_high, exposure_category)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (task_id) DO UPDATE SET
                    occ_code = excluded.occ_code,
                    task_text = excluded.task_text,
                    task_type = excluded.task_type,
                    digital_score = excluded.digital_score,
                    routine_score = excluded.routine_score,
                    cognitive_score = excluded.cognitive_score,
                    human_score = excluded.human_score,
                    exposure_low = excluded.exposure_low,
                    exposure_base = excluded.exposure_base,
                    exposure_high = excluded.exposure_high,
                    exposure_category = excluded.exposure_category
                """,
                (
                    str(r["task_id"]),
                    "15-2051",
                    str(r["task_text"]),
                    str(r.get("task_type", "")),
                    float(r.get("digital_score", 0.0)),
                    float(r.get("routine_score", 0.0)),
                    float(r.get("cognitive_score", 0.0)),
                    float(r.get("human_score", 0.0)),
                    float(r.get("exposure_low", 0.0)),
                    float(r.get("exposure_base", 0.0)),
                    float(r.get("exposure_high", 0.0)),
                    str(r.get("exposure_category", "low")),
                ),
            )
            onet_loaded += 1

    # --- O*NET AI Task Exposure: Peer occupations benchmark (v2.1) ---
    onet_peers_loaded = 0
    if ONET_PEERS_CSV.exists():
        onet_peers_df = pd.read_csv(ONET_PEERS_CSV)
        for _, r in onet_peers_df.iterrows():
            conn.execute(
                """
                INSERT INTO onet_task_peers
                    (task_uid, occ_code, occ_title, task_id, task_text, task_type,
                     digital_score, routine_score, cognitive_score, human_score,
                     exposure_low, exposure_base, exposure_high, exposure_category)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (task_uid) DO UPDATE SET
                    occ_code = excluded.occ_code,
                    occ_title = excluded.occ_title,
                    task_id = excluded.task_id,
                    task_text = excluded.task_text,
                    task_type = excluded.task_type,
                    digital_score = excluded.digital_score,
                    routine_score = excluded.routine_score,
                    cognitive_score = excluded.cognitive_score,
                    human_score = excluded.human_score,
                    exposure_low = excluded.exposure_low,
                    exposure_base = excluded.exposure_base,
                    exposure_high = excluded.exposure_high,
                    exposure_category = excluded.exposure_category
                """,
                (
                    str(r["task_uid"]),
                    str(r["occ_code"]),
                    str(r["occ_title"]),
                    str(r["task_id"]),
                    str(r["task_text"]),
                    str(r.get("task_type", "")),
                    float(r.get("digital_score", 0.0)),
                    float(r.get("routine_score", 0.0)),
                    float(r.get("cognitive_score", 0.0)),
                    float(r.get("human_score", 0.0)),
                    float(r.get("exposure_low", 0.0)),
                    float(r.get("exposure_base", 0.0)),
                    float(r.get("exposure_high", 0.0)),
                    str(r.get("exposure_category", "low")),
                ),
            )
            onet_peers_loaded += 1

    # --- Census Education Context (v2.2) ---
    EDUCATION_CSV = ROOT / "data" / "staging" / "education_by_state.csv"
    edu_loaded = 0
    if EDUCATION_CSV.exists():
        edu_df = pd.read_csv(EDUCATION_CSV)
        for _, r in edu_df.iterrows():
            state_code = str(r["state_code"])
            # find geography_id by state_code (area_type=2)
            cur = conn.execute(
                "SELECT geography_id FROM dim_geography WHERE state_code = ? AND area_type = 2",
                (state_code,),
            )
            row = cur.fetchone()
            if not row:
                continue
            geo_id = row[0]
            year = int(r["year"])
            conn.execute(
                """
                INSERT INTO fact_education
                    (geography_id, date_id, total_pop_25plus,
                     bachelor_share, master_plus_share, bachelor_plus_share)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT (geography_id, date_id) DO UPDATE SET
                    total_pop_25plus = excluded.total_pop_25plus,
                    bachelor_share = excluded.bachelor_share,
                    master_plus_share = excluded.master_plus_share,
                    bachelor_plus_share = excluded.bachelor_plus_share,
                    loaded_at = CURRENT_TIMESTAMP
                """,
                (
                    geo_id,
                    year,
                    int(r["total_pop_25plus"]) if pd.notna(r["total_pop_25plus"]) else None,
                    float(r["bachelor_share"]) if pd.notna(r["bachelor_share"]) else None,
                    float(r["master_plus_share"]) if pd.notna(r["master_plus_share"]) else None,
                    float(r["bachelor_plus_share"]) if pd.notna(r["bachelor_plus_share"]) else None,
                ),
            )
            edu_loaded += 1
    # --- O*NET AI Task Exposure: Engineering occupations benchmark (v2.5) ---
    ONET_ENG_CSV = ROOT / "data" / "analytics" / "onet_exposure_engineering.csv"
    onet_eng_loaded = 0
    if ONET_ENG_CSV.exists():
        onet_eng_df = pd.read_csv(ONET_ENG_CSV)
        for _, r in onet_eng_df.iterrows():
            conn.execute(
                """
                INSERT INTO onet_task_engineering
                    (task_uid, occ_code, occ_title, task_id, task_text, task_type,
                     digital_score, routine_score, cognitive_score, human_score,
                     exposure_low, exposure_base, exposure_high, exposure_category)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (task_uid) DO UPDATE SET
                    occ_code = excluded.occ_code,
                    occ_title = excluded.occ_title,
                    task_id = excluded.task_id,
                    task_text = excluded.task_text,
                    task_type = excluded.task_type,
                    digital_score = excluded.digital_score,
                    routine_score = excluded.routine_score,
                    cognitive_score = excluded.cognitive_score,
                    human_score = excluded.human_score,
                    exposure_low = excluded.exposure_low,
                    exposure_base = excluded.exposure_base,
                    exposure_high = excluded.exposure_high,
                    exposure_category = excluded.exposure_category
                """,
                (
                    str(r["task_uid"]),
                    str(r["occ_code"]),
                    str(r["occ_title"]),
                    str(r["task_id"]),
                    str(r["task_text"]),
                    str(r.get("task_type", "")),
                    float(r.get("digital_score", 0.0)),
                    float(r.get("routine_score", 0.0)),
                    float(r.get("cognitive_score", 0.0)),
                    float(r.get("human_score", 0.0)),
                    float(r.get("exposure_low", 0.0)),
                    float(r.get("exposure_base", 0.0)),
                    float(r.get("exposure_high", 0.0)),
                    str(r.get("exposure_category", "low")),
                ),
            )
            onet_eng_loaded += 1

    # --- O*NET AI Task Exposure: Popular professions (Sprint 4.4, v2.8) ---
    ONET_POPULAR_CSV = ROOT / "data" / "analytics" / "onet_exposure_popular.csv"
    onet_popular_loaded = 0
    if ONET_POPULAR_CSV.exists():
        onet_popular_df = pd.read_csv(ONET_POPULAR_CSV)
        for _, r in onet_popular_df.iterrows():
            conn.execute(
                """
                INSERT INTO onet_task_popular
                    (task_uid, occ_code, occ_title, task_id, task_text, task_type,
                     digital_score, routine_score, cognitive_score, human_score,
                     exposure_low, exposure_base, exposure_high, exposure_category)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (task_uid) DO UPDATE SET
                    occ_code = excluded.occ_code,
                    occ_title = excluded.occ_title,
                    task_id = excluded.task_id,
                    task_text = excluded.task_text,
                    task_type = excluded.task_type,
                    digital_score = excluded.digital_score,
                    routine_score = excluded.routine_score,
                    cognitive_score = excluded.cognitive_score,
                    human_score = excluded.human_score,
                    exposure_low = excluded.exposure_low,
                    exposure_base = excluded.exposure_base,
                    exposure_high = excluded.exposure_high,
                    exposure_category = excluded.exposure_category
                """,
                (
                    str(r["task_uid"]),
                    str(r["occ_code"]),
                    str(r["occ_title"]),
                    str(r["task_id"]),
                    str(r["task_text"]),
                    str(r.get("task_type", "")),
                    float(r.get("digital_score", 0.0)),
                    float(r.get("routine_score", 0.0)),
                    float(r.get("cognitive_score", 0.0)),
                    float(r.get("human_score", 0.0)),
                    float(r.get("exposure_low", 0.0)),
                    float(r.get("exposure_base", 0.0)),
                    float(r.get("exposure_high", 0.0)),
                    str(r.get("exposure_category", "low")),
                ),
            )
            onet_popular_loaded += 1
    conn.execute(
        """
        INSERT INTO data_lineage (source_id, transformation, rows_affected, notes)
        VALUES (?, 'load_to_db.py', ?, ?)
        """,
        (
            cpi_source_id,
            sal_rows_inserted + emp_rows_inserted + onet_loaded + onet_peers_loaded + edu_loaded + onet_eng_loaded + multi_occ_loaded + onet_popular_loaded,
            "Staging CSV -> Star Schema (with crosswalk, O*NET exposure, peer benchmark and Census education)",
        ),
    )

    # VIEW з temporal join до crosswalk
    conn.execute("DROP VIEW IF EXISTS v_real_salary_by_state")
    conn.execute(
        f"""
        CREATE VIEW v_real_salary_by_state AS
        SELECT
            fs.date_id AS year,
            dg.state_code,
            dg.area_title,
            do.occ_code AS canonical_occ_code,
            oc.source_occupation_code AS source_occ_code,
            oc.mapping_method,
            oc.mapping_confidence,
            fs.measure,
            fs.estimate AS nominal_estimate,
            ROUND(fs.estimate * (cpi_base.cpi_value / cpi_cur.cpi_value), 2) AS real_estimate_{BASE_YEAR},
            fs.value_status
        FROM fact_salary fs
        JOIN dim_geography dg ON fs.geography_id = dg.geography_id
        JOIN dim_occupation do ON fs.occupation_id = do.occupation_id
        JOIN occupation_crosswalk oc
            ON oc.canonical_occupation_id = fs.occupation_id
           AND fs.date_id BETWEEN oc.valid_from AND COALESCE(oc.valid_to, 9999)
           AND oc.source_system = 'BLS OEWS SOC'
        JOIN fact_cpi cpi_cur
            ON fs.date_id = cpi_cur.date_id
           AND cpi_cur.series_id = 'CUUR0000SA0'
        CROSS JOIN (
            SELECT cpi_value FROM fact_cpi
            WHERE date_id = {BASE_YEAR} AND series_id = 'CUUR0000SA0'
        ) cpi_base
        WHERE fs.measure IN ('a_median', 'a_mean')
        """
    )

    conn.commit()

    print("=== Кількість рядків у таблицях ===", flush=True)
    for tbl in [
        "dim_occupation", "dim_geography", "dim_date", "dim_source",
        "occupation_crosswalk",
        "fact_salary", "fact_employment", "fact_cpi", "fact_education",
        "onet_task", "onet_task_peers", "onet_task_engineering", "onet_task_popular",
        "data_lineage",
    ]:

        cnt = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"{tbl:22}: {cnt}", flush=True)

    conn.close()
    print(f"\nБД збережено: {DB_PATH}", flush=True)


if __name__ == "__main__":
    main()