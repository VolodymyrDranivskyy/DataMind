import json
from pathlib import Path
import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

NATIONAL_CSV = Path("data/analytics/national_proxy.csv")
OUT_JSON = Path("data/analytics/forecast_ets.json")
OUT_CSV = Path("data/analytics/forecast_ets.csv")


def mape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(np.mean(np.abs((y_true - y_pred) / y_true)) * 100.0)


def wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(np.sum(np.abs(y_true - y_pred)) / np.sum(np.abs(y_true)) * 100.0)


def metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    err = np.asarray(y_true) - np.asarray(y_pred)
    return {
        "MAE": float(np.mean(np.abs(err))),
        "RMSE": float(np.sqrt(np.mean(err ** 2))),
        "MAPE_pct": mape(y_true, y_pred),
        "WAPE_pct": wape(y_true, y_pred),
    }


def make_period_series(years, values) -> pd.Series:
    idx = pd.PeriodIndex([str(int(y)) for y in years], freq="Y")
    return pd.Series(np.asarray(values, dtype=float), index=idx)


def fit_damped_holt(series: pd.Series):
    model = ExponentialSmoothing(
        series.astype(float),
        trend="add",
        damped_trend=True,
        seasonal=None,
        initialization_method="estimated",
    )
    return model.fit(optimized=True)


def walk_forward_eval(df: pd.DataFrame, target_col: str = "proxy_nominal_median") -> dict:
    df = df.sort_values("year").reset_index(drop=True)
    years = df["year"].astype(int).tolist()
    vals = df[target_col].astype(float).tolist()

    folds = []

    # мінімум 3 точки для оцінки тренду
    for i in range(3, len(vals)):
        train_years = years[:i]
        test_year = years[i]
        series = make_period_series(train_years, vals[:i])
        y_true = vals[i]

        naive_pred = vals[i - 1]

        try:
            fit = fit_damped_holt(series)
            ets_pred = float(np.asarray(fit.forecast(1)).ravel()[0])
        except Exception as e:
            print(f"[WARN] ETS fit failed on {train_years}: {e}")
            ets_pred = naive_pred

        folds.append({
            "test_year": test_year,
            "y_true": y_true,
            "ets_pred": ets_pred,
            "naive_pred": naive_pred,
        })

    y_true_arr = np.array([f["y_true"] for f in folds])
    ets_arr = np.array([f["ets_pred"] for f in folds])
    naive_arr = np.array([f["naive_pred"] for f in folds])

    return {
        "folds": folds,
        "ets_metrics": metrics(y_true_arr, ets_arr),
        "naive_metrics": metrics(y_true_arr, naive_arr),
    }


def forecast_future(df: pd.DataFrame, steps: int = 1, target_col: str = "proxy_nominal_median") -> dict:
    df = df.sort_values("year").reset_index(drop=True)
    years = df["year"].astype(int).tolist()
    series = make_period_series(years, df[target_col].astype(float).values)

    fit = fit_damped_holt(series)
    base_forecast = np.asarray(fit.forecast(steps)).ravel()

    # Out-of-sample error estimate via walk-forward RMSE
    wf = walk_forward_eval(df, target_col=target_col)
    wf_rmse = float(wf["ets_metrics"]["RMSE"])

    # In-sample residual std (fallback)
    resid_std = float(np.std(fit.resid, ddof=1)) if len(fit.resid) > 1 else 0.0

    # t-multiplier for short series: with 5 points and ~2 params, df ~ 3,
    # t_{0.975, 3} ~ 3.18. This accounts for parameter uncertainty on short series.
    t_crit = 3.18
    pi_half_base = t_crit * max(wf_rmse, resid_std * 2.0)

    future_years = [max(years) + i + 1 for i in range(steps)]
    rows = []
    for idx, yr in enumerate(future_years):
        scale = np.sqrt(idx + 1)  # uncertainty grows with horizon
        rows.append({
            "year": yr,
            "forecast_nominal_median": float(base_forecast[idx]),
            "pi_low_95": float(base_forecast[idx] - pi_half_base * scale),
            "pi_high_95": float(base_forecast[idx] + pi_half_base * scale),
        })
    return {"rows": rows, "resid_std": resid_std, "wf_rmse": wf_rmse}


def main() -> None:
    df = pd.read_csv(NATIONAL_CSV)
    exact = df[df["mapping_method"] == "exact"].sort_values("year").copy()
    full = df.sort_values("year").copy()

    print(f"Exact years: {exact['year'].tolist()} ({len(exact)} pts)")
    print(f"Full years:  {full['year'].tolist()} ({len(full)} pts)")

    wf_exact = walk_forward_eval(exact)
    print("\n=== Walk-forward (exact 2021–2025) ===")
    print(pd.DataFrame(wf_exact["folds"]).to_string(index=False))
    print("ETS metrics:  ", wf_exact["ets_metrics"])
    print("Naive metrics:", wf_exact["naive_metrics"])

    fut = forecast_future(exact, steps=1)
    print("\n=== Forecast 2026 (exact series) ===")
    for r in fut["rows"]:
        print(
            f"{r['year']}: ${r['forecast_nominal_median']:,.0f} "
            f"[95% PI: ${r['pi_low_95']:,.0f} – ${r['pi_high_95']:,.0f}]"
        )

    wf_full = walk_forward_eval(full)
    print("\n=== Walk-forward (full incl. 2019–2020 proxy) ===")
    print("ETS metrics:  ", wf_full["ets_metrics"])
    print("Naive metrics:", wf_full["naive_metrics"])

    result = {
        "target": "national employment-weighted proxy nominal median",
        "exact_series": {
            "years": exact["year"].tolist(),
            "walk_forward": wf_exact,
            "forecast_2026": fut["rows"],
            "resid_std": fut["resid_std"],
        },
        "full_series_incl_proxy": {
            "years": full["year"].tolist(),
            "walk_forward": wf_full,
        },
    }
    OUT_JSON.write_text(json.dumps(result, indent=2), encoding="utf-8")

    hist = exact[["year", "proxy_nominal_median"]].copy()
    hist["type"] = "actual"
    hist = hist.rename(columns={"proxy_nominal_median": "value"})

    fc_df = pd.DataFrame(fut["rows"]).rename(columns={"forecast_nominal_median": "value"})
    fc_df["type"] = "forecast"
    out = pd.concat(
        [hist, fc_df[["year", "value", "type", "pi_low_95", "pi_high_95"]]],
        ignore_index=True,
    )
    out.to_csv(OUT_CSV, index=False)
    print(f"\nSaved: {OUT_JSON} and {OUT_CSV}")


if __name__ == "__main__":
    main()