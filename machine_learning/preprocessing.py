import sqlite3
from pathlib import Path
import pandas as pd

DB_PATH = Path("database/datamind.db")
OUT_DIR = Path("data/analytics")
NATIONAL_CSV = OUT_DIR / "national_proxy.csv"
PANEL_CSV = OUT_DIR / "panel_dataset.csv"
BASE_YEAR = 2025


def load_base_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    salary_sql = """
        SELECT
            year,
            state_code,
            area_title,
            source_occ_code,
            mapping_method,
            mapping_confidence,
            nominal_estimate,
            real_estimate_2025,
            value_status
        FROM v_real_salary_by_state
        WHERE measure = 'a_median'
    """
    sal = pd.read_sql_query(salary_sql, conn)

    emp_sql = """
        SELECT
            fe.date_id AS year,
            dg.state_code,
            dg.area_title,
            fe.employment,
            fe.value_status AS emp_status
        FROM fact_employment fe
        JOIN dim_geography dg ON dg.geography_id = fe.geography_id
        JOIN dim_occupation do ON do.occupation_id = fe.occupation_id
        WHERE do.occ_code = '15-2051'
    """
    emp = pd.read_sql_query(emp_sql, conn)
    conn.close()
    return sal, emp


def build_national_proxy(sal: pd.DataFrame, emp: pd.DataFrame) -> pd.DataFrame:
    merged = sal.merge(
        emp[["year", "state_code", "employment"]],
        on=["year", "state_code"],
        how="left",
    )
    merged = merged.dropna(subset=["nominal_estimate", "real_estimate_2025"]).copy()
    merged["w"] = merged["employment"].fillna(0.0)
    merged["w_nom"] = merged["nominal_estimate"] * merged["w"]
    merged["w_real"] = merged["real_estimate_2025"] * merged["w"]

    proxy = (
        merged.groupby(["year", "mapping_method"], as_index=False)
        .agg(
            n_states=("state_code", "nunique"),
            total_emp=("w", "sum"),
            sum_w_nom=("w_nom", "sum"),
            sum_w_real=("w_real", "sum"),
        )
    )
    proxy["proxy_nominal_median"] = proxy["sum_w_nom"] / proxy["total_emp"]
    proxy["proxy_real_median_2025"] = proxy["sum_w_real"] / proxy["total_emp"]
    proxy = proxy.sort_values("year").reset_index(drop=True)
    return proxy[
        [
            "year",
            "mapping_method",
            "n_states",
            "total_emp",
            "proxy_nominal_median",
            "proxy_real_median_2025",
        ]
    ]


def build_panel(sal: pd.DataFrame, emp: pd.DataFrame) -> pd.DataFrame:
    panel = sal.merge(
        emp[["year", "state_code", "employment"]],
        on=["year", "state_code"],
        how="left",
    ).sort_values(["state_code", "year"]).reset_index(drop=True)

    # Лаги по штату (тільки минулі роки — без leakage)
    panel["lag_nominal_median"] = (
        panel.groupby("state_code")["nominal_estimate"].shift(1)
    )
    panel["lag_employment"] = (
        panel.groupby("state_code")["employment"].shift(1)
    )
    return panel


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sal, emp = load_base_tables()

    proxy = build_national_proxy(sal, emp)
    proxy.to_csv(NATIONAL_CSV, index=False)
    print("=== National proxy (2019–2025) ===")
    print(proxy.to_string(index=False))

    panel = build_panel(sal, emp)
    panel.to_csv(PANEL_CSV, index=False)

    exact_panel = panel[panel["mapping_method"] == "exact"]
    print(f"\nPanel saved: {PANEL_CSV} ({len(panel)} rows)")
    print(f"Exact-only panel: {len(exact_panel)} rows, years: {sorted(exact_panel['year'].unique().tolist())}")
    print(f"Rows with valid lag_nominal (exact): {exact_panel['lag_nominal_median'].notna().sum()}")


if __name__ == "__main__":
    main()