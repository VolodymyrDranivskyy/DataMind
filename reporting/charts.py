"""Matplotlib chart generators for DataMind PDF reports (Sprint 3.2).

Generates 5 charts as PNG files (180 DPI) for embedding in the PDF:
- trend (Real vs Nominal 2021-2025)
- state_comparison (Top-15 states by real median 2025)
- forecast (ETS 2026 with 95% PI band)
- ai_exposure (two-panel: peer 11 + engineering 22)
- education (scatter + regression)
"""
import sqlite3
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # non-interactive backend (no display needed)

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "database" / "datamind.db"
BASE_YEAR = 2025

PRIMARY = "#1f77b4"
ACCENT = "#ff7f0e"
DANGER = "#d62728"
SUCCESS = "#2ca02c"
GRID = "#eaecef"


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _style_ax(ax) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(True, color=GRID, linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)


def chart_trend(output_path: Path, include_broader: bool = False) -> Path:
    """Real vs Nominal national proxy, 2021-2025."""
    conn = _conn()
    where = "1=1" if include_broader else "v.mapping_method = 'exact'"
    sql = f"""
        SELECT v.year,
               SUM(v.real_estimate_{BASE_YEAR} * fe.employment) / SUM(fe.employment) AS real_proxy,
               SUM(v.nominal_estimate * fe.employment) / SUM(fe.employment) AS nominal_proxy
        FROM v_real_salary_by_state v
        JOIN dim_geography dg ON dg.state_code = v.state_code
        JOIN fact_employment fe
          ON fe.geography_id = dg.geography_id
         AND fe.date_id = v.year
        WHERE v.measure = 'a_median'
          AND fe.value_status = 'ok'
          AND v.real_estimate_{BASE_YEAR} IS NOT NULL
          AND {where}
        GROUP BY v.year
        ORDER BY v.year
    """
    df = pd.read_sql_query(sql, conn)
    conn.close()

    fig, ax = plt.subplots(figsize=(10, 5.5))
    ax.plot(df["year"], df["real_proxy"], marker="o", linewidth=2.5,
            color=PRIMARY, label=f"Real Median ({BASE_YEAR} USD)", zorder=3)
    ax.plot(df["year"], df["nominal_proxy"], marker="o", linewidth=2.5,
            color=ACCENT, label="Nominal Median", zorder=3)

    peak_idx = df["real_proxy"].idxmax()
    peak_year = int(df.loc[peak_idx, "year"])
    peak_val = float(df.loc[peak_idx, "real_proxy"])
    span = float(df["real_proxy"].max() - df["real_proxy"].min())
    ax.annotate(
        f"Peak real wage: ${peak_val:,.0f} ({peak_year})",
        xy=(peak_year, peak_val),
        xytext=(peak_year, peak_val + span * 0.15),
        fontsize=10, fontweight="bold", color=PRIMARY,
        arrowprops=dict(arrowstyle="->", color=PRIMARY, lw=1.5),
    )

    ax.set_xlabel("Year", fontsize=11)
    ax.set_ylabel("Median wage, USD", fontsize=11)
    ax.set_title("Real vs Nominal wage - national proxy (2021-2025)",
                 fontsize=13, fontweight="bold")
    ax.legend(frameon=False, loc="lower right")
    _style_ax(ax)
    fig.tight_layout()
    fig.savefig(output_path, dpi=180)
    plt.close(fig)
    return output_path


