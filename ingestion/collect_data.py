import pandas as pd
from pathlib import Path

# Вказуємо шляхи до наших файлів (назва файлу з вашого скріншоту)
RAW_FILE = Path("data/raw/state_M2023_dl.xlsx")
STAGING_FILE = Path("data/staging/ds_salary_2023.csv")

def load_and_filter():
    print(f"⏳ Читаємо файл: {RAW_FILE}...")
    
    # Читаємо Excel-файл
    df = pd.read_excel(RAW_FILE)
    
    # Виводимо перші 5 колонок, щоб перевірити структуру
    print(f"Перші 5 колонок у файлі: {df.columns.tolist()[:5]}\n")
    
    # Фільтруємо дані: залишаємо тільки Data Scientist (SOC 15-2051)
    ds_df = df[df['OCC_CODE'].astype(str) == '15-2051']
    
    print(f"✅ Знайдено рядків для Data Scientist: {len(ds_df)}")
    
    # Зберігаємо результат у папку staging
    ds_df.to_csv(STAGING_FILE, index=False)
    print(f"💾 Дані успішно збережено у: {STAGING_FILE}")

if __name__ == "__main__":
    load_and_filter()