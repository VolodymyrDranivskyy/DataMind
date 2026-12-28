import json
import sqlite3
from datetime import datetime
from pathlib import Path
import pandas as pd
import altair as alt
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
    "dim_occupation", "dim_geography", "dim_date", "dim_source",
    "occupation_crosswalk", "fact_salary", "fact_employment",
    "fact_cpi", "fact_education", "data_lineage",
    "onet_task", "onet_task_peers", "onet_task_engineering", "onet_task_popular",
    "v_real_salary_by_state", "v_salary_by_occupation",
}


def csv_download_button(df, label, filename, key):
    """Render a Streamlit download button for a DataFrame as CSV."""
    csv_bytes = df.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label=label,
        data=csv_bytes,
        file_name=filename,
        mime="text/csv",
        key=key,
        help="Download the table as UTF-8 CSV (Excel-compatible).",
    )



@st.cache_data(ttl=3600)
def load_lineage(db_sig: tuple) -> pd.DataFrame:
    """Load latest ETL lineage entries."""
    conn = get_conn()
    try:
        df = pd.read_sql_query(
            """
            SELECT dl.lineage_id, ds.source_name, ds.dataset_code,
                   dl.transformation, dl.run_timestamp, dl.rows_affected, dl.notes
            FROM data_lineage dl
            LEFT JOIN dim_source ds ON ds.source_id = dl.source_id
            ORDER BY dl.run_timestamp DESC, dl.lineage_id DESC
            LIMIT 20
            """,
            conn,
        )
    except Exception:
        df = pd.DataFrame()
    conn.close()
    return df



@st.cache_data(ttl=3600)
def load_multi_occupation(db_sig: tuple) -> pd.DataFrame:
    """Load multi-occupation salary + employment (2021-2025, 10 occupations)."""
    conn = get_conn()
    try:
        df = pd.read_sql_query(
            """
            SELECT
                v.year,
                v.occ_code,
                v.occ_title,
                v.state_code,
                v.area_title,
                v.measure,
                v.real_estimate_2025,
                v.value_status,
                fe.employment
            FROM v_salary_by_occupation v
            JOIN dim_geography dg
              ON dg.state_code = v.state_code AND dg.area_type = 2
            JOIN dim_occupation do2 ON do2.occ_code = v.occ_code
            LEFT JOIN fact_employment fe
              ON fe.date_id = v.year
             AND fe.geography_id = dg.geography_id
             AND fe.occupation_id = do2.occupation_id
             AND fe.value_status = 'ok'
            WHERE v.year >= 2021
              AND v.measure IN ('a_median', 'a_mean')
              AND v.real_estimate_2025 IS NOT NULL
            """,
            conn,
        )
    except Exception as e:
        print(f"load_multi_occupation failed: {e}", flush=True)
        df = pd.DataFrame()
    conn.close()
    return df


@st.cache_data(ttl=3600)
def load_multi_occupation_exposure(db_sig: tuple) -> pd.DataFrame:
    """Load AI exposure for all occupations (union of peers + engineering + popular)."""
    conn = get_conn()
    try:
        df = pd.read_sql_query(
            """
            SELECT occ_code, occ_title,
                   COUNT(*) AS n_tasks,
                   ROUND(AVG(exposure_base), 3) AS mean_base,
                   ROUND(AVG(exposure_low), 3) AS mean_low,
                   ROUND(AVG(exposure_high), 3) AS mean_high
            FROM (
                SELECT occ_code, occ_title, exposure_base, exposure_low, exposure_high
                FROM onet_task_peers
                UNION ALL
                SELECT occ_code, occ_title, exposure_base, exposure_low, exposure_high
                FROM onet_task_engineering
                UNION ALL
                SELECT occ_code, occ_title, exposure_base, exposure_low, exposure_high
                FROM onet_task_popular
            )
            GROUP BY occ_code, occ_title
            """,
            conn,
        )
    except Exception as e:
        print(f"load_multi_occupation_exposure failed: {e}", flush=True)
        df = pd.DataFrame()
    conn.close()
    return df

@st.cache_data(ttl=3600, show_spinner=False)
def generate_pdf_report(state_name: str) -> bytes:
    """Generate PDF bytes for a given focus state (cached by state + 1h TTL)."""
    import sys
    import tempfile

    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from reporting.pdf_report import build_pdf

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
        tmp_path = Path(f.name)
    try:
        build_pdf(tmp_path, state_focus=state_name)
        return tmp_path.read_bytes()
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass

def latest_retrieval_date(lineage_df: pd.DataFrame) -> str:
    if lineage_df.empty:
        return "N/A"
    val = lineage_df.iloc[0]["run_timestamp"]
    return str(val)[:10] if val else "N/A"


def provenance_footer(sources, reference_period, unit, soc_code="15-2051",
                      retrieved=None, url=None, extra_note=None):
    """Compact provenance footer: source, period, unit, SOC, retrieved date."""
    parts = [
        f"**Source:** {', '.join(sources)}",
        f"**Period:** {reference_period}",
        f"**Unit:** {unit}",
        f"**SOC:** {soc_code}",
        f"**Retrieved:** {retrieved or 'N/A'}",
    ]
    line = " · ".join(parts)
    if url:
        line += f" · [source]({url})"
    st.caption(line)
    if extra_note:
        st.caption(f"ℹ️ {extra_note}")


def style_chart(chart):
    return (
        chart.configure_view(strokeWidth=0)
        .configure_axis(
            grid=True, gridColor="#eaecef", gridOpacity=0.7, domain=False,
            tickColor="#cccccc", labelColor="#333333",
            titleColor="#333333", titleFontWeight="normal",
        )
        .properties(background="#ffffff")
    )


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def db_signature() -> tuple[int, int]:
    if not DB_PATH.exists():
        return (0, 0)
    stat = DB_PATH.stat()
    return (stat.st_mtime_ns, stat.st_size)


def ensure_db() -> None:
    need_load = False
    if not DB_PATH.exists():
        need_load = True
    else:
        try:
            conn = sqlite3.connect(DB_PATH)
            existing = {
                r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type IN ('table','view')"
                ).fetchall()
            }
            if REQUIRED_TABLES - existing:
                need_load = True
            else:
                onet_csv = ANALYTICS_DIR / "onet_exposure.csv"
                expected_onet = len(pd.read_csv(onet_csv)) if onet_csv.exists() else 0
                actual_onet = conn.execute("SELECT COUNT(*) FROM onet_task").fetchone()[0]
                if expected_onet > 0 and actual_onet != expected_onet:
                    need_load = True
                if conn.execute("SELECT COUNT(*) FROM fact_salary").fetchone()[0] == 0:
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
            st.cache_data.clear()
            st.success("SQLite database is ready.")
        except Exception as e:
            st.error(f"Failed to build SQLite DB from staging files: {e}")
            st.stop()


ensure_db()
DB_SIG = db_signature()


