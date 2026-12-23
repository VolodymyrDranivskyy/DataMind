import json
import sqlite3
from pathlib import Path
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="DataMind — Data Scientists (SQLite + ML + AI Exposure)",
    layout="wide",
)

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "database" / "datamind.db"
SCHEMA_PATH = ROOT / "database" / "schema.sql"
BASE_YEAR = 2025
ANALYTICS_DIR = ROOT / "data" / "analytics"
STAGING_DIR = ROOT / "data" / "staging"

REQUIRED_TABLES = {
    "dim_occupation",
    "dim_geography",
    "dim_date",
    "dim_source",
    "occupation_crosswalk",
    "fact_salary",
    "fact_employment",
    "fact_cpi",
    "fact_education", 
    "data_lineage",
    "onet_task",
    "v_real_salary_by_state",
}


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def db_signature() -> tuple[int, int]:
    """Return (mtime_ns, size) to use as a cache key for DB-dependent loaders."""
    if not DB_PATH.exists():
        return (0, 0)
    stat = DB_PATH.stat()
    return (stat.st_mtime_ns, stat.st_size)


def ensure_db() -> None:
    """
    Build or migrate SQLite DB from committed staging/analytics CSVs if:
    - DB file does not exist
    - required tables/views are missing
    - onet_task row count mismatches committed onet_exposure.csv
    """
    need_load = False

    if not DB_PATH.exists():
        need_load = True
    else:
        try:
            conn = sqlite3.connect(DB_PATH)
            existing = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type IN ('table','view')"
                ).fetchall()
            }
            missing = REQUIRED_TABLES - existing
            if missing:
                need_load = True
            else:
                # Check O*NET task count against committed CSV (if CSV exists)
                onet_csv = ANALYTICS_DIR / "onet_exposure.csv"
                expected_onet = len(pd.read_csv(onet_csv)) if onet_csv.exists() else 0
                actual_onet = conn.execute("SELECT COUNT(*) FROM onet_task").fetchone()[0]
                if expected_onet > 0 and actual_onet != expected_onet:
                    need_load = True

                # Basic sanity: fact_salary must not be empty
                actual_salary = conn.execute("SELECT COUNT(*) FROM fact_salary").fetchone()[0]
                if actual_salary == 0:
                    need_load = True
            conn.close()
        except Exception:
            need_load = True

    if not need_load:
        return

    st.info(f"Building/updating SQLite database at {DB_PATH} ...")
    with st.spinner("Building/updating SQLite database from staging CSVs..."):
        try:
            import sys
            if str(ROOT) not in sys.path:
                sys.path.insert(0, str(ROOT))
            from ingestion.load_to_db import main as load_main
            load_main()
            # Clear all cached data after DB rebuild
            st.cache_data.clear()
            st.success("SQLite database is ready.")
        except Exception as e:
            st.error(f"Failed to build SQLite DB from staging files: {e}")
            st.stop()


# Ensure DB is ready BEFORE calling any cached loaders
ensure_db()

# Capture DB signature after ensure_db so cache keys reflect current DB
DB_SIG = db_signature()


@st.cache_data(ttl=3600)
def load_salary_view(include_broader: bool, db_sig: tuple) -> pd.DataFrame:
    conn = get_conn()
    where = "1=1" if include_broader else "mapping_method = 'exact'"
    df = pd.read_sql_query(
        f"SELECT * FROM v_real_salary_by_state WHERE {where}", conn
    )
    conn.close()
    return df


@st.cache_data(ttl=3600)
def load_employment(db_sig: tuple) -> pd.DataFrame:
    conn = get_conn()
    sql = """
        SELECT fe.date_id AS year, dg.state_code, dg.area_title,
               fe.employment, fe.value_status
        FROM fact_employment fe
        JOIN dim_geography dg ON dg.geography_id = fe.geography_id
        JOIN dim_occupation do ON do.occupation_id = fe.occupation_id
        WHERE do.occ_code = '15-2051'
    """
    df = pd.read_sql_query(sql, conn)
    conn.close()
    return df


