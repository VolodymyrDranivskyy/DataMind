import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
import pandas as pd

RAW_DIR = Path("data/raw")
STAGING_CSV = Path("data/staging/ds_state_trends.csv")
META_JSON = Path("data/staging/ds_state_trends_meta.json")
CPI_CSV = Path("data/staging/cpi_annual.csv")

OCC_CODE_TARGET = "15-2051"
OCC_TITLE_TARGET = "Data Scientists"
BASE_YEAR_TARGET = 2025

# Crosswalk (SCD Type 2): year -> (source SOC, mapping_method, confidence)
OCC_SOURCE_MAP = {
    2019: ("15-2098", "broader_proxy", 0.6),
    2020: ("15-2098", "broader_proxy", 0.6),
    2021: ("15-2051", "exact", 1.0),
    2022: ("15-2051", "exact", 1.0),
    2023: ("15-2051", "exact", 1.0),
    2024: ("15-2051", "exact", 1.0),
    2025: ("15-2051", "exact", 1.0),
}

STATE_NAME_TO_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR",
    "California": "CA", "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE",
    "District of Columbia": "DC", "Florida": "FL", "Georgia": "GA", "Hawaii": "HI",
    "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA",
    "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME",
    "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE",
    "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM",
    "New York": "NY", "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH",
    "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA", "Rhode Island": "RI",
    "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN", "Texas": "TX",
    "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def read_bls_excel(path: Path) -> pd.DataFrame:
    """Читає BLS OEWS Excel, автоматично знаходячи рядок із заголовком OCC_CODE."""
    preview = pd.read_excel(path, header=None, nrows=6)
    header_row = None
    for i in range(len(preview)):
        row_vals = [str(v).strip().upper() for v in preview.iloc[i].tolist()]
        if "OCC_CODE" in row_vals:
            header_row = i
            break
    if header_row is None:
        raise ValueError(f"Не знайдено заголовок OCC_CODE у файлі {path.name}")

    df = pd.read_excel(path, header=header_row, dtype=str)
    df.columns = [str(c).strip().upper() for c in df.columns]
    return df


def numeric_and_status(series: pd.Series) -> tuple[pd.Series, pd.Series]:
    raw = series.astype(str).str.strip()
    nums = pd.to_numeric(raw, errors="coerce")

    status = pd.Series("ok", index=series.index, dtype="object")
    status[raw.isin(["**", "*", "N/A", "NAN", "NONE", ""])] = "suppressed"
    status[raw == "#"] = "top_coded"
    status[nums.isna() & (status == "ok")] = "other_non_numeric"
    return nums, status


