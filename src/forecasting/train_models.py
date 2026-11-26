"""
train_models.py
Trains the next-month sales forecaster (see forecast_lib.py for the six models and the blend).

Run from the project folder (after build_features.py):
    python src/forecasting/train_models.py

Steps
    1. Validation: train on the training months except the last VALIDATION_MONTHS, predict
       those months, and set each category's blend weights (better model -> bigger weight).
       The test year is never used for any choice.
    2. Test: train on all training months, predict the test year (a full year the models
       never saw) and compare every model with the simple baselines.
    3. Final: retrain on train + test, forecast next month for every product, split it into
       sizes and recommend how much to order: forecast + safety stock - stock on hand, where
       safety stock = SERVICE_Z x the expected forecast error for a product of that size
       (error size learnt on the validation months).

Output
    models/forecasting/forecaster.joblib        all trained models, columns and blend weights
    reports/forecasting/summary.txt             readable results
    reports/forecasting/model_comparison.csv    MAE / RMSE / WAPE / bias / R2 per category and model
    reports/forecasting/test_predictions.csv    actual vs every model's prediction on the test year
    reports/forecasting/feature_importance.csv  top features per category (Random Forest)
    reports/forecasting/forecast_next_month.csv forecast per product, units to order, alert
    reports/forecasting/forecast_by_size.csv    the same, split into sizes
"""
import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import forecast_lib as fl  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
MODELS = ROOT / "models" / "forecasting"
REPORT = ROOT / "reports" / "forecasting"
MODELS.mkdir(parents=True, exist_ok=True)
REPORT.mkdir(parents=True, exist_ok=True)

VALIDATION_MONTHS = 6          # last 6 training target months -> pick blend weights
SERVICE_Z = 1.65               # safety stock = 1.65 x expected error (aims at ~95% service level;
                               # evaluate_models.py checks how this works out on the test year)
RISING_DEMAND = 1.30           # flag products whose forecast is 30%+ above this month's sales