@st.cache_data(ttl=3600)
def load_salary_view(include_broader: bool, db_sig: tuple) -> pd.DataFrame:
    conn = get_conn()
    where = "1=1" if include_broader else "mapping_method = 'exact'"
    df = pd.read_sql_query(f"SELECT * FROM v_real_salary_by_state WHERE {where}", conn)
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
    conn = get_conn()
    try:
        df = pd.read_sql_query("SELECT * FROM onet_task ORDER BY exposure_base DESC", conn)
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
            SELECT dg.state_code, dg.area_title,
                   fe.bachelor_share, fe.master_plus_share, fe.bachelor_plus_share,
                   v.real_estimate_2025 AS real_median_2025
            FROM fact_education fe
            JOIN dim_geography dg ON dg.geography_id = fe.geography_id
            JOIN v_real_salary_by_state v
              ON v.state_code = dg.state_code
             AND v.year = 2025 AND v.measure = 'a_median'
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
    ets_meta = json.loads(ets_json.read_text(encoding="utf-8")) if ets_json.exists() else {}
    ridge_meta = json.loads(ridge_json.read_text(encoding="utf-8")) if ridge_json.exists() else {}
    ridge_df = pd.read_csv(ridge_fc, dtype={"state_code": str}) if ridge_fc.exists() else pd.DataFrame()
    return ets_df, ets_meta, ridge_meta, ridge_df


lineage = load_lineage(DB_SIG)
with st.sidebar:
    st.markdown("### Data Sources & Lineage")
    st.markdown(f"**Last ETL run:** `{latest_retrieval_date(lineage)}`")
    with st.expander("Sources"):
        st.markdown(
            "- **BLS OEWS** — State wage + employment (2019–2025)\n"
            "- **BLS CPI-U** `CUUR0000SA0` — Inflation adjustment\n"
            "- **O*NET 31.1** — Task Statements (15-2051 + 11 peers + 22 engineering)\n"
            "- **Census ACS 2023** — B15003 Education\n"
        )
    with st.expander("Lineage details"):
        st.dataframe(lineage, width="stretch")
    st.divider()

include_broader = st.sidebar.checkbox(
    "Include 2019–2020 (SOC 15-2098, broader proxy)",
    value=False,
    help="2019–2020 use broader SOC category 15-2098 (mapping confidence 0.6).",
)

sal = load_salary_view(include_broader, DB_SIG)
emp = load_employment(DB_SIG)
dq = load_dq(DB_SIG)
onet = load_onet(DB_SIG)
edu = load_education(DB_SIG)
multi_occ = load_multi_occupation(DB_SIG)
multi_occ_exposure = load_multi_occupation_exposure(DB_SIG)
meta = load_meta()
ets_df, ets_meta, ridge_meta, ridge_df = load_ml_artifacts()

sal_med = sal[sal["measure"] == "a_median"].dropna(subset=[f"real_estimate_{BASE_YEAR}"]).copy()
sal_mean = sal[sal["measure"] == "a_mean"].dropna(subset=[f"real_estimate_{BASE_YEAR}"]).copy()

years = sorted(sal_med["year"].unique().tolist())
last_year = max(years)
last_df = sal_med[sal_med["year"] == last_year].copy()



with st.sidebar:
    st.divider()
    with st.expander("📄 Download PDF Report"):
        st.caption(
            "7-page PDF with 5 charts (Trend, State comparison, Forecast, "
            "AI Exposure, Education), executive summary, methodology, and full sources."
        )
        pdf_state_options = sorted(sal_med["area_title"].dropna().unique().tolist())
        default_pdf_idx = (
            pdf_state_options.index("Washington")
            if "Washington" in pdf_state_options
            else 0
        )
        pdf_focus_state = st.selectbox(
            "Focus state",
            pdf_state_options,
            index=default_pdf_idx,
            key="pdf_focus_state",
        )
        if st.button(
            "Generate PDF Report (~5-10s)",
            key="pdf_gen_btn",
            use_container_width=True,
        ):
            with st.spinner("Generating PDF with 5 charts..."):
                try:
                    pdf_bytes = generate_pdf_report(pdf_focus_state)
                    st.session_state["pdf_bytes"] = pdf_bytes
                    st.session_state["pdf_focus_saved"] = pdf_focus_state
                except Exception as e:
                    st.error(f"PDF generation failed: {e}")
        if "pdf_bytes" in st.session_state:
            st.download_button(
                label=f"⬇ Download {st.session_state['pdf_focus_saved']} report (.pdf)",
                data=st.session_state["pdf_bytes"],
                file_name=f"datamind_report_{st.session_state['pdf_focus_saved'].replace(' ', '_')}.pdf",
                mime="application/pdf",
                key="pdf_dl_btn",
                use_container_width=True,
            )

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
    top_row = last_df.sort_values(f"real_estimate_{BASE_YEAR}", ascending=False).iloc[0]
    c4.metric(
        f"Max Real Median ({last_year})",
        f"${top_row[f'real_estimate_{BASE_YEAR}']:,.0f}",
        top_row["area_title"],
    )

st.divider()

tab_trend, tab_compare, tab_compare_states, tab_compare_professions, tab_sql, tab_ml, tab_onet, tab_edu, tab_dq = st.tabs(
    [
        "Trend & Overview",
        "State Comparison",
        "Compare States",
        "Compare Professions",
        "SQL Analytics",
        "Forecast & ML",
        "AI Task Exposure",
        "Education Context",
        "Data Quality",
    ]
)

