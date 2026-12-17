import json
import sqlite3
from pathlib import Path
import pandas as pd

DB_PATH = Path("database/datamind.db")
SCHEMA_PATH = Path("database/schema.sql")
STAGING_CSV = Path("data/staging/ds_state_trends.csv")
CPI_CSV = Path("data/staging/cpi_annual.csv")
META_JSON = Path("data/staging/ds_state_trends_meta.json")

BASE_YEAR = 2025
OCC_CODE = "15-2051"
OCC_TITLE = "Data Scientists"
SALARY_MEASURES = ["a_median", "a_mean", "a_pct10", "a_pct25", "a_pct75", "a_pct90"]


def get_or_create_dim(conn, sql_select, params, sql_insert, insert_params):
    cur = conn.execute(sql_select, params)
    row = cur.fetchone()
    if row:
        return row[0]
    cur = conn.execute(sql_insert, insert_params)
    return cur.lastrowid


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
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    # 1. Створюємо БД і виконуємо схему
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(schema_sql)
    conn.commit()

    # 2. Читаємо staging
    df = pd.read_csv(
        STAGING_CSV,
        dtype={"area": str, "prim_state": str, "occ_code": str},
    )
    cpi_df = pd.read_csv(CPI_CSV)
    meta = json.loads(META_JSON.read_text(encoding="utf-8")) if META_JSON.exists() else {}
    raw_files_meta = meta.get("raw_files", {})

    # 3. Заповнюємо dim_date для всіх років (з CPI і з зарплат)
    all_years = sorted(set(df["year"].dropna().astype(int)).union(set(cpi_df["year"].dropna().astype(int))))
    for y in all_years:
        conn.execute(
            "INSERT OR IGNORE INTO dim_date (date_id, year, is_annual) VALUES (?, ?, 1)",
            (int(y), int(y)),
        )

    # 4. Заповнюємо dim_occupation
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

    # 5. Завантажуємо факти по кожному рядку staging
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

        # --- fact_employment ---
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

        # --- fact_salary (unpivot) ---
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
                    occ_id, geo_id, year, source_id,
                    measure, estimate, status, raw_marker,
                ),
            )
            sal_rows_inserted += 1

    # 6. Завантажуємо fact_cpi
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

    # 7. Lineage запис
    conn.execute(
        """
        INSERT INTO data_lineage (source_id, transformation, rows_affected, notes)
        VALUES (?, 'load_to_db.py', ?, ?)
        """,
        (cpi_source_id, sal_rows_inserted + emp_rows_inserted, "Staging CSV -> Star Schema"),
    )

    # 8. Аналітичний VIEW для реальних зарплат (SQL JOIN + CPI)
    conn.execute("DROP VIEW IF EXISTS v_real_salary_by_state")
    conn.execute(
        f"""
        CREATE VIEW v_real_salary_by_state AS
        SELECT
            fs.date_id AS year,
            dg.state_code,
            dg.area_title,
            do.occ_code,
            fs.measure,
            fs.estimate AS nominal_estimate,
            ROUND(fs.estimate * (cpi_base.cpi_value / cpi_cur.cpi_value), 2) AS real_estimate_{BASE_YEAR},
            fs.value_status
        FROM fact_salary fs
        JOIN dim_geography dg ON fs.geography_id = dg.geography_id
        JOIN dim_occupation do ON fs.occupation_id = do.occupation_id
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

    # 9. Перевірочні запити
    print("=== Кількість рядків у таблицях ===")
    for tbl in [
        "dim_occupation", "dim_geography", "dim_date", "dim_source",
        "fact_salary", "fact_employment", "fact_cpi", "data_lineage"
    ]:
        cnt = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"{tbl:16}: {cnt}")

    print("\n=== Приховані / non-ok статуси у fact_salary ===")
    for row in conn.execute(
        """
        SELECT date_id AS year, value_status, COUNT(*) AS cnt
        FROM fact_salary
        WHERE value_status != 'ok'
        GROUP BY date_id, value_status
        ORDER BY date_id
        """
    ):
        print(row)

    print("\n=== Топ-5 штатів за реальною медіаною 2025 (SQL JOIN + Window Function) ===")
    query_top = f"""
    WITH ranked AS (
        SELECT
            year,
            area_title,
            state_code,
            nominal_estimate,
            real_estimate_{BASE_YEAR},
            RANK() OVER (ORDER BY real_estimate_{BASE_YEAR} DESC) AS rnk
        FROM v_real_salary_by_state
        WHERE year = {BASE_YEAR} AND measure = 'a_median' AND real_estimate_{BASE_YEAR} IS NOT NULL
    )
    SELECT rnk, area_title, state_code, nominal_estimate, real_estimate_{BASE_YEAR}
    FROM ranked
    WHERE rnk <= 5
    ORDER BY rnk
    """
    for r in conn.execute(query_top):
        print(f"#{r[0]:<2} {r[1]:<22} ({r[2]})  nominal=${r[3]:,.0f}  real=${r[4]:,.0f}")

    print("\n=== Річна зміна реальної медіани (LAG) для Washington та California ===")
    query_yoy = f"""
    WITH base AS (
        SELECT year, area_title, real_estimate_{BASE_YEAR} AS real_med
        FROM v_real_salary_by_state
        WHERE measure = 'a_median' AND state_code IN ('WA', 'CA')
    )
    SELECT
        area_title,
        year,
        ROUND(real_med, 0) AS real_med,
        ROUND(
            100.0 * (real_med - LAG(real_med) OVER (PARTITION BY area_title ORDER BY year))
            / LAG(real_med) OVER (PARTITION BY area_title ORDER BY year),
            2
        ) AS yoy_pct
    FROM base
    ORDER BY area_title, year
    """
    for r in conn.execute(query_yoy):
        yoy = f"{r[3]:+.2f}%" if r[3] is not None else "   n/a"
        print(f"{r[0]:<12} {r[1]}  ${r[2]:,.0f}  {yoy}")

    conn.close()
    print(f"\nБД збережено: {DB_PATH}")


if __name__ == "__main__":
    main()