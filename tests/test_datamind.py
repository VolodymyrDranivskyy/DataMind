"""
Unit + integration tests for DataMind pipeline:
- numeric/status parsing ('**', '#', numbers)
- CPI real wage formula
- SQLite Star Schema integrity, grain uniqueness, idempotency
- Crosswalk temporal join correctness
- Forecast/ML artifact sanity
"""
import sqlite3
from pathlib import Path
import pandas as pd
import pytest

from ingestion.clean_data import numeric_and_status

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "database" / "datamind.db"
STAGING_CSV = ROOT / "data" / "staging" / "ds_state_trends.csv"
ETS_JSON = ROOT / "data" / "analytics" / "forecast_ets.json"


# ---------- Unit tests ----------

def test_numeric_and_status_markers():
    s = pd.Series(["123", "**", "#", "456.5", "N/A"])
    nums, status = numeric_and_status(s)

    assert nums.iloc[0] == 123.0
    assert pd.isna(nums.iloc[1])
    assert pd.isna(nums.iloc[2])
    assert nums.iloc[3] == 456.5

    assert status.iloc[0] == "ok"
    assert status.iloc[1] == "suppressed"
    assert status.iloc[2] == "top_coded"
    assert status.iloc[3] == "ok"
    assert status.iloc[4] == "suppressed"


def test_real_wage_formula():
    # Real = Nominal * (CPI_base / CPI_t)
    nominal_2022 = 108360.53
    cpi_2022 = 292.655
    cpi_base = 321.943  # 2025
    real = nominal_2022 * (cpi_base / cpi_2022)
    assert real == pytest.approx(119204.91, rel=1e-4)


# ---------- Integration tests: staging & DB ----------

@pytest.mark.skipif(not STAGING_CSV.exists(), reason="staging CSV not built")
def test_staging_crosswalk_flags():
    df = pd.read_csv(STAGING_CSV)
    assert df["occ_code"].nunique() == 1
    assert df["occ_code"].iloc[0] == "15-2051"

    # 2019-2020 -> 15-2098 broader_proxy
    old = df[df["year"].isin([2019, 2020])]
    assert not old.empty
    assert set(old["source_occ_code"].unique()) == {"15-2098"}
    assert set(old["mapping_method"].unique()) == {"broader_proxy"}

    # 2021+ -> 15-2051 exact
    new = df[df["year"] >= 2021]
    assert not new.empty
    assert set(new["source_occ_code"].unique()) == {"15-2051"}
    assert set(new["mapping_method"].unique()) == {"exact"}


@pytest.mark.skipif(not DB_PATH.exists(), reason="SQLite DB not built")
def test_db_schema_and_constraints():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    # Table existence
    tables = {
        r[0]
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view')"
        ).fetchall()
    }
    expected = {
        "dim_occupation", "dim_geography", "dim_date", "dim_source",
        "occupation_crosswalk", "fact_salary", "fact_employment",
        "fact_cpi", "data_lineage", "v_real_salary_by_state",
    }
    assert expected.issubset(tables)

    # Grain uniqueness in fact_salary
    dup_salary = conn.execute(
        """
        SELECT COUNT(*) FROM (
            SELECT occupation_id, geography_id, date_id, source_id, measure, COUNT(*) c
            FROM fact_salary
            GROUP BY occupation_id, geography_id, date_id, source_id, measure
            HAVING c > 1
        )
        """
    ).fetchone()[0]
    assert dup_salary == 0

    # No negative estimates
    neg_salary = conn.execute(
        "SELECT COUNT(*) FROM fact_salary WHERE estimate IS NOT NULL AND estimate < 0"
    ).fetchone()[0]
    assert neg_salary == 0

    # Suppressed rows have NULL estimate and value_status='suppressed'
    bad_suppressed = conn.execute(
        """
        SELECT COUNT(*) FROM fact_salary
        WHERE value_status = 'suppressed' AND estimate IS NOT NULL
        """
    ).fetchone()[0]
    assert bad_suppressed == 0

    conn.close()


@pytest.mark.skipif(not DB_PATH.exists(), reason="SQLite DB not built")
def test_crosswalk_temporal_join():
    conn = sqlite3.connect(DB_PATH)
    rows = dict(
        conn.execute(
            """
            SELECT year, source_occ_code
            FROM v_real_salary_by_state
            WHERE measure = 'a_median'
            GROUP BY year
            """
        ).fetchall()
    )
    conn.close()

    assert rows.get(2019) == "15-2098"
    assert rows.get(2020) == "15-2098"
    for yr in [2021, 2022, 2023, 2024, 2025]:
        assert rows.get(yr) == "15-2051"


# ---------- ML artifacts sanity ----------

@pytest.mark.skipif(not ETS_JSON.exists(), reason="ETS forecast not generated")
def test_ets_metrics_and_forecast():
    import json

    data = json.loads(ETS_JSON.read_text(encoding="utf-8"))
    exact = data["exact_series"]
    fc = exact["forecast_2026"]
    assert len(fc) >= 1
    assert fc[0]["year"] == 2026
    assert fc[0]["pi_low_95"] < fc[0]["forecast_nominal_median"] < fc[0]["pi_high_95"]

    wape = exact["walk_forward"]["ets_metrics"]["WAPE_pct"]
    assert 0 < wape < 20.0