def chart_state_comparison(output_path: Path, top_n: int = 15) -> Path:
    """Top-N states by real median 2025."""
    conn = _conn()
    sql = f"""
        SELECT area_title, real_estimate_{BASE_YEAR} AS real_median
        FROM v_real_salary_by_state
        WHERE year = {BASE_YEAR}
          AND measure = 'a_median'
          AND real_estimate_{BASE_YEAR} IS NOT NULL
        ORDER BY real_estimate_{BASE_YEAR} DESC
        LIMIT {top_n}
    """
    df = pd.read_sql_query(sql, conn)
    conn.close()

    df = df.iloc[::-1].reset_index(drop=True)

    fig, ax = plt.subplots(figsize=(10, 6.5))
    bars = ax.barh(df["area_title"], df["real_median"], color=PRIMARY)
    for bar, v in zip(bars, df["real_median"]):
        ax.text(v + 1500, bar.get_y() + bar.get_height() / 2,
                f"${v:,.0f}", va="center", fontsize=9)

    ax.set_xlabel(f"Real Median wage (USD {BASE_YEAR}-adjusted)", fontsize=11)
    ax.set_title(f"Top {top_n} states - Real Median wage ({BASE_YEAR})",
                 fontsize=13, fontweight="bold")
    _style_ax(ax)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(output_path, dpi=180)
    plt.close(fig)
    return output_path


def chart_forecast(output_path: Path) -> Path:
    """ETS 2026 forecast with 95% PI band."""
    csv_path = ROOT / "data" / "analytics" / "forecast_ets.csv"
    if not csv_path.exists():
        raise FileNotFoundError(
            f"{csv_path} not found. Run python machine_learning/forecast_ets.py first."
        )
    df = pd.read_csv(csv_path)
    hist = df[df["type"] == "actual"].sort_values("year")
    fc = df[df["type"] == "forecast"].sort_values("year")

    fig, ax = plt.subplots(figsize=(10, 5.5))

    if not fc.empty and not hist.empty:
        last_actual = hist.iloc[-1]
        band_years = [int(last_actual["year"])] + fc["year"].tolist()
        band_low = [float(last_actual["value"])] + fc["pi_low_95"].tolist()
        band_high = [float(last_actual["value"])] + fc["pi_high_95"].tolist()
        ax.fill_between(band_years, band_low, band_high,
                        color=ACCENT, alpha=0.25,
                        label="95% Prediction Interval", zorder=2)

    ax.plot(hist["year"], hist["value"], marker="o", linewidth=2.5,
            color=PRIMARY, label="Actuals", zorder=3)

    if not fc.empty:
        ax.plot(fc["year"], fc["value"], marker="o", markersize=10,
                linewidth=2.5, color=ACCENT, label="Forecast 2026", zorder=4)
        fc_val = float(fc.iloc[0]["value"])
        ax.annotate(
            f"${fc_val:,.0f}",
            xy=(fc.iloc[0]["year"], fc_val),
            xytext=(10, 10), textcoords="offset points",
            fontsize=11, fontweight="bold", color=ACCENT,
        )

    ax.set_xlabel("Year", fontsize=11)
    ax.set_ylabel("Nominal median wage (USD)", fontsize=11)
    ax.set_title("ETS 2026 forecast with 95% prediction interval",
                 fontsize=13, fontweight="bold")
    ax.legend(frameon=False, loc="upper left")
    _style_ax(ax)
    fig.tight_layout()
    fig.savefig(output_path, dpi=180)
    plt.close(fig)
    return output_path


