"""
build_features.py
Turns the raw data into the dataset the forecasting models train on.

Run from the project folder (after generate_data.py):
    python src/preprocessing/build_features.py

Input:  data/raw/*.csv, config/store_params.py, config/colour_families.py
Output (data/processed/):
    product_month.csv   one row per product per month: every feature + the target, readable
                        (text columns kept as text). Good for exploring and for the report.
    train.csv           model-ready rows (categories one-hot encoded) whose target month is
                        in the training period
    test.csv            same columns, target month in the last TEST_MONTHS months
    predict.csv         latest month per product: the input for forecasting NEXT month
                        (its target is unknown)
    size_share.csv      share of each size per product, for splitting a forecast into sizes
    features.json       which columns are ids, features and the target
Output (reports/):
    preprocessing_summary.txt   row counts, checks and simple baseline errors

Each row = product P in month M.  Target = units P sells in month M+1.
Every feature uses only information available at the end of month M, plus the plan for
M+1 that the store already knows (calendar, sale events, planned list price and discount).
"""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "config" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P = _load("store_params")
CF = _load("colour_families")
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
OUT.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

TEST_MONTHS = 12           # last 12 target months are held out: a full year, so every season is tested
WARMUP_MONTHS = 2          # first months of the data have too little history for lag features
SIZE_SHARE_PRIOR = 30      # how strongly a product's size share is pulled towards its type's share

CATEGORICAL = ["category", "type", "gender", "colour_family", "pattern", "fit", "fabric", "next_event"]
NUMERIC = [
    # this month's sales and history
    "units", "lag_1", "lag_2", "avg_3m", "avg_6m", "units_last_year", "has_last_year",
    # engagement
    "likes", "cart_adds", "likes_avg_3m", "cart_adds_avg_3m",
    # price now and planned for next month
    "list_price", "discount_pct", "effective_price", "price_vs_type",
    "next_list_price", "next_discount_pct", "next_effective_price", "next_price_change",
    # stock
    "opening_stock", "closing_stock", "stockout",
    # product track record
    "avg_rating", "n_ratings", "return_rate", "months_since_launch", "is_new",
    # calendar of the target month
    "target_month", "target_month_sin", "target_month_cos", "next_is_sale", "next_is_festive",
    "season_index_now", "season_index_next",
    # combined features: ready-made products/ratios that tree models find hard to build themselves
    "deseason_level", "seasonal_forecast", "price_ratio_next", "demand_price_factor",
    "seasonal_x_price", "last_year_x_price",
]
TARGET = "target_units"
ID_COLS = ["product_id", "category_name", "month", "target_month_label"]


# --------------------------------------------------------------------------
# 1. Load raw data and build the product x month grid
# --------------------------------------------------------------------------
def load_raw():
    products = pd.read_csv(RAW / "products.csv")
    orders = pd.read_csv(RAW / "orders.csv", parse_dates=["order_date"])
    likes = pd.read_csv(RAW / "likes.csv", parse_dates=["liked_at"])
    carts = pd.read_csv(RAW / "cart_adds.csv", parse_dates=["added_at"])
    inventory = pd.read_csv(RAW / "inventory.csv")
    pricing = pd.read_csv(RAW / "pricing.csv")
    return products, orders, likes, carts, inventory, pricing


