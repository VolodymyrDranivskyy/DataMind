# DataMind — Limitations & Research Validation

Consolidated limitations, methodological caveats, and validation results. Referenced from `README.md`, `docs/methodology.md` (§16), and the live dashboard.

## 1. AI Task Exposure — Experimental Proxy

**What it is:** rule-based lexical baseline inspired by Felten et al. (2021) and Eloundou et al. (2023), applied to O*NET Task Statements.

**What it is NOT:**
- NOT a prediction of job disappearance
- NOT validated against actual observed AI adoption
- NOT LLM-scored (deterministic rule-based instead)

**Scoring:**
- 4 dimensions: `digital`, `routine`, `cognitive`, `human` (human interaction reduces exposure)
- 3 weight scenarios: Optimistic (high) / Base / Pessimistic (low)
- Per-task exposure in [0, 1]; mean base per occupation
- Shared across 62 occupations: 54 Data Scientists + 308 peers (11) + 884 engineering (22) + 843 popular (29)

**Test-Retest Reliability (solo researcher):**
- Sample: 30 O*NET Data Scientist tasks (random seed=42)
- Procedure: `rater_round1` day 0; `rater_round2` after 7 days, without seeing round1 or `exposure_base`
- **Results: Spearman ρ = 0.326 (p = 0.079), ICC(2,1) = 0.145 — poor** (per Koo & Li 2016)
- **Interpretation:** subjective human judgment of AI exposure is noisy — the same annotator gives different scores after a week. This supports using a **deterministic rule-based baseline** (reproducible by construction) over subjective annotation.
- **What would raise reliability:** anchored rubric (explicit examples per score level), 2+ independent annotators, LLM-assisted annotation.

**Sensitivity range is used everywhere** — we never cite a single exposure number without [low–base–high].

## 2. Forecasting — 5-Year Series Limitation

**Series length:**
- 5 exact annual points (2021–2025) for Data Scientists
- 7 points if 2019–2020 `broader_proxy` included (toggle in UI)
- 7-year and 5-year series are NOT concatenated without comparability flag

**Model choice:**
- **Damped Holt / ETS** (2 params: level + damped trend, no seasonality) — chosen over ARIMA (would overfit 5 points)
- **Walk-forward validation** (chronological): folds at 2024, 2025
- **ETS WAPE 1.40% vs Naive 3.23%**; MAE ≈ $1,657, RMSE ≈ $1,726 (exact series)
- Panel Ridge (state-level, ~250 obs): **~7% WAPE** — higher due to idiosyncratic state shocks

**Prediction interval (95% PI for 2026):**
- **$118.4k – $129.4k** (point: $123,900)
- Method: walk-forward RMSE × t_crit (t_crit=3.18, df≈3) × √h
- In-sample residual PI ($600 wide) was **rejected as methodologically too narrow** — on 5 points the model almost perfectly fits, creating artificial confidence

**Extrapolation:**
- Forecast horizon: 1 year (2026). Beyond 2026 not recommended — damped trend slows growth
- **No real wage forecast** (would require future CPI → cascading error); real wages shown historically only

## 3. Correlation ≠ Causation

- **Education Context:** Pearson r = 0.661 (Bachelor's+ share vs real median wage, n=49 states, 2023 vs 2025)
- **Association, not causation** — Data Scientists are part of the educated population; agglomeration effects (tech hubs concentrate both education and wages)
- We never claim "more education → higher wages"

## 4. Data Limitations

| Issue | Handling |
|---|---|
| **Suppressed (`**` in BLS OEWS)** | `estimate = NULL` with `value_status = 'suppressed'` — never imputed to 0 or mean. Overall: ~1.48% of `fact_salary` cells |
| **SOC reclassification (15-2098 → 15-2051)** | SCD Type 2 crosswalk with `broader_proxy` (confidence 0.6) for 2019–2020. UI toggle: "Include 2019–2020 (broader proxy)" |
| **State count variation** | 51 jurisdictions in 2023–2024; **49 in 2025** (1 state suppressed) |
| **National proxy vs official BLS total** | Our proxy is employment-weighted across state medians — may differ from official BLS US estimate |
| **Suppressed in forecasting** | Excluded from weight sum |
| **O*NET vintage** | O*NET 31.1; some SOC codes missing from this release |
| **Short time series** | 5 exact annual points — sufficient for ETS, NOT for ARIMA |
| **Real wage base** | Base year 2025; older years adjusted by CPI-U annual average |

## 5. Research Validation Summary

| Aspect | Status |
|---|---|
| AI exposure — intra-rater reliability | ⚠️ Poor (ρ=0.326, ICC=0.145) — reported honestly |
| AI exposure — inter-rater reliability | ⛔ Not tested (solo researcher) |
| AI exposure — external validity vs actual automation | ⛔ Not tested (no longitudinal outcome data) |
| Forecasting — walk-forward validation | ✅ 2 folds (2024, 2025); WAPE 1.40% vs Naive 3.23% |
| Forecasting — PI | ✅ Walk-forward RMSE-based with t-multiplier |
| Data integrity — SHA256 | ✅ Every RAW file; lineage in `dim_source.file_sha256` |
| Data integrity — idempotency | ✅ All loads `ON CONFLICT DO UPDATE` |
| Test coverage | ✅ 20 pytest (unit + integration); green CI |
| Reproducibility | ✅ Committed demo CSV; cloud bootstrap rebuilds DB |

## 6. What We Would Do Next

1. **Anchored rubric** (explicit examples per score level 0–3) for higher reliability
2. **Inter-rater reliability** with 2+ independent annotators
3. **LLM-assisted annotation** (GPT-4 rubric E0–E3, Eloundou et al. 2023) — compare with rule-based
4. **BLS Employment Projections (2023–2033)** for 10-year outlook — *Sprint 5.1–5.4, next priority*
5. **Metro-level data (OEWS Metro) + USAspending.gov** for infrastructure forecast (v3.0, deferred)
6. **BEA Regional Price Parities** for regional cost-of-living adjustment (deferred)
7. **Panel model with fixed effects** for state-level forecasts (currently Ridge + OneHot state)

## 7. Honest Assessment

DataMind is an **experimental analytics platform** for research, education, and portfolio purposes. It is NOT:
- A financial or career advice tool
- An authoritative source — verify critical decisions against official BLS / O*NET / Census
- A production system with role-based access, multi-user auth, or paid API (triggers for PostgreSQL migration in `methodology.md` §5)

We report negative results honestly (poor reliability, short series, suppressed cells) rather than hiding them. This is a design principle.