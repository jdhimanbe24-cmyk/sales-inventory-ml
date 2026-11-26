"""
evaluate_models.py
A deeper evaluation of the forecaster. Run AFTER train_models.py (it reuses the blend weights):
    python src/forecasting/evaluate_models.py            # retrain every month (about 5-8 min)
    python src/forecasting/evaluate_models.py --every 3  # retrain every 3 months (faster)

What it measures
    1. Noise floor - the best error ANY model could reach. The data is synthetic, so we know the
       true expected demand behind every sale (data/evaluation_only/true_demand.csv, never used
       for training). Predicting with that true value leaves only random noise, which no model
       can predict. We report how much of the possible improvement the models capture.
    2. Walk-forward test - the way the store will really use the system: for each month of the
       test year, train on everything before it, forecast that month, then move on one month.
    3. Where the errors are - by month, peak vs off-season, sale months, new vs established
       products, months with stockouts, and bias (over- vs under-forecasting).
    4. Business value - simulate ordering stock from the forecasts against the true demand of
       the test year and count stockouts and leftover stock, compared with simple rules.
    5. Charts for the report.

Output (reports/forecasting/evaluation/):
    evaluation_summary.txt, walk_forward_predictions.csv, segment_errors.csv,
    inventory_simulation.csv and charts/*.png
"""
import argparse
import json
import sys
import time
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import forecast_lib as fl  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
TRUTH = ROOT / "data" / "evaluation_only" / "true_demand.csv"
OUT = ROOT / "reports" / "forecasting" / "evaluation"
CHARTS = OUT / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)

BUFFER = 0.20                  # a simple flat buffer, to compare methods on equal terms
STOCKOUT_TARGET = 0.05         # "keep stockouts at or below 5% of product-months"

# chart style: one hue per series, fixed order; text stays in ink colours
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
INK, INK2, GRID, ACTUAL = "#0b0b0b", "#52514e", "#e6e5e0", "#3a3936"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.titlecolor": INK,
                     "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False})