# ---------------- Trend & Overview ----------------
with tab_trend:
    st.subheader("Wage Dynamics Over Time")
    ALL_STATES = "All states (employment-weighted proxy)"
    state_options = [ALL_STATES] + sorted(sal_med["area_title"].dropna().unique().tolist())
    selected_state = st.selectbox("Select state or aggregate", state_options, index=0)

    if selected_state == ALL_STATES:
        merged = sal_med.merge(
            emp[["year", "state_code", "employment"]],
            on=["year", "state_code"], how="left",
        )
        merged["w"] = merged["employment"].fillna(0)
        merged["w_real"] = merged[f"real_estimate_{BASE_YEAR}"] * merged["w"]
        merged["w_nom"] = merged["nominal_estimate"] * merged["w"]
        trend = (
            merged.groupby("year").agg(
                sum_w=("w", "sum"), sum_real=("w_real", "sum"),
                sum_nom=("w_nom", "sum"), n_states=("state_code", "nunique"),
            ).reset_index()
        )
        trend["Real Median"] = trend["sum_real"] / trend["sum_w"]
        trend["Nominal Median"] = trend["sum_nom"] / trend["sum_w"]
        st.caption(
            "Employment-weighted proxy across states "
            "(may differ from official BLS national estimate)."
        )
    else:
        trend = sal_med[sal_med["area_title"] == selected_state].sort_values("year").copy()
        trend["Real Median"] = trend[f"real_estimate_{BASE_YEAR}"]
        trend["Nominal Median"] = trend["nominal_estimate"]
        st.caption(f"State: {selected_state}")

    long_df = trend[["year", "Real Median", "Nominal Median"]].melt(
        id_vars="year", var_name="Series", value_name="USD"
    )

    line_chart = (
        alt.Chart(long_df)
        .mark_line(point=True, strokeWidth=2.5)
        .encode(
            x=alt.X("year:O", title="Year"),
            y=alt.Y("USD:Q", title="Median wage, USD"),
            color=alt.Color(
                "Series:N", title="Series",
                scale=alt.Scale(
                    domain=["Real Median", "Nominal Median"],
                    range=["#1f77b4", "#ff7f0e"],
                ),
            ),
            tooltip=["year:O", "Series:N", alt.Tooltip("USD:Q", format=",.0f")],
        )
    )

    real_only = long_df[long_df["Series"] == "Real Median"]
    if not real_only.empty:
        peak_idx = real_only["USD"].idxmax()
        peak_year = str(int(real_only.loc[peak_idx, "year"]))
        peak_val = float(real_only.loc[peak_idx, "USD"])
        annot_df = pd.DataFrame([{
            "year": peak_year, "USD": peak_val,
            "label": f"Peak real wage: ${peak_val:,.0f} ({peak_year})",
        }])
        annot_chart = (
            alt.Chart(annot_df)
            .mark_text(align="left", dx=10, dy=-12, fontSize=12,
                       fontWeight="bold", color="#1f77b4")
            .encode(x="year:O", y="USD:Q", text="label")
        )
        line_chart = line_chart + annot_chart

    st.altair_chart(style_chart(line_chart).properties(height=360), width="stretch")
    st.caption(
        "Blue = inflation-adjusted (2025 USD). Orange = nominal. "
        "The gap between the two lines is the effect of inflation over time."
    )

    with st.expander("Show trend table"):
        st.dataframe(trend, width="stretch")
        safe_state = selected_state[:20].replace(" ", "_")
        csv_download_button(
            trend, "Download trend CSV",
            f"datamind_trend_{safe_state}.csv", "dl_trend",
        )


    provenance_footer(
        sources=["BLS OEWS State", "BLS CPI-U (annual avg)"],
        reference_period="2019–2025" if include_broader else "2021–2025",
        unit="USD/year (2025-adjusted)",
        soc_code="15-2051" + (" (15-2098 for 2019–2020)" if include_broader else ""),
        retrieved=latest_retrieval_date(lineage),
        url="https://www.bls.gov/oes/",
    )


# ---------------- State Comparison ----------------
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

    bar = (
        alt.Chart(chart_df)
        .mark_bar(color="#1f77b4")
        .encode(
            y=alt.Y("area_title:N", sort="-x", title=None),
            x=alt.X(
                f"{sort_col}:Q",
                title="USD (2025-adjusted)" if "real" in sort_col else "USD (nominal)",
            ),
            tooltip=[
                alt.Tooltip("area_title:N"),
                alt.Tooltip(f"{sort_col}:Q", format=",.0f"),
                alt.Tooltip("value_status:N"),
            ],
        )
    )
    bar_height = min(max(280, 24 * top_n), 900)
    st.altair_chart(style_chart(bar).properties(height=bar_height), width="stretch")

    with st.expander("Show state table"):
        cols = [
            "year", "state_code", "area_title", "source_occ_code",
            "mapping_method", "mapping_confidence", "nominal_estimate",
            f"real_estimate_{BASE_YEAR}", "value_status",
        ]
        cols = [c for c in cols if c in last_df.columns]
        state_tbl = last_df.sort_values(sort_col, ascending=False)[cols]
        st.dataframe(state_tbl, width="stretch")
        csv_download_button(
            state_tbl, "Download state comparison CSV",
            f"datamind_state_comparison_{last_year}.csv", "dl_state_compare",
        )


    provenance_footer(
        sources=["BLS OEWS State", "BLS CPI-U"],
        reference_period=f"{last_year}",
        unit="USD/year (2025-adjusted) · employment: persons",
        soc_code="15-2051",
        retrieved=latest_retrieval_date(lineage),
        url="https://www.bls.gov/oes/",
    )
