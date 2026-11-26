"""
generate_data.py
Creates the synthetic raw dataset for the Intelligent Sales & Inventory Management System.
All numbers come from config/store_params.py.

Run from the project folder:
    python src/data_generation/generate_data.py

Output (data/raw/):
    products.csv   one row per product (colour/print variant)
    customers.csv  one row per customer
    orders.csv     one row per item bought (order line)
    likes.csv      one row per customer-product like
    cart_adds.csv  one row per add-to-cart event
    inventory.csv  one row per product per month (stock level, restock, stockout flag)
    pricing.csv    one row per product per month (list price and discount the shop set)
Also data/evaluation_only/true_demand.csv - the hidden true demand, for evaluating models only.

How the data is built
---------------------
1. Products are sampled from every type x attribute x fabric combination of each category.
2. Customers get a gender, city/region, budget, favourite categories and colours.
3. For every product and month, expected demand =
       base units x product weight x seasonality x sale-event uplift x festive uplift
       x yearly growth x discount effect
   and actual demand = Poisson(expected x random noise).
   A few products get one permanent price cut or rise, which changes demand like a discount.
4. The store manager stocks each product a bit above expected demand; occasional supply
   problems cause stockouts, so units sold = min(demand, stock).
5. Units sold are split across sizes (size share) and given to customers who are likely
   to buy that product (gender, favourite categories/colours, budget, climate).
6. Likes and cart adds follow sales, and partly lead next month's sales, so they are
   useful forecasting features.
"""
import importlib.util
import itertools
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("store_params", ROOT / "config" / "store_params.py")
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

OUT = ROOT / "data" / "raw"
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(P.RANDOM_SEED)

MONTHS = pd.period_range(P.START_MONTH, periods=P.N_MONTHS, freq="M")
COLOUR_KEYS = {"colour", "shade", "frame_colour"}
FIT_KEYS = {"fit"}
WINTER_CATEGORIES = {c for c in P.CATEGORIES if c.startswith("Winter")}

# Customer settings  [ESTIMATE] (Tier 2/3 cities drive much of India's online growth, source 2)
CITIES = {
    # city: (tier, region)
    "Delhi": (1, "North"), "Mumbai": (1, "West"), "Bengaluru": (1, "South"), "Hyderabad": (1, "South"),
    "Chennai": (1, "South"), "Kolkata": (1, "East"), "Pune": (1, "West"),
    "Jaipur": (2, "North"), "Lucknow": (2, "North"), "Chandigarh": (2, "North"), "Indore": (2, "West"),
    "Coimbatore": (2, "South"), "Nagpur": (2, "West"), "Kochi": (2, "South"), "Bhopal": (2, "North"),
    "Ludhiana": (3, "North"), "Dehradun": (3, "North"), "Jalandhar": (3, "North"), "Guwahati": (3, "East"),
    "Raipur": (3, "East"), "Mysuru": (3, "South"), "Udaipur": (3, "North"), "Shimla": (3, "North"),
}
TIER_SHARE = {1: 0.40, 2: 0.35, 3: 0.25}
AGE_GROUPS = {"18-24": 0.35, "25-34": 0.40, "35-44": 0.17, "45+": 0.08}
BUDGETS = {"Low": (500, 0.45), "Mid": (900, 0.40), "High": (1600, 0.15)}   # typical spend per item (INR)
WINTER_CLIMATE = {"North": 1.5, "East": 1.0, "West": 0.8, "South": 0.55}   # winter wear affinity by region


def price_ending_99(lo, hi):
    p = rng.uniform(lo, hi)
    return int(min(hi, max(lo, round(p / 100) * 100 - 1)))