def chart_ai_exposure(output_path: Path) -> Path:
    """Two-panel: Peer Benchmark + Engineering Benchmark."""
    conn = _conn()
    peers_sql = """
        SELECT occ_title, ROUND(AVG(exposure_base), 3) AS mean_base
        FROM onet_task_peers
        GROUP BY occ_code, occ_title
        ORDER BY mean_base DESC
    """
    eng_sql = """
        SELECT occ_title, ROUND(AVG(exposure_base), 3) AS mean_base
        FROM onet_task_engineering
        GROUP BY occ_code, occ_title
        ORDER BY mean_base DESC
    """
    peers = pd.read_sql_query(peers_sql, conn)
    eng = pd.read_sql_query(eng_sql, conn)
    conn.close()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 6))

    peers_s = peers.iloc[::-1].reset_index(drop=True)
    colors_p = [ACCENT if "Data Scientists" in t else PRIMARY for t in peers_s["occ_title"]]
    ax1.barh(peers_s["occ_title"], peers_s["mean_base"], color=colors_p)
    ax1.set_xlabel("Mean base exposure (0-1)", fontsize=10)
    ax1.set_title("Peer Professions (11 tech/quant)", fontsize=11, fontweight="bold")
    ax1.axvline(0.436, color=DANGER, linestyle="--", linewidth=1.2, alpha=0.7)
    ax1.tick_params(axis="y", labelsize=8)
    _style_ax(ax1)
    ax1.grid(axis="y", visible=False)

    eng_s = eng.iloc[::-1].reset_index(drop=True)
    ax2.barh(eng_s["occ_title"], eng_s["mean_base"], color=SUCCESS)
    ax2.set_xlabel("Mean base exposure (0-1)", fontsize=10)
    ax2.set_title("Engineering Occupations (22)", fontsize=11, fontweight="bold")
    ax2.axvline(0.436, color=DANGER, linestyle="--", linewidth=1.2, alpha=0.7,
                label="Data Scientists (0.436)")
    ax2.legend(frameon=False, fontsize=8, loc="lower right")
    ax2.tick_params(axis="y", labelsize=7)
    _style_ax(ax2)
    ax2.grid(axis="y", visible=False)

    fig.suptitle("AI Task Exposure - Peer and Engineering Benchmarks",
                 fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(output_path, dpi=180)
    plt.close(fig)
    return output_path


def chart_education(output_path: Path) -> Path:
    """Scatter: Bachelor's+ share vs real median (2025) + regression."""
    conn = _conn()
    sql = f"""
        SELECT dg.state_code, dg.area_title,
               fe.bachelor_plus_share,
               v.real_estimate_{BASE_YEAR} AS real_median
        FROM fact_education fe
        JOIN dim_geography dg ON dg.geography_id = fe.geography_id
        JOIN v_real_salary_by_state v
          ON v.state_code = dg.state_code
         AND v.year = {BASE_YEAR}
         AND v.measure = 'a_median'
         AND v.real_estimate_{BASE_YEAR} IS NOT NULL
        WHERE fe.date_id = 2023
    """
    df = pd.read_sql_query(sql, conn)
    conn.close()

    x = df["bachelor_plus_share"].values
    y = df["real_median"].values

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.scatter(x, y, s=80, color=PRIMARY, alpha=0.75, zorder=3)

    if len(x) >= 2:
        m, b = np.polyfit(x, y, 1)
        x_line = np.linspace(x.min(), x.max(), 100)
        r = float(np.corrcoef(x, y)[0, 1])
        ax.plot(x_line, m * x_line + b, color=ACCENT, linestyle="--",
                linewidth=2, label=f"Linear fit (r = {r:.3f})")

    top5 = df.nlargest(5, "real_median")
    for _, row in top5.iterrows():
        ax.annotate(row["state_code"],
                    xy=(row["bachelor_plus_share"], row["real_median"]),
                    xytext=(5, 5), textcoords="offset points",
                    fontsize=9, fontweight="bold")

    ax.set_xlabel("Bachelor's+ share of population 25+", fontsize=11)
    ax.set_ylabel(f"Real Median wage (USD {BASE_YEAR}-adjusted)", fontsize=11)
    ax.set_title("Education vs Real Median wage (Census ACS 2023 vs BLS 2025)",
                 fontsize=13, fontweight="bold")
    ax.legend(frameon=False, loc="lower right")
    _style_ax(ax)
    fig.tight_layout()
    fig.savefig(output_path, dpi=180)
    plt.close(fig)
    return output_path


def generate_all_charts(output_dir: Path) -> dict[str, Path]:
    """Generate all PDF charts and return a dict of {name: path}."""
    output_dir.mkdir(parents=True, exist_ok=True)
    return {
        "trend": chart_trend(output_dir / "chart_trend.png"),
        "state_comparison": chart_state_comparison(output_dir / "chart_state_comparison.png"),
        "forecast": chart_forecast(output_dir / "chart_forecast.png"),
        "ai_exposure": chart_ai_exposure(output_dir / "chart_ai_exposure.png"),
        "education": chart_education(output_dir / "chart_education.png"),
    }


if __name__ == "__main__":
    out = ROOT / "reporting" / "charts_cache"
    charts = generate_all_charts(out)
    for name, path in charts.items():
        print(f"[OK] {name}: {path}")