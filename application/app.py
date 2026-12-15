import json
from pathlib import Path
import pandas as pd
import streamlit as st

st.set_page_config(page_title="DataMind — Data Scientists 2021–2025", layout="wide")

STAGING_CSV = Path("data/staging/ds_state_trends.csv")
META_JSON = Path("data/staging/ds_state_trends_meta.json")


@st.cache_data
def load_data() -> pd.DataFrame:
    return pd.read_csv(STAGING_CSV)


@st.cache_data
def load_meta() -> dict:
    if META_JSON.exists():
        return json.loads(META_JSON.read_text(encoding="utf-8"))
    return {}


df = load_data()
meta = load_meta()

base_year = int(meta.get("base_year", df["base_year"].dropna().iloc[0]))
years = sorted(df["year"].unique().tolist())
last_year = max(years)
last_df = df[df["year"] == last_year].copy()

st.title("DataMind — Data Scientists (SOC 15-2051)")
st.caption(
    f"Source: BLS OEWS State ({min(years)}–{last_year}) + BLS CPI-U. "
    f"Real wages are adjusted to {base_year} dollars."
)

# --- Key metrics ---
c1, c2, c3, c4 = st.columns(4)
c1.metric("Data Years", f"{min(years)}–{last_year}")
c2.metric(f"States + DC ({last_year})", last_df["area_title"].nunique())
suppressed_total = int(
    (df["tot_emp_status"] != "ok").sum() + (df["median_status"] != "ok").sum()
)
c3.metric("Suppressed / non-numeric cells", suppressed_total)

last_real_df = last_df.dropna(subset=["real_median_base"]).sort_values(
    "real_median_base", ascending=False
)
if not last_real_df.empty:
    top_row = last_real_df.iloc[0]
    c4.metric(
        f"Max Real Median ({last_year})",
        f"${top_row['real_median_base']:,.0f}",
        f"↑ {top_row['area_title']}",
    )

st.divider()

# --- Time trend ---
st.subheader("Wage Dynamics Over Time")
ALL_STATES = "All states (employment-weighted proxy)"
state_options = [ALL_STATES] + sorted(df["area_title"].dropna().unique().tolist())
selected_state = st.selectbox("Select a state or aggregate", state_options, index=0)

if selected_state == ALL_STATES:
    tmp = df.dropna(subset=["tot_emp", "a_median"]).copy()
    tmp["w_median"] = tmp["a_median"] * tmp["tot_emp"]
    tmp["w_real_median"] = tmp["real_median_base"] * tmp["tot_emp"]
    tmp["w_mean"] = tmp["a_mean"] * tmp["tot_emp"]
    tmp["w_real_mean"] = tmp["real_mean_base"] * tmp["tot_emp"]
    trend = (
        tmp.groupby("year")
        .agg(
            tot_emp=("tot_emp", "sum"),
            w_median=("w_median", "sum"),
            w_real_median=("w_real_median", "sum"),
            w_mean=("w_mean", "sum"),
            w_real_mean=("w_real_mean", "sum"),
        )
        .reset_index()
    )
    trend["Real Median (proxy)"] = trend["w_real_median"] / trend["tot_emp"]
    trend["Nominal Median (proxy)"] = trend["w_median"] / trend["tot_emp"]
    trend["Real Mean (proxy)"] = trend["w_real_mean"] / trend["tot_emp"]
    trend["Nominal Mean (proxy)"] = trend["w_mean"] / trend["tot_emp"]
    trend_note = (
        "Aggregate across jurisdictions, weighted by employment "
        "(proxy, not official US total). May differ from official BLS national estimate."
    )
else:
    trend = df[df["area_title"] == selected_state].sort_values("year").copy()
    trend["Real Median"] = trend["real_median_base"]
    trend["Nominal Median"] = trend["a_median"]
    trend["Real Mean"] = trend["real_mean_base"]
    trend["Nominal Mean"] = trend["a_mean"]
    trend_note = f"State: {selected_state}"

st.caption(trend_note)

metric_choice = st.radio(
    "Metric",
    ["Real Median", "Nominal Median", "Real Mean", "Nominal Mean"],
    horizontal=True,
)

if selected_state == ALL_STATES:
    col_name = {
        "Real Median": "Real Median (proxy)",
        "Nominal Median": "Nominal Median (proxy)",
        "Real Mean": "Real Mean (proxy)",
        "Nominal Mean": "Nominal Mean (proxy)",
    }[metric_choice]
else:
    col_name = metric_choice

trend_plot = trend.set_index("year")[[col_name]]
st.line_chart(trend_plot)

with st.expander("Show trend table"):
    st.dataframe(trend[["year", "tot_emp", col_name]], width="stretch")

st.divider()

# --- State comparison ---
st.subheader(f"State Comparison ({last_year})")
mode = st.radio(
    "Metric for comparison",
    [
        f"Real Median ({base_year} USD)",
        "Nominal Median",
        "Real Mean",
        "Nominal Mean",
    ],
    horizontal=True,
)

col_map = {
    f"Real Median ({base_year} USD)": "real_median_base",
    "Nominal Median": "a_median",
    "Real Mean": "real_mean_base",
    "Nominal Mean": "a_mean",
}
sort_col = col_map[mode]

max_n = max(10, int(last_df["area_title"].nunique()))
top_n = st.slider(
    "Show top N states", min_value=10, max_value=max_n, value=min(20, max_n)
)

chart_df = last_df.sort_values(sort_col, ascending=False).head(top_n)
st.bar_chart(chart_df, x="area_title", y=sort_col, sort=f"-{sort_col}")

with st.expander("Show state table"):
    show_cols = [
        "area_title",
        "tot_emp",
        "tot_emp_status",
        "a_median",
        "real_median_base",
        "a_mean",
        "real_mean_base",
    ]
    show_cols = [c for c in show_cols if c in last_df.columns]
    st.dataframe(
        last_df.sort_values(sort_col, ascending=False)[show_cols],
        width="stretch",
    )

st.divider()

# --- Data quality ---
st.subheader("Data Quality & Lineage")
dq_rows = []
for y, g in df.groupby("year"):
    dq_rows.append(
        {
            "year": int(y),
            "rows": int(len(g)),
            "tot_emp_suppressed": int((g["tot_emp_status"] == "suppressed").sum()),
            "median_non_ok": int((g["median_status"] != "ok").sum()),
            "mean_non_ok": int((g["mean_status"] != "ok").sum()),
            "cpi": float(g["cpi"].dropna().iloc[0]) if g["cpi"].notna().any() else None,
        }
    )
st.dataframe(pd.DataFrame(dq_rows), width="stretch")

if meta.get("raw_files"):
    with st.expander("RAW files and SHA256"):
        st.json(meta["raw_files"])

with st.expander("All data (staging)"):
    st.dataframe(df, width="stretch")