# --------------------------------------------------------------------------
# 1. Products
# --------------------------------------------------------------------------
def build_products():
    rows = []
    for cat, cd in P.CATEGORIES.items():
        combos = []
        for tname, td in cd["types"].items():
            attrs = cd.get("type_attributes", {}).get(tname, cd["attributes"])
            keys = list(attrs)
            for vals in itertools.product(*[list(attrs[k]) for k in keys]):
                for fabric in td["fabrics"]:
                    combos.append((tname, dict(zip(keys, vals)), fabric))

        by_type = {}
        for i, (t, _, _) in enumerate(combos):
            by_type.setdefault(t, []).append(i)

        # every type gets a few products, the rest are spread by type popularity
        chosen = []
        for t, idxs in by_type.items():
            chosen += list(rng.choice(idxs, size=min(P.MIN_PRODUCTS_PER_TYPE, len(idxs)), replace=False))
        taken = set(chosen)
        remaining = [i for i in range(len(combos)) if i not in taken]
        w = np.array([cd["types"][combos[i][0]]["weight"] / len(by_type[combos[i][0]]) for i in remaining])
        extra = cd["n_products"] - len(chosen)
        chosen += list(rng.choice(remaining, size=extra, replace=False, p=w / w.sum()))

        for i in chosen:
            tname, a, fabric = combos[i]
            td = cd["types"][tname]
            attrs = cd.get("type_attributes", {}).get(tname, cd["attributes"])
            colour = next((a[k] for k in a if k in COLOUR_KEYS), "")
            fit = next((a[k] for k in a if k in FIT_KEYS), "")
            pattern = next((a[k] for k in a if k not in COLOUR_KEYS | FIT_KEYS), "")
            attr_weight = float(np.prod([attrs[k][a[k]] for k in a]))

            quality = rng.uniform(0, 1)  # hidden product quality: better products rate higher and sell more
            rating = P.RATING_RANGE[0] + (P.RATING_RANGE[1] - P.RATING_RANGE[0]) * quality
            popularity = rng.uniform(*P.PRODUCT_POPULARITY) * (0.85 + 0.30 * quality)
            launch = 0 if rng.random() > P.NEW_PRODUCT_SHARE else int(rng.integers(4, P.N_MONTHS - 3))
            name_parts = [colour, "" if pattern == "Solid" else pattern, fit, fabric, tname]

            # list price, and for some products one later price change (cut or rise)
            launch_price = price_ending_99(*td["price"])
            new_price, change_idx = launch_price, -1
            lo, hi = max(launch + 3, 6), P.N_MONTHS - 2
            if rng.random() < P.PRICE_CHANGE_SHARE and lo < hi:
                change_idx = int(rng.integers(lo, hi))
                size = rng.uniform(*P.PRICE_CHANGE_SIZE) * rng.choice([-1, 1])
                new_price = int(round(launch_price * (1 + size) / 100) * 100 - 1)
                if new_price == launch_price:
                    new_price += 100 if size > 0 else -100

            rows.append({
                "category": cat,
                "type": tname,
                "gender": td["gender"],
                "product_name": " ".join(x for x in name_parts if x),
                "colour": colour,
                "pattern": pattern,
                "fit": fit,
                "fabric": fabric,
                "sizes": "|".join(td["sizes"]),
                "base_price": new_price,          # current list price (after any price change)
                "launch_month": str(MONTHS[launch]),
                # hidden generation values (not written to products.csv)
                "_launch_idx": launch,
                "_launch_price": launch_price,
                "_change_idx": change_idx,
                "_weight": td["weight"] * attr_weight * popularity,
                "_base_units": rng.uniform(*cd["base_monthly_units"]),
                "_rating": rating,
                "_size_share": td["sizes"],
            })

    df = pd.DataFrame(rows).sample(frac=1, random_state=P.RANDOM_SEED).reset_index(drop=True)
    df.insert(0, "product_id", [f"P{i + 1:04d}" for i in range(len(df))])
    style_key = df[["category", "type", "pattern", "fit", "fabric"]].astype(str).agg("|".join, axis=1)
    df.insert(1, "style_id", "S" + (style_key.astype("category").cat.codes + 1).astype(str).str.zfill(4))
    return df


# --------------------------------------------------------------------------
# 2. Customers
# --------------------------------------------------------------------------
def build_customers(products):
    n = P.N_CUSTOMERS
    tiers = rng.choice(list(TIER_SHARE), size=n, p=list(TIER_SHARE.values()))
    city_names = np.array(list(CITIES))
    city_tier = np.array([CITIES[c][0] for c in city_names])
    cities = np.array([rng.choice(city_names[city_tier == t]) for t in tiers])

    gender = rng.choice(["Women", "Men"], size=n, p=[0.52, 0.48])
    age = rng.choice(list(AGE_GROUPS), size=n, p=list(AGE_GROUPS.values()))
    budget = rng.choice(list(BUDGETS), size=n, p=[v[1] for v in BUDGETS.values()])
    # 35% of customers exist from the start, the rest sign up over the two years
    signup = np.where(rng.random(n) < 0.35, 0, rng.integers(1, P.N_MONTHS - 2, size=n))
    signup_dates = [(MONTHS[m].start_time + pd.Timedelta(days=int(rng.integers(0, 28)))).date() for m in signup]

    cats = list(P.CATEGORIES)
    all_colours = sorted(set(products["colour"]))
    fav_cats, fav_cols = [], []
    for g in gender:
        allowed = [c for c in cats if not (g == "Men" and c == "Dresses")]
        fav_cats.append("|".join(rng.choice(allowed, size=3, replace=False)))
        fav_cols.append("|".join(rng.choice(all_colours, size=3, replace=False)))

    df = pd.DataFrame({
        "customer_id": [f"C{i + 1:05d}" for i in range(n)],
        "gender": gender,
        "age_group": age,
        "city": cities,
        "city_tier": tiers,
        "region": [CITIES[c][1] for c in cities],
        "signup_date": signup_dates,
        # hidden preferences (not written to customers.csv)
        "_signup_idx": signup,
        "_budget": [BUDGETS[b][0] for b in budget],
        "_activity": np.clip(rng.lognormal(0, 0.8, size=n), 0.1, 4.0),   # some shop much more than others
        "_fav_cats": fav_cats,
        "_fav_cols": fav_cols,
    })
    return df