# ---------------- Compare States (Sprint 2.2 simplified) ----------------
with tab_compare_states:
    st.subheader("Compare Two States — Side-by-Side Analysis")
    st.caption(
        "Deep-dive comparison: real wages (median and mean), employment, "
        "year-over-year dynamics (2021–2025), and delta table."
    )

    all_states = sorted(sal_med["area_title"].dropna().unique().tolist())
    cA, cB = st.columns(2)
    default_A = "Washington" if "Washington" in all_states else all_states[0]
    default_B = "California" if "California" in all_states else all_states[min(1, len(all_states) - 1)]
    state_A = cA.selectbox("State A", all_states, index=all_states.index(default_A), key="cmp_state_a")
    state_B = cB.selectbox("State B", all_states, index=all_states.index(default_B), key="cmp_state_b")

    if state_A == state_B:
        st.warning("Please select two different states.")
    else:
        sal_A = sal[sal["area_title"] == state_A]
        sal_B = sal[sal["area_title"] == state_B]

        def _latest(df, measure, year):
            if df.empty:
                return None
            sub = df[(df["year"] == year) & (df["measure"] == measure)]
            if sub.empty:
                return None
            v = sub[f"real_estimate_{BASE_YEAR}"].iloc[0]
            return float(v) if pd.notna(v) else None

        med_A = _latest(sal_A, "a_median", last_year)
        med_B = _latest(sal_B, "a_median", last_year)
        mean_A = _latest(sal_A, "a_mean", last_year)
        mean_B = _latest(sal_B, "a_mean", last_year)

        emp_A_rows = emp[(emp["area_title"] == state_A) & (emp["year"] == last_year)]
        emp_B_rows = emp[(emp["area_title"] == state_B) & (emp["year"] == last_year)]
        emp_A = int(emp_A_rows["employment"].iloc[0]) if not emp_A_rows.empty and pd.notna(emp_A_rows["employment"].iloc[0]) else None
        emp_B = int(emp_B_rows["employment"].iloc[0]) if not emp_B_rows.empty and pd.notna(emp_B_rows["employment"].iloc[0]) else None

        st.markdown(f"### {state_A} vs {state_B} — {last_year} snapshot")

        col1, col2, col3 = st.columns(3)
        col1.metric(f"{state_A} — Real Median", f"${med_A:,.0f}" if med_A else "N/A")
        col2.metric(f"{state_B} — Real Median", f"${med_B:,.0f}" if med_B else "N/A")
        if med_A is not None and med_B is not None and med_B:
            delta = med_A - med_B
            delta_str = f"{'+' if delta >= 0 else '-'}${abs(delta):,.0f}"
            pct = 100.0 * delta / med_B
            pct_str = f"{'+' if pct >= 0 else '-'}{abs(pct):.1f}%"
            col3.metric("Delta (A − B)", delta_str, pct_str)
        else:
            col3.metric("Delta (A − B)", "N/A")

        rows = []
        for key, label in [("a_median", "Real Median"), ("a_mean", "Real Mean")]:
            vA = _latest(sal_A, key, last_year)
            vB = _latest(sal_B, key, last_year)
            d = (vA - vB) if (vA is not None and vB is not None) else None
            p = (100.0 * d / vB) if (d is not None and vB) else None
            rows.append({"Metric": label, state_A: vA, state_B: vB, "Delta (A − B)": d, "Delta %": p})
        d_emp = (emp_A - emp_B) if (emp_A is not None and emp_B is not None) else None
        p_emp = (100.0 * d_emp / emp_B) if (d_emp is not None and emp_B) else None
        rows.append({"Metric": "Employment (2025)", state_A: emp_A, state_B: emp_B, "Delta (A − B)": d_emp, "Delta %": p_emp})

        cmp_df = pd.DataFrame(rows)

        st.markdown("**All metrics side-by-side (2025, real 2025-adjusted)**")
        cmp_display = cmp_df.copy()
        for col_name in [state_A, state_B, "Delta (A − B)"]:
            cmp_display[col_name] = cmp_display[col_name].apply(lambda x: f"{x:,.0f}" if pd.notna(x) else "N/A")
        cmp_display["Delta %"] = cmp_display["Delta %"].apply(lambda x: f"{x:+.1f}%" if pd.notna(x) else "N/A")
        st.dataframe(cmp_display, width="stretch")
        csv_download_button(
            cmp_df,
            f"Download {state_A} vs {state_B} comparison CSV",
            f"datamind_compare_{state_A[:15].replace(' ', '_')}_vs_{state_B[:15].replace(' ', '_')}.csv",
            "dl_compare",
        )

        st.markdown("**Real Median wage trajectory (2021–2025)**")
        df_A_med = sal_A[sal_A["measure"] == "a_median"].sort_values("year")
        df_B_med = sal_B[sal_B["measure"] == "a_median"].sort_values("year")
        long_df = pd.concat(
            [df_A_med.assign(state=state_A), df_B_med.assign(state=state_B)],
            ignore_index=True,
        )[["year", "state", f"real_estimate_{BASE_YEAR}"]].rename(
            columns={f"real_estimate_{BASE_YEAR}": "RealMedian"}
        )
        line = (
            alt.Chart(long_df)
            .mark_line(point=True, strokeWidth=2.5)
            .encode(
                x=alt.X("year:O", title="Year"),
                y=alt.Y("RealMedian:Q", title="Real Median wage (USD 2025-adjusted)"),
                color=alt.Color(
                    "state:N",
                    title="State",
                    legend=alt.Legend(
                        orient="top",
                        direction="horizontal",
                        labelLimit=300,
                    ),
                ),
                tooltip=["year:O", "state:N", alt.Tooltip("RealMedian:Q", format=",.0f")],
            )
        )
        st.altair_chart(style_chart(line).properties(height=360), width="stretch")

        st.markdown("**Real Median: first → last year (Delta %)**")
        c1, c2 = st.columns(2)
        for state, df_s, col in [(state_A, df_A_med, c1), (state_B, df_B_med, c2)]:
            if len(df_s) >= 2:
                first_val = float(df_s.iloc[0][f"real_estimate_{BASE_YEAR}"])
                last_val = float(df_s.iloc[-1][f"real_estimate_{BASE_YEAR}"])
                pct = 100.0 * (last_val - first_val) / first_val if first_val else 0.0
                sign = "+" if pct >= 0 else ""
                col.metric(state, f"${first_val:,.0f} → ${last_val:,.0f}", f"{sign}{pct:.1f}%")

        provenance_footer(
            sources=["BLS OEWS State", "BLS CPI-U", "BLS OEWS Employment"],
            reference_period=f"2021–{last_year}",
            unit="USD/year (2025-adjusted) · employment: persons",
            soc_code="15-2051",
            retrieved=latest_retrieval_date(lineage),
            url="https://www.bls.gov/oes/",
        )


