import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_XLSX = ROOT / "data" / "raw" / "onet" / "Task Statements.xlsx"
STAGING_CSV = ROOT / "data" / "staging" / "onet_tasks_15-2051.csv"
META_JSON = ROOT / "data" / "staging" / "onet_tasks_15-2051_meta.json"

TARGET_SOC = "15-2051.00"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def main() -> None:
    if not RAW_XLSX.exists():
        raise FileNotFoundError(f"Не знайдено файл O*NET: {RAW_XLSX}")

    df = pd.read_excel(RAW_XLSX, dtype=str)
    df.columns = [str(c).strip() for c in df.columns]

    print("=== Колонки O*NET Task Statements ===")
    print(list(df.columns))
    print(f"Всього рядків у файлі: {len(df)}")

    soc_col = next((c for c in df.columns if "O*NET-SOC Code" in c or "SOC Code" in c), None)
    if soc_col is None:
        raise ValueError("Не знайдено колонку O*NET-SOC Code")

    df[soc_col] = df[soc_col].astype(str).str.strip()

    # Фільтруємо Data Scientists (15-2051.00), про всяк випадок підтримуємо 15-2051.*
    ds = df[df[soc_col].str.startswith("15-2051")].copy()

    if ds.empty:
        raise SystemExit("Не знайдено рядків для 15-2051")

    # Нормалізуємо назви колонок у зручні внутрішні імена
    rename_map = {}
    for c in ds.columns:
        cu = c.upper()
        if "TASK ID" in cu:
            rename_map[c] = "task_id"
        elif cu == "TASK":
            rename_map[c] = "task_text"
        elif "TASK TYPE" in cu:
            rename_map[c] = "task_type"
        elif "INCUMBENT" in cu:
            rename_map[c] = "incumbents_responding"
        elif "TITLE" in cu:
            rename_map[c] = "occ_title"
        elif "DATE" in cu:
            rename_map[c] = "onet_date"
        elif "DOMAIN SOURCE" in cu:
            rename_map[c] = "domain_source"

    ds = ds.rename(columns=rename_map)

    required = ["task_id", "task_text"]
    for req in required:
        if req not in ds.columns:
            raise ValueError(f"Не знайдено очікувану колонку {req}. Є: {list(ds.columns)}")

    ds["task_id"] = ds["task_id"].astype(str).str.strip()
    ds["task_text"] = (
        ds["task_text"]
        .astype(str)
        .apply(lambda s: re.sub(r"\s+", " ", s).strip())
    )
    ds["task_type"] = ds.get("task_type", pd.Series([""] * len(ds))).astype(str).str.strip().str.title()

    # Прибираємо дублікати по task_id, якщо є
    ds = ds.drop_duplicates(subset=["task_id"]).copy()

    # Числова частота (якщо є)
    if "incumbents_responding" in ds.columns:
        ds["incumbents_responding"] = pd.to_numeric(ds["incumbents_responding"], errors="coerce")
    else:
        ds["incumbents_responding"] = pd.NA

    # Зберігаємо staging
    STAGING_CSV.parent.mkdir(parents=True, exist_ok=True)
    ds.to_csv(STAGING_CSV, index=False)

    meta = {
        "source_file": str(RAW_XLSX),
        "source_sha256": sha256_file(RAW_XLSX),
        "target_soc": TARGET_SOC,
        "rows_extracted": int(len(ds)),
        "task_types": ds["task_type"].value_counts(dropna=False).to_dict(),
        "processed_at": datetime.now().isoformat(timespec="seconds"),
        "staging_file": str(STAGING_CSV),
    }
    META_JSON.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nЗнайдено завдань для 15-2051: {len(ds)}")
    print("Розподіл Task Type:")
    print(ds["task_type"].value_counts().to_string())
    print(f"\nЗбережено: {STAGING_CSV}")
    print(f"Метадані:  {META_JSON}")

    print("\n=== Перші 10 завдань ===")
    for i, row in ds.head(10).iterrows():
        print(f"- [{row['task_type']}] ({row['task_id']}): {row['task_text']}")


if __name__ == "__main__":
    main()