@st.cache_data(ttl=3600)
def load_dq(db_sig: tuple) -> pd.DataFrame:
    conn = get_conn()
    sql = """
        SELECT date_id AS year, COUNT(*) AS total_rows, COUNT(estimate) AS non_null_rows,
               SUM(CASE WHEN value_status='suppressed' THEN 1 ELSE 0 END) AS suppressed_rows,
               SUM(CASE WHEN value_status='top_coded' THEN 1 ELSE 0 END) AS top_coded_rows,
               ROUND(100.0*SUM(CASE WHEN value_status='suppressed' THEN 1 ELSE 0 END)/COUNT(*), 2) AS suppressed_pct
        FROM fact_salary GROUP BY date_id ORDER BY date_id
    """
    df = pd.read_sql_query(sql, conn)
    conn.close()
    return df


def load_onet(db_sig: tuple) -> pd.DataFrame:
    """Small query (~54 rows): read directly, no stale cache risk."""
    conn = get_conn()
    try:
        df = pd.read_sql_query(
            "SELECT * FROM onet_task ORDER BY exposure_base DESC", conn
        )
    except Exception:
        df = pd.DataFrame()
    conn.close()
    return df

@st.cache_data(ttl=3600)
def load_education(db_sig: tuple) -> pd.DataFrame:
    conn = get_conn()
    try:
        df = pd.read_sql_query(
            """
            SELECT
                dg.state_code,
                dg.area_title,
                fe.bachelor_share,
                fe.master_plus_share,
                fe.bachelor_plus_share,
                v.real_estimate_2025 AS real_median_2025
            FROM fact_education fe
            JOIN dim_geography dg ON dg.geography_id = fe.geography_id
            JOIN v_real_salary_by_state v
              ON v.state_code = dg.state_code
             AND v.year = 2025
             AND v.measure = 'a_median'
             AND v.real_estimate_2025 IS NOT NULL
            WHERE fe.date_id = 2023
            """,
            conn,
        )
    except Exception as e:
        print(f"load_education query failed: {e}", flush=True)
        df = pd.DataFrame()
    conn.close()
    return df



@st.cache_data(ttl=3600)
def load_meta() -> dict:
    p = STAGING_DIR / "ds_state_trends_meta.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


@st.cache_data(ttl=3600)
def load_ml_artifacts():
    ets_csv = ANALYTICS_DIR / "forecast_ets.csv"
    ets_json = ANALYTICS_DIR / "forecast_ets.json"
    ridge_json = ANALYTICS_DIR / "panel_ridge_metrics.json"
    ridge_fc = ANALYTICS_DIR / "panel_forecast_2026.csv"

    ets_df = pd.read_csv(ets_csv) if ets_csv.exists() else pd.DataFrame()
    ets_meta = (
        json.loads(ets_json.read_text(encoding="utf-8")) if ets_json.exists() else {}
    )
    ridge_meta = (
        json.loads(ridge_json.read_text(encoding="utf-8"))
        if ridge_json.exists()
        else {}
    )
    ridge_df = (
        pd.read_csv(ridge_fc, dtype={"state_code": str})
        if ridge_fc.exists()
        else pd.DataFrame()
    )
    return ets_df, ets_meta, ridge_meta, ridge_df


include_broader = st.sidebar.checkbox(
    "Include 2019–2020 (SOC 15-2098, broader proxy)",
    value=False,
    help="2019–2020 use broader SOC category 15-2098 (mapping confidence 0.6).",
)

sal = load_salary_view(include_broader, DB_SIG)
emp = load_employment(DB_SIG)
dq = load_dq(DB_SIG)
edu = load_education(DB_SIG)
onet = load_onet(DB_SIG)
meta = load_meta()
ets_df, ets_meta, ridge_meta, ridge_df = load_ml_artifacts()

sal_med = (
    sal[sal["measure"] == "a_median"]
    .dropna(subset=[f"real_estimate_{BASE_YEAR}"])
    .copy()
)
sal_mean = (
    sal[sal["measure"] == "a_mean"]
    .dropna(subset=[f"real_estimate_{BASE_YEAR}"])
    .copy()
)

