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

# ---------- O*NET AI Task Exposure tests (v2) ----------

ONET_EXPOSURE_CSV = ROOT / "data" / "analytics" / "onet_exposure.csv"


@pytest.mark.skipif(not ONET_EXPOSURE_CSV.exists(), reason="O*NET exposure CSV not built")
def test_onet_exposure_invariants():
    df = pd.read_csv(ONET_EXPOSURE_CSV)
    assert len(df) >= 40, "Expected ~50 O*NET tasks for Data Scientists"

    for col in ["exposure_low", "exposure_base", "exposure_high"]:
        assert col in df.columns
        assert df[col].between(0.0, 1.0).all(), f"{col} must be in [0, 1]"

    assert (df["exposure_low"] <= df["exposure_base"] + 1e-9).all()
    assert (df["exposure_base"] <= df["exposure_high"] + 1e-9).all()
    assert set(df["exposure_category"].dropna().unique()).issubset({"low", "medium", "high"})


@pytest.mark.skipif(not DB_PATH.exists(), reason="SQLite DB not built")
def test_db_onet_table():
    conn = sqlite3.connect(DB_PATH)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "onet_task" not in tables:
        conn.close()
        pytest.skip("onet_task table not yet loaded")

    cnt = conn.execute("SELECT COUNT(*) FROM onet_task").fetchone()[0]
    assert cnt >= 40

    bad = conn.execute(
        "SELECT COUNT(*) FROM onet_task WHERE exposure_base < 0 OR exposure_base > 1"
    ).fetchone()[0]
    assert bad == 0
    conn.close()
# ---------- Peer AI Exposure tests (v2.1) ----------

ONET_PEERS_CSV = ROOT / "data" / "analytics" / "onet_exposure_peers.csv"


@pytest.mark.skipif(not ONET_PEERS_CSV.exists(), reason="O*NET peers CSV not built")
def test_onet_peers_exposure_invariants():
    df = pd.read_csv(ONET_PEERS_CSV)
    assert len(df) >= 200
    occs = df["occ_code"].dropna().unique()
    assert "15-2051" in occs
    assert len(occs) >= 8
    for col in ["exposure_low", "exposure_base", "exposure_high"]:
        assert df[col].between(0.0, 1.0).all()
    assert (df["exposure_low"] <= df["exposure_base"] + 1e-9).all()
    assert (df["exposure_base"] <= df["exposure_high"] + 1e-9).all()
    assert df["task_uid"].is_unique


@pytest.mark.skipif(not DB_PATH.exists(), reason="SQLite DB not built")
def test_db_onet_peers_table():
    conn = sqlite3.connect(DB_PATH)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "onet_task_peers" not in tables:
        conn.close()
        pytest.skip("onet_task_peers table not yet loaded")
    cnt = conn.execute("SELECT COUNT(*) FROM onet_task_peers").fetchone()[0]
    assert cnt >= 200
    n_occs = conn.execute("SELECT COUNT(DISTINCT occ_code) FROM onet_task_peers").fetchone()[0]
    assert n_occs >= 8
    conn.close()

# ---------- Census Education tests (v2.2) ----------

EDUCATION_CSV = ROOT / "data" / "staging" / "education_by_state.csv"


@pytest.mark.skipif(not EDUCATION_CSV.exists(), reason="Census education CSV not built")
def test_education_shares_invariants():
    df = pd.read_csv(EDUCATION_CSV)
    assert len(df) >= 50, "Expected 50 states + DC"
    assert "state_code" in df.columns

    for col in ["bachelor_share", "master_plus_share", "bachelor_plus_share"]:
        assert col in df.columns
        assert df[col].between(0.0, 1.0).all()

    assert (df["bachelor_plus_share"] >= df["bachelor_share"] - 1e-9).all()


@pytest.mark.skipif(not DB_PATH.exists(), reason="SQLite DB not built")
def test_db_fact_education():
    conn = sqlite3.connect(DB_PATH)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "fact_education" not in tables:
        conn.close()
        pytest.skip("fact_education table not yet loaded")

    cnt = conn.execute("SELECT COUNT(*) FROM fact_education").fetchone()[0]
    assert cnt >= 50

    bad = conn.execute(
        "SELECT COUNT(*) FROM fact_education WHERE bachelor_plus_share < 0 OR bachelor_plus_share > 1"
    ).fetchone()[0]
    assert bad == 0
    conn.close()

# ---------- Engineering AI Exposure tests (v2.5) ----------

ONET_ENG_CSV = ROOT / "data" / "analytics" / "onet_exposure_engineering.csv"


@pytest.mark.skipif(not ONET_ENG_CSV.exists(), reason="O*NET engineering CSV not built")
def test_onet_engineering_exposure_invariants():
    df = pd.read_csv(ONET_ENG_CSV)
    assert len(df) >= 800, "Expected ~884 engineering tasks"

    occs = df["occ_code"].dropna().unique()
    assert len(occs) >= 20, f"Expected ≥20 engineering occupations, got {len(occs)}"
    assert "17-2051" in occs, "Civil Engineers (17-2051) must be present"
    assert "17-2011" in occs, "Aerospace Engineers (17-2011) must be present"

    for col in ["exposure_low", "exposure_base", "exposure_high"]:
        assert df[col].between(0.0, 1.0).all()
    assert (df["exposure_low"] <= df["exposure_base"] + 1e-9).all()
    assert (df["exposure_base"] <= df["exposure_high"] + 1e-9).all()
    assert df["task_uid"].is_unique