# ---------------- Compare Professions (Sprint 4.2, v2.8) ----------------
with tab_compare_professions:
    st.subheader("Compare Professions — Side-by-Side Analysis")
    st.caption(
        "Cross-occupation comparison: real wages (median, mean), employment, "
        "AI Task Exposure, and year-over-year dynamics (2021–2025)."
    )

    if multi_occ.empty:
        st.info("No multi-occupation data loaded. Run `clean_data_multi.py` + `load_to_db.py`.")
    else:
                        # Category filter (Sprint 4.4 — 62 professions, 10 categories)
        def _occ_category(occ_code: str) -> str:
            prefix = occ_code.split("-")[0]
            return {
                "15": "Tech & Quant",
                "17": "Engineering",
                "29": "Healthcare",
                "25": "Education",
                "13": "Business & Finance",
                "11": "Business & Finance",
                "23": "Legal",
                "33": "Protective Service",
                "47": "Construction & Trades",
                "41": "Sales",
                "43": "Office & Admin",
                "35": "Food Service",
            }.get(prefix, "Other")

        all_occ_pairs = multi_occ[["occ_code", "occ_title"]].drop_duplicates().sort_values("occ_title").copy()
        all_occ_pairs["category"] = all_occ_pairs["occ_code"].apply(_occ_category)
        cat_counts = all_occ_pairs["category"].value_counts().to_dict()
        total_count = len(all_occ_pairs)
        category_options = [f"All ({total_count})"] + [
            f"{cat} ({cat_counts.get(cat, 0)})"
            for cat in sorted(cat_counts.keys())
            if cat != "Other"
        ]
        category_filter_label = st.selectbox(
            "Filter by category",
            category_options,
            index=0,
            key="cmp_prof_category_filter_v2",
        )
        category_filter = category_filter_label.split(" (")[0]

        if category_filter != "All":
            all_occ_pairs = all_occ_pairs[all_occ_pairs["category"] == category_filter]

        occ_pairs = all_occ_pairs[["occ_code", "occ_title"]].values.tolist()
        label_map = {f"{t} ({c})": c for c, t in occ_pairs}
        labels = list(label_map.keys())

        # Defaults: Data Scientists, Software Developers, Civil Engineers
        default_labels = []
        for target_code in ["15-2051", "15-1252", "17-2051"]:
            match = [l for l, c in label_map.items() if c == target_code]
            default_labels.append(match[0] if match else labels[0])



        c1, c2, c3 = st.columns(3)
        prof_1 = c1.selectbox(
            "Profession 1", labels,
            index=labels.index(default_labels[0]) if default_labels[0] in labels else 0,
            key="cmp_prof_1",
        )
        prof_2 = c2.selectbox(
            "Profession 2", labels,
            index=labels.index(default_labels[1]) if default_labels[1] in labels else 1,
            key="cmp_prof_2",
        )
        prof_3 = c3.selectbox(
            "Profession 3", labels,
            index=labels.index(default_labels[2]) if default_labels[2] in labels else 2,
            key="cmp_prof_3",
        )

        selected_profs = [
            (label_map[prof_1], prof_1.split(" (")[0]),
            (label_map[prof_2], prof_2.split(" (")[0]),
            (label_map[prof_3], prof_3.split(" (")[0]),
        ]
        selected_codes = [p[0] for p in selected_profs]

        if len(set(selected_codes)) < 3:
            st.warning("Please select 3 different professions.")
        else:
            # National proxy per profession (employment-weighted, real median 2025)
            proxy_by_prof = {}
            emp_by_prof = {}
            for code in selected_codes:
                sub = multi_occ[
                    (multi_occ["occ_code"] == code)
                    & (multi_occ["measure"] == "a_median")
                    & (multi_occ["year"] == last_year)
                ].dropna(subset=["real_estimate_2025", "employment"])
                if not sub.empty and sub["employment"].sum() > 0:
                    proxy_by_prof[code] = float(
                        (sub["real_estimate_2025"] * sub["employment"]).sum()
                        / sub["employment"].sum()
                    )
                    emp_by_prof[code] = int(sub["employment"].sum())

            st.markdown(f"### {last_year} snapshot — Employment-weighted national proxy (real median)")
            mc1, mc2, mc3 = st.columns(3)
            for i, (code, title) in enumerate(selected_profs):
                metric = proxy_by_prof.get(code)
                emp_val = emp_by_prof.get(code)
                col = [mc1, mc2, mc3][i]
                col.metric(
                    title,
                    f"${metric:,.0f}" if metric else "N/A",
                    f"{emp_val:,} employed" if emp_val else None,
                )

            st.markdown("**Real Median wage trajectory (2021–2025)**")
            traj_rows = []
            for code, title in selected_profs:
                sub = multi_occ[
                    (multi_occ["occ_code"] == code)
                    & (multi_occ["measure"] == "a_median")
                    & (multi_occ["real_estimate_2025"].notna())
                ].copy()
                for yr in sorted(sub["year"].unique()):
                    yr_sub = sub[sub["year"] == yr].dropna(subset=["employment"])
                    if not yr_sub.empty and yr_sub["employment"].sum() > 0:
                        proxy_yr = float(
                            (yr_sub["real_estimate_2025"] * yr_sub["employment"]).sum()
                            / yr_sub["employment"].sum()
                        )
                        traj_rows.append({
                            "year": int(yr),
                            "profession": title,
                            "proxy_real_median": proxy_yr,
                        })

            traj_df = pd.DataFrame(traj_rows)
            if not traj_df.empty:
                traj_line = (
                    alt.Chart(traj_df)
                    .mark_line(point=True, strokeWidth=2.5)
                    .encode(
                        x=alt.X("year:O", title="Year"),
                        y=alt.Y(
                            "proxy_real_median:Q",
                            title="Real Median wage, USD 2025-adjusted",
                        ),
                        color=alt.Color(
                            "profession:N",
                            title="Profession",
                            legend=alt.Legend(
                                orient="top",
                                direction="horizontal",
                                labelLimit=300,
                            ),
                        ),
                        tooltip=[
                            "year:O",
                            "profession:N",
                            alt.Tooltip("proxy_real_median:Q", format=",.0f"),
                        ],
                    )
                )
                st.altair_chart(
                    style_chart(traj_line).properties(height=360),
                    width="stretch",
                )
                st.caption(
                    "Each line = employment-weighted national proxy for that profession across states."
                )

            st.markdown("**AI Task Exposure — mean base (0–1)**")
            if not multi_occ_exposure.empty:
                exp_rows = []
                for code, title in selected_profs:
                    e = multi_occ_exposure[multi_occ_exposure["occ_code"] == code]
                    if not e.empty:
                        exp_rows.append({
                            "Profession": title,
                            "Mean base": float(e.iloc[0]["mean_base"]),
                            "Mean low": float(e.iloc[0]["mean_low"]),
                            "Mean high": float(e.iloc[0]["mean_high"]),
                            "Tasks": int(e.iloc[0]["n_tasks"]),
                        })
                if exp_rows:
                    exp_df = pd.DataFrame(exp_rows)
                    exp_bar = (
                        alt.Chart(exp_df)
                        .mark_bar()
                        .encode(
                            y=alt.Y("Profession:N", sort="-x", title=None),
                            x=alt.X("Mean base:Q", title="Mean base AI exposure (0–1)"),
                            color=alt.Color("Profession:N", legend=None),
                            tooltip=[
                                "Profession:N",
                                alt.Tooltip("Mean base:Q", format=".3f"),
                                "Tasks:Q",
                            ],
                        )
                    )
                    st.altair_chart(
                        style_chart(exp_bar).properties(height=180),
                        width="stretch",
                    )
                    st.dataframe(exp_df, width="stretch")
                else:
                    st.info("AI exposure data not available for selected professions.")
            else:
                st.info("AI exposure data not loaded.")

            st.markdown("**Detailed comparison table (2025 snapshot)**")
            table_rows = []
            for code, title in selected_profs:
                sub_2025 = multi_occ[
                    (multi_occ["occ_code"] == code) & (multi_occ["year"] == last_year)
                ]
                med = sub_2025[sub_2025["measure"] == "a_median"]["real_estimate_2025"].median()
                mean_val = sub_2025[sub_2025["measure"] == "a_mean"]["real_estimate_2025"].median()
                proxy = proxy_by_prof.get(code)
                emp_val = emp_by_prof.get(code)
                exp = multi_occ_exposure[multi_occ_exposure["occ_code"] == code]
                exp_base = float(exp.iloc[0]["mean_base"]) if not exp.empty else None
                table_rows.append({
                    "Profession": title,
                    "SOC code": code,
                    "Real Median (national proxy, 2025)": proxy,
                    "Real Mean (median of state means)": float(mean_val) if pd.notna(mean_val) else None,
                    "Employment (2025, total)": emp_val,
                    "AI Exposure (mean base)": exp_base,
                })
            table_df = pd.DataFrame(table_rows)
            st.dataframe(table_df, width="stretch")
            csv_download_button(
                table_df,
                "Download professions comparison CSV",
                "datamind_compare_professions.csv",
                "dl_compare_professions",
            )

            provenance_footer(
                sources=["BLS OEWS State", "BLS CPI-U", "O*NET 31.1"],
                reference_period=f"2021–{last_year}",
                unit="USD/year (2025-adjusted) · employment: persons · AI exposure [0, 1]",
                soc_code=", ".join(selected_codes),
                retrieved=latest_retrieval_date(lineage),
                url="https://www.bls.gov/oes/",
            )





