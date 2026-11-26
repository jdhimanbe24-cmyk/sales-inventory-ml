"""
rec_lib.py
Recommendation model code, shared by train_recommender.py and (later) the ML service.

How a recommendation score is built for customer C and product P
-----------------------------------------------------------------
1. Signals. Every buy, cart add and like is an interaction, weighted by strength
   (buy 3, cart add 2, like 1) and by how recent it is (weight halves every HALF_LIFE_DAYS).

2. Lift. Raw counts mostly say "popular products get lots of interactions". What matters is
   how much MORE customer C interacts with P than an average customer would:
       lift = (C's interactions with P + a) / (expected for C and P + a)
   expected = C's total activity x P's share of all interactions. We work with log(lift):
   above 0 = C likes P more than average, below 0 = less.

3. Preference of C for P (0..1, from two methods):
   cf       item-based collaborative filtering: products whose lift pattern across customers
            resembles the products C over-likes ("customers like you also chose")
   content  content matching: P's attributes (category, type, gender, colour, colour family,
            pattern, fabric, price band) compared with the attributes C over-likes
   preference = (cf + w_content x content) / (1 + w_content)

4. Score = exp(sharpness x preference)       how much C would like P
         x (popular_now + eps)               what is selling now among C's gender (season!)
         x (price_fit + 0.05) ^ w_price      close to C's average spend
         x (rating + 0.5) ^ w_rating         well-rated products
         x 0.2 if P is for the other gender  (still allows gifts)
   Already bought or not-yet-launched products are never recommended.
   New customers have no history -> preference is 0 -> they get the popular-items fallback.
"""
import numpy as np
import pandas as pd

SIGNAL_WEIGHTS = {"buy": 3.0, "cart": 2.0, "like": 1.0}
HALF_LIFE_DAYS = 120
LIFT_SMOOTHING = 0.5
POPULAR_WINDOW_DAYS = 30
GENDER_MISMATCH = 0.2
PARAMS = ["w_content", "sharpness", "eps", "w_price", "w_rating"]
CONTENT_COLS = ["category", "type", "gender", "colour", "colour_family", "pattern", "fabric", "price_band"]
SIZE_SYSTEMS = {
    "letter": ["XS", "S", "M", "L", "XL", "XXL"],
    "waist": ["26", "28", "30", "32", "34", "36", "38"],
    "shoe": ["5", "6", "7", "8", "9", "10", "11"],
}


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
def load_events(raw_dir):
    """All interactions as one table: customer_id, product_id, date, signal."""
    o = pd.read_csv(raw_dir / "orders.csv", usecols=["customer_id", "product_id", "order_date"],
                    parse_dates=["order_date"]).rename(columns={"order_date": "date"})
    c = pd.read_csv(raw_dir / "cart_adds.csv", usecols=["customer_id", "product_id", "added_at"],
                    parse_dates=["added_at"]).rename(columns={"added_at": "date"})
    lk = pd.read_csv(raw_dir / "likes.csv", usecols=["customer_id", "product_id", "liked_at"],
                     parse_dates=["liked_at"]).rename(columns={"liked_at": "date"})
    o["signal"], c["signal"], lk["signal"] = "buy", "cart", "like"
    return pd.concat([o, c, lk], ignore_index=True)


def price_bands(prices):
    """Five price bands by price quintile."""
    return pd.qcut(prices, 5, labels=["Budget", "Value", "Mid", "Premium", "Luxury"]).astype(str)


# --------------------------------------------------------------------------
# Model parts
# --------------------------------------------------------------------------
def interaction_matrix(events, cutoff, cust_index, item_index):
    """customers x products: weighted, time-decayed interaction strength before cutoff."""
    ev = events[events["date"] < cutoff]
    age = (cutoff - ev["date"]).dt.days.to_numpy()
    w = ev["signal"].map(SIGNAL_WEIGHTS).to_numpy() * 0.5 ** (age / HALF_LIFE_DAYS)
    ci = ev["customer_id"].map(cust_index).to_numpy()
    ii = ev["product_id"].map(item_index).to_numpy()
    W = np.zeros((len(cust_index), len(item_index)), dtype=np.float32)
    np.add.at(W, (ci, ii), w.astype(np.float32))
    return W