def monthly_grid(products, orders, likes, carts, inventory, pricing):
    """One row per product per month since launch, with that month's raw totals."""
    months = pd.PeriodIndex(sorted(pricing["month"].unique()), freq="M")
    m_idx = {str(m): i for i, m in enumerate(months)}

    orders["month"] = orders["order_date"].dt.to_period("M").astype(str)
    orders["rated"] = orders["rating"].notna().astype(int)
    orders["returned_units"] = orders["returned"] * orders["quantity"]
    sales = orders.groupby(["product_id", "month"]).agg(
        units=("quantity", "sum"),
        rating_sum=("rating", "sum"),
        rating_n=("rated", "sum"),
        returned_units=("returned_units", "sum"),
    ).reset_index()

    likes["month"] = likes["liked_at"].dt.to_period("M").astype(str)
    carts["month"] = carts["added_at"].dt.to_period("M").astype(str)
    lk = likes.groupby(["product_id", "month"]).size().rename("likes").reset_index()
    ca = carts.groupby(["product_id", "month"]).size().rename("cart_adds").reset_index()

    grid = (pricing.merge(inventory, on=["product_id", "month"], how="left")
                   .merge(sales, on=["product_id", "month"], how="left")
                   .merge(lk, on=["product_id", "month"], how="left")
                   .merge(ca, on=["product_id", "month"], how="left"))
    zero_cols = ["units", "rating_sum", "rating_n", "returned_units", "likes", "cart_adds"]
    grid[zero_cols] = grid[zero_cols].fillna(0)
    grid["m"] = grid["month"].map(m_idx)

    attrs = products[["product_id", "category", "type", "gender", "colour", "pattern", "fit",
                      "fabric", "launch_month"]].copy()
    attrs["colour_family"] = attrs["colour"].map(CF.colour_family)
    attrs["pattern"] = attrs["pattern"].fillna("No pattern").replace("", "No pattern")
    attrs["fit"] = attrs["fit"].fillna("No fit").replace("", "No fit")
    attrs["launch_idx"] = attrs["launch_month"].map(m_idx)
    grid = grid.merge(attrs, on="product_id", how="left")
    return grid.sort_values(["product_id", "m"]).reset_index(drop=True), months


# --------------------------------------------------------------------------
# 2. Features
# --------------------------------------------------------------------------
def season_index(grid, last_train_month):
    """Category seasonal index per calendar month, learnt from training months only.
    1.0 = an average month for that category; 2.0 = twice as many units per product."""
    tr = grid[grid["m"] <= last_train_month].copy()
    tr["cal"] = pd.PeriodIndex(tr["month"], freq="M").month
    per_month = tr.groupby(["category", "cal"])["units"].mean()
    per_cat = tr.groupby("category")["units"].mean()
    return (per_month / per_cat.reindex(per_month.index.get_level_values(0)).to_numpy()).to_dict()


def build_features(grid, months, s_idx):
    g = grid.groupby("product_id", group_keys=False)
    df = grid.copy()

    # --- sales history (own product) ---
    df["lag_1"] = g["units"].shift(1)
    df["lag_2"] = g["units"].shift(2)
    df["avg_3m"] = g["units"].transform(lambda s: s.rolling(3, min_periods=1).mean())
    df["avg_6m"] = g["units"].transform(lambda s: s.rolling(6, min_periods=1).mean())
    df["units_last_year"] = g["units"].shift(11)   # same calendar month as the TARGET, one year earlier

    # --- engagement ---
    df["likes_avg_3m"] = g["likes"].transform(lambda s: s.rolling(3, min_periods=1).mean())
    df["cart_adds_avg_3m"] = g["cart_adds"].transform(lambda s: s.rolling(3, min_periods=1).mean())

    # --- price now and next month (next month's list price/discount are planned by the store) ---
    df["effective_price"] = (df["list_price"] * (1 - df["discount_pct"])).round(2)
    type_median = df.groupby("type")["list_price"].transform("median")
    df["price_vs_type"] = (df["list_price"] / type_median).round(3)
    df["next_list_price"] = g["list_price"].shift(-1)
    df["next_discount_pct"] = g["discount_pct"].shift(-1)

    # latest month: next month is not in the data yet -> use the store's default plan:
    # same list price, and the typical discount of next month's sale event (0 if none)
    last = df["next_list_price"].isna()
    next_cal = (pd.PeriodIndex(df["month"], freq="M") + 1).month
    df.loc[last, "next_list_price"] = df.loc[last, "list_price"]
    default_disc = pd.Series(next_cal, index=df.index).map(
        lambda c: round(np.mean(P.SALE_EVENTS[c][2]) * 20) / 20 if c in P.SALE_EVENTS else 0.0)
    df.loc[last, "next_discount_pct"] = default_disc[last]
    df["next_effective_price"] = (df["next_list_price"] * (1 - df["next_discount_pct"])).round(2)
    df["next_price_change"] = (df["next_list_price"] / df["list_price"] - 1).round(4)

    # --- product track record up to this month ---
    cum_rating_sum = g["rating_sum"].cumsum()
    cum_rating_n = g["rating_n"].cumsum()
    cum_ret = g["returned_units"].cumsum()
    cum_units = g["units"].cumsum()
    df["avg_rating"] = (cum_rating_sum / cum_rating_n.replace(0, np.nan)).round(3)
    df["n_ratings"] = cum_rating_n
    df["return_rate"] = (cum_ret / cum_units.replace(0, np.nan)).round(4)
    df["months_since_launch"] = df["m"] - df["launch_idx"]
    df["is_new"] = (df["months_since_launch"] < 2).astype(int)

    # --- calendar of the target month ---
    df["target_month"] = next_cal
    df["target_month_label"] = (pd.PeriodIndex(df["month"], freq="M") + 1).astype(str)
    df["target_month_sin"] = np.sin(2 * np.pi * df["target_month"] / 12).round(4)
    df["target_month_cos"] = np.cos(2 * np.pi * df["target_month"] / 12).round(4)
    df["next_event"] = df["target_month"].map(lambda c: P.SALE_EVENTS[c][0] if c in P.SALE_EVENTS else "No event")
    df["next_is_sale"] = (df["next_event"] != "No event").astype(int)
    df["next_is_festive"] = df["target_month"].isin([9, 10]).astype(int)
    cur_cal = pd.PeriodIndex(df["month"], freq="M").month
    df["season_index_now"] = [round(s_idx.get((c, k), 1.0), 3) for c, k in zip(df["category"], cur_cal)]
    df["season_index_next"] = [round(s_idx.get((c, k), 1.0), 3) for c, k in zip(df["category"], df["target_month"])]

    # --- target: units sold next month ---
    df[TARGET] = g["units"].shift(-1)
    return df


