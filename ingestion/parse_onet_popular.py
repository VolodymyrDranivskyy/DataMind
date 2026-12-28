"""Parse O*NET Task Statements for 29 popular professions (Sprint 4.4).

Covers healthcare, education, business/finance, legal, trades, sales, admin,
food service — for full cross-occupation comparison with AI exposure.
"""
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_XLSX = ROOT / "data" / "raw" / "onet" / "Task Statements.xlsx"
STAGING_CSV = ROOT / "data" / "staging" / "onet_tasks_popular.csv"
META_JSON = ROOT / "data" / "staging" / "onet_tasks_popular_meta.json"

POPULAR_SOC_CODES = {
    # Healthcare
    "29-1141": "Registered Nurses",
    "29-1051": "Pharmacists",
    "29-1123": "Physical Therapists",
    "29-1292": "Dental Hygienists",
    "29-1071": "Physician Assistants",
    # Education
    "25-2021": "Elementary School Teachers",
    "25-2031": "Secondary School Teachers",
    "25-2011": "Preschool Teachers",
    "25-9041": "Teaching Assistants",
    # Business & Finance
    "13-2011": "Accountants and Auditors",
    "13-2051": "Financial and Investment Analysts",
    "13-1111": "Management Analysts",
    "13-1161": "Market Research Analysts and Marketing Specialists",
    "13-2052": "Personal Financial Advisors",
    "11-2021": "Marketing Managers",
    # Legal
    "23-1011": "Lawyers",
    "23-2011": "Paralegals and Legal Assistants",
    # Protective Service
    "33-3051": "Police and Sheriff's Patrol Officers",
    "33-2011": "Firefighters",
    # Construction & Trades
    "47-2111": "Electricians",
    "47-2152": "Plumbers, Pipefitters, and Steamfitters",
    "47-2031": "Carpenters",
    "47-2061": "Construction Laborers",
    # Sales
    "41-2031": "Retail Salespersons",
    "41-4012": "Sales Representatives, Wholesale and Manufacturing",
    # Admin Support
    "43-4051": "Customer Service Representatives",
    "43-3031": "Bookkeeping, Accounting, and Auditing Clerks",
    "43-9061": "Office Clerks, General",
    # Food Service
    "35-2014": "Cooks, Restaurant",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def main() -> None:
    if not RAW_XLSX.exists():
        raise FileNotFoundError(f"O*NET file not found: {RAW_XLSX}")

    df = pd.read_excel(RAW_XLSX, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]

    soc_col = next(
        (c for c in df.columns if "O*NET-SOC Code" in c or "SOC Code" in c), None
    )
    if soc_col is None:
        raise ValueError("O*NET-SOC Code column not found")

    df[soc_col] = df[soc_col].astype(str).str.strip()
    df["_short_soc"] = df[soc_col].str.split(".").str[0]

    found = set(df["_short_soc"].unique())
    popular_found = [c for c in POPULAR_SOC_CODES if c in found]
    popular_missing = [c for c in POPULAR_SOC_CODES if c not in found]

    print("=== Popular SOC codes coverage ===", flush=True)
    print(f"Found: {len(popular_found)}/{len(POPULAR_SOC_CODES)}", flush=True)
    for c in popular_found:
        n = len(df[df["_short_soc"] == c])
        print(f"  [OK]   {c}  {POPULAR_SOC_CODES[c]:<55} ({n} tasks)", flush=True)
    if popular_missing:
        print("\nMissing in this O*NET release:", flush=True)
        for c in popular_missing:
            print(f"  [MISS] {c}  {POPULAR_SOC_CODES[c]}", flush=True)

    df = df[df["_short_soc"].isin(popular_found)].copy()

    rename_map = {"_short_soc": "occ_code"}
    for c in df.columns:
        cu = c.upper()
        if "TASK ID" in cu:
            rename_map[c] = "task_id"
        elif cu == "TASK":
            rename_map[c] = "task_text"
        elif "TASK TYPE" in cu:
            rename_map[c] = "task_type"
        elif "INCUMBENT" in cu:
            rename_map[c] = "incumbents_responding"
        elif "TITLE" in cu and "SOC" not in cu:
            rename_map[c] = "occ_title"
        elif "DATE" in cu:
            rename_map[c] = "onet_date"

    df = df.rename(columns=rename_map)

    for req in ["task_id", "task_text", "occ_code"]:
        if req not in df.columns:
            raise ValueError(f"Missing required column {req}")

    df["task_id"] = df["task_id"].astype(str).str.strip()
    df["occ_code"] = df["occ_code"].astype(str).str.strip()
    df["task_text"] = (
        df["task_text"].astype(str).apply(lambda s: re.sub(r"\s+", " ", s).strip())
    )
    df["task_type"] = (
        df.get("task_type", pd.Series([""] * len(df)))
        .astype(str).str.strip().str.title()
    )
    df["occ_title"] = df["occ_code"].map(POPULAR_SOC_CODES)
    df["task_uid"] = df["occ_code"] + ":" + df["task_id"]
    df = df.drop_duplicates(subset=["task_uid"]).copy()

    STAGING_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(STAGING_CSV, index=False)

    meta = {
        "source_file": str(RAW_XLSX),
        "source_sha256": sha256_file(RAW_XLSX),
        "popular_soc_codes": {c: POPULAR_SOC_CODES[c] for c in popular_found},
        "rows_extracted": int(len(df)),
        "processed_at": datetime.now().isoformat(timespec="seconds"),
        "staging_file": str(STAGING_CSV),
    }
    META_JSON.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nTotal popular tasks: {len(df)}", flush=True)
    print(f"Saved: {STAGING_CSV}", flush=True)
    print("\nTasks per occupation:", flush=True)
    print(df.groupby(["occ_code", "occ_title"]).size().to_string(), flush=True)


if __name__ == "__main__":
    main()