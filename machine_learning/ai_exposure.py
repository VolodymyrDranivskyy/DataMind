import json
import re
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
STAGING_CSV = ROOT / "data" / "staging" / "onet_tasks_15-2051.csv"
OUT_CSV = ROOT / "data" / "analytics" / "onet_exposure.csv"
OUT_JSON = ROOT / "data" / "analytics" / "onet_exposure_summary.json"

# Регулярні патерни для 4 вимірів
PATTERNS = {
    "digital": [
        r"\bdata\b", r"\bdatasets?\b", r"\bdatabase", r"\balgorithms?\b",
        r"\bmodels?\b", r"\bsoftware\b", r"\bcode\b", r"\bprogramming\b",
        r"\bmachine learning\b", r"\bvisualization", r"\bstatistical\b",
        r"\bpipeline", r"\bsql\b", r"\bcloud\b", r"\bcomput", r"\bpython\b",
        r"\bmathematical\b", r"\bmetrics?\b",
    ],
    "routine": [
        r"\bclean\b", r"\bmanipulate\b", r"\bprocess\b", r"\bvalidate\b",
        r"\btest\b", r"\bmonitor\b", r"\bmaintain\b", r"\bdocument",
        r"\breport", r"\bstandard", r"\broutine\b", r"\bextract",
        r"\bcompile\b", r"\bautomate", r"\bcompare\b", r"\bidentify\b",
    ],
    "cognitive": [
        r"\banaly", r"\bdesign\b", r"\bdevelop", r"\bevaluat", r"\binterpret",
        r"\bformulat", r"\bpredict", r"\brecommend", r"\boptimi[sz]",
        r"\bassess\b", r"\bdetermine\b", r"\bhypothes", r"\bexplor",
        r"\binvestigat", r"\bmethodology\b", r"\bmodel", r"\balgorithm",
        r"\bstatistic", r"\bresearch", r"\bidentify\b",
    ],
    "human": [
        r"\bpresent", r"\bdeliver", r"\bcommunicat", r"\bstakeholders?\b",
        r"\bmanagement\b", r"\bclients?\b", r"\bcollaborat", r"\bconsult",
        r"\btrain", r"\bmentor", r"\bteam", r"\boral\b", r"\bwritten\b",
        r"\bbusiness\b", r"\bpartners?\b", r"\bend users?\b", r"\busers?\b",
    ],
}

WEIGHTS = {
    "optimistic_high": {"digital": 0.50, "routine": 0.25, "cognitive": 0.30, "human": -0.10},
    "base": {"digital": 0.40, "routine": 0.20, "cognitive": 0.30, "human": -0.20},
    "pessimistic_low": {"digital": 0.25, "routine": 0.15, "cognitive": 0.20, "human": -0.35},
}


def dimension_score(text: str, patterns: list[str]) -> tuple[float, int]:
    hits = sum(1 for p in patterns if re.search(p, text, flags=re.IGNORECASE))
    if hits == 0:
        return 0.0, 0
    if hits == 1:
        return 0.6, 1
    return 1.0, hits


def exposure_from_weights(row: pd.Series, w: dict) -> float:
    val = (
        w["digital"] * row["digital_score"]
        + w["routine"] * row["routine_score"]
        + w["cognitive"] * row["cognitive_score"]
        + w["human"] * row["human_score"]
    )
    return float(max(0.0, min(1.0, val * 1.25)))


def category(score: float) -> str:
    if score >= 0.60:
        return "high"
    if score >= 0.35:
        return "medium"
    return "low"


def main() -> None:
    if not STAGING_CSV.exists():
        raise FileNotFoundError(f"Не знайдено {STAGING_CSV}. Спочатку запустіть parse_onet.py")

    df = pd.read_csv(STAGING_CSV)
    if "task_text" not in df.columns:
        raise ValueError("Немає колонки task_text у staging CSV")

    df["task_text"] = df["task_text"].astype(str).str.strip()

    for dim, pats in PATTERNS.items():
        scores, hits = [], []
        for txt in df["task_text"]:
            s, h = dimension_score(txt, pats)
            scores.append(s)
            hits.append(h)
        df[f"{dim}_score"] = scores
        df[f"{dim}_hits"] = hits

    # Sensitivity analysis
    for name, w in WEIGHTS.items():
        df[f"exposure_{name}"] = df.apply(lambda r: exposure_from_weights(r, w), axis=1)

    df["exposure_low"] = df["exposure_pessimistic_low"]
    df["exposure_base"] = df["exposure_base"]
    df["exposure_high"] = df["exposure_optimistic_high"]
    df["exposure_category"] = df["exposure_base"].apply(category)

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT_CSV, index=False)

    summary = {
        "n_tasks": int(len(df)),
        "exposure_base_mean": float(df["exposure_base"].mean()),
        "exposure_base_median": float(df["exposure_base"].median()),
        "exposure_low_mean": float(df["exposure_low"].mean()),
        "exposure_high_mean": float(df["exposure_high"].mean()),
        "category_counts": df["exposure_category"].value_counts().to_dict(),
        "share_high_exposure_base": float((df["exposure_base"] >= 0.7).mean()),
        "share_low_exposure_base": float((df["exposure_base"] < 0.4).mean()),
        "dimension_means": {
            d: float(df[f"{d}_score"].mean()) for d in PATTERNS.keys()
        },
        "methodology": "Rule-based lexical baseline inspired by Felten et al. (2021) / Eloundou et al. (2023); experimental proxy, not a prediction of job disappearance.",
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Tasks scored: {len(df)}")
    print("Mean exposure base:", round(summary["exposure_base_mean"], 3))
    print("Category counts:", summary["category_counts"])
    print("Dimension means:", {k: round(v, 3) for k, v in summary["dimension_means"].items()})

    print("\n=== Top 10 most exposed tasks (base) ===")
    top = df.sort_values("exposure_base", ascending=False).head(10)
    for _, r in top.iterrows():
        print(f"[{r['exposure_base']:.2f} ({r['exposure_low']:.2f}-{r['exposure_high']:.2f})] {r['task_text'][:140]}")

    print("\n=== Top 5 least exposed tasks (base) ===")
    low = df.sort_values("exposure_base", ascending=True).head(5)
    for _, r in low.iterrows():
        print(f"[{r['exposure_base']:.2f} ({r['exposure_low']:.2f}-{r['exposure_high']:.2f})] {r['task_text'][:140]}")

    print(f"\nSaved: {OUT_CSV}")
    print(f"Saved: {OUT_JSON}")


if __name__ == "__main__":
    main()