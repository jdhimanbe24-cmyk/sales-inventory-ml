"""
train_recommender.py
Builds and tests the product recommender (method in rec_lib.py).

Run from the project folder (after generate_data.py; needs only numpy, pandas, matplotlib):
    python src/recommendation/train_recommender.py

How it is tested (like the forecaster: only the past is used to predict the future)
    validation: learn from everything before 1 Apr 2026, recommend 10 products to every
                customer, and check them against what they actually bought Apr-Jun 2026.
                The tuning parameters are chosen here (grid search on NDCG@10).
    test:       learn from everything before 1 Jul 2026, check against Jul-Sep 2026 purchases,
                with the parameters chosen above. These purchases were never used for any choice.
    final:      learn from everything, recommend for October 2026 -> files for the app.

Metrics (all "@10" = looking at the 10 recommended products)
    hit rate    share of customers who bought at least one of their 10 recommendations
    precision   share of the 10 recommendations that were bought
    recall      share of the customer's purchases that were among the 10
    NDCG        like recall, but a hit at rank 1 counts more than a hit at rank 10
    coverage    share of the catalogue that gets recommended to anyone

Output
    models/recommendation/recommender.pkl           the final model (for the ML service; standard pickle)
    reports/recommendation/summary.txt              results in words and tables
    reports/recommendation/method_comparison.csv    every method's metrics on the test period
    reports/recommendation/recommendations_top10.csv  10 products per customer, with a reason
    reports/recommendation/similar_products.csv     "customers who liked this also liked" per product
    reports/recommendation/popular_now.csv          popular-items fallback, per gender
    reports/recommendation/customer_profiles.csv    favourite category, average spend, usual sizes
    reports/recommendation/charts/*.png
"""
import importlib.util
import itertools
import sys
import time
from pathlib import Path

import gzip
import pickle
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rec_lib as rl  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
MODELS = ROOT / "models" / "recommendation"
REPORT = ROOT / "reports" / "recommendation"
CHARTS = REPORT / "charts"
for d in (MODELS, CHARTS):
    d.mkdir(parents=True, exist_ok=True)

_spec = importlib.util.spec_from_file_location("colour_families", ROOT / "config" / "colour_families.py")
CF = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(CF)

K = 10
SEED = 42
VALIDATION_CUTOFF = pd.Timestamp("2026-04-01")
TEST_CUTOFF = pd.Timestamp("2026-07-01")
WINDOW_MONTHS = 3
GRID = {
    "w_content": [0, 0.25, 0.5, 1.0],
    "sharpness": [2, 3, 4, 6],
    "eps": [0.02, 0.05, 0.1],
    "w_price": [0, 0.5, 1.0],
    "w_rating": [0, 0.5],
}
BEST_POSSIBLE = "Best possible (knows true tastes)"
HYBRID = "Hybrid: CF + content + popularity (tuned)"
DISCOUNT = 1 / np.log2(np.arange(2, K + 2))

BLUE, ORANGE, AQUA, GREY = "#2a78d6", "#eb6834", "#1baf7a", "#a8a7a0"
INK, INK2, GRIDC = "#0b0b0b", "#52514e", "#e6e5e0"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": GRIDC, "axes.labelcolor": INK2, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.titlecolor": INK, "axes.spines.top": False,
                     "axes.spines.right": False, "legend.frameon": False})


# --------------------------------------------------------------------------
def relevant_items(orders, model, start, months):
    """Products each customer bought in the window, that existed before it and they hadn't bought."""
    end = start + pd.DateOffset(months=months)
    w = orders[(orders["order_date"] >= start) & (orders["order_date"] < end)]
    ci = w["customer_id"].map(model["cust_index"]).to_numpy()
    ii = w["product_id"].map(model["item_index"]).to_numpy()
    keep = model["launched"][ii] & ~model["bought"][ci, ii]
    rel = {}
    for c, i in zip(ci[keep], ii[keep]):
        rel.setdefault(c, set()).add(i)
    return rel


def truth_matrix(rows, rel, n_items):
    R = np.zeros((len(rows), n_items), dtype=bool)
    for j, row in enumerate(rows):
        R[j, list(rel[row])] = True
    return R