def main() -> None:
    if not CPI_CSV.exists():
        raise SystemExit(f"Не знайдено {CPI_CSV}. Спочатку запустіть fetch_cpi.py")

    cpi_df = pd.read_csv(CPI_CSV)
    cpi_map = dict(zip(cpi_df["year"].astype(int), cpi_df["cpi_value"].astype(float)))

    available_base = [y for y in cpi_map if y <= BASE_YEAR_TARGET]
    base_year = max(available_base) if available_base else max(cpi_map)
    cpi_base = cpi_map[base_year]

    files = sorted(RAW_DIR.glob("state_M*_dl.xlsx"))
    if not files:
        files = sorted(RAW_DIR.rglob("state_M*_dl.xlsx"))
    if not files:
        raise SystemExit("У data/raw/ не знайдено файлів state_MYYYY_dl.xlsx")

    frames = []
    raw_meta = {}
    processed_years = set()

    for path in files:
        m = re.search(r"state_M(\d{4})_dl\.xlsx$", path.name)
        if not m:
            continue
        year = int(m.group(1))
        if year in processed_years:
            continue

        if year not in OCC_SOURCE_MAP:
            print(f"[SKIP] {year}: немає в OCC_SOURCE_MAP")
            continue

        source_occ_code, mapping_method, mapping_conf = OCC_SOURCE_MAP[year]

        df = read_bls_excel(path)
        df["OCC_CODE"] = df["OCC_CODE"].astype(str).str.strip()

        ds = df[
            (df["OCC_CODE"] == source_occ_code) &
            (df["AREA_TYPE"].astype(str).str.strip() == "2")
        ].copy()

        if ds.empty:
            print(f"[WARN] {year}: не знайдено рядків для {source_occ_code} / AREA_TYPE=2")
            continue

        tot_emp, tot_emp_status = numeric_and_status(ds["TOT_EMP"])
        a_median, median_status = numeric_and_status(ds["A_MEDIAN"])

        if "A_MEAN" in ds.columns:
            a_mean, mean_status = numeric_and_status(ds["A_MEAN"])
        else:
            a_mean = pd.Series([pd.NA] * len(ds), index=ds.index, dtype="object")
            mean_status = pd.Series(["suppressed"] * len(ds), index=ds.index, dtype="object")

        ds["year"] = year
        ds["tot_emp"] = tot_emp
        ds["tot_emp_status"] = tot_emp_status
        ds["a_median"] = a_median
        ds["median_status"] = median_status
        ds["a_mean"] = a_mean
        ds["mean_status"] = mean_status

        for col in ["A_PCT10", "A_PCT25", "A_PCT75", "A_PCT90"]:
            if col in ds.columns:
                ds[col.lower()] = pd.to_numeric(ds[col], errors="coerce")
            else:
                ds[col.lower()] = pd.NA

        ds["area"] = ds["AREA"].astype(str).str.strip()
        ds["area_title"] = ds["AREA_TITLE"].astype(str).str.strip()

        # PRIM_STATE з'явився не в усіх роках: для старих файлів мапимо з AREA_TITLE
        if "PRIM_STATE" in ds.columns:
            ds["prim_state"] = ds["PRIM_STATE"].astype(str).str.strip()
        else:
            ds["prim_state"] = (
                ds["area_title"].map(STATE_NAME_TO_ABBR).fillna(ds["area"])
            )

        ds["source_occ_code"] = ds["OCC_CODE"]
        ds["source_occ_title"] = ds["OCC_TITLE"].astype(str).str.strip()
        ds["occ_code"] = OCC_CODE_TARGET
        ds["occ_title"] = OCC_TITLE_TARGET
        ds["mapping_method"] = mapping_method
        ds["mapping_confidence"] = mapping_conf

        cpi_year = cpi_map.get(year)
        ds["cpi"] = cpi_year
        if cpi_year:
            ds["real_median_base"] = ds["a_median"] * (cpi_base / cpi_year)
            ds["real_mean_base"] = ds["a_mean"] * (cpi_base / cpi_year)
        else:
            ds["real_median_base"] = pd.NA
            ds["real_mean_base"] = pd.NA

        ds["base_year"] = base_year

        keep_cols = [
            "year", "area", "area_title", "prim_state",
            "occ_code", "occ_title",
            "source_occ_code", "source_occ_title",
            "mapping_method", "mapping_confidence",
            "tot_emp", "tot_emp_status",
            "a_median", "median_status",
            "a_mean", "mean_status",
            "a_pct10", "a_pct25", "a_pct75", "a_pct90",
            "cpi", "real_median_base", "real_mean_base", "base_year",
        ]
        keep_cols = [c for c in keep_cols if c in ds.columns]
        frames.append(ds[keep_cols])

        raw_meta[str(year)] = {
            "file": path.name,
            "sha256": sha256_file(path),
            "rows_extracted": int(len(ds)),
            "source_occ_code": source_occ_code,
            "mapping_method": mapping_method,
        }
        processed_years.add(year)
        print(f"[OK] {year}: {len(ds)} рядків (source={source_occ_code}, {mapping_method})")

    if not frames:
        raise SystemExit("Немає даних для об'єднання")

    all_df = pd.concat(frames, ignore_index=True).sort_values(
        ["year", "a_median"], ascending=[True, False]
    )

    STAGING_CSV.parent.mkdir(parents=True, exist_ok=True)
    all_df.to_csv(STAGING_CSV, index=False)

    meta = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "occupation_code": OCC_CODE_TARGET,
        "occupation_title": OCC_TITLE_TARGET,
        "base_year": base_year,
        "cpi_base": cpi_base,
        "years": sorted(all_df["year"].unique().tolist()),
        "total_rows": int(len(all_df)),
        "raw_files": raw_meta,
    }
    META_JSON.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nЗбережено: {STAGING_CSV} ({len(all_df)} рядків, роки: {meta['years']})")
    print(f"Базовий рік для реальних зарплат: {base_year} (CPI={cpi_base:.2f})")


if __name__ == "__main__":
    main()