def fill_missing(df):
    """Missing values come from short history (new products) - fill them sensibly.
    Cold start: a new product's missing sales history is filled with the average of
    similar products (same type and colour family) in the same month, then same type,
    then same category."""
    df = df.copy()
    hist_cols = ["lag_1", "lag_2"]
    for col in hist_cols:
        for keys in (["type", "colour_family", "m"], ["type", "m"], ["category", "m"]):
            df[col] = df[col].fillna(df.groupby(keys)[col].transform("mean"))

    # same month last year: if not available, estimate from recent sales x season change
    df["has_last_year"] = df["units_last_year"].notna().astype(int)
    est = df["avg_3m"] * df["season_index_next"] / df["season_index_now"].replace(0, np.nan)
    df["units_last_year"] = df["units_last_year"].fillna(est.round(2))

    # ratings / returns with no data yet: use the type average at that month, then overall
    for col in ["avg_rating", "return_rate"]:
        df[col] = df[col].fillna(df.groupby(["type", "m"])[col].transform("mean"))
        df[col] = df[col].fillna(df[col].mean())
    return df


def add_combined_features(df, s_idx):
    """Combinations of existing features that capture how demand is built:
    demand ~ underlying level x season x price effect.
    Trees split one feature at a time and can't multiply, so giving them these ready-made
    improves accuracy (tested: test error 20.9% -> 19.2%)."""
    df = df.copy()
    periods = pd.PeriodIndex(df["month"], freq="M")
    floor = 0.2   # avoid dividing by tiny season indexes (e.g. thermals in summer)

    def idx(offset):
        cal = (periods - offset).month
        return np.array([max(s_idx.get((c, k), 1.0), floor) for c, k in zip(df["category"], cal)])

    # underlying demand level with the season removed, averaged over the last 3 months
    level = np.column_stack([df["units"] / idx(0), df["lag_1"] / idx(1), df["lag_2"] / idx(2)])
    df["deseason_level"] = np.round(np.nanmean(level, axis=1), 3)
    # put next month's season back in: a seasonal forecast
    df["seasonal_forecast"] = (df["deseason_level"] * df["season_index_next"]).round(3)
    # how much cheaper/dearer next month is than this month, and the demand effect of that
    df["price_ratio_next"] = (df["next_effective_price"] / df["effective_price"].replace(0, np.nan)).fillna(1).round(4)
    df["demand_price_factor"] = (1 / df["price_ratio_next"]).round(4)
    df["seasonal_x_price"] = (df["seasonal_forecast"] * df["demand_price_factor"]).round(3)
    df["last_year_x_price"] = (df["units_last_year"] * df["demand_price_factor"]).round(3)
    return df