def evaluate(recs, R, n_items_live):
    """recs: (customers x K) recommended product indexes; R: what they really bought."""
    hits = np.take_along_axis(R, recs, axis=1)
    n_true = R.sum(axis=1)
    ideal = np.cumsum(DISCOUNT)[np.minimum(n_true, K) - 1]
    return {"hit_rate": float(hits.any(axis=1).mean()), "precision": float(hits.sum(axis=1).mean() / K),
            "recall": float((hits.sum(axis=1) / n_true).mean()),
            "ndcg": float(((hits * DISCOUNT).sum(axis=1) / ideal).mean()),
            "coverage": len(np.unique(recs)) / n_items_live, "customers": len(recs)}


def setup(model, orders, cutoff):
    rel = relevant_items(orders, model, cutoff, WINDOW_MONTHS)
    rows = np.array(sorted(rel))
    parts = rl.build_parts(model, rows)
    R = truth_matrix(rows, rel, len(model["item_ids"]))
    return rows, parts, R, int(model["launched"].sum())


def history_bucket(n):
    return np.select([n == 0, n <= 5, n <= 20], ["new (no history)", "1-5 interactions", "6-20 interactions"],
                     "21+ interactions")


def svd_alternative(model, rows, parts, params, rank=16):
    """Matrix factorisation alternative (not in the project plan): low-rank version of the lift
    matrix as the preference, combined with demand, price and rating in the same way."""
    L = model["L"]
    mu = L.mean(axis=0, keepdims=True)
    U, s, Vt = np.linalg.svd(L - mu, full_matrices=False)
    pref = rl.scale_rows((U[rows, :rank] * s[:rank]) @ Vt[:rank])
    alt = dict(parts, cf=pref)
    return rl.combine(alt, dict(params, w_content=0.0), use=("cf", "popular", "price", "rating"))


