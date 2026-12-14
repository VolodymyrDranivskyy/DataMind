import os
import json
import requests
from dotenv import load_dotenv

load_dotenv()  # читає .env
api_key = os.getenv("BLS_API_KEY")

if not api_key:
    raise SystemExit("BLS_API_KEY не знайдено у .env")

url = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
payload = {
    "seriesid": ["CUUR0000SA0"],  # CPI: All items, U.S. city average
    "startyear": "2022",
    "endyear": "2023",
    "registrationkey": api_key,
}

response = requests.post(url, json=payload, timeout=15)
print("HTTP status:", response.status_code)
data = response.json()
print("API status:", data.get("status"))
print("Message:", data.get("message"))