def wape(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    return np.sum(np.abs(y - p)) / np.sum(y)


def bias(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    return np.sum(p - y) / np.sum(y)


# --------------------------------------------------------------------------
# 2. Walk-forward
# --------------------------------------------------------------------------
def walk_forward(labeled, features, target, weights, months, every):
    out = []
    stage = None
    for i, T in enumerate(months):
        if stage is None or i % every == 0:
            hist = labeled[labeled["target_month_label"] < T]
            t = time.time()
            stage = fl.fit_stage(hist, features, target)
            print(f"  {T}: retrained on {len(hist):,} rows ({time.time() - t:.0f}s)", flush=True)
        cur = labeled[labeled["target_month_label"] == T]
        p = fl.predict_stage(stage, cur)
        res = cur[["product_id", "category_name", "target_month_label", target, "units", "months_since_launch",
                   "season_index_next", "next_is_sale"]].copy()
        res["pred_blend"] = fl.apply_blend(p, cur["category_name"], weights)
        res["pred_baseline_seasonal"] = fl.seasonal_baseline(cur)
        res["pred_baseline_last_month"] = cur["units"].to_numpy()
        out.append(res)
    return pd.concat(out)


# --------------------------------------------------------------------------
# 4. Inventory simulation
# --------------------------------------------------------------------------
def simulate(pred, demand, buffer, stock=None):
    """Order up to forecast x (1 + buffer) - or a given stock level - for each product-month,
    and compare with true demand.
    Simplification: each month is judged on its own (no stock carried between months)."""
    if stock is None:
        stock = np.asarray(pred, float) * (1 + buffer)
    stock = np.asarray(stock, float)
    d = np.asarray(demand, float)
    sold = np.minimum(d, stock)
    return {
        "stockout_rate": float(np.mean(d > stock + 1e-9)),       # share of product-months that run out
        "fill_rate": float(sold.sum() / d.sum()),                 # share of demand that could be served
        "lost_units": float((d - sold).sum()),
        "leftover_pct": float(np.maximum(stock - d, 0).sum() / d.sum()),  # unsold stock vs demand
    }


def buffer_for_target(pred, demand, target):
    for b in np.arange(0, 3.001, 0.01):
        r = simulate(pred, demand, b)
        if r["stockout_rate"] <= target:
            return b, r
    return np.nan, None


# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=1, help="retrain every N months in the walk-forward test")
    args = ap.parse_args()
    t0 = time.time()

    meta = json.loads((PROC / "features.json").read_text())
    FEATURES, TARGET = meta["model_features"], meta["target"]
    train = pd.read_csv(PROC / "train.csv")
    test = pd.read_csv(PROC / "test.csv")
    model_file = ROOT / "models" / "forecasting" / "forecaster.joblib"
    if not model_file.exists():
        sys.exit("Run src/forecasting/train_models.py first (it sets the blend weights).")
    saved = joblib.load(model_file)
    weights, err_model, z_used = saved["weights"], saved["error_model"], saved["service_z"]
    static = pd.read_csv(ROOT / "reports" / "forecasting" / "test_predictions.csv")
    labeled = pd.concat([train, test], ignore_index=True)
    months = sorted(test["target_month_label"].unique())
    print(f"Booster: {fl.BOOSTER}. Walk-forward over {months[0]}..{months[-1]}, retrain every {args.every} month(s)")

    # ---------------- 2. walk-forward ----------------
    wf = walk_forward(labeled, FEATURES, TARGET, weights, months, args.every)

    inv = pd.read_csv(ROOT / "data" / "raw" / "inventory.csv")[["product_id", "month", "stockout"]]
    wf = wf.merge(inv.rename(columns={"month": "target_month_label", "stockout": "stockout_in_target_month"}),
                  on=["product_id", "target_month_label"], how="left")
    has_truth = TRUTH.exists()
    if has_truth:
        truth = pd.read_csv(TRUTH).rename(columns={"month": "target_month_label"})
        wf = wf.merge(truth, on=["product_id", "target_month_label"], how="left")
    else:   # real data: true demand unknown -> use sales (understates demand in stockout months)
        wf["expected_demand"] = np.nan
        wf["true_demand"] = wf[TARGET]
    wf.to_csv(OUT / "walk_forward_predictions.csv", index=False)
    y = wf[TARGET]

    lines = ["FORECAST EVALUATION", "", f"Booster: {fl.BOOSTER}",
             f"Test year: {months[0]} .. {months[-1]} ({len(wf):,} product-months)", ""]

    # ---------------- 1 + 2. headline errors ----------------
    st = static.set_index(["product_id", "target_month_label"]).loc[
        list(zip(wf["product_id"], wf["target_month_label"])), "pred_blend"].to_numpy()
    rows = [("Baseline: same as this month", wape(y, wf["pred_baseline_last_month"]), bias(y, wf["pred_baseline_last_month"])),
            ("Baseline: 3-month avg x season", wape(y, wf["pred_baseline_seasonal"]), bias(y, wf["pred_baseline_seasonal"])),
            ("ML blend, trained once (static)", wape(y, st), bias(y, st)),
            (f"ML blend, walk-forward (every {args.every} mo)", wape(y, wf["pred_blend"]), bias(y, wf["pred_blend"]))]
    if has_truth:
        rows.append(("Noise floor (perfect knowledge)", wape(y, wf["expected_demand"]), bias(y, wf["expected_demand"])))
    lines.append("1. ACCURACY (WAPE = total error as % of units; bias + = over-forecast)")
    lines.append(f"  {'method':44s} {'WAPE':>7s} {'bias':>7s}")
    for name, w, b in rows:
        lines.append(f"  {name:44s} {w:7.1%} {b:+7.1%}")
    base_w, ml_w = rows[1][1], rows[3][1]
    if has_truth:
        floor_w = rows[4][1]
        captured = (base_w - ml_w) / (base_w - floor_w)
        lines.append(f"\n  The best possible error is about {floor_w:.1%} (the rest is random noise).")
        lines.append(f"  Going from the simple rule ({base_w:.1%}) to that floor is the improvement available;")
        lines.append(f"  the ML blend achieves {captured:.0%} of it.")

    # ---------------- 3. segments ----------------
    seg_rows = []

    def add_segment(group, label, mask):
        part = wf[mask]
        if len(part) == 0:
            return
        r = {"group": group, "segment": label, "rows": len(part),
             "wape_ml": wape(part[TARGET], part["pred_blend"]),
             "wape_baseline": wape(part[TARGET], part["pred_baseline_seasonal"]),
             "bias_ml": bias(part[TARGET], part["pred_blend"])}
        if has_truth:
            r["wape_floor"] = wape(part[TARGET], part["expected_demand"])
        seg_rows.append(r)

    for c in sorted(wf["category_name"].unique()):
        add_segment("category", c, wf["category_name"] == c)
    for m in months:
        add_segment("target month", m, wf["target_month_label"] == m)
    add_segment("season", "peak (season index >= 1.3)", wf["season_index_next"] >= 1.3)
    add_segment("season", "normal", wf["season_index_next"].between(0.7, 1.3, inclusive="neither"))
    add_segment("season", "off-season (<= 0.7)", wf["season_index_next"] <= 0.7)
    add_segment("sale event next month", "yes", wf["next_is_sale"] == 1)
    add_segment("sale event next month", "no", wf["next_is_sale"] == 0)
    add_segment("product age", "new (< 3 months old)", wf["months_since_launch"] < 3)
    add_segment("product age", "established", wf["months_since_launch"] >= 3)
    add_segment("stockout in target month", "yes (sales capped)", wf["stockout_in_target_month"] == 1)
    add_segment("stockout in target month", "no", wf["stockout_in_target_month"] == 0)
    seg = pd.DataFrame(seg_rows)
    seg.to_csv(OUT / "segment_errors.csv", index=False, float_format="%.4f")

    lines += ["", "2/3. WHERE THE ERRORS ARE (walk-forward ML blend vs 3-month avg x season rule)"]
    hdr = f"  {'segment':40s} {'rows':>5s} {'ML':>7s} {'rule':>7s} {'ML bias':>8s}" + (f" {'floor':>7s}" if has_truth else "")
    for group in seg["group"].unique():
        lines.append(f"\n  [{group}]")
        lines.append(hdr)
        for r in seg[seg["group"] == group].itertuples():
            line = f"  {r.segment:40s} {r.rows:5d} {r.wape_ml:7.1%} {r.wape_baseline:7.1%} {r.bias_ml:+8.1%}"
            if has_truth:
                line += f" {r.wape_floor:7.1%}"
            lines.append(line)

    # ---------------- 4. inventory simulation ----------------
    demand = wf["true_demand"]
    policies = {"ML forecast": wf["pred_blend"], "Rule: 3-month avg x season": wf["pred_baseline_seasonal"],
                "Rule: same as this month": wf["pred_baseline_last_month"]}
    sim_rows = []
    for name, pred in policies.items():
        for b in np.round(np.arange(0, 1.01, 0.05), 2):
            sim_rows.append({"policy": name, "buffer": b, **simulate(pred, demand, b)})
    sim = pd.DataFrame(sim_rows)
    sim.to_csv(OUT / "inventory_simulation.csv", index=False, float_format="%.4f")

    lines += ["", "", "4. BUSINESS VALUE: ordering stock from the forecast (test year, against "
              + ("TRUE demand)" if has_truth else "sales)")]
    rec = simulate(None, demand, 0, stock=fl.stock_target(wf["pred_blend"], err_model, z_used))
    lines.append(f"  RECOMMENDED: ML forecast + statistical safety stock (z = {z_used}), as used by train_models.py")
    lines.append(f"    stockouts {rec['stockout_rate']:.1%} of product-months | demand served {rec['fill_rate']:.1%} "
                 f"| extra stock {rec['leftover_pct']:.1%} of demand")
    z_rows = []
    for z in np.round(np.arange(0, 3.01, 0.25), 2):
        z_rows.append({"policy": "ML + statistical safety stock", "buffer": z,
                       **simulate(None, demand, 0, stock=fl.stock_target(wf["pred_blend"], err_model, z))})
    sim = pd.concat([sim, pd.DataFrame(z_rows)], ignore_index=True)
    sim.to_csv(OUT / "inventory_simulation.csv", index=False, float_format="%.4f")
    lines.append(f"\n  a) Same flat {BUFFER:.0%} safety buffer for every method:")
    lines.append(f"  {'policy':32s} {'stockouts':>10s} {'demand served':>14s} {'extra stock':>12s}")
    for name, pred in policies.items():
        r = simulate(pred, demand, BUFFER)
        lines.append(f"  {name:32s} {r['stockout_rate']:10.1%} {r['fill_rate']:14.1%} {r['leftover_pct']:12.1%}")
    lines.append(f"\n  b) Buffer each method needs to keep stockouts at or below {STOCKOUT_TARGET:.0%} of product-months:")
    lines.append(f"  {'policy':32s} {'buffer':>8s} {'extra stock':>12s} {'demand served':>14s}")
    need = {}
    for name, pred in policies.items():
        b, r = buffer_for_target(pred, demand, STOCKOUT_TARGET)
        need[name] = (b, r)
        if r:
            lines.append(f"  {name:32s} {b:8.0%} {r['leftover_pct']:12.1%} {r['fill_rate']:14.1%}")
    z_ok = next((z for z in np.arange(0, 4.001, 0.01)
                 if simulate(None, demand, 0, stock=fl.stock_target(wf["pred_blend"], err_model, z))["stockout_rate"]
                 <= STOCKOUT_TARGET), np.nan)
    rz = simulate(None, demand, 0, stock=fl.stock_target(wf["pred_blend"], err_model, z_ok))
    lines.append(f"  {'ML + statistical safety stock':32s} {'z=' + format(z_ok, '.2f'):>8s} {rz['leftover_pct']:12.1%} {rz['fill_rate']:14.1%}")
    rule_left = need["Rule: 3-month avg x season"][1]["leftover_pct"]
    lines.append(f"\n  For the same {STOCKOUT_TARGET:.0%} stockout target, ML + statistical safety stock needs "
                 f"{1 - rz['leftover_pct'] / rule_left:.0%} less extra stock than the best simple rule,")
    lines.append(f"  and {1 - rz['leftover_pct'] / need['ML forecast'][1]['leftover_pct']:.0%} less than the ML forecast with a flat buffer.")
    lines.append("  (Simplification: each month is judged on its own; unsold stock is not carried over.)")

    # ---------------- 5. charts ----------------
    cats = sorted(wf["category_name"].unique())
    monthly = wf.groupby(["category_name", "target_month_label"])[[TARGET, "pred_blend", "pred_baseline_seasonal"]].sum()
    fig, axes = plt.subplots(3, 3, figsize=(12, 8.5), sharex=True)
    x = np.arange(len(months))
    for ax, c in zip(axes.flat, cats):
        d = monthly.loc[c].reindex(months)
        ax.plot(x, d[TARGET], color=ACTUAL, lw=2.4, label="Actual sales")
        ax.plot(x, d["pred_blend"], color=BLUE, lw=2, label="ML forecast")
        ax.plot(x, d["pred_baseline_seasonal"], color=ORANGE, lw=2, ls="--", label="Simple rule")
        ax.set_title(c, loc="left", fontsize=10)
        ax.set_ylim(bottom=0)
        ax.grid(axis="y", color=GRID, lw=0.6)
        ax.set_xticks(x[::3], [pd.Period(m).strftime("%b %y") for m in months[::3]], fontsize=7)
    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", ncol=3, bbox_to_anchor=(0.99, 0.995))
    fig.suptitle("Test year: actual vs forecast units per month (walk-forward)", x=0.01, ha="left", fontsize=12, color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(CHARTS / "actual_vs_forecast.png", dpi=150)
    plt.close(fig)

    cs = seg[seg["group"] == "category"].set_index("segment").loc[cats]
    fig, ax = plt.subplots(figsize=(8, 5))
    yy = np.arange(len(cats))
    series = [("wape_baseline", "Simple rule", ORANGE), ("wape_ml", "ML forecast", BLUE)]
    if has_truth:
        series.append(("wape_floor", "Best possible (noise floor)", AQUA))
    h = 0.8 / len(series)
    for i, (col, lab, colr) in enumerate(series):
        ax.barh(yy + (i - (len(series) - 1) / 2) * h, cs[col] * 100, height=h * 0.9, color=colr, label=lab)
    ax.set_yticks(yy, cats)
    ax.invert_yaxis()
    ax.set_xlabel("WAPE (% of units)")
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.legend(loc="lower right")
    ax.set_title("Forecast error by category (lower is better)", loc="left")
    fig.tight_layout()
    fig.savefig(CHARTS / "error_by_category.png", dpi=150)
    plt.close(fig)

    ms = seg[seg["group"] == "target month"].set_index("segment").loc[months]
    fig, ax = plt.subplots(figsize=(9, 3.8))
    ax.bar(x - 0.2, ms["wape_baseline"] * 100, width=0.38, color=ORANGE, label="Simple rule")
    ax.bar(x + 0.2, ms["wape_ml"] * 100, width=0.38, color=BLUE, label="ML forecast")
    ax.set_xticks(x, [pd.Period(m).strftime("%b %y") for m in months], fontsize=8)
    ax.set_ylabel("WAPE (% of units)")
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.legend()
    ax.set_title("Forecast error by month of the test year", loc="left")
    fig.tight_layout()
    fig.savefig(CHARTS / "error_by_month.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 4.5))
    d = sim[sim["policy"] == "ML + statistical safety stock"]
    ax.plot(d["leftover_pct"] * 100, d["stockout_rate"] * 100, color=AQUA, lw=2, marker="o", ms=4,
            label="ML + statistical safety stock")
    ax.plot(rec["leftover_pct"] * 100, rec["stockout_rate"] * 100, marker="o", ms=9, color=AQUA,
            markeredgecolor="white", markeredgewidth=2)
    for (name, colr) in zip(policies, [BLUE, ORANGE, INK2]):
        d = sim[sim["policy"] == name]
        ax.plot(d["leftover_pct"] * 100, d["stockout_rate"] * 100, color=colr, lw=2, marker="o", ms=4, label=name)
        r = simulate(policies[name], demand, BUFFER)
        ax.plot(r["leftover_pct"] * 100, r["stockout_rate"] * 100, marker="o", ms=9, color=colr,
                markeredgecolor="white", markeredgewidth=2)
    ax.axhline(STOCKOUT_TARGET * 100, color=INK2, lw=0.8, ls=":")
    ax.text(ax.get_xlim()[1], STOCKOUT_TARGET * 100, f" {STOCKOUT_TARGET:.0%} target", va="bottom", ha="right", color=INK2)
    ax.set_xlabel("Extra (unsold) stock, % of demand")
    ax.set_ylabel("Product-months that run out of stock, %")
    ax.set_ylim(bottom=0)
    ax.set_xlim(left=0)
    ax.grid(color=GRID, lw=0.6)
    ax.legend()
    ax.set_title(f"Stockouts vs extra stock (lower-left is better; big dots = settings used)", loc="left", fontsize=10)
    fig.tight_layout()
    fig.savefig(CHARTS / "stock_tradeoff.png", dpi=150)
    plt.close(fig)

    imp = pd.read_csv(ROOT / "reports" / "forecasting" / "feature_importance.csv")
    imp = imp[imp["category"].str.startswith("SHARED")].sort_values("importance").tail(15)
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.barh(imp["feature"], imp["importance"], color=BLUE)
    ax.set_xlabel("Importance (Random Forest, shared model)")
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.set_title("What drives the forecast: top 15 features", loc="left")
    fig.tight_layout()
    fig.savefig(CHARTS / "feature_importance.png", dpi=150)
    plt.close(fig)

    lines.append(f"\nCharts: {CHARTS}")
    lines.append(f"Done in {time.time() - t0:.0f}s")
    text = "\n".join(lines) + "\n"
    (OUT / "evaluation_summary.txt").write_text(text, encoding="utf-8")
    print("\n" + text)


if __name__ == "__main__":
    main()
