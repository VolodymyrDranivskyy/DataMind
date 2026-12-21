import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

PANEL_CSV = Path("data/analytics/panel_dataset.csv")
OUT_METRICS = Path("data/analytics/panel_ridge_metrics.json")
OUT_FORECAST = Path("data/analytics/panel_forecast_2026.csv")


def wape(y_true, y_pred) -> float:
    return float(np.sum(np.abs(y_true - y_pred)) / np.sum(np.abs(y_true)) * 100.0)


def mape(y_true, y_pred) -> float:
    return float(np.mean(np.abs((y_true - y_pred) / y_true)) * 100.0)


def metrics(y_true, y_pred) -> dict:
    err = np.asarray(y_true) - np.asarray(y_pred)
    return {
        "MAE": float(np.mean(np.abs(err))),
        "RMSE": float(np.sqrt(np.mean(err ** 2))),
        "MAPE_pct": mape(y_true, y_pred),
        "WAPE_pct": wape(y_true, y_pred),
    }


def make_pipeline() -> Pipeline:
    num_cols = ["year", "lag_nominal_median", "lag_employment"]
    cat_cols = ["state_code"]

    pre = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), num_cols),
            ("cat", OneHotEncoder(handle_unknown="ignore"), cat_cols),
        ]
    )
    return Pipeline([
        ("pre", pre),
        ("ridge", Ridge(alpha=1.0)),
    ])


def main() -> None:
    df = pd.read_csv(PANEL_CSV, dtype={"state_code": str})
    # Беремо тільки exact (2021–2025) і рядки з відомими лагами
    df = df[df["mapping_method"] == "exact"].copy()
    df = df.dropna(subset=["nominal_estimate", "lag_nominal_median"]).copy()
    # Захист від NaN у lag_employment (деякі штати мають suppressed у попередньому році)
    df["lag_employment"] = df["lag_employment"].fillna(df["lag_employment"].median())

    years = sorted(df["year"].unique().tolist())
    print(f"Panel exact years with lag: {years}, rows={len(df)}")

    # Walk-forward: train 2022–2023 -> 2024; train 2022–2024 -> 2025
    folds = []
    y_true_all, pred_ridge_all, pred_naive_all = [], [], []

    for test_year in [2024, 2025]:
        train = df[df["year"] < test_year]
        test = df[df["year"] == test_year].dropna(subset=["nominal_estimate", "lag_nominal_median"])
        if train.empty or test.empty:
            continue

        pipe = make_pipeline()
        X_train = train[["year", "state_code", "lag_nominal_median", "lag_employment"]].copy()
        y_train = train["nominal_estimate"].values
        pipe.fit(X_train, y_train)

        X_test = test[["year", "state_code", "lag_nominal_median", "lag_employment"]].copy()
        y_true = test["nominal_estimate"].values
        pred_ridge = pipe.predict(X_test)
        pred_naive = test["lag_nominal_median"].values

        y_true_all.extend(y_true.tolist())
        pred_ridge_all.extend(pred_ridge.tolist())
        pred_naive_all.extend(pred_naive.tolist())

        folds.append({
            "test_year": int(test_year),
            "n_train": int(len(train)),
            "n_test": int(len(test)),
            "ridge": metrics(y_true, pred_ridge),
            "naive": metrics(y_true, pred_naive),
        })
        print(f"\n--- Fold test_year={test_year} (train rows={len(train)}, test rows={len(test)}) ---")
        print("Ridge:", folds[-1]["ridge"])
        print("Naive:", folds[-1]["naive"])

    overall_ridge = metrics(np.array(y_true_all), np.array(pred_ridge_all))
    overall_naive = metrics(np.array(y_true_all), np.array(pred_naive_all))
    print("\n=== Overall walk-forward metrics ===")
    print("Ridge:", overall_ridge)
    print("Naive:", overall_naive)

    # Final fit на всіх доступних роках (2022–2025) -> прогноз 2026 для кожного штату
    final_pipe = make_pipeline()
    X_all = df[["year", "state_code", "lag_nominal_median", "lag_employment"]].copy()
    y_all = df["nominal_estimate"].values
    final_pipe.fit(X_all, y_all)

    last_year_df = df[df["year"] == max(years)].copy()
    fc_rows = last_year_df[[
        "state_code", "area_title", "nominal_estimate", "employment"
    ]].rename(columns={
        "nominal_estimate": "nominal_2025",
        "employment": "employment_2025",
    })
    fc_rows["year"] = max(years) + 1
    fc_rows["lag_nominal_median"] = fc_rows["nominal_2025"]
    fc_rows["lag_employment"] = fc_rows["employment_2025"].fillna(fc_rows["employment_2025"].median())

    X_fc = fc_rows[["year", "state_code", "lag_nominal_median", "lag_employment"]].copy()
    fc_rows["forecast_nominal_2026"] = final_pipe.predict(X_fc)
    fc_rows["naive_nominal_2026"] = fc_rows["nominal_2025"]
    fc_rows["implied_yoy_pct"] = (
        (fc_rows["forecast_nominal_2026"] - fc_rows["nominal_2025"])
        / fc_rows["nominal_2025"] * 100.0
    )
    fc_rows = fc_rows.sort_values("forecast_nominal_2026", ascending=False)
    fc_rows.to_csv(OUT_FORECAST, index=False)

    print("\n=== Top-5 forecast 2026 (Ridge panel) ===")
    print(
        fc_rows[[
            "state_code", "area_title", "nominal_2025",
            "forecast_nominal_2026", "implied_yoy_pct"
        ]].head(5).to_string(index=False)
    )

    out = {
        "model": "Ridge(alpha=1.0) on year + state_code one-hot + lag_nominal + lag_employment",
        "target": "nominal_median (a_median)",
        "folds": folds,
        "overall_ridge": overall_ridge,
        "overall_naive": overall_naive,
        "forecast_file": str(OUT_FORECAST),
    }
    OUT_METRICS.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nSaved: {OUT_METRICS}, {OUT_FORECAST}")


if __name__ == "__main__":
    main()