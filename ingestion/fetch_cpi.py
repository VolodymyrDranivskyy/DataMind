import json
import os
from pathlib import Path
import pandas as pd
import requests
from dotenv import load_dotenv

load_dotenv()
API_KEY = os.getenv("BLS_API_KEY")

RAW_JSON = Path("data/raw/cpi_2019_2026.json")
STAGING_CSV = Path("data/staging/cpi_annual.csv")


def main() -> None:
    if not API_KEY:
        raise SystemExit("BLS_API_KEY не знайдено у .env")

    url = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
    payload = {
        "seriesid": ["CUUR0000SA0"],  # CPI-U, All items, U.S. city average
        "startyear": "2019",
        "endyear": "2026",
        "annualaverage": True,
        "registrationkey": API_KEY,
    }
    response = requests.post(url, json=payload, timeout=20)
    response.raise_for_status()
    data = response.json()

    print("API status:", data.get("status"))
    if data.get("status") != "REQUEST_SUCCEEDED":
        print("Message:", data.get("message"))
        raise SystemExit(1)

    RAW_JSON.parent.mkdir(parents=True, exist_ok=True)
    RAW_JSON.write_text(json.dumps(data, indent=2), encoding="utf-8")

    series = data["Results"]["series"][0]["data"]
    rows = []
    for item in series:
        if item.get("period") == "M13":  # annual average
            rows.append({
                "year": int(item["year"]),
                "cpi_value": float(item["value"]),
            })

    df = pd.DataFrame(rows).sort_values("year")
    STAGING_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(STAGING_CSV, index=False)

    print(df.to_string(index=False))
    print(f"\nЗбережено: {STAGING_CSV}")


if __name__ == "__main__":
    main()