# --------------------------------------------------------------------------
def main():
    t0 = time.time()
    products = pd.read_csv(RAW / "products.csv")
    products["colour_family"] = products["colour"].map(CF.colour_family)
    products["pattern"] = products["pattern"].fillna("No pattern")
    products["price_band"] = rl.price_bands(products["base_price"])
    customers = pd.read_csv(RAW / "customers.csv")
    orders = pd.read_csv(RAW / "orders.csv", parse_dates=["order_date"])
    events = rl.load_events(RAW)
    print(f"Loaded {len(events):,} interactions ({time.time() - t0:.0f}s)")

    # ---------------- 1. validation: choose the parameters ----------------
    vm = rl.fit(events, orders, customers, products, VALIDATION_CUTOFF)
    rows, parts, R, live = setup(vm, orders, VALIDATION_CUTOFF)
    results = []
    for combo in itertools.product(*GRID.values()):
        p = dict(zip(GRID, combo))
        results.append({**p, **evaluate(rl.top_k(rl.combine(parts, p), K), R, live)})
    search = pd.DataFrame(results).sort_values("ndcg", ascending=False)
    search.to_csv(REPORT / "parameter_search_validation.csv", index=False, float_format="%.4f")
    params = {k: float(search.iloc[0][k]) for k in GRID}
    print(f"Validation: {len(rows):,} customers, {len(results)} settings tried, best {params} "
          f"(NDCG@10 {search.iloc[0]['ndcg']:.3f}) ({time.time() - t0:.0f}s)")

    # ---------------- 2. test ----------------
    tm = rl.fit(events, orders, customers, products, TEST_CUTOFF)
    rows, parts, R, live = setup(tm, orders, TEST_CUTOFF)
    rng = np.random.default_rng(SEED)
    one = dict(params, w_content=1.0, sharpness=1.0)
    scores = {
        "Random": np.where(parts["blocked"], -np.inf, rng.random(parts["blocked"].shape)),
        "Popular items (by gender)": rl.combine(parts, dict(params, eps=0.0), use=("popular",)),
        "Content matching only": rl.combine(parts, one, use=("content",)),
        "Item-based CF only": rl.combine(parts, one, use=("cf",)),
        "Hybrid without CF": rl.combine(parts, params, use=("content", "popular", "price", "rating")),
        "Hybrid without content": rl.combine(parts, params, use=("cf", "popular", "price", "rating")),
        HYBRID: rl.combine(parts, params),
        "Alternative: matrix factorisation (SVD)": svd_alternative(tm, rows, parts, params),
    }
    aff_file = ROOT / "data" / "evaluation_only" / "true_affinity.npy"
    if aff_file.exists():
        # rank by the generator's TRUE purchase chance (hidden tastes x what sold); only possible
        # because the data is synthetic - shows how close the recommender gets to the limit
        aff = np.load(aff_file)
        end = TEST_CUTOFF + pd.DateOffset(months=WINDOW_MONTHS)
        active = (pd.to_datetime(customers["signup_date"]) < end).to_numpy()
        win = orders[(orders["order_date"] >= TEST_CUTOFF) & (orders["order_date"] < end)]
        sold = win.groupby("product_id")["quantity"].sum().reindex(tm["item_ids"]).fillna(0).to_numpy()
        share = sold / (aff[active].sum(axis=0) + 1e-9)
        scores[BEST_POSSIBLE] = np.where(parts["blocked"], -np.inf, aff[rows] * share[None, :])
    recs_by = {n: rl.top_k(s, K) for n, s in scores.items()}
    comp = pd.DataFrame([{"method": n, **evaluate(r, R, live)} for n, r in recs_by.items()])
    comp.to_csv(REPORT / "method_comparison.csv", index=False, float_format="%.4f")

    hyb, pop = recs_by[HYBRID], recs_by["Popular items (by gender)"]
    n_hist = tm["profiles"].set_index("customer_id").loc[tm["cust_ids"][rows], "n_interactions"].to_numpy()
    buckets = history_bucket(n_hist)
    seg_rows = []
    for b in ["new (no history)", "1-5 interactions", "6-20 interactions", "21+ interactions"]:
        mask = buckets == b
        if mask.sum() == 0:
            continue
        mh, mp = evaluate(hyb[mask], R[mask], live), evaluate(pop[mask], R[mask], live)
        seg_rows.append({"segment": b, "customers": int(mask.sum()), "hit_hybrid": mh["hit_rate"],
                         "hit_popular": mp["hit_rate"], "ndcg_hybrid": mh["ndcg"], "ndcg_popular": mp["ndcg"]})
    seg = pd.DataFrame(seg_rows)
    seg.to_csv(REPORT / "segments_test.csv", index=False, float_format="%.4f")

    # new products (launched in the 4 months before the cutoff): little interaction history yet,
    # so this is where content matching (attributes) should help most
    launch = pd.PeriodIndex(products["launch_month"], freq="M").start_time
    new_items = np.asarray((launch < TEST_CUTOFF) & (launch >= TEST_CUTOFF - pd.DateOffset(months=4)))
    Rn = R & new_items[None, :]
    has_new = Rn.any(axis=1)
    new_hit = {n: float(np.take_along_axis(Rn, recs_by[n], axis=1)[has_new].any(axis=1).mean())
               for n in [HYBRID, "Hybrid without content", "Popular items (by gender)"]}
    print(f"Test: {len(rows):,} customers ({time.time() - t0:.0f}s)")

    # ---------------- 3. final model on all data -> outputs for the app ----------------
    final_cutoff = (orders["order_date"].max() + pd.Timedelta(days=1)).normalize()
    fm = rl.fit(events, orders, customers, products, final_cutoff, params=params)
    item_name = products["product_name"].to_numpy()
    item_cat = products["category"].to_numpy()
    n_int = fm["profiles"]["n_interactions"].to_numpy()
    frames = []
    for start in range(0, len(fm["cust_ids"]), 5000):          # in chunks to keep memory small
        r = np.arange(start, min(start + 5000, len(fm["cust_ids"])))
        top, score, pf = rl.recommend(fm, r, params, K)
        cf_part = np.take_along_axis(pf["cf"], top, axis=1)
        # which past product explains a CF recommendation best: something the customer really
        # engaged with (interaction strength) that is most similar to the recommended product
        strength = np.log1p(fm["W"][r])
        because = np.argmax(strength[:, :, None] * fm["S"][:, top].transpose(1, 0, 2), axis=1)
        ct_raw = np.take_along_axis(pf["content"], top, axis=1)
        no_hist = np.broadcast_to((n_int[r] == 0)[:, None], top.shape)
        reason = np.select(
            [no_hist, cf_part >= 0.6, ct_raw >= 0.6],
            ["Trending now", np.char.add("Similar to ", item_name[because].astype(str)),
             np.char.add(np.char.add("Matches your style (", item_cat[top].astype(str)), ")")],
            "Trending now")
        frames.append(pd.DataFrame({
            "customer_id": np.repeat(fm["cust_ids"][r], K), "rank": np.tile(np.arange(1, K + 1), len(r)),
            "product_id": fm["item_ids"][top].ravel(), "product_name": item_name[top].ravel(),
            "category": item_cat[top].ravel(), "reason": reason.ravel()}))
    recs = pd.concat(frames, ignore_index=True)
    recs.to_csv(REPORT / "recommendations_top10.csv", index=False)

    # similar products: mostly co-interaction (CF), some attribute similarity (helps new products)
    content_sim = fm["F"] @ fm["F"].T
    np.fill_diagonal(content_sim, 0)
    cf_sim = fm["S"] / (fm["S"].max(axis=1, keepdims=True) + 1e-9)
    sim = 0.7 * cf_sim + 0.3 * content_sim
    sim[:, ~fm["launched"]] = -1
    top_sim = np.argsort(-sim, axis=1)[:, :K]
    pd.DataFrame({
        "product_id": np.repeat(fm["item_ids"], K), "rank": np.tile(np.arange(1, K + 1), len(fm["item_ids"])),
        "similar_product_id": fm["item_ids"][top_sim].ravel(), "similar_product_name": item_name[top_sim].ravel(),
        "similarity": np.round(np.take_along_axis(sim, top_sim, axis=1), 4).ravel(),
    }).to_csv(REPORT / "similar_products.csv", index=False)

    pop_rows = []
    for g, v in fm["pop"].items():
        v = np.where(fm["launched"], v, -1)
        for rank, j in enumerate(np.argsort(-v)[:20]):
            pop_rows.append((g, rank + 1, fm["item_ids"][j], item_name[j], round(float(v[j]), 4)))
    pd.DataFrame(pop_rows, columns=["gender", "rank", "product_id", "product_name", "popularity"]).to_csv(
        REPORT / "popular_now.csv", index=False)
    fm["profiles"].to_csv(REPORT / "customer_profiles.csv", index=False)

    keep = {k: v for k, v in fm.items() if k not in ("bought", "W")}
    keep["W"] = fm["W"].astype(np.float16)                              # smaller file
    keep["bought_pairs"] = np.argwhere(fm["bought"]).astype(np.int32)   # compact form of "already bought"
    with gzip.open(MODELS / "recommender.pkl", "wb") as f:      # plain pickle: needs no extra packages
        pickle.dump(keep, f, protocol=pickle.HIGHEST_PROTOCOL)

    # ---------------- charts ----------------
    order = ["Random", "Popular items (by gender)", "Content matching only", "Item-based CF only",
             "Hybrid without CF", "Hybrid without content", HYBRID]
    colours = [GREY, ORANGE, AQUA, AQUA, AQUA, AQUA, BLUE]
    if BEST_POSSIBLE in recs_by:
        order.append(BEST_POSSIBLE)
        colours.append(INK2)
    c = comp.set_index("method")
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.4))
    for ax, metric, title in zip(axes, ["hit_rate", "ndcg"], ["Hit rate @10", "NDCG @10"]):
        vals = c.loc[order, metric] * 100
        ax.barh(order, vals, color=colours)
        for y, v in enumerate(vals):
            ax.text(v, y, f" {v:.1f}" + ("%" if metric == "hit_rate" else ""), va="center", color=INK2)
        ax.invert_yaxis()
        ax.set_title(title + (" (%)" if metric == "hit_rate" else " (x100)") + ", higher is better", loc="left")
        ax.grid(axis="x", color=GRIDC, lw=0.6)
        ax.set_axisbelow(True)
        ax.set_xlim(0, vals.max() * 1.2)
    axes[1].set_yticks([])
    fig.suptitle("Recommendation methods on purchases they never saw (Jul-Sep 2026)", x=0.01, ha="left",
                 fontsize=12, color=INK)
    fig.tight_layout()
    fig.savefig(CHARTS / "method_comparison.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    x = np.arange(len(seg))
    ax.bar(x - 0.2, seg["hit_popular"] * 100, width=0.38, color=ORANGE, label="Popular items")
    ax.bar(x + 0.2, seg["hit_hybrid"] * 100, width=0.38, color=BLUE, label="Hybrid recommender")
    ax.set_xticks(x, seg["segment"])
    ax.set_ylabel("Hit rate @10, %")
    ax.grid(axis="y", color=GRIDC, lw=0.6)
    ax.set_axisbelow(True)
    ax.legend()
    ax.set_title("Hit rate by customer history (new customers get the popular-items fallback)", loc="left",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(CHARTS / "hit_rate_by_history.png", dpi=150)
    plt.close(fig)

    # ---------------- summary ----------------
    L = ["RECOMMENDATION RESULTS", "",
         f"Test: learn from data before {TEST_CUTOFF.date()}, recommend {K} products per customer, check against",
         f"what {len(rows):,} customers actually bought in the next {WINDOW_MONTHS} months (never used for tuning).",
         "", "Parameters (chosen on the validation period, Apr-Jun 2026): "
         + ", ".join(f"{k} {v:g}" for k, v in params.items()), "",
         f"  {'method':42s} {'hit rate':>9s} {'precision':>10s} {'recall':>8s} {'NDCG':>7s} {'coverage':>9s}"]
    for n in order + ["Alternative: matrix factorisation (SVD)"]:
        r = c.loc[n]
        L.append(f"  {n:42s} {r['hit_rate']:9.1%} {r['precision']:10.1%} {r['recall']:8.1%} {r['ndcg']:7.3f} "
                 f"{r['coverage']:9.1%}")
    h, p, rnd = c.loc[HYBRID], c.loc["Popular items (by gender)"], c.loc["Random"]
    L.append(f"\n  The hybrid recommends a product the customer goes on to buy for {h['hit_rate']:.0%} of customers,")
    L.append(f"  vs {p['hit_rate']:.0%} for popular items and {rnd['hit_rate']:.0%} for random picks "
             f"(NDCG {h['ndcg'] / p['ndcg']:.2f}x popular items).")
    L.append(f"  Without collaborative filtering NDCG falls from {h['ndcg']:.3f} to {c.loc['Hybrid without CF', 'ndcg']:.3f}: "
             f"CF is the main source of personalisation.")
    L.append(f"  Without content matching overall NDCG is {c.loc['Hybrid without content', 'ndcg']:.3f} (almost the same), but on")
    L.append(f"  purchases of NEW products ({int(new_items.sum())} launched in the last 4 months, {int(has_new.sum()):,} customers)")
    L.append(f"  the hit rate is {new_hit[HYBRID]:.1%} with content vs {new_hit['Hybrid without content']:.1%} without "
             f"(popular items {new_hit['Popular items (by gender)']:.1%}):")
    L.append("  content matching is what lets new products be recommended before they have history.")
    svd = c.loc["Alternative: matrix factorisation (SVD)"]
    L.append(f"  Tested alternative, not in the project plan: matrix factorisation (SVD) reaches NDCG {svd['ndcg']:.3f}")
    L.append(f"  (hit rate {svd['hit_rate']:.0%}) but recommends a narrower range ({svd['coverage']:.0%} of products) - future scope.")
    if BEST_POSSIBLE in c.index:
        o = c.loc[BEST_POSSIBLE]
        L.append(f"  Best possible (knowing every customer's true tastes): hit rate {o['hit_rate']:.0%}, NDCG {o['ndcg']:.3f};")
        L.append(f"  the hybrid closes {(h['ndcg'] - p['ndcg']) / (o['ndcg'] - p['ndcg']):.0%} of the gap from popular "
                 f"items to that limit.")
    L += ["", "By customer history (hit rate @10):", f"  {'segment':22s} {'customers':>9s} {'hybrid':>8s} {'popular':>8s}"]
    for r in seg.itertuples():
        L.append(f"  {r.segment:22s} {r.customers:9d} {r.hit_hybrid:8.1%} {r.hit_popular:8.1%}")
    L += ["  (new customers have no history, so they get the popular-items fallback)", "",
          f"Final model: learnt from all data up to {final_cutoff.date()}; "
          f"{len(recs):,} recommendations for {recs['customer_id'].nunique():,} customers.",
          "Reasons shown: " + ", ".join(f"'{k}' {v:.0%}" for k, v in recs["reason"].str.extract(
              r"^(Similar to|Matches your style|Trending now)")[0].value_counts(normalize=True).items()),
          f"\nDone in {time.time() - t0:.0f}s"]
    text = "\n".join(L) + "\n"
    (REPORT / "summary.txt").write_text(text, encoding="utf-8")
    print("\n" + text)


if __name__ == "__main__":
    main()