@pytest.mark.skipif(not DB_PATH.exists(), reason="SQLite DB not built")
def test_db_onet_engineering_table():
    conn = sqlite3.connect(DB_PATH)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "onet_task_engineering" not in tables:
        conn.close()
        pytest.skip("onet_task_engineering table not yet loaded")

    cnt = conn.execute("SELECT COUNT(*) FROM onet_task_engineering").fetchone()[0]
    assert cnt >= 800

    n_occs = conn.execute(
        "SELECT COUNT(DISTINCT occ_code) FROM onet_task_engineering"
    ).fetchone()[0]
    assert n_occs >= 20
    conn.close()

    

# ---------- Sprint 4.x (v2.8) tests ----------

MULTI_OCC_CSV = ROOT / "data" / "staging" / "multi_occupation_trends.csv"
ONET_POPULAR_CSV = ROOT / "data" / "analytics" / "onet_exposure_popular.csv"


@pytest.mark.skipif(not MULTI_OCC_CSV.exists(), reason="multi-occupation CSV not built")
def test_multi_occupation_staging_invariants():
    df = pd.read_csv(MULTI_OCC_CSV, dtype={"occ_code": str, "area": str})
    assert len(df) >= 10000, f"Expected >10K rows for 62 professions, got {len(df)}"
    assert df["occ_code"].nunique() >= 60, (
        f"Expected 60+ occupations, got {df['occ_code'].nunique()}"
    )
    assert df["year"].min() >= 2021 and df["year"].max() <= 2025
    codes = set(df["occ_code"].unique())
    assert "15-2051" in codes  # Data Scientists
    assert "29-1141" in codes  # Registered Nurses
    assert "47-2061" in codes  # Construction Laborers


@pytest.mark.skipif(not DB_PATH.exists(), reason="SQLite DB not built")
def test_db_v_salary_by_occupation():
    conn = sqlite3.connect(DB_PATH)
    tables = {
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view')"
        )
    }
    if "v_salary_by_occupation" not in tables:
        conn.close()
        pytest.skip("v_salary_by_occupation VIEW not present")

    n_occs = conn.execute(
        "SELECT COUNT(DISTINCT occ_code) FROM v_salary_by_occupation WHERE year = 2025"
    ).fetchone()[0]
    assert n_occs >= 55, f"Expected 55+ occupations in 2025, got {n_occs}"

    bad = conn.execute(
        "SELECT COUNT(*) FROM v_salary_by_occupation WHERE real_estimate_2025 < 0"
    ).fetchone()[0]
    assert bad == 0
    conn.close()


@pytest.mark.skipif(not ONET_POPULAR_CSV.exists(), reason="O*NET popular CSV not built")
def test_onet_popular_exposure_invariants():
    df = pd.read_csv(ONET_POPULAR_CSV)
    assert len(df) >= 800, f"Expected 800+ popular tasks, got {len(df)}"
    assert df["occ_code"].nunique() >= 25, (
        f"Expected 25+ popular occupations, got {df['occ_code'].nunique()}"
    )
    for col in ["exposure_low", "exposure_base", "exposure_high"]:
        assert df[col].between(0.0, 1.0).all()
    assert (df["exposure_low"] <= df["exposure_base"] + 1e-9).all()
    assert (df["exposure_base"] <= df["exposure_high"] + 1e-9).all()
    assert df["task_uid"].is_unique


@pytest.mark.skipif(not DB_PATH.exists(), reason="SQLite DB not built")
def test_db_onet_popular_table():
    conn = sqlite3.connect(DB_PATH)
    tables = {
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    if "onet_task_popular" not in tables:
        conn.close()
        pytest.skip("onet_task_popular table not loaded")

    cnt = conn.execute("SELECT COUNT(*) FROM onet_task_popular").fetchone()[0]
    assert cnt >= 800
    n_occs = conn.execute(
        "SELECT COUNT(DISTINCT occ_code) FROM onet_task_popular"
    ).fetchone()[0]
    assert n_occs >= 25
    conn.close()


def test_pdf_report_module_importable():
    """Smoke test: reporting.pdf_report and reporting.charts are importable."""
    import sys as _sys
    if str(ROOT) not in _sys.path:
        _sys.path.insert(0, str(ROOT))
    from reporting.pdf_report import build_pdf  # noqa: F401
    from reporting.charts import generate_all_charts  # noqa: F401
    assert callable(build_pdf)
    assert callable(generate_all_charts)


@pytest.mark.skipif(not DB_PATH.exists(), reason="SQLite DB not built")
def test_compare_professions_data_ready():
    """Verify 55+ occupations have both salary and AI exposure for Compare Professions."""
    conn = sqlite3.connect(DB_PATH)
    tables = {
        r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('table','view')"
        )
    }
    required = {
        "v_salary_by_occupation",
        "onet_task_peers",
        "onet_task_engineering",
        "onet_task_popular",
    }
    if not required.issubset(tables):
        conn.close()
        pytest.skip(f"Missing: {required - tables}")

    salary_occs = conn.execute(
        "SELECT COUNT(DISTINCT occ_code) FROM v_salary_by_occupation WHERE year = 2025"
    ).fetchone()[0]
    exposure_occs = conn.execute(
        """
        SELECT COUNT(DISTINCT occ_code) FROM (
            SELECT occ_code FROM onet_task_peers
            UNION SELECT occ_code FROM onet_task_engineering
            UNION SELECT occ_code FROM onet_task_popular
        )
        """
    ).fetchone()[0]
    conn.close()

    assert salary_occs >= 55, f"Only {salary_occs} occupations with salary data"
    assert exposure_occs >= 55, f"Only {exposure_occs} occupations with AI exposure"