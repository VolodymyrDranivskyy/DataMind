"""PDF Report Generator for DataMind.

Sprint 3.1: cover page, executive summary (KPI table + key insights),
methodology & limitations, sources.

Sprint 3.2 will add charts (trend, state comparison, forecast, AI exposure).
Sprint 3.3 will integrate into Streamlit UI.
"""
import argparse
import sqlite3
import sys
from datetime import date
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from PIL import Image as PILImage
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase.pdfmetrics import registerFontFamily
import matplotlib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DB_PATH = ROOT / "database" / "datamind.db"
BASE_YEAR = 2025
OCC_CODE = "15-2051"
OCC_TITLE = "Data Scientists"


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_key_metrics(conn: sqlite3.Connection) -> dict:
    """Headline metrics for executive summary."""
    sql = f"""
        SELECT area_title, real_estimate_{BASE_YEAR} AS real_median
        FROM v_real_salary_by_state
        WHERE year = {BASE_YEAR}
          AND measure = 'a_median'
          AND real_estimate_{BASE_YEAR} IS NOT NULL
        ORDER BY real_estimate_{BASE_YEAR} DESC
    """
    df = pd.read_sql_query(sql, conn)
    if df.empty:
        return {}
    top = df.iloc[0]
    bottom = df.iloc[-1]
    median_of_states = float(df["real_median"].median())
    return {
        "top_state": str(top["area_title"]),
        "top_median": float(top["real_median"]),
        "bottom_state": str(bottom["area_title"]),
        "bottom_median": float(bottom["real_median"]),
        "median_of_states": median_of_states,
        "n_states": int(len(df)),
    }


def get_national_proxy(conn: sqlite3.Connection) -> float | None:
    """Employment-weighted national proxy (median)."""
    sql = f"""
        SELECT SUM(v.real_estimate_{BASE_YEAR} * fe.employment) / SUM(fe.employment) AS proxy
        FROM v_real_salary_by_state v
        JOIN dim_geography dg ON dg.state_code = v.state_code
        JOIN fact_employment fe
          ON fe.geography_id = dg.geography_id
         AND fe.date_id = v.year
        WHERE v.year = {BASE_YEAR}
          AND v.measure = 'a_median'
          AND fe.value_status = 'ok'
          AND v.real_estimate_{BASE_YEAR} IS NOT NULL
    """
    row = pd.read_sql_query(sql, conn).iloc[0]
    return float(row["proxy"]) if pd.notna(row["proxy"]) else None


def get_state_row(conn: sqlite3.Connection, state_title: str) -> dict | None:
    sql = f"""
        SELECT area_title, real_estimate_{BASE_YEAR} AS real_median
        FROM v_real_salary_by_state
        WHERE year = {BASE_YEAR}
          AND measure = 'a_median'
          AND area_title = ?
    """
    df = pd.read_sql_query(sql, conn, params=[state_title])
    if df.empty:
        return None
    row = df.iloc[0]
    return {
        "area_title": str(row["area_title"]),
        "real_median": float(row["real_median"]) if pd.notna(row["real_median"]) else None,
    }
def _register_fonts() -> bool:
    """Register DejaVuSans fonts (full Unicode: ≠, →, ×, ≈ etc)."""
    try:
        ttf_dir = Path(matplotlib.__file__).parent / "mpl-data" / "fonts" / "ttf"
        fonts = [
            ("DejaVuSans", "DejaVuSans.ttf"),
            ("DejaVuSans-Bold", "DejaVuSans-Bold.ttf"),
            ("DejaVuSans-Oblique", "DejaVuSans-Oblique.ttf"),
            ("DejaVuSans-BoldOblique", "DejaVuSans-BoldOblique.ttf"),
        ]
        for name, fname in fonts:
            path = ttf_dir / fname
            if path.exists():
                pdfmetrics.registerFont(TTFont(name, str(path)))
        registerFontFamily(
            "DejaVuSans",
            normal="DejaVuSans",
            bold="DejaVuSans-Bold",
            italic="DejaVuSans-Oblique",
            boldItalic="DejaVuSans-BoldOblique",
        )
        return True
    except Exception as e:
        print(f"[WARN] DejaVuSans not registered: {e}", flush=True)
        return False