def affinity_matrix(customers, products):
    """How likely each customer is to pick each product (customers x products)."""
    cg = customers["gender"].to_numpy()[:, None]
    pg = products["gender"].to_numpy()[None, :]
    gender = np.where(pg == "Unisex", 1.0,
                      np.where(pg == cg, 1.0, np.where(pg == "Men", 0.05, 0.08)))  # small share = gifts

    fav_cat = np.array([[c in fc.split("|") for c in products["category"]] for fc in customers["_fav_cats"]])
    fav_col = np.array([[c in fc.split("|") for c in products["colour"]] for fc in customers["_fav_cols"]])

    price_fit = np.exp(-1.2 * np.abs(np.log(products["base_price"].to_numpy()[None, :]
                                            / customers["_budget"].to_numpy()[:, None])))
    is_winter = products["category"].isin(WINTER_CATEGORIES).to_numpy()[None, :]
    climate = np.where(is_winter, customers["region"].map(WINTER_CLIMATE).to_numpy()[:, None], 1.0)

    taste = design_taste(customers, products)
    return (gender * (1 + 2.0 * fav_cat) * (1 + 0.8 * fav_col) * price_fit * climate * taste
            * customers["_activity"].to_numpy()[:, None])


def design_taste(customers, products):
    """Hidden match between each customer's taste and each design's style (see store_params).
    Uses its own random generator, so the sales numbers stay the same as without it."""
    trng = np.random.default_rng(P.RANDOM_SEED + 7)
    styles = sorted(products["style_id"].unique())
    z = trng.normal(size=(len(styles), P.TASTE_DIMENSIONS))
    z /= np.linalg.norm(z, axis=1, keepdims=True)
    style_vec = dict(zip(styles, z))
    zp = np.vstack([style_vec[s] for s in products["style_id"]])        # colour variants share a style
    t = trng.normal(size=(len(customers), P.TASTE_DIMENSIONS))
    t /= np.linalg.norm(t, axis=1, keepdims=True)
    return np.exp(P.TASTE_STRENGTH * (t @ zp.T))


# --------------------------------------------------------------------------
# 3. Monthly demand, stock and sales
# --------------------------------------------------------------------------
def monthly_plan(products):
    """Discount, expected demand, stock and units sold per product per month."""
    n_p, n_m = len(products), P.N_MONTHS
    discount = np.zeros((n_p, n_m))
    expected = np.zeros((n_p, n_m))
    list_price = np.zeros((n_p, n_m), dtype=int)
    for j, pr in products.iterrows():
        cd = P.CATEGORIES[pr["category"]]
        t_season = cd.get("type_seasonality", {}).get(pr["type"], {})
        festive = P.FESTIVE_EXTRA_UPLIFT.get(f"{pr['category']}|{pr['type']}", {})
        for m in range(pr["_launch_idx"], n_m):
            cm = MONTHS[m].month
            event = P.SALE_EVENTS.get(cm)
            if event and rng.random() < 0.85:          # most products join a sale event
                d = rng.uniform(*event[2])
            elif rng.random() < 0.5:
                d = 0.0
            else:
                d = rng.uniform(0.05, P.NORMAL_MONTH_DISCOUNT[1])
            d = round(d * 20) / 20                      # round to 5%
            discount[j, m] = d
            changed = pr["_change_idx"] >= 0 and m >= pr["_change_idx"]
            list_price[j, m] = pr["base_price"] if changed else pr["_launch_price"]
            expected[j, m] = (pr["_base_units"] * pr["_weight"]
                              * cd["seasonality"][cm] * t_season.get(cm, 1.0)
                              * (event[1] if event else 1.0) * festive.get(cm, 1.0)
                              * (1 + P.YEARLY_GROWTH) ** (m / 12)
                              * (0.6 if m == pr["_launch_idx"] and m > 0 else 1.0)   # slow first month
                              * (1 - d) ** (-P.ELASTICITY)
                              * (list_price[j, m] / pr["_launch_price"]) ** (-P.ELASTICITY))  # price change

    noise = rng.lognormal(-P.MONTHLY_NOISE_SD ** 2 / 2, P.MONTHLY_NOISE_SD, size=expected.shape)
    demand = rng.poisson(expected * noise)

    # Store manager stocks 0-50% above expected demand; sometimes supply fails
    opening = np.zeros_like(demand)
    restock = np.zeros_like(demand)
    sold = np.zeros_like(demand)
    stockout = np.zeros_like(demand, dtype=bool)
    for j in range(n_p):
        closing = 0
        for m in range(products.at[j, "_launch_idx"], n_m):
            target = int(round(expected[j, m] * rng.uniform(1.0, 1.5))) + 3
            if rng.random() < P.STOCKOUT_PROB:
                target = int(round(target * rng.uniform(0.4, 0.8)))
            opening[j, m] = max(closing, target)
            restock[j, m] = opening[j, m] - closing
            sold[j, m] = min(demand[j, m], opening[j, m])
            stockout[j, m] = demand[j, m] > opening[j, m]
            closing = opening[j, m] - sold[j, m]
    return discount, list_price, expected, demand, opening, restock, sold, stockout


