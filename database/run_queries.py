"""
Виконує всі .sql файли з database/queries/ проти database/datamind.db
і друкує результати у зручному табличному вигляді.
"""
import sqlite3
from pathlib import Path
import pandas as pd

DB_PATH = Path("database/datamind.db")
QUERIES_DIR = Path("database/queries")


def run_one(conn: sqlite3.Connection, path: Path) -> None:
    sql = path.read_text(encoding="utf-8")
    print("\n" + "=" * 78)
    print(f"FILE: {path.name}")
    print("=" * 78)
    try:
        df = pd.read_sql_query(sql, conn)
    except Exception as e:
        print(f"ERROR: {e}")
        return
    print(f"Rows returned: {len(df)}")
    with pd.option_context("display.max_columns", 50, "display.width", 200):
        print(df.to_string(index=False))


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")

    files = sorted(QUERIES_DIR.glob("*.sql"))
    if not files:
        raise SystemExit(f"Не знайдено .sql у {QUERIES_DIR}")

    for f in files:
        run_one(conn, f)

    conn.close()


if __name__ == "__main__":
    main()