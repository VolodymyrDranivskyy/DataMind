import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_XLSX = ROOT / "data" / "raw" / "onet" / "Task Statements.xlsx"
STAGING_CSV = ROOT / "data" / "staging" / "onet_tasks_engineering.csv"
META_JSON = ROOT / "data" / "staging" / "onet_tasks_engineering_meta.json"

# Engineering occupations (SOC 2018) — 22 codes (18 engineers + 4 technicians)
ENGINEERING_SOC_CODES = {
    # Professional engineers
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
    # Engineering technicians
    "17-3022": "Civil Engineering Technologists and Technicians",
    "17-3023": "Electrical and Electronic Engineering Technologists and Technicians",
    "17-3027": "Mechanical Engineering Technologists and Technicians",
    "17-3029": "Engineering Technologists and Technicians, Except Drafters, All Other",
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

    found_codes = set(df["_short_soc"].unique())
    eng_found = [c for c in ENGINEERING_SOC_CODES if c in found_codes]
    eng_missing = [c for c in ENGINEERING_SOC_CODES if c not in found_codes]

    print("=== Engineering SOC codes coverage ===", flush=True)
    print(f"Found: {len(eng_found)}/{len(ENGINEERING_SOC_CODES)}", flush=True)
    for c in eng_found:
        n = len(df[df["_short_soc"] == c])
        print(f"  [OK]   {c}  {ENGINEERING_SOC_CODES[c]:<55} ({n} tasks)", flush=True)
    if eng_missing:
        print("\nMissing in this O*NET release:", flush=True)
        for c in eng_missing:
            print(f"  [MISS] {c}  {ENGINEERING_SOC_CODES[c]}", flush=True)

    df = df[df["_short_soc"].isin(eng_found)].copy()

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
            raise ValueError(f"Missing required column {req}. Present: {list(df.columns)}")

    df["task_id"] = df["task_id"].astype(str).str.strip()
    df["occ_code"] = df["occ_code"].astype(str).str.strip()
    df["task_text"] = (
        df["task_text"].astype(str).apply(lambda s: re.sub(r"\s+", " ", s).strip())
    )
    df["task_type"] = (
        df.get("task_type", pd.Series([""] * len(df)))
        .astype(str).str.strip().str.title()
    )
    df["occ_title"] = df["occ_code"].map(ENGINEERING_SOC_CODES)
    df["task_uid"] = df["occ_code"] + ":" + df["task_id"]
    df = df.drop_duplicates(subset=["task_uid"]).copy()

    STAGING_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(STAGING_CSV, index=False)

    meta = {
        "source_file": str(RAW_XLSX),
        "source_sha256": sha256_file(RAW_XLSX),
        "engineering_soc_codes": {c: ENGINEERING_SOC_CODES[c] for c in eng_found},
        "rows_extracted": int(len(df)),
        "processed_at": datetime.now().isoformat(timespec="seconds"),
        "staging_file": str(STAGING_CSV),
    }
    META_JSON.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nTotal engineering tasks: {len(df)}", flush=True)
    print(f"Saved: {STAGING_CSV}", flush=True)
    print("\nTasks per occupation:", flush=True)
    print(df.groupby(["occ_code", "occ_title"]).size().to_string(), flush=True)


if __name__ == "__main__":
    main()