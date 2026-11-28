"""
Модуль моніторингу оновлень на сайтах джерел даних.
Перевіряє HTTP-заголовок Last-Modified та повідомляє про нові релізи.
"""
import requests
from datetime import datetime

def check_source(name: str, url: str) -> dict:
    """Перевіряє доступність URL та повертає метадані."""
    try:
        # Маскуємося під реальний браузер Google Chrome
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        # Використовуємо GET замість HEAD, але зі stream=True, щоб не качати весь сайт
        response = requests.get(url, headers=headers, timeout=10, stream=True)
        
        return {
            "name": name,
            "status": response.status_code,
            "last_modified": response.headers.get("Last-Modified", "N/A"),
        }
    except requests.RequestException as e:
        return {
            "name": name,
            "status": "ERROR",
            "last_modified": "N/A", # Додали цей ключ, щоб уникнути KeyError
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
        # Використовуємо .get() для безпечного доступу до словника
        print(f"[{result.get('status')}] {result.get('name'):12} | Last modified: {result.get('last_modified')}")