def log_lift(W):
    """log( (observed + a) / (expected + a) ); expected = customer activity x product share."""
    total = W.sum()
    E = W.sum(axis=1, keepdims=True) * W.sum(axis=0, keepdims=True) / max(total, 1e-9)
    return np.log((W + LIFT_SMOOTHING) / (E + LIFT_SMOOTHING)).astype(np.float32)


def item_similarity(L):
    """Similarity between products = correlation of their lift across customers (positive part)."""
    X = L - L.mean(axis=0, keepdims=True)
    X = X / (np.linalg.norm(X, axis=0, keepdims=True) + 1e-9)
    S = (X.T @ X).astype(np.float32)
    np.fill_diagonal(S, 0)
    return np.clip(S, 0, None)


def item_features(items):
    """One-hot attribute matrix (products x attribute values), each row length-normalised."""
    F = pd.get_dummies(items[CONTENT_COLS].astype(str), prefix=CONTENT_COLS).to_numpy(dtype=np.float32)
    return F / (np.linalg.norm(F, axis=1, keepdims=True) + 1e-9)


def scale_rows(M):
    """Min-max scale each customer's scores to 0..1 (a customer with no signal gets all 0)."""
    lo = M.min(axis=1, keepdims=True)
    rng = M.max(axis=1, keepdims=True) - lo
    return np.where(rng > 1e-9, (M - lo) / np.where(rng > 1e-9, rng, 1), 0).astype(np.float32)


def cf_scores(L_rows, S):
    return scale_rows((L_rows @ S) / (S.sum(axis=0, keepdims=True) + 1e-9))


def content_scores(L_rows, F):
    return scale_rows((L_rows @ F) @ F.T)


def popularity(events, customers, cutoff, item_index):
    """Purchases in the last POPULAR_WINDOW_DAYS before cutoff, per customer gender, scaled 0..1."""
    start = cutoff - pd.Timedelta(days=POPULAR_WINDOW_DAYS)
    b = events[(events["signal"] == "buy") & (events["date"] >= start) & (events["date"] < cutoff)]
    b = b.merge(customers[["customer_id", "gender"]], on="customer_id")
    pop = {}
    for g in ["Men", "Women"]:
        counts = b[b["gender"] == g]["product_id"].value_counts()
        v = np.zeros(len(item_index), dtype=np.float32)
        for pid, n in counts.items():
            if pid in item_index:
                v[item_index[pid]] = n
        pop[g] = v / v.max() if v.max() > 0 else v
    return pop


def customer_profiles(orders, events, customers, items, cutoff):
    """Favourite category, average spend, usual sizes and history size per customer (before cutoff)."""
    o = orders[orders["order_date"] < cutoff].merge(items[["product_id", "category"]], on="product_id")
    prof = customers[["customer_id", "gender"]].copy().set_index("customer_id")
    prof["avg_spend"] = o.groupby("customer_id")["price_paid"].mean().round(0)
    ev = events[events["date"] < cutoff].merge(items[["product_id", "category"]], on="product_id")
    ev["w"] = ev["signal"].map(SIGNAL_WEIGHTS)
    fav = ev.groupby(["customer_id", "category"])["w"].sum().reset_index()
    fav = fav.sort_values("w", ascending=False).drop_duplicates("customer_id").set_index("customer_id")
    prof["favourite_category"] = fav["category"]
    for name, sizes in SIZE_SYSTEMS.items():
        s = o[o["size"].astype(str).isin(sizes)]
        prof[f"usual_size_{name}"] = s.groupby("customer_id")["size"].agg(lambda x: x.astype(str).mode().iloc[0])
    prof["n_interactions"] = ev.groupby("customer_id").size()
    prof["n_interactions"] = prof["n_interactions"].fillna(0).astype(int)
    return prof.reset_index()


def price_fit(avg_spend, prices):
    """1 when the product costs what the customer usually spends, lower the further away."""
    a = np.asarray(avg_spend, float)[:, None]
    p = np.asarray(prices, float)[None, :]
    fit = np.exp(-1.2 * np.abs(np.log(p / np.where(np.isnan(a), 1, a))))
    return np.where(np.isnan(a), 1.0, fit).astype(np.float32)   # unknown spend -> neutral


