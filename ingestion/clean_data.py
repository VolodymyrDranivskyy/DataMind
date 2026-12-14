import json
from datetime import datetime
from pathlib import Path
import pandas as pd

RAW_PATH = Path("data/raw/state_M2023_dl.xlsx")
STAGING_CSV = Path("data/staging/ds_state_2023.csv")
META_JSON = Path("data/staging/ds_state_2023_meta.json")
RAW_SHA256 = "E76DAF090FC4EA8BD2061839DCC151B7FBEE7007D9F602CFD1645A2261E9D887"

def to_number(series: pd.Series) -> pd.Series:
    """Конвертує колонку в число; нечислові маркери (#, **) стають NaN."""
    return pd.to_numeric(series, errors="coerce")

def main() -> None:
    df = pd.read_excel(RAW_PATH, dtype={"OCC_CODE": str})

    # Фільтруємо Data Scientists (SOC 15-2051)
    ds = df[df["OCC_CODE"].str.strip() == "15-2051"].copy()

    print("=== Унікальні AREA_TYPE серед 15-2051 ===")
    print(ds["AREA_TYPE"].value_counts(dropna=False).to_string())

    print("\n=== Унікальні PRIM_STATE (перші 10) ===")
    print(ds["PRIM_STATE"].unique()[:10])

    # Перевірка "брудних" (нечислових) значень у ключових колонках
    for col in ["TOT_EMP", "A_MEDIAN", "A_MEAN"]:
        if col in ds.columns:
            non_numeric = ds[pd.to_numeric(ds[col], errors="coerce").isna()][col].unique()
            print(f"\nНечислові значення у {col}: {non_numeric}")

    # Залишаємо лише штати + DC (AREA_TYPE == 2), виключаємо території (3)
    ds_states = ds[ds["AREA_TYPE"].astype(str) == "2"].copy()

    # Конвертуємо числові колонки
    for col in ["TOT_EMP", "A_MEDIAN", "A_MEAN", "A_PCT10", "A_PCT25", "A_PCT75", "A_PCT90"]:
        if col in ds_states.columns:
            ds_states[col] = to_number(ds_states[col])

    # Вибираємо потрібні колонки для staging
    keep_cols = [
        "AREA", "AREA_TITLE", "PRIM_STATE", "OCC_CODE", "OCC_TITLE",
        "TOT_EMP", "A_MEDIAN", "A_MEAN", "A_PCT10", "A_PCT25", "A_PCT75", "A_PCT90"
    ]
    keep_cols = [c for c in keep_cols if c in ds_states.columns]
    ds_clean = ds_states[keep_cols].sort_values("A_MEDIAN", ascending=False)

    STAGING_CSV.parent.mkdir(parents=True, exist_ok=True)
    ds_clean.to_csv(STAGING_CSV, index=False)

    meta = {
        "source_file": str(RAW_PATH),
        "source_sha256": RAW_SHA256,
        "occupation_code": "15-2051",
        "occupation_title": "Data Scientists",
        "year": 2023,
        "rows_extracted": len(ds_clean),
        "processed_at": datetime.now().isoformat(timespec="seconds"),
        "staging_file": str(STAGING_CSV),
    }
    META_JSON.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nЗбережено staging CSV: {STAGING_CSV} ({len(ds_clean)} рядків)")
    print(f"Збережено метадані: {META_JSON}")
    print("\nТоп-5 штатів за медіаною:")
    print(ds_clean[["AREA_TITLE", "TOT_EMP", "A_MEDIAN", "A_MEAN"]].head(5).to_string(index=False))

if __name__ == "__main__":
    main()