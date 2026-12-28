"""Extract OEWS state-level salary + employment for 10 occupations.

Sprint 4.1 (v2.8) — for Compare Professions.

Reads already-downloaded `state_MYYYY_dl.xlsx` files (2019-2025) and extracts
rows for a predefined list of SOC codes (peer + engineering + baseline 15-2051).

Output: data/staging/multi_occupation_trends.csv
"""
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
STAGING_CSV = ROOT / "data" / "staging" / "multi_occupation_trends.csv"
META_JSON = ROOT / "data" / "staging" / "multi_occupation_trends_meta.json"
CPI_CSV = ROOT / "data" / "staging" / "cpi_annual.csv"
BASE_YEAR_TARGET = 2025

# Occupations for cross-comparison (62 total: 11 tech/quant + 22 engineering + 29 popular)
OCCUPATIONS = {
    # --- Tech & Quant (11, onet_task_peers) ---
    "15-2051": "Data Scientists",
    "15-2041": "Statisticians",
    "15-2031": "Operations Research Analysts",
    "15-2021": "Mathematicians",
    "15-2011": "Actuaries",
    "15-1252": "Software Developers",
    "15-1211": "Computer Systems Analysts",
    "15-1212": "Information Security Analysts",
    "15-1221": "Computer and Information Research Scientists",
    "15-1253": "Software QA Analysts and Testers",
    "15-1255": "Web and Digital Interface Designers",
    # --- Engineering (22, onet_task_engineering) ---
    "17-2011": "Aerospace Engineers",
    "17-2021": "Agricultural Engineers",
    "17-2031": "Bioengineers and Biomedical Engineers",
    "17-2041": "Chemical Engineers",
    "17-2051": "Civil Engineers",
    "17-2061": "Computer Hardware Engineers",
    "17-2071": "Electrical Engineers",
    "17-2072": "Electronics Engineers, Except Computer",
    "17-2081": "Environmental Engineers",
    "17-2111": "Health and Safety Engineers",
    "17-2112": "Industrial Engineers",
    "17-2121": "Marine Engineers and Naval Architects",
    "17-2131": "Materials Engineers",
    "17-2141": "Mechanical Engineers",
    "17-2151": "Mining and Geological Engineers",
    "17-2161": "Nuclear Engineers",
    "17-2171": "Petroleum Engineers",
    "17-2199": "Engineers, All Other",
    "17-3022": "Civil Engineering Technologists and Technicians",
    "17-3023": "Electrical and Electronic Engineering Technologists and Technicians",
    "17-3027": "Mechanical Engineering Technologists and Technicians",
    "17-3029": "Engineering Technologists and Technicians, Except Drafters, All Other",
    # --- Healthcare (5, onet_task_popular) ---
    "29-1141": "Registered Nurses",
    "29-1051": "Pharmacists",
    "29-1123": "Physical Therapists",
    "29-1292": "Dental Hygienists",
    "29-1071": "Physician Assistants",
    # --- Education (4, onet_task_popular) ---
    "25-2021": "Elementary School Teachers, Except Special Education",
    "25-2031": "Secondary School Teachers, Except Special and Career/Technical Education",
    "25-2011": "Preschool Teachers, Except Special Education",
    "25-9041": "Teaching Assistants, Except Postsecondary",
    # --- Business & Finance (6, onet_task_popular) ---
    "13-2011": "Accountants and Auditors",
    "13-2051": "Financial and Investment Analysts",
    "13-1111": "Management Analysts",
    "13-1161": "Market Research Analysts and Marketing Specialists",
    "13-2052": "Personal Financial Advisors",
    "11-2021": "Marketing Managers",
    # --- Legal (2, onet_task_popular) ---
    "23-1011": "Lawyers",
    "23-2011": "Paralegals and Legal Assistants",
    # --- Protective Service (2, onet_task_popular) ---
    "33-3051": "Police and Sheriff's Patrol Officers",
    "33-2011": "Firefighters",
    # --- Construction & Trades (4, onet_task_popular) ---
    "47-2111": "Electricians",
    "47-2152": "Plumbers, Pipefitters, and Steamfitters",
    "47-2031": "Carpenters",
    "47-2061": "Construction Laborers",
    # --- Sales (2, onet_task_popular) ---
    "41-2031": "Retail Salespersons",
    "41-4012": "Sales Representatives, Wholesale and Manufacturing",
    # --- Admin Support (3, onet_task_popular) ---
    "43-4051": "Customer Service Representatives",
    "43-3031": "Bookkeeping, Accounting, and Auditing Clerks",
    "43-9061": "Office Clerks, General",
    # --- Food Service (1, onet_task_popular) ---
    "35-2014": "Cooks, Restaurant",
}

# We use 2021-2025 (5 years, all in SOC 2018 exact period — no crosswalk needed)
YEARS_TO_INCLUDE = [2021, 2022, 2023, 2024, 2025]


def read_bls_excel(path: Path) -> pd.DataFrame:
    preview = pd.read_excel(path, header=None, nrows=6)
    header_row = None
    for i in range(len(preview)):
        row_vals = [str(v).strip().upper() for v in preview.iloc[i].tolist()]
        if "OCC_CODE" in row_vals:
            header_row = i
            break
    if header_row is None:
        raise ValueError(f"Header not found in {path.name}")
    df = pd.read_excel(path, header=header_row, dtype=str)
    df.columns = [str(c).strip().upper() for c in df.columns]
    return df