def _make_styles():
    styles = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "DataMindTitle", parent=styles["Title"],
            fontName="DejaVuSans-Bold",
            fontSize=32, spaceAfter=8, textColor=colors.HexColor("#1f77b4"),
        ),
        "subtitle": ParagraphStyle(
            "DataMindSubtitle", parent=styles["Normal"],
            fontName="DejaVuSans",
            fontSize=13, textColor=colors.HexColor("#666666"), spaceAfter=24,
        ),
        "h1": ParagraphStyle(
            "H1Custom", parent=styles["Heading1"],
            fontName="DejaVuSans-Bold",
            fontSize=18, spaceBefore=18, spaceAfter=10,
            textColor=colors.HexColor("#1f77b4"),
        ),
        "h2": ParagraphStyle(
            "H2Custom", parent=styles["Heading2"],
            fontName="DejaVuSans-Bold",
            fontSize=13, spaceBefore=12, spaceAfter=6,
        ),
        "body": ParagraphStyle(
            "BodyCustom", parent=styles["Normal"],
            fontName="DejaVuSans",
        ),
        "small": ParagraphStyle(
            "SmallCustom", parent=styles["Normal"],
            fontName="DejaVuSans",
            fontSize=8, textColor=colors.HexColor("#888888"),
        ),
    }