# ---------------- SQL Analytics ----------------
with tab_sql:
    st.subheader("SQL Analytics: Rank Dynamics, Mean–Median Gap, National Proxy")

    if not last_df.empty:
        merged_last = last_df.merge(
            emp[["year", "state_code", "employment"]],
            on=["year", "state_code"], how="left",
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

        st.markdown("**Market structure: Employment vs Real Median wage (2025)**")
        scatter_df = (
            merged_last.dropna(subset=["employment"])
            .query("employment > 0").copy()
        )
        if not scatter_df.empty:
            scatter = (
                alt.Chart(scatter_df)
                .mark_circle(size=90, color="#1f77b4", opacity=0.7)
                .encode(
                    x=alt.X("employment:Q",
                            title="Employment (persons, log scale)",
                            scale=alt.Scale(type="log")),
                    y=alt.Y(f"real_estimate_{BASE_YEAR}:Q",
                            title="Real Median wage, USD 2025-adjusted"),
                    tooltip=[
                        alt.Tooltip("area_title:N"),
                        alt.Tooltip("employment:Q", format=",.0f"),
                        alt.Tooltip(f"real_estimate_{BASE_YEAR}:Q", format=",.0f"),
                    ],
                )
            )
            top_for_label = scatter_df.sort_values(
                f"real_estimate_{BASE_YEAR}", ascending=False
            ).head(2)
            label_df = top_for_label.assign(
                label=top_for_label["area_title"].str.slice(0, 12)
            )[["employment", f"real_estimate_{BASE_YEAR}", "label"]]
            label_chart = (
                alt.Chart(label_df)
                .mark_text(align="left", dx=6, dy=-4, fontSize=11, color="#333333")
                .encode(x="employment:Q",
                        y=f"real_estimate_{BASE_YEAR}:Q", text="label")
            )
            st.altair_chart(
                style_chart(scatter + label_chart).properties(height=360),
                width="stretch",
            )
            st.caption(
                "Each point = one state/DC. X is log-scaled because employment "
                "ranges from ~200 to ~39,000. Top-right = large market with high pay; "
                "right-bottom = high employment, lower wage; left-top = small-sample outliers."
            )

        st.markdown("**Distribution of state-level real median wages (2025)**")
        hist = (
            alt.Chart(last_df)
            .mark_bar(color="#1f77b4", opacity=0.85)
            .encode(
                x=alt.X(f"real_estimate_{BASE_YEAR}:Q",
                        bin=alt.Bin(maxbins=20),
                        title="Real Median wage, USD 2025-adjusted"),
                y=alt.Y("count()", title="Number of states"),
            )
        )
        st.altair_chart(style_chart(hist).properties(height=280), width="stretch")

        if not sal_mean.empty:
            last_mean = sal_mean[sal_mean["year"] == last_year][
                ["state_code", "area_title", f"real_estimate_{BASE_YEAR}"]
            ].rename(columns={f"real_estimate_{BASE_YEAR}": "real_mean"})
            gap_df = (
                last_df[["state_code", "area_title", f"real_estimate_{BASE_YEAR}"]]
                .rename(columns={f"real_estimate_{BASE_YEAR}": "real_median"})
                .merge(last_mean, on=["state_code", "area_title"], how="inner")
            )
            gap_df["mean_minus_median_pct"] = (
                100.0 * (gap_df["real_mean"] - gap_df["real_median"])
                / gap_df["real_median"]
            )
            st.markdown("**Top 10 Mean–Median Gaps (2025)**")
            gap_top = gap_df.sort_values(
                "mean_minus_median_pct", ascending=False
            ).head(10)
            st.dataframe(gap_top, width="stretch")
            csv_download_button(
                gap_top, "Download mean–median gaps CSV",
                f"datamind_mean_median_gaps_{last_year}.csv", "dl_gap",
            )


    provenance_footer(
        sources=["BLS OEWS State (2021–2025)", "BLS CPI-U (base 2025)"],
        reference_period="2021–2025 actuals → 2026 forecast",
        unit="USD/year (nominal)",
        soc_code="15-2051",
        retrieved=latest_retrieval_date(lineage),
        extra_note="Walk-forward validation; RMSE-based 95% PI (t_crit=3.18, df≈3).",
    )


# ---------------- Forecast & ML ----------------
with tab_ml:
    st.subheader("Forecast & ML (Nominal Median, 2026)")
    st.caption(
        "Nominal forecasts are produced to avoid cascading CPI errors; real wages "
        "are shown historically only. Walk-forward validation uses chronological "
        "folds (no random shuffle)."
    )

    if not ets_df.empty and ets_meta:
        exact_meta = ets_meta.get("exact_series", {})
        fc_rows = exact_meta.get("forecast_2026", [])
        ets_m = exact_meta.get("walk_forward", {}).get("ets_metrics", {})
        naive_m = exact_meta.get("walk_forward", {}).get("naive_metrics", {})

        col_a, col_b, col_c = st.columns([1, 1.4, 1])
        if fc_rows:
            fc0 = fc_rows[0]
            col_a.metric("ETS Forecast 2026 (nominal proxy)",
                         f"${fc0['forecast_nominal_median']:,.0f}")
            col_b.metric("95% Prediction Interval (2026)",
                         f"${fc0['pi_low_95']/1000:.1f}k – ${fc0['pi_high_95']/1000:.1f}k")
        col_c.metric("ETS WAPE (exact, walk-forward)",
                     f"{ets_m.get('WAPE_pct', float('nan')):.2f}%")

        st.markdown(
            "**National proxy: actuals (2021–2025) + ETS forecast (2026) with 95% prediction interval**"
        )

        hist_ets = ets_df[ets_df["type"] == "actual"][["year", "value"]].copy()
        hist_ets["type"] = "actual"
        fc_only = ets_df[ets_df["type"] == "forecast"][
            ["year", "value", "pi_low_95", "pi_high_95"]
        ].copy()
        fc_only["type"] = "forecast"

        plot_df = pd.concat([hist_ets, fc_only], ignore_index=True).sort_values("year")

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
            .mark_line(point=True, strokeWidth=2.5)
            .encode(
                x=alt.X("year:O", title="Year"),
                y=alt.Y("value:Q", title="Nominal proxy median (USD)"),
                color=alt.Color("type:N", title="Series",
                                scale=alt.Scale(
                                    domain=["actual", "forecast"],
                                    range=["#1f77b4", "#ff7f0e"])),
            )
        )
        st.altair_chart(
            style_chart(band + lines_chart).properties(height=360),
            width="stretch",
        )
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
        csv_download_button(
            m_df, "Download ETS metrics CSV",
            "datamind_ets_metrics.csv", "dl_ets",
        )

        with st.expander("Forecast table (2026)"):
            fc_table = pd.DataFrame(fc_rows)
            st.dataframe(fc_table, width="stretch")
            csv_download_button(
                fc_table, "Download forecast 2026 CSV",
                "datamind_forecast_2026.csv", "dl_forecast_2026",
            )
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
        csv_download_button(
            r_df, "Download Ridge metrics CSV",
            "datamind_ridge_metrics.csv", "dl_ridge",
        )

        st.markdown("**Top 10 states — Ridge nominal forecast 2026**")
        show_cols = ["state_code", "area_title", "nominal_2025",
                     "forecast_nominal_2026", "implied_yoy_pct"]
        show_cols = [c for c in show_cols if c in ridge_df.columns]
        ridge_top = ridge_df[show_cols].head(10)
        st.dataframe(ridge_top, width="stretch")
        csv_download_button(
            ridge_top, "Download Ridge top-10 forecast CSV",
            "datamind_ridge_forecast_2026.csv", "dl_ridge_top10",
        )

        st.caption(
            "Methodological note: national ETS WAPE (~1.4%) is much lower than "
            "state-level panel WAPE (~7%) because aggregation smooths idiosyncratic "
            "state shocks and small-sample volatility."
        )
    else:
        st.info(
            "Run `python machine_learning/panel_ridge.py` to generate panel forecast artifacts."
        )


    provenance_footer(
        sources=["O*NET Task Statements (15-2051)", "O*NET peers (11) + engineering (22)"],
        reference_period="O*NET 31.1 (latest)",
        unit="Exposure score [0, 1]",
        soc_code="15-2051 · peers · engineering",
        retrieved=latest_retrieval_date(lineage),
        url="https://www.onetcenter.org/database.html",
        extra_note="Experimental rule-based proxy (Felten 2021 / Eloundou 2023). NOT a job-disappearance prediction.",
    )