def gender_multiplier(cust_gender, item_gender):
    cg = np.asarray(cust_gender)[:, None]
    ig = np.asarray(item_gender)[None, :]
    return np.where((ig == "Unisex") | (ig == cg), 1.0, GENDER_MISMATCH).astype(np.float32)


def build_parts(model, rows):
    """Score parts (customers in `rows` x products), each 0..1."""
    L = model["L"][rows]
    return {
        "cf": cf_scores(L, model["S"]),
        "content": content_scores(L, model["F"]),
        "popular": np.vstack([model["pop"].get(g, model["pop"]["Women"]) for g in model["cust_gender"][rows]]),
        "price": price_fit(model["avg_spend"][rows], model["prices"]),
        "rating": np.broadcast_to(model["rating"], (len(rows), len(model["rating"]))),
        "gender": gender_multiplier(model["cust_gender"][rows], model["item_gender"]),
        "blocked": model["bought"][rows] | ~model["launched"][None, :],
    }


def combine(parts, p, use=("cf", "content", "popular", "price", "rating")):
    """Final score from the parts and the tuned parameters p (see module docstring).
    `use` lets the evaluation switch parts off to show what each one adds."""
    pref = np.zeros_like(parts["cf"])
    wc = p["w_content"] if "content" in use else 0.0
    if "cf" in use:
        pref = pref + parts["cf"]
    if "content" in use:
        pref = pref + wc * parts["content"]
    denom = (1.0 if "cf" in use else 0.0) + wc
    pref = pref / denom if denom > 0 else pref
    score = np.exp(p["sharpness"] * pref) if ("cf" in use or "content" in use) else np.ones_like(pref)
    if "popular" in use:
        score = score * (parts["popular"] + p["eps"])
    if "price" in use:
        score = score * (parts["price"] + 0.05) ** p["w_price"]
    if "rating" in use:
        score = score * (parts["rating"] + 0.5) ** p["w_rating"]
    score = score * parts["gender"]
    return np.where(parts["blocked"], -np.inf, score)


def top_k(score, k):
    idx = np.argpartition(-score, k, axis=1)[:, :k]
    order = np.argsort(-np.take_along_axis(score, idx, axis=1), axis=1)
    return np.take_along_axis(idx, order, axis=1)


# --------------------------------------------------------------------------
# Building a model at a point in time
# --------------------------------------------------------------------------
def fit(events, orders, customers, items, cutoff, params=None):
    """Everything needed to recommend at `cutoff`, using only data before it."""
    cust_ids = customers["customer_id"].to_numpy()
    item_ids = items["product_id"].to_numpy()
    cust_index = {c: i for i, c in enumerate(cust_ids)}
    item_index = {p: i for i, p in enumerate(item_ids)}

    W = interaction_matrix(events, cutoff, cust_index, item_index)
    L = log_lift(W)
    prof = customer_profiles(orders, events, customers, items, cutoff).set_index("customer_id").loc[cust_ids]

    past = orders[orders["order_date"] < cutoff]
    rating = past.groupby("product_id")["rating"].mean().reindex(item_ids)
    rating = ((rating.fillna(rating.mean()) - 1) / 4).clip(0, 1).to_numpy(dtype=np.float32)

    bought = np.zeros((len(cust_ids), len(item_ids)), dtype=bool)
    bought[past["customer_id"].map(cust_index).to_numpy(), past["product_id"].map(item_index).to_numpy()] = True
    launched = np.asarray(pd.PeriodIndex(items["launch_month"], freq="M").start_time < cutoff)

    return {
        "cutoff": cutoff, "cust_ids": cust_ids, "item_ids": item_ids,
        "cust_index": cust_index, "item_index": item_index,
        "W": W, "L": L, "S": item_similarity(L), "F": item_features(items),
        "pop": popularity(events, customers, cutoff, item_index),
        "rating": rating, "prices": items["base_price"].to_numpy(float),
        "avg_spend": prof["avg_spend"].to_numpy(float),
        "cust_gender": prof["gender"].to_numpy(), "item_gender": items["gender"].to_numpy(),
        "bought": bought, "launched": launched, "profiles": prof.reset_index(), "params": params,
    }


def recommend(model, rows, params, k=10):
    """Top-k product indexes for the customer rows, plus the score and parts (for explanations)."""
    parts = build_parts(model, rows)
    score = combine(parts, params)
    return top_k(score, k), score, parts