# --------------------------------------------------------------------------
# 4. Events: orders, likes, cart adds
# --------------------------------------------------------------------------
def random_dates(m, k):
    start = MONTHS[m].start_time
    return start + pd.to_timedelta(rng.integers(0, MONTHS[m].days_in_month, size=k), unit="D")


def build_events(products, customers, aff, discount, list_price, expected, sold):
    signup = customers["_signup_idx"].to_numpy()
    cust_ids = customers["customer_id"].to_numpy()
    orders, likes, carts = [], [], []

    for j, pr in products.iterrows():
        sizes = list(pr["_size_share"])
        share = rng.dirichlet(np.array(list(pr["_size_share"].values())) * 150)  # small per-product variation
        free = sizes == ["Free Size"]
        ret_rate = P.RETURN_RATE_FREE_SIZE if free else P.RETURN_RATE_WITH_SIZE_GUIDE

        for m in range(pr["_launch_idx"], P.N_MONTHS):
            p = aff[:, j] * (signup <= m)
            p = p / p.sum()
            nxt = expected[j, m + 1] if m + 1 < P.N_MONTHS else expected[j, m]

            n = int(sold[j, m])
            if n:
                cust = rng.choice(len(p), size=n, p=p)
                returned = rng.random(n) < ret_rate
                rated = rng.random(n) < P.SHARE_WHO_RATE
                rating = np.clip(np.round(rng.normal(pr["_rating"], 0.7, size=n) - returned * 1.0), 1, 5)
                orders.append(pd.DataFrame({
                    "order_date": random_dates(m, n),
                    "customer_id": cust_ids[cust],
                    "product_id": pr["product_id"],
                    "size": rng.choice(sizes, size=n, p=share),
                    "unit_price": list_price[j, m],
                    "discount_pct": discount[j, m],
                    "returned": returned.astype(int),
                    "rating": np.where(rated, rating, np.nan),
                }))

            # likes: half follow this month's sales, half lead next month's
            k = rng.poisson((0.5 * sold[j, m] + 0.5 * nxt) * rng.uniform(*P.LIKES_PER_SALE))
            if k:
                likes.append(pd.DataFrame({
                    "customer_id": cust_ids[rng.choice(len(p), size=k, p=p)],
                    "product_id": pr["product_id"],
                    "liked_at": random_dates(m, k),
                }))
            # cart adds: mostly this month's buyers and browsers, some lead next month
            k = rng.poisson((0.7 * sold[j, m] + 0.3 * nxt) * rng.uniform(*P.CART_ADDS_PER_SALE))
            if k:
                carts.append(pd.DataFrame({
                    "customer_id": cust_ids[rng.choice(len(p), size=k, p=p)],
                    "product_id": pr["product_id"],
                    "size": rng.choice(sizes, size=k, p=share),
                    "added_at": random_dates(m, k),
                }))

    # order lines: same customer + day + product + size merge into one line with quantity
    o = pd.concat(orders, ignore_index=True)
    # group a customer's items in the same month into a few shopping trips (multi-item orders)
    cm = o["customer_id"] + "|" + o["order_date"].dt.to_period("M").astype(str)
    g = pd.factorize(cm)[0]
    n_items = np.bincount(g)
    trips = np.maximum(1, rng.binomial(n_items, 0.6))[g]
    trip = (rng.random(len(o)) * trips).astype(int)
    o["order_date"] = o.groupby([g, trip])["order_date"].transform("min")
    o = (o.groupby(["customer_id", "order_date", "product_id", "size"], as_index=False)
          .agg(quantity=("returned", "size"), unit_price=("unit_price", "first"),
               discount_pct=("discount_pct", "first"), returned=("returned", "max"),
               rating=("rating", "first")))
    o["price_paid"] = (o["unit_price"] * (1 - o["discount_pct"])).round().astype(int)
    o = o.sort_values(["order_date", "customer_id"]).reset_index(drop=True)
    order_no = pd.factorize(o["customer_id"] + "|" + o["order_date"].astype(str))[0] + 1   # numbered by date
    o.insert(0, "order_id", "O" + pd.Series(order_no).astype(str).str.zfill(7))
    o.insert(1, "order_item_id", [f"OI{i + 1:07d}" for i in range(len(o))])
    o = o[["order_id", "order_item_id", "order_date", "customer_id", "product_id", "size", "quantity",
           "unit_price", "discount_pct", "price_paid", "returned", "rating"]]

    lk = (pd.concat(likes, ignore_index=True).sort_values("liked_at")
            .drop_duplicates(["customer_id", "product_id"]).reset_index(drop=True))   # a like is one per pair
    ca = pd.concat(carts, ignore_index=True).sort_values("added_at").reset_index(drop=True)
    return o, lk, ca


