import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parent
app_path = ROOT / "application" / "app.py"

if __name__ == "__main__":
    runpy.run_path(str(app_path), run_name="__main__")