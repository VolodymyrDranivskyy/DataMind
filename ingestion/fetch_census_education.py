import json
import os
from pathlib import Path
import pandas as pd
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("CENSUS_API_KEY")

ROOT = Path(__file__).resolve().parents[1]
RAW_JSON = ROOT / "data" / "raw" / "census_education_2023.json"
STAGING_CSV = ROOT / "data" / "staging" / "education_by_state.csv"

YEAR = 2023
DATASET = "acs/acs5"

# B15003 variables:
# 001E = Total population 25+
# 022E = Bachelor's degree
# 023E = Master's degree
# 024E = Professional school degree
# 025E = Doctorate degree
VARIABLES = [
    "NAME",
    "B15003_001E",
    "B15003_022E",
    "B15003_023E",
    "B15003_024E",
    "B15003_025E",
]

# Mapping FIPS state code -> 2-letter abbreviation (partial, enough for 50 states + DC)
FIPS_TO_ABBR = {
    "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA",
    "08": "CO", "09": "CT", "10": "DE", "11": "DC", "12": "FL",
    "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN",
    "19": "IA", "20": "KS", "21": "KY", "22": "LA", "23": "ME",
    "24": "MD", "25": "MA", "26": "MI", "27": "MN", "28": "MS",
    "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH",
    "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND",
    "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
    "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT",
    "50": "VT", "51": "VA", "53": "WA", "54": "WV", "55": "WI",
    "56": "WY",
}


def main() -> None:
    url = f"https://api.census.gov/data/{YEAR}/{DATASET}"
    params = {
        "get": ",".join(VARIABLES),
        "for": "state:*",
    }
    if API_KEY:
        params["key"] = API_KEY

    print(f"Requesting Census ACS {YEAR} {DATASET} ...", flush=True)
    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()
    data = response.json()

    RAW_JSON.parent.mkdir(parents=True, exist_ok=True)
    RAW_JSON.write_text(json.dumps(data, indent=2), encoding="utf-8")

    header, *rows = data
    df = pd.DataFrame(rows, columns=header)

    numeric_cols = [
        "B15003_001E",
        "B15003_022E",
        "B15003_023E",
        "B15003_024E",
        "B15003_025E",
    ]
    for c in numeric_cols:
        df[c] = pd.to_numeric(df[c], errors="coerce")

    df["state_code"] = df["state"].map(FIPS_TO_ABBR)
    df = df.dropna(subset=["state_code"]).copy()

    total = df["B15003_001E"].replace(0, pd.NA)
    bachelor = df["B15003_022E"]
    master_plus = df["B15003_023E"] + df["B15003_024E"] + df["B15003_025E"]
    bachelor_plus = bachelor + master_plus

    out = pd.DataFrame({
        "state_code": df["state_code"],
        "state_name": df["NAME"],
        "year": YEAR,
        "total_pop_25plus": total.astype("Int64"),
        "bachelor_share": (bachelor / total).round(4),
        "master_plus_share": (master_plus / total).round(4),
        "bachelor_plus_share": (bachelor_plus / total).round(4),
    }).sort_values("state_code")

    STAGING_CSV.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(STAGING_CSV, index=False)

    print(f"Saved: {STAGING_CSV}")
    print(f"Rows: {len(out)}")
    print(out.head(10).to_string(index=False))


if __name__ == "__main__":
    main()