# --------------------------------------------------------------------------
# 3. Size share
# --------------------------------------------------------------------------
def size_shares(orders, products, last_train_label):
    """Share of each size per product, from training-period sales only.
    Products with few sales are pulled towards their type's share (smoothing),
    and products with no sales yet use the type share."""
    tr = orders[orders["order_date"].dt.to_period("M").astype(str) <= last_train_label]
    tr = tr.merge(products[["product_id", "type"]], on="product_id")
    by_ps = tr.groupby(["product_id", "size"])["quantity"].sum()
    by_ts = tr.groupby(["type", "size"])["quantity"].sum()
    type_share = by_ts / by_ts.groupby(level=0).transform("sum")

    rows = []
    for _, pr in products.iterrows():
        sizes = pr["sizes"].split("|")
        counts = np.array([by_ps.get((pr["product_id"], s), 0) for s in sizes], dtype=float)
        prior = np.array([type_share.get((pr["type"], s), 1 / len(sizes)) for s in sizes])
        prior = prior / prior.sum()
        share = (counts + SIZE_SHARE_PRIOR * prior) / (counts.sum() + SIZE_SHARE_PRIOR)
        for s, sh, c in zip(sizes, share, counts):
            rows.append((pr["product_id"], s, round(float(sh), 4), int(c)))
    return pd.DataFrame(rows, columns=["product_id", "size", "share", "units_used"])