years = sorted(sal_med["year"].unique().tolist())
last_year = max(years)
last_df = sal_med[sal_med["year"] == last_year].copy()

st.title("DataMind — Data Scientists (SOC 15-2051)")
st.caption(
    f"Source: BLS OEWS State + BLS CPI-U (base {BASE_YEAR}). "
    f"Real wages adjusted to {BASE_YEAR} dollars. Loaded from SQLite Star Schema."
)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Data Years", f"{min(years)}–{last_year}")
c2.metric(f"States + DC ({last_year})", last_df["state_code"].nunique())
c3.metric("Suppressed cells (all years)", int(dq["suppressed_rows"].sum()))
if not last_df.empty:
    top_row = last_df.sort_values(
        f"real_estimate_{BASE_YEAR}", ascending=False
    ).iloc[0]
    c4.metric(
        f"Max Real Median ({last_year})",
        f"${top_row[f'real_estimate_{BASE_YEAR}']:,.0f}",
        top_row["area_title"],
    )

st.divider()

tab_trend, tab_compare, tab_sql, tab_ml, tab_onet, tab_edu, tab_dq = st.tabs(
    [
        "Trend & Overview",
        "State Comparison",
        "SQL Analytics",
        "Forecast & ML",
        "AI Task Exposure",
        "Education Context",
        "Data Quality",
    ]
)

with tab_trend:
    st.subheader("Wage Dynamics Over Time")
    ALL_STATES = "All states (employment-weighted proxy)"
    state_options = [ALL_STATES] + sorted(
        sal_med["area_title"].dropna().unique().tolist()
    )
    selected_state = st.selectbox(
        "Select state or aggregate", state_options, index=0
    )

    if selected_state == ALL_STATES:
        merged = sal_med.merge(
            emp[["year", "state_code", "employment"]],
            on=["year", "state_code"],
            how="left",
        )
        merged["w"] = merged["employment"].fillna(0)
        merged["w_real"] = merged[f"real_estimate_{BASE_YEAR}"] * merged["w"]
        merged["w_nom"] = merged["nominal_estimate"] * merged["w"]
        trend = (
            merged.groupby("year")
            .agg(
                sum_w=("w", "sum"),
                sum_real=("w_real", "sum"),
                sum_nom=("w_nom", "sum"),
                n_states=("state_code", "nunique"),
            )
            .reset_index()
        )
        trend["Real Median (proxy)"] = trend["sum_real"] / trend["sum_w"]
        trend["Nominal Median (proxy)"] = trend["sum_nom"] / trend["sum_w"]
        plot_col = "Real Median (proxy)"
        st.caption(
            "Employment-weighted proxy across states (may differ from official BLS national estimate)."
        )
    else:
        trend = (
            sal_med[sal_med["area_title"] == selected_state]
            .sort_values("year")
            .copy()
        )
        trend["Real Median"] = trend[f"real_estimate_{BASE_YEAR}"]
        trend["Nominal Median"] = trend["nominal_estimate"]
        plot_col = "Real Median"
        st.caption(f"State: {selected_state}")

    st.line_chart(trend.set_index("year")[[plot_col]])
    with st.expander("Show trend table"):
        st.dataframe(trend, width="stretch")

with tab_compare:
    st.subheader(f"State Comparison ({last_year})")
    metric_choice = st.radio(
        "Metric",
        [f"Real Median ({BASE_YEAR} USD)", "Nominal Median"],
        horizontal=True,
    )
    sort_col = (
        f"real_estimate_{BASE_YEAR}"
        if metric_choice.startswith("Real")
        else "nominal_estimate"
    )
    max_n = max(10, int(last_df["area_title"].nunique()))
    top_n = st.slider("Show top N states", 10, max_n, min(20, max_n))
    chart_df = last_df.sort_values(sort_col, ascending=False).head(top_n)
    st.bar_chart(chart_df, x="area_title", y=sort_col, sort=f"-{sort_col}")
    with st.expander("Show state table"):
        cols = [
            "year",
            "state_code",
            "area_title",
            "source_occ_code",
            "mapping_method",
            "mapping_confidence",
            "nominal_estimate",
            f"real_estimate_{BASE_YEAR}",
            "value_status",
        ]
        cols = [c for c in cols if c in last_df.columns]
        st.dataframe(
            last_df.sort_values(sort_col, ascending=False)[cols], width="stretch"
        )

