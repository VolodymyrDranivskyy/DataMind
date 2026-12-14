"""
Модуль моніторингу оновлень на сайтах джерел даних.
Перевіряє доступність джерел та HTTP-заголовок Last-Modified.
"""
import requests
from datetime import datetime


def check_source(name: str, url: str) -> dict:
    """Перевіряє доступність URL та повертає метадані."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }
    try:
        response = requests.head(url, headers=headers, timeout=10, allow_redirects=True)
        return {
            "name": name,
            "status": response.status_code,
            "last_modified": response.headers.get("Last-Modified", "N/A"),
            "error": None,
        }
    except requests.RequestException as e:
        return {
            "name": name,
            "status": "ERROR",
            "last_modified": "N/A",
            "error": str(e),
        }


if __name__ == "__main__":
    print(f"--- Перевірка джерел даних: {datetime.now().strftime('%Y-%m-%d %H:%M')} ---")

    sources = [
        ("BLS OEWS", "https://www.bls.gov/oes/"),
        ("FRED", "https://fred.stlouisfed.org/"),
        ("O*NET", "https://www.onetonline.org/"),
    ]

    for name, url in sources:
        result = check_source(name, url)
        if result["status"] == "ERROR":
            print(f"[ERROR] {result['name']:12} | {result['error']}")
        else:
            print(f"[{result['status']}] {result['name']:12} | Last modified: {result['last_modified']}")