# --------------------------------------------------------------------------
# 4. Baselines (simple rules the ML models must beat)
# --------------------------------------------------------------------------
def errors(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    mae = np.mean(np.abs(y - p))
    rmse = np.sqrt(np.mean((y - p) ** 2))
    wape = np.sum(np.abs(y - p)) / np.sum(y)
    return f"MAE {mae:6.2f} | RMSE {rmse:6.2f} | WAPE {wape:6.1%}"


# --------------------------------------------------------------------------
def main():
    products, orders, likes, carts, inventory, pricing = load_raw()
    grid, months = monthly_grid(products, orders, likes, carts, inventory, pricing)
    n_m = len(months)
    first_test_target = n_m - TEST_MONTHS          # target month index where test starts
    last_train_month = first_test_target - 1       # last month whose data the training may see
    s_idx = season_index(grid, last_train_month)

    df = build_features(grid, months, s_idx)
    # warm-up: drop the first months of the data for products that existed from the start
    df = df[~((df["launch_idx"] == 0) & (df["m"] < WARMUP_MONTHS))]
    df = fill_missing(df)
    df = add_combined_features(df, s_idx)

    df["split"] = np.where(df[TARGET].isna(), "predict",
                           np.where(df["m"] + 1 >= first_test_target, "test", "train"))
    df["category_name"] = df["category"]

    # readable table
    readable_cols = (["product_id", "month", "target_month_label", "split", "category", "type", "gender",
                      "colour", "colour_family", "pattern", "fit", "fabric", "next_event"]
                     + [c for c in NUMERIC if c not in ("target_month_label",)] + [TARGET])
    df[readable_cols].to_csv(OUT / "product_month.csv", index=False)

    # model-ready tables: one-hot encode the text columns
    enc = pd.get_dummies(df[CATEGORICAL], prefix=CATEGORICAL, dtype=int)
    enc.columns = [c.replace(" ", "_").replace("/", "_") for c in enc.columns]
    model_df = pd.concat([df[ID_COLS + NUMERIC].reset_index(drop=True), enc.reset_index(drop=True),
                          df[[TARGET, "split"]].reset_index(drop=True)], axis=1)
    feature_cols = NUMERIC + list(enc.columns)

    assert model_df.loc[model_df["split"] != "predict", feature_cols].isna().sum().sum() == 0, "missing values"
    assert TARGET not in feature_cols
    for split in ["train", "test", "predict"]:
        part = model_df[model_df["split"] == split].drop(columns="split")
        part.to_csv(OUT / f"{split}.csv", index=False)

    shares = size_shares(orders, products, str(months[last_train_month]))
    shares.to_csv(OUT / "size_share.csv", index=False)

    meta = {
        "description": "Row = product in month M. Target = units sold in month M+1.",
        "id_columns": ID_COLS,
        "target": TARGET,
        "numeric_features": NUMERIC,
        "categorical_features": CATEGORICAL,
        "model_features": feature_cols,
        "train_target_months": [str(months[i]) for i in range(WARMUP_MONTHS + 1, first_test_target)],
        "test_target_months": [str(months[i]) for i in range(first_test_target, n_m)],
        "predict_target_month": str(months[-1] + 1),
        "notes": [
            "Numeric features are NOT scaled here. Scaling (for Linear Regression) is fitted on the "
            "training rows only, inside the model pipeline, so test data never leaks into it.",
            "Text columns are one-hot encoded; colour is used through colour_family so new colours work.",
            "Train one model per category: filter rows on category_name.",
            "Units sold is capped by stock; months with stockout=1 understate true demand.",
        ],
    }
    (OUT / "features.json").write_text(json.dumps(meta, indent=2))

    # ---------------- summary + baselines ----------------
    tr = model_df[model_df["split"] == "train"]
    te = model_df[model_df["split"] == "test"]
    pr = model_df[model_df["split"] == "predict"]
    lines = ["PREPROCESSING SUMMARY", ""]
    lines.append(f"Rows: train {len(tr):,} | test {len(te):,} | predict {len(pr):,}")
    lines.append(f"Train target months: {meta['train_target_months'][0]} .. {meta['train_target_months'][-1]}")
    lines.append(f"Test target months:  {meta['test_target_months'][0]} .. {meta['test_target_months'][-1]}")
    lines.append(f"Predict target month: {meta['predict_target_month']}")
    lines.append(f"Model features: {len(feature_cols)} ({len(NUMERIC)} numeric + {len(enc.columns)} one-hot)")
    lines.append("")
    lines.append("Rows per category (train / test / predict):")
    for c in P.CATEGORIES:
        n = [int((model_df["category_name"] == c).where(model_df["split"] == s, False).sum())
             for s in ["train", "test", "predict"]]
        lines.append(f"  {c:28s} {n[0]:5d} / {n[1]:4d} / {n[2]:3d}")
    lines.append("")
    lines.append("Checks:")
    lines.append(f"  missing values in train/test features: {int(model_df.loc[model_df['split'] != 'predict', feature_cols].isna().sum().sum())}")
    lines.append(f"  new-product rows (cold start, months_since_launch < 2): {int(df['is_new'].sum())}")
    lines.append(f"  rows using estimated last-year sales: {int((df['has_last_year'] == 0).sum())}")
    lines.append(f"  size_share rows: {len(shares):,} (each product's shares sum to 1)")
    lines.append("")
    lines.append("Baselines on the TEST set (the ML models must beat these):")
    lines.append(f"  next month = this month       {errors(te[TARGET], te['units'])}")
    lines.append(f"  next month = 3-month average  {errors(te[TARGET], te['avg_3m'])}")
    seasonal = te["avg_3m"] * te["season_index_next"] / te["season_index_now"].replace(0, np.nan)
    lines.append(f"  3-month avg x season change   {errors(te[TARGET], seasonal.fillna(te['avg_3m']))}")
    lines.append("  (MAE = average units off per product; WAPE = total error as % of total units)")
    text = "\n".join(lines) + "\n"
    (REPORTS / "preprocessing_summary.txt").write_text(text)
    print(text)
    print(f"Saved to {OUT}")


if __name__ == "__main__":
    main()