# ---------------- AI Task Exposure ----------------
with tab_onet:
    st.subheader("AI Task Exposure (O*NET Tasks, experimental proxy)")
    st.caption(
        "Rule-based lexical baseline inspired by Felten et al. (2021) / "
        "Eloundou et al. (2023). This is an experimental proxy, NOT a prediction "
        "of job disappearance."
    )

    if onet.empty:
        st.info(
            "No O*NET exposure data loaded. Run ingestion/parse_onet.py and machine_learning/ai_exposure.py."
        )
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("Tasks analyzed", len(onet))
        c2.metric("Mean base exposure", f"{onet['exposure_base'].mean():.2f}")
        c3.metric("High exposure tasks (base ≥ 0.60)",
                  int((onet["exposure_base"] >= 0.60).sum()))

        st.markdown(
            "**Top 15 most exposed tasks (base score with low–high sensitivity range)**"
        )
        top_onet = onet.head(15).copy()
        top_onet["range"] = top_onet.apply(
            lambda r: f"{r['exposure_low']:.2f} – {r['exposure_high']:.2f}", axis=1
        )
        top_show = top_onet[["task_id", "task_type", "task_text",
                             "exposure_base", "range", "exposure_category"]]
        st.dataframe(top_show, width="stretch")
        csv_download_button(
            top_show, "Download top-15 exposed tasks CSV",
            "datamind_onet_top15_exposed.csv", "dl_onet_top15",
        )

        st.markdown("**Top 10 least exposed tasks**")
        low_onet = onet.sort_values("exposure_base", ascending=True).head(10)
        low_show = low_onet[["task_id", "task_text",
                             "exposure_base", "exposure_category"]]
        st.dataframe(low_show, width="stretch")
        csv_download_button(
            low_show, "Download bottom-10 exposed tasks CSV",
            "datamind_onet_bottom10_exposed.csv", "dl_onet_bottom10",
        )

        st.markdown("**Exposure distribution (base)**")
        dist = (
            onet["exposure_category"]
            .value_counts()
            .reindex(["low", "medium", "high"])
            .fillna(0).astype(int).reset_index()
        )
        dist.columns = ["category", "count"]
        dist_chart = (
            alt.Chart(dist)
            .mark_bar()
            .encode(
                x=alt.X("category:N", title="Exposure category",
                        sort=["low", "medium", "high"]),
                y=alt.Y("count:Q", title="Number of tasks"),
                color=alt.Color("category:N", title=None,
                                scale=alt.Scale(
                                    domain=["low", "medium", "high"],
                                    range=["#2ca02c", "#ff7f0e", "#d62728"]),
                                legend=None),
                tooltip=["category:N", "count:Q"],
            )
        )
        st.altair_chart(style_chart(dist_chart).properties(height=280), width="stretch")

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
                SELECT occ_code, occ_title, COUNT(*) AS n_tasks,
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
            st.info(
                "No peer benchmark data loaded. Run parse_onet_peers.py + ai_exposure_peers.py."
            )
        else:
            peers_df.insert(0, "rank", range(1, len(peers_df) + 1))
            peer_bar = (
                alt.Chart(peers_df)
                .mark_bar(color="#1f77b4")
                .encode(
                    y=alt.Y("occ_title:N", sort="-x", title=None),
                    x=alt.X("mean_base:Q", title="Mean base exposure (0–1)"),
                    tooltip=[
                        alt.Tooltip("occ_title:N"),
                        alt.Tooltip("mean_base:Q", format=".3f"),
                        alt.Tooltip("n_tasks:Q", format=",.0f"),
                    ],
                )
            )
            st.altair_chart(
                style_chart(peer_bar).properties(height=max(280, 26 * len(peers_df))),
                width="stretch",
            )
            peer_show = peers_df[
                ["rank", "occ_code", "occ_title", "n_tasks", "mean_base",
                 "mean_low", "mean_high", "share_high_pct"]
            ]
            st.dataframe(peer_show, width="stretch")
            csv_download_button(
                peer_show, "Download peer benchmark CSV",
                "datamind_peer_benchmark_11occupations.csv", "dl_peers",
            )

            st.divider()
            st.markdown("### Engineering Occupations Benchmark")
            st.caption(
                "Same rule-based exposure scoring applied to 22 engineering occupations from O*NET. "
                "Rank 1 = highest mean base exposure. Dashed red line = Data Scientists mean base (0.436)."
            )

            conn_eng = get_conn()
            try:
                eng_df = pd.read_sql_query(
                    """
                    SELECT occ_code, occ_title, COUNT(*) AS n_tasks,
                           ROUND(AVG(exposure_base), 3) AS mean_base,
                           ROUND(AVG(exposure_low), 3) AS mean_low,
                           ROUND(AVG(exposure_high), 3) AS mean_high,
                           ROUND(AVG(CASE WHEN exposure_category = 'high' THEN 1.0 ELSE 0.0 END) * 100, 1) AS share_high_pct
                    FROM onet_task_engineering
                    GROUP BY occ_code, occ_title
                    ORDER BY mean_base DESC
                    """,
                    conn_eng,
                )
            except Exception:
                eng_df = pd.DataFrame()
            conn_eng.close()

            if eng_df.empty:
                st.info(
                    "No engineering benchmark data loaded. Run parse_onet_engineering.py + ai_exposure_engineering.py."
                )
            else:
                eng_df.insert(0, "rank", range(1, len(eng_df) + 1))
                eng_bar = (
                    alt.Chart(eng_df)
                    .mark_bar(color="#2ca02c")
                    .encode(
                        y=alt.Y("occ_title:N", sort="-x", title=None),
                        x=alt.X("mean_base:Q", title="Mean base exposure (0–1)"),
                        tooltip=[
                            alt.Tooltip("occ_title:N"),
                            alt.Tooltip("mean_base:Q", format=".3f"),
                            alt.Tooltip("n_tasks:Q", format=",.0f"),
                            alt.Tooltip("share_high_pct:Q", format=".1f"),
                        ],
                    )
                )
                ds_ref_df = pd.DataFrame({"x": [0.436], "label": ["Data Scientists (0.436)"]})
                ds_line = (
                    alt.Chart(ds_ref_df)
                    .mark_rule(color="#d62728", strokeDash=[4, 4], strokeWidth=1.5)
                    .encode(x="x:Q")
                )
                ds_label = (
                    alt.Chart(ds_ref_df)
                    .mark_text(align="left", dx=4, dy=-8, fontSize=11,
                               color="#d62728", fontWeight="bold")
                    .encode(x="x:Q", y=alt.value(0), text="label")
                )
                st.altair_chart(
                    style_chart(eng_bar + ds_line + ds_label).properties(
                        height=max(320, 24 * len(eng_df))
                    ),
                    width="stretch",
                )
                st.caption(
                    "All 22 engineering occupations fall below Data Scientists (0.436). "
                    "Civil Engineers — central for infrastructure use cases — at 0.291 (rank 6/22)."
                )
                eng_show = eng_df[
                    ["rank", "occ_code", "occ_title", "n_tasks", "mean_base",
                     "mean_low", "mean_high", "share_high_pct"]
                ]
                st.dataframe(eng_show, width="stretch")
                csv_download_button(
                    eng_show, "Download engineering benchmark CSV",
                    "datamind_engineering_benchmark_22occupations.csv", "dl_eng",
                )


    provenance_footer(
        sources=["Census ACS 5-year 2023 (B15003)", "BLS OEWS State (2025)"],
        reference_period="2023 education · 2025 wages",
        unit="Share of population 25+ · USD/year (2025-adjusted)",
        soc_code="15-2051",
        retrieved=latest_retrieval_date(lineage),
        url="https://www.census.gov/data/developers/data-sets/acs-5year.html",
        extra_note="Associational, not causal (Data Scientists are part of educated population).",
    )