# --------------------------------------------------------------------------
def main():
    t0 = time.time()
    products = build_products()
    customers = build_customers(products)
    aff = affinity_matrix(customers, products)
    discount, list_price, expected, demand, opening, restock, sold, stockout = monthly_plan(products)
    orders, likes, carts = build_events(products, customers, aff, discount, list_price, expected, sold)

    inv_rows, price_rows, truth_rows = [], [], []
    for j, pid in enumerate(products["product_id"]):
        for m in range(products.at[j, "_launch_idx"], P.N_MONTHS):
            inv_rows.append((pid, str(MONTHS[m]), int(opening[j, m]), int(restock[j, m]),
                             int(opening[j, m] - sold[j, m]), int(stockout[j, m])))
            price_rows.append((pid, str(MONTHS[m]), int(list_price[j, m]), discount[j, m]))
            truth_rows.append((pid, str(MONTHS[m]), round(float(expected[j, m]), 3), int(demand[j, m])))
    inventory = pd.DataFrame(inv_rows, columns=["product_id", "month", "opening_stock", "restocked_units",
                                                "closing_stock", "stockout"])

    products.loc[:, ~products.columns.str.startswith("_")].to_csv(OUT / "products.csv", index=False)
    customers.loc[:, ~customers.columns.str.startswith("_")].to_csv(OUT / "customers.csv", index=False)
    orders.to_csv(OUT / "orders.csv", index=False, date_format="%Y-%m-%d")
    likes.to_csv(OUT / "likes.csv", index=False, date_format="%Y-%m-%d")
    carts.to_csv(OUT / "cart_adds.csv", index=False, date_format="%Y-%m-%d")
    pricing = pd.DataFrame(price_rows, columns=["product_id", "month", "list_price", "discount_pct"])
    inventory.to_csv(OUT / "inventory.csv", index=False)
    pricing.to_csv(OUT / "pricing.csv", index=False)

    # Hidden "ground truth", used ONLY to evaluate the models (never as a feature):
    #   expected_demand = the true average demand the generator used (no random noise)
    #   true_demand     = demand including noise, BEFORE stock limits (sales = min(true_demand, stock))
    # A real store never knows these; we can, because we generated the data.
    truth_dir = ROOT / "data" / "evaluation_only"
    truth_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(truth_rows, columns=["product_id", "month", "expected_demand", "true_demand"]).to_csv(
        truth_dir / "true_demand.csv", index=False)
    # true customer x product purchase affinity (rows = customers.csv order, columns = products.csv order),
    # used only to measure the best possible recommendation score
    np.save(truth_dir / "true_affinity.npy", aff.astype(np.float32))

    print(f"Done in {time.time() - t0:.0f}s -> {OUT}")
    for name, df in [("products", products), ("customers", customers), ("orders", orders),
                     ("likes", likes), ("cart_adds", carts), ("inventory", inventory),
                     ("pricing", pricing)]:
        print(f"  {name:10s} {len(df):>8,} rows")
    print(f"  units sold {int(orders['quantity'].sum()):,} | orders {orders['order_id'].nunique():,} "
          f"| stockout months {inventory['stockout'].mean():.1%}")


if __name__ == "__main__":
    main()