def main():
    t0 = time.time()
    meta = json.loads((PROC / "features.json").read_text())
    FEATURES, TARGET = meta["model_features"], meta["target"]
    train = pd.read_csv(PROC / "train.csv")
    test = pd.read_csv(PROC / "test.csv")
    predict = pd.read_csv(PROC / "predict.csv")
    size_share = pd.read_csv(PROC / "size_share.csv")
    print(f"Booster: {fl.BOOSTER}")

    # 1) validation -> blend weights
    val_months = sorted(train["target_month_label"].unique())[-VALIDATION_MONTHS:]
    fit_part = train[~train["target_month_label"].isin(val_months)]
    val_part = train[train["target_month_label"].isin(val_months)]
    print(f"[1/3] validation: train {len(fit_part):,} rows, validate on {val_months[0]}..{val_months[-1]}")
    val_preds = fl.predict_stage(fl.fit_stage(fit_part, FEATURES, TARGET), val_part)
    weights = fl.blend_weights(val_preds, val_part[TARGET].to_numpy(), val_part["category_name"])
    # forecast error size, from validation months whose sales were not capped by a stockout
    inv = pd.read_csv(ROOT / "data" / "raw" / "inventory.csv")[["product_id", "month", "stockout"]]
    vp = val_part[["product_id", "target_month_label", TARGET]].merge(
        inv.rename(columns={"month": "target_month_label"}), on=["product_id", "target_month_label"], how="left")
    clean = (vp["stockout"] != 1).to_numpy()
    val_blend = fl.apply_blend(val_preds, val_part["category_name"], weights)
    err_model = fl.fit_error_model(val_part[TARGET].to_numpy()[clean], val_blend[clean])

    # 2) test year
    print(f"[2/3] test: train {len(train):,} rows, test on {len(test):,} unseen rows")
    stage = fl.fit_stage(train, FEATURES, TARGET)
    preds = fl.predict_stage(stage, test)
    preds["blend"] = fl.apply_blend(preds, test["category_name"], weights)
    preds["baseline_seasonal"] = fl.seasonal_baseline(test)
    preds["baseline_last_month"] = test["units"].to_numpy()
    all_models = fl.MEMBERS + ["blend", "baseline_seasonal", "baseline_last_month"]

    rows = []
    for cat in sorted(test["category_name"].unique()):
        mask = (test["category_name"] == cat).to_numpy()
        for name in all_models:
            rows.append({"category": cat, "model": name, "test_rows": int(mask.sum()),
                         **fl.metrics(test.loc[mask, TARGET], preds.loc[mask, name])})
    for name in all_models:
        rows.append({"category": "ALL", "model": name, "test_rows": len(test),
                     **fl.metrics(test[TARGET], preds[name])})
    comp = pd.DataFrame(rows)
    comp.to_csv(REPORT / "model_comparison.csv", index=False, float_format="%.4f")

    test_out = test[["product_id", "category_name", "month", "target_month_label", TARGET]].copy()
    for name in all_models:
        test_out[f"pred_{name}"] = np.round(preds[name].to_numpy(dtype=float), 2)
    test_out.to_csv(REPORT / "test_predictions.csv", index=False)

    importance = []
    for cat, c in stage["category"].items():
        imp = pd.Series(c["models"]["random_forest"].feature_importances_, index=c["cols"]).nlargest(10)
        importance += [{"category": cat, "rank": i + 1, "feature": f, "importance": round(v, 4)}
                       for i, (f, v) in enumerate(imp.items())]
    s = stage["shared"]
    imp = pd.Series(s["models"]["random_forest"].feature_importances_, index=s["cols"]).nlargest(15)
    importance += [{"category": "SHARED (all categories)", "rank": i + 1, "feature": f, "importance": round(v, 4)}
                   for i, (f, v) in enumerate(imp.items())]
    importance = pd.DataFrame(importance)
    importance.to_csv(REPORT / "feature_importance.csv", index=False)

    # 3) final models on all labelled data -> next-month forecast
    full = pd.concat([train, test])
    print(f"[3/3] final: retrain on {len(full):,} rows, forecast {predict['target_month_label'].iloc[0]}")
    final = fl.fit_stage(full, FEATURES, TARGET)
    joblib.dump({"stage": final, "weights": weights, "error_model": err_model, "service_z": SERVICE_Z,
                 "features": FEATURES, "target": TARGET,
                 "booster": fl.BOOSTER, "members": fl.MEMBERS,
                 "trained_on_target_months": [full["target_month_label"].min(), full["target_month_label"].max()]},
                MODELS / "forecaster.joblib")
    fp = fl.predict_stage(final, predict)
    forecast = fl.apply_blend(fp, predict["category_name"], weights)

    products = pd.read_csv(ROOT / "data" / "raw" / "products.csv")[["product_id", "product_name", "type"]]
    fc = pd.DataFrame({
        "product_id": predict["product_id"].to_numpy(), "category": predict["category_name"].to_numpy(),
        "forecast_month": predict["target_month_label"].to_numpy(),
        "units_this_month": predict["units"].to_numpy(), "forecast_units": np.round(forecast, 1),
        "stock_now": predict["closing_stock"].to_numpy(),
    }).merge(products, on="product_id", how="left")
    fc["safety_stock"] = np.round(SERVICE_Z * fl.forecast_sigma(fc["forecast_units"], err_model), 1)
    need = fc["forecast_units"] + fc["safety_stock"] - fc["stock_now"]
    fc["units_to_order"] = np.ceil(np.clip(need, 0, None)).astype(int)
    fc["demand_change"] = (fc["forecast_units"] / fc["units_this_month"].replace(0, np.nan) - 1).round(3)
    fc["alert"] = np.select(
        [fc["forecast_units"] >= RISING_DEMAND * fc["units_this_month"], fc["units_to_order"] == 0],
        ["Demand rising - order early", "Enough stock"], default="Normal reorder")
    fc = fc[["product_id", "product_name", "category", "type", "forecast_month", "units_this_month",
             "forecast_units", "demand_change", "safety_stock", "stock_now", "units_to_order", "alert"]
            ].sort_values(["category", "product_id"])
    fc.to_csv(REPORT / "forecast_next_month.csv", index=False)

    by_size = size_share.merge(fc[["product_id", "forecast_month", "forecast_units", "units_to_order"]],
                               on="product_id")
    by_size["forecast_units"] = (by_size["forecast_units"] * by_size["share"]).round(1)
    by_size["units_to_order"] = np.ceil(by_size["units_to_order"] * by_size["share"]).astype(int)
    by_size[["product_id", "size", "share", "forecast_month", "forecast_units", "units_to_order"]].to_csv(
        REPORT / "forecast_by_size.csv", index=False)

    # ---------------- summary ----------------
    overall = comp[comp["category"] == "ALL"].set_index("model")
    lines = ["FORECASTING RESULTS", "",
             f"Target: units sold next month, per product. Test = {test['target_month_label'].min()} .. "
             f"{test['target_month_label'].max()} ({len(test):,} product-months the models never saw).",
             f"Booster: {fl.BOOSTER}", "",
             "Overall test error (lower is better; R2 higher is better; bias + = over-forecast):",
             f"  {'model':32s} {'MAE':>7s} {'RMSE':>7s} {'WAPE':>7s} {'bias':>7s} {'R2':>6s}"]
    for name in all_models:
        m = overall.loc[name]
        lines.append(f"  {fl.LABELS[name]:32s} {m['MAE']:7.2f} {m['RMSE']:7.2f} {m['WAPE']:7.1%} "
                     f"{m['bias']:+7.1%} {m['R2']:6.3f}")
    gain = 1 - overall.loc["blend", "WAPE"] / overall.loc["baseline_seasonal", "WAPE"]
    lines.append(f"\n  Blend error is {gain:.0%} lower than the best simple baseline.")

    lines += ["", "Test WAPE per category:",
              f"  {'category':28s} {'linear':>7s} {'forest':>7s} {'boost':>7s} {'shared*':>8s} {'blend':>7s} {'baseline':>9s}"]
    pv = comp[comp["category"] != "ALL"].pivot(index="category", columns="model", values="WAPE")
    for cat, r in pv.iterrows():
        shared = min(r["shared_linear"], r["shared_random_forest"], r["shared_xgboost"])
        lines.append(f"  {cat:28s} {r['linear']:7.1%} {r['random_forest']:7.1%} {r['xgboost']:7.1%} "
                     f"{shared:8.1%} {r['blend']:7.1%} {r['baseline_seasonal']:9.1%}")
    lines.append("  (* best of the three shared models)")

    lines += ["", "Average blend weights (all categories):"]
    avg_w = pd.DataFrame(weights).T.mean()
    lines.append("  " + ", ".join(f"{fl.LABELS[k]} {v:.2f}" for k, v in avg_w.items()))

    lines += ["", "Top 5 features per category (Random Forest importance):"]
    for cat, g in importance.groupby("category"):
        lines.append(f"  {cat:28s} " + ", ".join(g.sort_values("rank")["feature"].head(5)))

    n_rise = int((fc["alert"] == "Demand rising - order early").sum())
    lines += ["", f"Next-month forecast ({fc['forecast_month'].iloc[0]}): {fc['forecast_units'].sum():,.0f} units "
                  f"across {len(fc)} products (this month sold {fc['units_this_month'].sum():,.0f}).",
              f"  Recommended order: {fc['units_to_order'].sum():,} units (forecast + safety stock - stock on hand;",
              f"  safety stock = {SERVICE_Z} x expected error, error model a={err_model['a']:.2f}, b={err_model['b']:.4f}).",
              f"  {n_rise} products flagged 'Demand rising - order early'."]
    top = fc.sort_values("forecast_units", ascending=False).head(5)
    lines.append("  Top 5 forecasts: " + "; ".join(f"{r.product_name} ({r.forecast_units:.0f})" for r in top.itertuples()))
    lines.append(f"\nDone in {time.time() - t0:.0f}s. Models saved to {MODELS / 'forecaster.joblib'}")
    text = "\n".join(lines) + "\n"
    (REPORT / "summary.txt").write_text(text, encoding="utf-8")
    print("\n" + text)


if __name__ == "__main__":
    main()