# ---------------- Education Context ----------------
with tab_edu:
    st.subheader("Education Context (Census ACS 2023) vs Real Wages (2025)")
    st.caption(
        "Bachelor's+ share = (Bachelor's + Master's + Professional + Doctorate) / population 25+. "
        "Source: Census ACS 5-year 2023, table B15003. Real wages adjusted to 2025 USD."
    )

    if edu.empty:
        st.info(
            "No education data loaded. Run fetch_census_education.py and load_to_db.py."
        )
    else:
        corr_b = edu["bachelor_plus_share"].corr(edu["real_median_2025"])
        corr_m = edu["master_plus_share"].corr(edu["real_median_2025"])

        c1, c2, c3 = st.columns(3)
        c1.metric("Pearson r: Bachelor's+ vs real median", f"{corr_b:.3f}")
        c2.metric("Pearson r: Master's+ vs real median", f"{corr_m:.3f}")
        c3.metric("States in sample", len(edu))

        st.markdown("**Scatter plot: Bachelor's+ share vs 2025 real median wage**")
        edu_scatter = (
            alt.Chart(edu)
            .mark_circle(size=80, opacity=0.75, color="#1f77b4")
            .encode(
                x=alt.X("bachelor_plus_share:Q",
                        title="Bachelor's+ share of 25+ population"),
                y=alt.Y("real_median_2025:Q",
                        title="Real Median wage, USD 2025-adjusted"),
                tooltip=[
                    alt.Tooltip("state_code:N"),
                    alt.Tooltip("bachelor_plus_share:Q", format=".3f"),
                    alt.Tooltip("real_median_2025:Q", format=",.0f"),
                ],
            )
        )
        edu_reg = (
            alt.Chart(edu)
            .transform_regression("bachelor_plus_share", "real_median_2025")
            .mark_line(color="#ff7f0e", strokeDash=[5, 5], strokeWidth=2)
        )
        st.altair_chart(
            style_chart(edu_scatter + edu_reg).properties(height=360),
            width="stretch",
        )

        st.markdown("**Top 10 states by Bachelor's+ share**")
        edu_top = edu.sort_values("bachelor_plus_share", ascending=False).head(10)
        st.dataframe(edu_top, width="stretch")
        csv_download_button(
            edu_top, "Download education CSV",
            "datamind_education_by_state.csv", "dl_edu",
        )

        with st.expander("Show full education table"):
            st.dataframe(
                edu.sort_values("real_median_2025", ascending=False),
                width="stretch",
            )


# ---------------- Data Quality ----------------
with tab_dq:
    st.subheader("Data Quality & Lineage")

    # --- DQ Summary Metrics ---
    latest_run = latest_retrieval_date(lineage)
    years_covered = sorted(dq["year"].tolist()) if not dq.empty else []
    years_str = f"{min(years_covered)}–{max(years_covered)}" if years_covered else "N/A"
    total_suppressed = int(dq["suppressed_rows"].sum()) if not dq.empty else 0
    total_top_coded = int(dq["top_coded_rows"].sum()) if not dq.empty else 0
    total_rows = int(dq["total_rows"].sum()) if not dq.empty else 0
    suppress_pct_overall = (100.0 * total_suppressed / total_rows) if total_rows > 0 else 0.0

    mc1, mc2, mc3, mc4 = st.columns(4)
    mc1.metric("Data as of", latest_run)
    mc2.metric("Years covered", years_str)
    mc3.metric("Total rows in fact_salary", f"{total_rows:,}")
    mc4.metric("Suppressed / top-coded cells", f"{total_suppressed} / {total_top_coded}")
    st.caption(
        f"Overall suppressed share: **{suppress_pct_overall:.2f}%** "
        f"({total_suppressed} of {total_rows:,} fact_salary cells). "
        "Suppressed values are stored as NULL with value_status='suppressed' - never imputed to 0 or mean."
    )

    st.markdown("**Year-by-year data quality breakdown**")
    st.dataframe(dq, width="stretch")
    csv_download_button(
        dq, "Download DQ report CSV",
        "datamind_data_quality_report.csv", "dl_dq",
    )

    st.divider()
    st.markdown("**ETL Lineage (last 20 runs)**")
    if not lineage.empty:
        st.dataframe(lineage, width="stretch")
        csv_download_button(
            lineage, "Download lineage CSV",
            "datamind_etl_lineage.csv", "dl_lineage",
        )
    else:
        st.info("No lineage records found in data_lineage table.")

    st.divider()
    st.markdown("**Official Data Sources**")
    st.markdown(
        """
| Source | Dataset | Period | URL |
|---|---|---|---|
| BLS OEWS State | Wage + employment by occupation x geography | 2019-2025 | https://www.bls.gov/oes/tables.htm |
| BLS CPI-U (CUUR0000SA0) | Inflation adjustment (annual avg) | 2019-2025 | https://www.bls.gov/cpi/ |
| O*NET 31.1 | Task Statements (15-2051 + 11 peers + 22 engineering) | latest | https://www.onetcenter.org/database.html |
| Census ACS 2023 | B15003 Educational Attainment | 2023 | https://www.census.gov/data/developers/data-sets/acs-5year.html |
| BLS Public Data API v2 | CPI series | 2019-2025 | https://www.bls.gov/developers/ |
        """
    )

    with st.expander("RAW files and SHA256 (integrity check)"):
        if meta.get("raw_files"):
            st.json(meta["raw_files"])
        else:
            st.info("No RAW file metadata found.")

    provenance_footer(
        sources=["BLS OEWS State", "BLS CPI-U", "O*NET 31.1", "Census ACS 2023"],
        reference_period="2019-2025",
        unit="Cell counts - % suppressed",
        soc_code="15-2051",
        retrieved=latest_retrieval_date(lineage),
        extra_note="Suppressed values stored as NULL with value_status='suppressed'; never imputed to 0 or mean.",
    )
