import pandas as pd

path = "data/raw/state_M2023_dl.xlsx"

# Читаємо з першим рядком як заголовком (header=0 за замовчуванням)
df = pd.read_excel(path, dtype={"OCC_CODE": str})

print("=== Колонки ===")
print(list(df.columns))

print("\n=== Розмір ===")
print(df.shape)

# Шукаємо Data Scientists (SOC 15-2051)
if "OCC_CODE" in df.columns:
    ds = df[df["OCC_CODE"].astype(str).str.strip().str.startswith("15-2051")]
    print(f"\n=== Знайдено рядків для 15-2051: {len(ds)} ===")
    
    cols_to_show = [c for c in ["AREA_TITLE", "OCC_CODE", "OCC_TITLE", "TOT_EMP", "A_MEDIAN", "A_MEAN"] if c in df.columns]
    print(ds[cols_to_show].head(15).to_string())
else:
    print("Колонка OCC_CODE все ще не знайдена. Ось перші 3 рядки:")
    print(df.head(3).to_string())