def numeric_and_status(series: pd.Series):
    raw = series.astype(str).str.strip()
    nums = pd.to_numeric(raw, errors="coerce")
    status = pd.Series("ok", index=series.index, dtype="object")
    status[raw.isin(["**", "*", "N/A", "NAN", "NONE", ""])] = "suppressed"
    status[raw == "#"] = "top_coded"
    status[nums.isna() & (status == "ok")] = "other_non_numeric"
    return nums, status


def main() -> None:
    if not CPI_CSV.exists():
        raise SystemExit(f"{CPI_CSV} not found. Run fetch_cpi.py first.")

    cpi_df = pd.read_csv(CPI_CSV)
    cpi_map = dict(zip(cpi_df["year"].astype(int), cpi_df["cpi_value"].astype(float)))
    cpi_base = cpi_map[BASE_YEAR_TARGET]

    files = sorted(RAW_DIR.glob("state_M*_dl.xlsx"))
    if not files:
        raise SystemExit("No state_MYYYY_dl.xlsx files in data/raw/")

    frames = []
    for path in files:
        m = re.search(r"state_M(\d{4})_dl\.xlsx$", path.name)
        if not m:
            continue
        year = int(m.group(1))
        if year not in YEARS_TO_INCLUDE:
            print(f"[SKIP] {year} (outside 2021-2025 range)")
            continue

        df = read_bls_excel(path)
        df["OCC_CODE"] = df["OCC_CODE"].astype(str).str.strip()

        # Filter by all target occupations and AREA_TYPE == 2 (states + DC)
        occ_codes = list(OCCUPATIONS.keys())
        mask = df["OCC_CODE"].isin(occ_codes) & (df["AREA_TYPE"].astype(str).str.strip() == "2")
        sub = df[mask].copy()

        if sub.empty:
            print(f"[WARN] {year}: no rows found")
            continue

        tot_emp, tot_emp_status = numeric_and_status(sub["TOT_EMP"])
        a_median, median_status = numeric_and_status(sub["A_MEDIAN"])
        a_mean, mean_status = numeric_and_status(sub["A_MEAN"]) if "A_MEAN" in sub.columns else (pd.Series([pd.NA] * len(sub)), pd.Series(["suppressed"] * len(sub)))

        sub["year"] = year
        sub["tot_emp"] = tot_emp
        sub["tot_emp_status"] = tot_emp_status
        sub["a_median"] = a_median
        sub["median_status"] = median_status
        sub["a_mean"] = a_mean
        sub["mean_status"] = mean_status

        for col in ["A_PCT10", "A_PCT25", "A_PCT75", "A_PCT90"]:
            if col in sub.columns:
                sub[col.lower()] = pd.to_numeric(sub[col], errors="coerce")
            else:
                sub[col.lower()] = pd.NA

        sub["prim_state"] = sub["PRIM_STATE"].astype(str).str.strip() if "PRIM_STATE" in sub.columns else sub["AREA_TITLE"]
        sub["area"] = sub["AREA"].astype(str).str.strip()
        sub["area_title"] = sub["AREA_TITLE"].astype(str).str.strip()
        sub["occ_code"] = sub["OCC_CODE"]
        sub["occ_title"] = sub["OCC_CODE"].map(OCCUPATIONS)

        cpi_year = cpi_map.get(year)
        sub["cpi"] = cpi_year
        if cpi_year:
            sub["real_median_base"] = sub["a_median"] * (cpi_base / cpi_year)
            sub["real_mean_base"] = sub["a_mean"] * (cpi_base / cpi_year)
        else:
            sub["real_median_base"] = pd.NA
            sub["real_mean_base"] = pd.NA
        sub["base_year"] = BASE_YEAR_TARGET

        keep_cols = [
            "year", "area", "area_title", "prim_state",
            "occ_code", "occ_title",
            "tot_emp", "tot_emp_status",
            "a_median", "median_status",
            "a_mean", "mean_status",
            "a_pct10", "a_pct25", "a_pct75", "a_pct90",
            "cpi", "real_median_base", "real_mean_base", "base_year",
        ]
        keep_cols = [c for c in keep_cols if c in sub.columns]
        frames.append(sub[keep_cols])

        print(f"[OK] {year}: {len(sub)} rows ({sub['occ_code'].nunique()} occupations)")

    if not frames:
        raise SystemExit("No data extracted")

    all_df = pd.concat(frames, ignore_index=True).sort_values(
        ["occ_code", "year", "a_median"], ascending=[True, True, False]
    )

    STAGING_CSV.parent.mkdir(parents=True, exist_ok=True)
    all_df.to_csv(STAGING_CSV, index=False)

    meta = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "years": sorted(all_df["year"].unique().tolist()),
        "occupations": OCCUPATIONS,
        "total_rows": int(len(all_df)),
        "rows_per_occupation": all_df.groupby("occ_code").size().to_dict(),
    }
    META_JSON.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nSaved: {STAGING_CSV} ({len(all_df)} rows)")
    print(f"Occupations: {all_df['occ_code'].nunique()}")
    print("\nRows per occupation:")
    print(all_df.groupby(["occ_code", "occ_title"]).size().to_string())


if __name__ == "__main__":
    main()