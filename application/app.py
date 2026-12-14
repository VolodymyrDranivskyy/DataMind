import pandas as pd
import streamlit as st

st.set_page_config(page_title="DataMind — Data Scientists 2023", layout="wide")

@st.cache_data
def load_data() -> pd.DataFrame:
    return pd.read_csv("data/staging/ds_state_2023.csv")

df = load_data()

st.title("DataMind — Data Scientists (SOC 15-2051), 2023")
st.caption("Джерело: BLS OEWS May 2023 (State-level). Зарплати номінальні, USD/рік.")

col1, col2, col3 = st.columns(3)
col1.metric("Штатів у вибірці", len(df))
col2.metric("Макс. медіана", f"${df['A_MEDIAN'].max():,.0f}",
            df.loc[df['A_MEDIAN'].idxmax(), 'AREA_TITLE'])
col3.metric("Сумарна зайнятість", f"{df['TOT_EMP'].sum():,.0f}")

st.subheader("Медіанна зарплата за штатами (2023)")
top_n = st.slider("Показати топ N штатів", min_value=10, max_value=len(df), value=20)

chart_df = df.sort_values("A_MEDIAN", ascending=False).head(top_n)
st.bar_chart(chart_df, x="AREA_TITLE", y="A_MEDIAN", sort="-A_MEDIAN")

with st.expander("Показати таблицю даних"):
    st.dataframe(df, width="stretch")