def _build_kpi_table(metrics: dict, state_row: dict | None, proxy: float | None) -> Table:
    """KPI summary table for exec summary."""
    rows = [["Metric", "Value"]]
    if proxy:
        rows.append(["Employment-weighted national proxy (median)", f"${proxy:,.0f}"])
    if state_row and state_row.get("real_median") is not None:
        delta_pct = ""
        if proxy:
            d = state_row["real_median"] - proxy
            delta_pct = f" ({100.0 * d / proxy:+.1f}% vs proxy)"
        rows.append([f"{state_row['area_title']} — Real Median", f"${state_row['real_median']:,.0f}{delta_pct}"])
    if metrics:
        rows.append([f"Top state ({metrics['top_state']})", f"${metrics['top_median']:,.0f}"])
        rows.append([f"Lowest state ({metrics['bottom_state']})", f"${metrics['bottom_median']:,.0f}"])
        rows.append(["Median of state medians", f"${metrics['median_of_states']:,.0f}"])
        rows.append(["States + DC in sample", str(metrics["n_states"])])

    table = Table(rows, colWidths=[9.5 * cm, 6.5 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f77b4")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "DejaVuSans-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "DejaVuSans"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dddddd")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f5f5")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return table


def _build_sources_table() -> Table:
    rows = [
        ["Source", "Dataset", "URL"],
        ["BLS OEWS State", "Wage + employment 2019–2025", "bls.gov/oes/tables.htm"],
        ["BLS CPI-U", "CUUR0000SA0 (annual avg)", "bls.gov/cpi"],
        ["O*NET 31.1", "Task Statements (15-2051 + peers + engineering)", "onetcenter.org/database.html"],
        ["Census ACS 2023", "B15003 Educational Attainment", "census.gov/data"],
        ["BLS Public Data API v2", "CPI series", "bls.gov/developers"],
    ]
    table = Table(rows, colWidths=[3.5 * cm, 7.5 * cm, 5 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f77b4")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "DejaVuSans-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "DejaVuSans"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dddddd")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f5f5")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return table

def _image_flowable(path: Path, width_cm: float = 16) -> Image:
    """Create an Image flowable preserving aspect ratio."""
    with PILImage.open(path) as pim:
        w, h = pim.size
    aspect = h / w
    width = width_cm * cm
    height = width * aspect
    return Image(str(path), width=width, height=height)



def build_pdf(output_path: Path, state_focus: str = "Washington") -> Path:
    """Generate a PDF report with charts (Sprint 3.2)."""
    _register_fonts()
    conn = _conn()
    metrics = get_key_metrics(conn)
    proxy = get_national_proxy(conn)
    state_row = get_state_row(conn, state_focus)
    conn.close()

    # Generate charts (Sprint 3.2)
    from reporting.charts import generate_all_charts
    charts_dir = ROOT / "reporting" / "charts_cache"
    charts = generate_all_charts(charts_dir)

    styles = _make_styles()
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    story = []

    # --- Cover page ---
    story.append(Spacer(1, 3 * cm))
    story.append(Paragraph("DataMind", styles["title"]))
    story.append(Paragraph(
        "U.S. Labor Market Research &amp; Analytics Platform",
        styles["subtitle"],
    ))
    story.append(Spacer(1, 1 * cm))
    story.append(Paragraph(
        f"<b>Occupation:</b> {OCC_TITLE} (SOC {OCC_CODE})<br/>"
        f"<b>Focus state:</b> {state_focus}<br/>"
        f"<b>Reference year:</b> {BASE_YEAR} (real wages, 2025-adjusted)<br/>"
        f"<b>Generated:</b> {date.today().isoformat()}<br/>"
        f"<b>Sources:</b> BLS OEWS &middot; BLS CPI-U &middot; O*NET 31.1 &middot; Census ACS 2023",
        styles["body"],
    ))
    story.append(PageBreak())

    # --- Executive Summary ---
    story.append(Paragraph("Executive Summary", styles["h1"]))
    story.append(Paragraph(
        "This report summarizes the U.S. labor market for Data Scientists "
        f"(SOC {OCC_CODE}) using official BLS, O*NET, and Census data. "
        f"Real wages are adjusted to {BASE_YEAR} dollars using CPI-U.",
        styles["body"],
    ))
    story.append(Spacer(1, 0.3 * cm))
    story.append(_build_kpi_table(metrics, state_row, proxy))
    story.append(Spacer(1, 0.5 * cm))

    story.append(Paragraph("Key Insights", styles["h2"]))
    insights = []
    if proxy and metrics:
        top_delta = 100.0 * (metrics["top_median"] / proxy - 1)
        insights.append(
            f"<b>Real wage plateau 2021–2025:</b> nominal wages grew ~26% while CPI "
            f"rose ~25.9% — real purchasing power remained roughly flat (~$120k)."
        )
        insights.append(
            f"<b>Top state:</b> {metrics['top_state']} at ${metrics['top_median']:,.0f} "
            f"({top_delta:+.1f}% vs national proxy ${proxy:,.0f})."
        )
    insights.append(
        "<b>AI Task Exposure:</b> Data Scientists rank 2/11 among tech/quant professions "
        "(mean base 0.436); all 22 engineering professions fall below "
        "(Civil Engineers 0.291, rank 6/22)."
    )
    insights.append(
        "<b>Education context:</b> Pearson r = 0.661 between state-level Bachelor's+ "
        "share and 2025 real median wage (r = 0.574 for Master's+). "
        "Associational, not causal."
    )
    for ins in insights:
        story.append(Paragraph(f"• {ins}", styles["body"]))
        story.append(Spacer(1, 0.15 * cm))

    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph(
        "<i>Full interactive analysis with 8 tabs: "
        "https://datamind-analytics.streamlit.app</i>",
        styles["small"],
    ))

        # --- Market Overview (charts) ---
    story.append(PageBreak())
    story.append(Paragraph("Market Overview — Real vs Nominal wage", styles["h1"]))
    story.append(Paragraph(
        "Nominal wages for Data Scientists grew ~26% over 2021–2025, "
        "but CPI-U rose ~25.9% over the same period, so real purchasing power "
        "stayed roughly flat (~$120k).",
        styles["body"],
    ))
    story.append(Spacer(1, 0.3 * cm))
    story.append(_image_flowable(charts["trend"], width_cm=16))
    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph(f"Top 15 states — Real Median wage ({BASE_YEAR})", styles["h2"]))
    story.append(_image_flowable(charts["state_comparison"], width_cm=16))

    # --- Forecast & AI Task Exposure ---
    story.append(PageBreak())
    story.append(Paragraph("Forecast &amp; AI Task Exposure", styles["h1"]))
    story.append(Paragraph(
        "ETS Damped Holt forecast for 2026: WAPE 1.40% vs 3.23% Naive baseline. "
        "AI Task Exposure: Data Scientists rank 2/11 among tech/quant peers "
        "(mean base 0.436); all 22 engineering professions fall below.",
        styles["body"],
    ))
    story.append(Spacer(1, 0.3 * cm))
    story.append(_image_flowable(charts["forecast"], width_cm=16))
    story.append(Spacer(1, 0.4 * cm))
    story.append(_image_flowable(charts["ai_exposure"], width_cm=16))

    # --- Education Context ---
    story.append(PageBreak())
    story.append(Paragraph("Education Context", styles["h1"]))
    story.append(Paragraph(
        "Pearson r = 0.661 between state-level Bachelor's+ share "
        "(Census ACS 2023) and 2025 real median wage (r = 0.574 for Master's+; "
        "n = 49 states). Correlation is associational, not causal.",
        styles["body"],
    ))
    story.append(Spacer(1, 0.3 * cm))
    story.append(_image_flowable(charts["education"], width_cm=16))


    # --- Methodology & Limitations ---
    story.append(PageBreak())
    story.append(Paragraph("Methodology &amp; Limitations", styles["h1"]))

    methodology_items = [
        ("Data sources", "BLS OEWS State (May 2019–2025), BLS CPI-U (CUUR0000SA0, annual average), "
                         "O*NET Task Statements 31.1, Census ACS 5-year 2023 (B15003)."),
        ("Real wage adjustment", "Real = Nominal × (CPI_2025 / CPI_year). Base year = 2025. "
                                  "Forecasts use nominal wages to avoid cascading CPI errors."),
        ("Suppressed values", "BLS suppresses cells with small sample or confidentiality concerns. "
                              "Stored as NULL with value_status='suppressed', never imputed to 0 or mean."),
        ("SOC classification", "BLS OEWS used SOC 15-2098 (broader) for Data Scientists in 2019–2020, "
                               "and 15-2051 from 2021. Crosswalk with SCD Type 2 temporal join prevents naive concatenation."),
        ("AI Task Exposure", "Rule-based lexical baseline inspired by Felten et al. (2021) and "
                             "Eloundou et al. (2023). Experimental proxy, NOT a prediction of job disappearance."),
        ("Correlation ≠ causation", "Education correlation is associational. Data Scientists are "
                                    "themselves part of the educated population; agglomeration effects apply."),
        ("Forecasting", "Chronological walk-forward validation (no random shuffle). "
                        "95% PI based on walk-forward RMSE with t-multiplier (t_crit=3.18, df≈3)."),
        ("Idempotency & lineage", "All loads use ON CONFLICT DO UPDATE (UPSERT). SHA256 hashes of RAW files "
                                  "and data_lineage records ensure reproducibility."),
    ]
    for title, text in methodology_items:
        story.append(Paragraph(f"<b>{title}:</b> {text}", styles["body"]))
        story.append(Spacer(1, 0.2 * cm))

    # --- Sources ---
    story.append(Paragraph("Sources", styles["h1"]))
    story.append(_build_sources_table())
    story.append(Spacer(1, 0.4 * cm))
    story.append(Paragraph(
        f"Report generated on {date.today().isoformat()} by DataMind v2.6. "
        "DataMind is an experimental analytics platform; figures are for research "
        "and educational purposes. Always verify critical decisions against official sources.",
        styles["small"],
    ))

    doc.build(story)
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate DataMind PDF report.")
    parser.add_argument("--output", default="datamind_report.pdf", help="Output PDF path")
    parser.add_argument("--state", default="Washington", help="Focus state")
    args = parser.parse_args()
    out_path = Path(args.output)
    result = build_pdf(out_path, state_focus=args.state)
    print(f"PDF generated: {result}")