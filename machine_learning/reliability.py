import argparse
from pathlib import Path
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
ONET_EXPOSURE_CSV = ROOT / "data" / "analytics" / "onet_exposure.csv"
SAMPLE_CSV = ROOT / "data" / "analytics" / "onet_manual_review_sample.csv"


def make_sample(n: int = 30, seed: int = 42) -> None:
    df = pd.read_csv(ONET_EXPOSURE_CSV)
    sample = df.sample(n=min(n, len(df)), random_state=seed).copy()
    sample = sample[["task_id", "task_type", "task_text", "exposure_base"]].copy()
    sample["rater_round1"] = ""
    sample["rater_round2"] = ""
    SAMPLE_CSV.parent.mkdir(parents=True, exist_ok=True)
    sample.to_csv(SAMPLE_CSV, index=False)
    print(f"Sample of {len(sample)} tasks saved to: {SAMPLE_CSV}")
    print("Fill 'rater_round1' now, then after ~1 week fill 'rater_round2' without looking back.")


def evaluate_sample() -> None:
    if not SAMPLE_CSV.exists():
        raise FileNotFoundError(f"Sample file not found: {SAMPLE_CSV}")

    df = pd.read_csv(SAMPLE_CSV)
    df["rater_round1"] = pd.to_numeric(df["rater_round1"], errors="coerce")
    df["rater_round2"] = pd.to_numeric(df["rater_round2"], errors="coerce")
    valid = df.dropna(subset=["rater_round1", "rater_round2"]).copy()

    if len(valid) < 5:
        print("Not enough rated rows (need >= 5 with both rounds filled).")
        return

    rho, pval = spearmanr(valid["rater_round1"], valid["rater_round2"])

    x1 = valid["rater_round1"].values
    x2 = valid["rater_round2"].values
    n = len(x1)
    mean_x = (x1 + x2) / 2.0
    grand_mean = mean_x.mean()
    ss_between_rows = 2 * ((mean_x - grand_mean) ** 2).sum()
    ss_between_cols = n * (((x1.mean() + x2.mean()) / 2.0 - grand_mean) ** 2) * 2
    ss_total = ((x1 - grand_mean) ** 2).sum() + ((x2 - grand_mean) ** 2).sum()
    ss_error = ss_total - ss_between_rows - ss_between_cols
    ms_rows = ss_between_rows / (n - 1) if n > 1 else float("nan")
    ms_cols = ss_between_cols / 1.0
    ms_error = ss_error / (n - 1) if n > 1 else float("nan")
    icc = (
        (ms_rows - ms_error) / (ms_rows + ms_cols + ms_error)
        if (ms_rows + ms_cols + ms_error) != 0
        else float("nan")
    )

    print(f"Rated rows: {n}")
    print(f"Spearman rho: {rho:.3f} (p={pval:.4g})")
    print(f"Approx ICC(2,1): {icc:.3f}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evaluate", action="store_true", help="Compute reliability after both rounds are filled")
    parser.add_argument("--n", type=int, default=30)
    args = parser.parse_args()

    if args.evaluate:
        evaluate_sample()
    else:
        make_sample(n=args.n)


if __name__ == "__main__":
    main()