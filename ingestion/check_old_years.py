import pandas as pd
from pathlib import Path

def read_bls(path):
    preview = pd.read_excel(path, header=None, nrows=6)
    header_row = next(
        (i for i in range(len(preview))
         if "OCC_CODE" in [str(v).strip().upper() for v in preview.iloc[i].tolist()]),
        None
    )
    df = pd.read_excel(path, header=header_row, dtype=str)
    df.columns = [str(c).strip().upper() for c in df.columns]
    return df

for year in [2019, 2020]:
    path = Path(f"data/raw/state_M{year}_dl.xlsx")
    if not path.exists():
        print(year, "файл відсутній")
        continue
    df = read_bls(path)
    print(f"\n=== {year} ===")
    print("AREA_TYPE counts:", df["AREA_TYPE"].astype(str).str.strip().value_counts().to_dict())

    # Шукаємо Data Scientist за назвою або кодом
    mask_title = df["OCC_TITLE"].astype(str).str.upper().str.contains("DATA SCIENT", na=False)
    mask_code = df["OCC_CODE"].astype(str).str.strip().str.startswith("15-20", na=False)
    print("Рядки з 'DATA SCIENT' у назві:", len(df[mask_title]))
    if not df[mask_title].empty:
        print(df[mask_title][["OCC_CODE", "OCC_TITLE", "AREA_TYPE", "AREA_TITLE", "TOT_EMP", "A_MEDIAN"]].head(10).to_string(index=False))
    print("Коди, що починаються на 15-20:", sorted(df[mask_code]["OCC_CODE"].astype(str).str.strip().unique())[:10])