with tab_sql:
    st.subheader("SQL Analytics: Rank Dynamics, Mean–Median Gap, National Proxy")
    if not last_df.empty:
        merged_last = last_df.merge(
            emp[["year", "state_code", "employment"]],
            on=["year", "state_code"],
            how="left",
        )
        w_sum = (
            merged_last[f"real_estimate_{BASE_YEAR}"]
            * merged_last["employment"].fillna(0)
        ).sum()
        emp_sum = merged_last["employment"].fillna(0).sum()
        proxy = w_sum / emp_sum if emp_sum else None
        if proxy:
            st.metric(
                "Employment-weighted national proxy (real median)",
                f"${proxy:,.0f}",
            )
        if not sal_mean.empty:
            last_mean = (
                sal_mean[sal_mean["year"] == last_year][
                    ["state_code", "area_title", f"real_estimate_{BASE_YEAR}"]
                ]
                .rename(columns={f"real_estimate_{BASE_YEAR}": "real_mean"})
            )
            gap_df = (
                last_df[["state_code", "area_title", f"real_estimate_{BASE_YEAR}"]]
                .rename(columns={f"real_estimate_{BASE_YEAR}": "real_median"})
                .merge(last_mean, on=["state_code", "area_title"], how="inner")
            )
            gap_df["mean_minus_median_pct"] = (
                100.0
                * (gap_df["real_mean"] - gap_df["real_median"])
                / gap_df["real_median"]
            )
            st.markdown("**Top 10 Mean–Median Gaps (2025)**")
            st.dataframe(
                gap_df.sort_values("mean_minus_median_pct", ascending=False).head(
                    10
                ),
                width="stretch",
            )

