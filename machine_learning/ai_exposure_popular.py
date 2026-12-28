"""Score AI exposure for 29 popular professions (Sprint 4.4)."""
import json
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from machine_learning.ai_exposure import (  # noqa: E402
    PATTERNS,
    WEIGHTS,
    dimension_score,
    exposure_from_weights,
    category,
)

STAGING_CSV = ROOT / "data" / "staging" / "onet_tasks_popular.csv"
OUT_CSV = ROOT / "data" / "analytics" / "onet_exposure_popular.csv"
OUT_JSON = ROOT / "data" / "analytics" / "onet_exposure_popular_summary.json"


def main() -> None:
    if not STAGING_CSV.exists():
        raise FileNotFoundError(
            f"{STAGING_CSV} not found. Run ingestion/parse_onet_popular.py first."
        )

    df = pd.read_csv(STAGING_CSV)
    df["task_text"] = df["task_text"].astype(str).str.strip()

    for dim, pats in PATTERNS.items():
        scores, hits = [], []
        for txt in df["task_text"]:
            s, h = dimension_score(txt, pats)
            scores.append(s)
            hits.append(h)
        df[f"{dim}_score"] = scores
        df[f"{dim}_hits"] = hits

    for name, w in WEIGHTS.items():
        df[f"exposure_{name}"] = df.apply(lambda r: exposure_from_weights(r, w), axis=1)

    df["exposure_low"] = df["exposure_pessimistic_low"]
    df["exposure_base"] = df["exposure_base"]
    df["exposure_high"] = df["exposure_optimistic_high"]
    df["exposure_category"] = df["exposure_base"].apply(category)

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_CSV, index=False)

    agg = (
        df.groupby(["occ_code", "occ_title"], as_index=False)
        .agg(
            n_tasks=("task_uid", "count"),
            mean_base=("exposure_base", "mean"),
            mean_low=("exposure_low", "mean"),
            mean_high=("exposure_high", "mean"),
            share_high_pct=("exposure_category", lambda s: (s == "high").mean() * 100.0),
            share_low_pct=("exposure_category", lambda s: (s == "low").mean() * 100.0),
        )
        .sort_values("mean_base", ascending=False)
        .reset_index(drop=True)
    )
    agg["rank"] = agg.index + 1

    summary = {
        "n_occupations": int(len(agg)),
        "total_tasks": int(len(df)),
        "occupations": agg.to_dict(orient="records"),
        "methodology": (
            "Rule-based lexical baseline (same scoring as ai_exposure.py) "
            "applied across 29 popular professions from O*NET Task Statements."
        ),
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Popular tasks scored: {len(df)}", flush=True)
    print(f"Occupations: {len(agg)}", flush=True)
    print("\n=== Popular occupations ranked by mean base exposure ===", flush=True)
    print(
        agg[["rank", "occ_code", "occ_title", "n_tasks", "mean_base", "share_high_pct"]].to_string(
            index=False
        ),
        flush=True,
    )
    print(f"\nSaved: {OUT_CSV}", flush=True)
    print(f"Saved: {OUT_JSON}", flush=True)


if __name__ == "__main__":
    main()