with tab_ml:
    st.subheader("Forecast & ML (Nominal Median, 2026)")
    st.caption(
        "Nominal forecasts are produced to avoid cascading CPI errors; real wages are shown historically only. "
        "Walk-forward validation uses chronological folds (no random shuffle)."
    )

    if not ets_df.empty and ets_meta:
        exact_meta = ets_meta.get("exact_series", {})
        fc_rows = exact_meta.get("forecast_2026", [])
        ets_m = exact_meta.get("walk_forward", {}).get("ets_metrics", {})
        naive_m = exact_meta.get("walk_forward", {}).get("naive_metrics", {})

        col_a, col_b, col_c = st.columns([1, 1.4, 1])
        if fc_rows:
            fc0 = fc_rows[0]
            col_a.metric("ETS Forecast 2026 (nominal proxy)", f"${fc0['forecast_nominal_median']:,.0f}")
            col_b.metric(
                "95% Prediction Interval (2026)",
                f"${fc0['pi_low_95']/1000:.1f}k – ${fc0['pi_high_95']/1000:.1f}k",
            )
        col_c.metric("ETS WAPE (exact, walk-forward)", f"{ets_m.get('WAPE_pct', float('nan')):.2f}%")

        st.markdown("**National proxy: actuals (2021–2025) + ETS forecast (2026) with 95% prediction interval**")
        import altair as alt

        hist = ets_df[ets_df["type"] == "actual"][["year", "value"]].copy()
        hist["type"] = "actual"
        fc_only = ets_df[ets_df["type"] == "forecast"][["year", "value", "pi_low_95", "pi_high_95"]].copy()
        fc_only["type"] = "forecast"

        plot_df = pd.concat([hist, fc_only], ignore_index=True).sort_values("year")

        last_actual = plot_df[plot_df["type"] == "actual"].sort_values("year").iloc[-1]
        band_rows = [{
            "year": int(last_actual["year"]),
            "pi_low_95": float(last_actual["value"]),
            "pi_high_95": float(last_actual["value"]),
        }]
        for _, r in fc_only.iterrows():
            band_rows.append({
                "year": int(r["year"]),
                "pi_low_95": float(r["pi_low_95"]),
                "pi_high_95": float(r["pi_high_95"]),
            })
        band_df = pd.DataFrame(band_rows)

        band = (
            alt.Chart(band_df)
            .mark_area(opacity=0.25, color="#ff7f0e")
            .encode(
                x=alt.X("year:O", title="Year"),
                y=alt.Y("pi_low_95:Q", title="Nominal proxy median (USD)"),
                y2="pi_high_95:Q",
            )
        )
        lines_chart = (
            alt.Chart(plot_df)
            .mark_line(point=True)
            .encode(
                x=alt.X("year:O", title="Year"),
                y=alt.Y("value:Q", title="Nominal proxy median (USD)"),
                color=alt.Color(
                    "type:N",
                    title="Series",
                    scale=alt.Scale(domain=["actual", "forecast"], range=["#1f77b4", "#ff7f0e"]),
                ),
            )
        )
        st.altair_chart((band + lines_chart).properties(height=360), width="stretch")
        st.caption(
            "Shaded band = 95% prediction interval for the 2026 ETS forecast "
            "(walk-forward RMSE-based with t-multiplier for short series; t_crit=3.18, df≈3)."
        )

        st.markdown("**Walk-forward metrics: ETS (damped Holt) vs Naive — exact series**")
        m_df = pd.DataFrame([
            {"model": "ETS (damped Holt)", **ets_m},
            {"model": "Naive (last value)", **naive_m},
        ])
        st.dataframe(m_df, width="stretch")

        with st.expander("Forecast table (2026)"):
            st.dataframe(pd.DataFrame(fc_rows), width="stretch")
    else:
        st.info("Run `python machine_learning/forecast_ets.py` to generate ETS artifacts.")

    st.divider()
    if ridge_meta and not ridge_df.empty:
        st.markdown("**Panel Ridge (state × year): walk-forward overall metrics**")
        r_df = pd.DataFrame([
            {"model": "Panel Ridge(alpha=1.0)", **ridge_meta.get("overall_ridge", {})},
            {"model": "Naive (lag median)", **ridge_meta.get("overall_naive", {})},
        ])
        st.dataframe(r_df, width="stretch")

        st.markdown("**Top 10 states — Ridge nominal forecast 2026**")
        show_cols = ["state_code", "area_title", "nominal_2025", "forecast_nominal_2026", "implied_yoy_pct"]
        show_cols = [c for c in show_cols if c in ridge_df.columns]
        st.dataframe(ridge_df[show_cols].head(10), width="stretch")

        st.caption(
            "Methodological note: national ETS WAPE (~1.4%) is much lower than state-level panel WAPE (~7%) "
            "because aggregation smooths idiosyncratic state shocks and small-sample volatility."
        )
    else:
        st.info("Run `python machine_learning/panel_ridge.py` to generate panel forecast artifacts.")


with tab_onet:
    st.subheader("AI Task Exposure (O*NET Tasks, experimental proxy)")
    st.caption(
        "Rule-based lexical baseline inspired by Felten et al. (2021) / Eloundou et al. (2023). "
        "This is an experimental proxy, NOT a prediction of job disappearance."
    )

    if onet.empty:
        st.info(
            "No O*NET exposure data loaded. Run ingestion/parse_onet.py and machine_learning/ai_exposure.py."
        )
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("Tasks analyzed", len(onet))
        c2.metric("Mean base exposure", f"{onet['exposure_base'].mean():.2f}")
        c3.metric(
            "High exposure tasks (base ≥ 0.60)",
            int((onet["exposure_base"] >= 0.60).sum()),
        )

        st.markdown(
            "**Top 15 most exposed tasks (base score with low–high sensitivity range)**"
        )
        top_onet = onet.head(15).copy()
        top_onet["range"] = top_onet.apply(
            lambda r: f"{r['exposure_low']:.2f} – {r['exposure_high']:.2f}",
            axis=1,
        )
        st.dataframe(
            top_onet[
                [
                    "task_id",
                    "task_type",
                    "task_text",
                    "exposure_base",
                    "range",
                    "exposure_category",
                ]
            ],
            width="stretch",
        )

        st.markdown("**Top 10 least exposed tasks**")
        low_onet = onet.sort_values("exposure_base", ascending=True).head(10)
        st.dataframe(
            low_onet[
                ["task_id", "task_text", "exposure_base", "exposure_category"]
            ],
            width="stretch",
        )

        st.markdown("**Exposure distribution (base)**")
        dist = (
            onet["exposure_category"]
            .value_counts()
            .reindex(["low", "medium", "high"])
            .fillna(0)
            .astype(int)
        )
        st.bar_chart(dist)
        st.divider()
        st.markdown("### Peer Professions Benchmark")
        st.caption(
            "Same rule-based exposure scoring applied to related tech/quant occupations from O*NET. "
            "Rank 1 = highest mean base exposure."
        )
        conn2 = get_conn()
        try:
            peers_df = pd.read_sql_query(
                """
                SELECT
                    occ_code,
                    occ_title,
                    COUNT(*) AS n_tasks,
                    ROUND(AVG(exposure_base), 3) AS mean_base,
                    ROUND(AVG(exposure_low), 3) AS mean_low,
                    ROUND(AVG(exposure_high), 3) AS mean_high,
                    ROUND(AVG(CASE WHEN exposure_category = 'high' THEN 1.0 ELSE 0.0 END) * 100, 1) AS share_high_pct
                FROM onet_task_peers
                GROUP BY occ_code, occ_title
                ORDER BY mean_base DESC
                """,
                conn2,
            )
        except Exception:
            peers_df = pd.DataFrame()
        conn2.close()

        if peers_df.empty:
            st.info("No peer benchmark data loaded. Run parse_onet_peers.py + ai_exposure_peers.py.")
        else:
            peers_df.insert(0, "rank", range(1, len(peers_df) + 1))
            st.bar_chart(peers_df, x="occ_title", y="mean_base", sort="-mean_base")
            st.dataframe(
                peers_df[
                    ["rank", "occ_code", "occ_title", "n_tasks", "mean_base",
                     "mean_low", "mean_high", "share_high_pct"]
                ],
                width="stretch",
            )

with tab_edu:
    st.subheader("Education Context (Census ACS 2023) vs Real Wages (2025)")
    st.caption(
        "Bachelor's+ share = (Bachelor's + Master's + Professional + Doctorate) / population 25+. "
        "Source: Census ACS 5-year 2023, table B15003. Real wages adjusted to 2025 USD."
    )

    if edu.empty:
        st.info("No education data loaded. Run fetch_census_education.py and load_to_db.py.")
    else:
        corr_b = edu["bachelor_plus_share"].corr(edu["real_median_2025"])
        corr_m = edu["master_plus_share"].corr(edu["real_median_2025"])

        c1, c2, c3 = st.columns(3)
        c1.metric("Pearson r: Bachelor's+ vs real median", f"{corr_b:.3f}")
        c2.metric("Pearson r: Master's+ vs real median", f"{corr_m:.3f}")
        c3.metric("States in sample", len(edu))

        st.markdown("**Scatter plot: Bachelor's+ share vs 2025 real median wage**")
        st.scatter_chart(
            edu,
            x="bachelor_plus_share",
            y="real_median_2025",
            color="state_code",
        )

        st.markdown("**Top 10 states by Bachelor's+ share**")
        st.dataframe(
            edu.sort_values("bachelor_plus_share", ascending=False).head(10),
            width="stretch",
        )

        with st.expander("Show full education table"):
            st.dataframe(
                edu.sort_values("real_median_2025", ascending=False),
                width="stretch",
            )

with tab_dq:
    st.subheader("Data Quality & Lineage")
    st.dataframe(dq, width="stretch")
    if meta.get("raw_files"):
        with st.expander("RAW files and SHA256"):
            st.json(meta["raw_files"])
    st.caption(
        "Suppressed values are stored as NULL in fact_salary with value_status='suppressed'."
    )