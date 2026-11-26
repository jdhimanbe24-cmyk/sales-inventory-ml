"""
ml_service/app.py
The Python ML service: a small REST API that the Spring Boot web app calls for forecasts and
recommendations. Uses only Python's standard library for the web part (no Flask/FastAPI needed).

Start it from the project folder:
    python ml_service/app.py                 # http://127.0.0.1:8000
    python ml_service/app.py --port 8090     # another port

Endpoints (all GET return JSON; see ml_service/README.md for examples)
    GET  /health
    GET  /forecast/{product_id}                       next-month forecast, sizes, order, alert, history
    GET  /forecast/{product_id}/whatif?discount=0.3&price=599
                                                      re-forecast with another discount / price
                                                      (needs scikit-learn + xgboost, like training)
    GET  /forecasts?category=Swimwear&alert=rising    all forecasts, optional filters (dashboard)
    GET  /recommendations/{customer_id}?k=10          personalised products with reasons
    GET  /recommendations/new?gender=Women&k=10       for a brand-new customer (popular fallback)
    GET  /similar/{product_id}?k=10                   "you may also like" for a product page
    GET  /popular?gender=Men&k=20                     popular now
    GET  /customers/{customer_id}/profile             favourite category, average spend, usual sizes
    POST /reload                                      reload model files after the monthly retrain

What it reads (produced by the training scripts)
    models/recommendation/recommender.pkl, models/forecasting/forecaster.joblib (what-if only),
    reports/forecasting/forecast_next_month.csv + forecast_by_size.csv,
    data/processed/product_month.csv + predict.csv, data/raw/products.csv
"""
import argparse
import gzip
import json
import pickle
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "recommendation"))
sys.path.insert(0, str(ROOT / "src" / "forecasting"))
import rec_lib as rl  # noqa: E402

FILES = {
    "products": ROOT / "data" / "raw" / "products.csv",
    "forecast": ROOT / "reports" / "forecasting" / "forecast_next_month.csv",
    "forecast_size": ROOT / "reports" / "forecasting" / "forecast_by_size.csv",
    "history": ROOT / "data" / "processed" / "product_month.csv",
    "predict": ROOT / "data" / "processed" / "predict.csv",
    "recommender": ROOT / "models" / "recommendation" / "recommender.pkl",
    "forecaster": ROOT / "models" / "forecasting" / "forecaster.joblib",
}
HISTORY_MONTHS = 12


class NotFound(Exception):
    pass


class BadRequest(Exception):
    pass


# --------------------------------------------------------------------------
# The ML state: everything loaded once at start (and again on /reload)
# --------------------------------------------------------------------------
class ML:
    def __init__(self):
        self.lock = threading.Lock()
        self._forecaster = None          # loaded only when a what-if is first asked for
        self.load()

    def load(self):
        t = time.time()
        products = pd.read_csv(FILES["products"])
        self.products = products.set_index("product_id")
        self.forecast = pd.read_csv(FILES["forecast"]).set_index("product_id")
        self.forecast_size = pd.read_csv(FILES["forecast_size"])
        hist = pd.read_csv(FILES["history"], usecols=["product_id", "month", "units", "target_month_label",
                                                      "target_units", "split"])
        self.history = hist
        self.predict = pd.read_csv(FILES["predict"]).set_index("product_id")
        with gzip.open(FILES["recommender"], "rb") as f:
            m = pickle.load(f)
        bought = np.zeros((len(m["cust_ids"]), len(m["item_ids"])), dtype=bool)
        bought[m["bought_pairs"][:, 0], m["bought_pairs"][:, 1]] = True
        m["bought"] = bought
        m["W"] = m["W"].astype(np.float32)
        self.rec = m
        self.item_name = products.set_index("product_id").loc[m["item_ids"], "product_name"].to_numpy()
        self.item_cat = products.set_index("product_id").loc[m["item_ids"], "category"].to_numpy()
        content_sim = m["F"] @ m["F"].T
        np.fill_diagonal(content_sim, 0)
        cf_sim = m["S"] / (m["S"].max(axis=1, keepdims=True) + 1e-9)
        sim = 0.7 * cf_sim + 0.3 * content_sim
        sim[:, ~m["launched"]] = -1
        self.similar = sim
        self._forecaster = None
        self.loaded_at = time.strftime("%Y-%m-%d %H:%M:%S")
        print(f"Loaded models and data in {time.time() - t:.1f}s")

    # ---------------- helpers ----------------
    def product_info(self, pid):
        if pid not in self.products.index:
            raise NotFound(f"unknown product_id {pid}")
        p = self.products.loc[pid]
        return {"product_id": pid, "product_name": p["product_name"], "category": p["category"],
                "type": p["type"], "gender": p["gender"], "colour": p["colour"],
                "price": int(p["base_price"]), "sizes": str(p["sizes"]).split("|")}

    @staticmethod
    def clean(v):
        if isinstance(v, (np.integer,)):
            return int(v)
        if isinstance(v, (np.floating, float)):
            return None if np.isnan(v) else round(float(v), 2)
        return v

    # ---------------- forecasts ----------------
    def forecast_for(self, pid):
        info = self.product_info(pid)
        if pid not in self.forecast.index:
            raise NotFound(f"no forecast for {pid}")
        f = self.forecast.loc[pid]
        sizes = self.forecast_size[self.forecast_size["product_id"] == pid]
        h = self.history[self.history["product_id"] == pid].sort_values("month").tail(HISTORY_MONTHS)
        return {
            **info,
            "forecast_month": f["forecast_month"],
            "units_this_month": self.clean(f["units_this_month"]),
            "forecast_units": self.clean(f["forecast_units"]),
            "demand_change_pct": self.clean(f["demand_change"] * 100),
            "safety_stock": self.clean(f["safety_stock"]),
            "stock_now": self.clean(f["stock_now"]),
            "units_to_order": self.clean(f["units_to_order"]),
            "alert": f["alert"],
            "by_size": [{"size": str(r.size), "share": self.clean(r.share), "forecast_units": self.clean(r.forecast_units),
                         "units_to_order": self.clean(r.units_to_order)} for r in sizes.itertuples()],
            "history": [{"month": r.month, "units": self.clean(r.units)} for r in h.itertuples()],
        }

    def forecasts(self, category=None, alert=None):
        f = self.forecast.reset_index()
        if category:
            f = f[f["category"].str.lower() == category.lower()]
        if alert:
            f = f[f["alert"].str.lower().str.contains(alert.lower())]
        f = f.sort_values("forecast_units", ascending=False)
        return {"count": len(f), "forecasts": [{k: self.clean(v) for k, v in r.items()}
                                                for r in f.to_dict(orient="records")]}

    def forecaster(self):
        if self._forecaster is None:
            try:
                import joblib
                import forecast_lib  # noqa: F401  (needed to unpickle)
                self._forecaster = joblib.load(FILES["forecaster"])
            except ImportError as e:
                raise RuntimeError(f"what-if needs the training packages (pip install -r requirements.txt): {e}")
        return self._forecaster

    def whatif(self, pid, discount=None, price=None):
        info = self.product_info(pid)
        if pid not in self.predict.index:
            raise NotFound(f"no forecast input for {pid}")
        fc = self.forecaster()           # raises a clear 503 if the training packages are missing
        import forecast_lib as fl
        row = self.predict.loc[[pid]].copy()
        if discount is not None:
            if not 0 <= discount < 0.95:
                raise BadRequest("discount must be between 0 and 0.95 (e.g. 0.3 for 30%)")
            row["next_discount_pct"] = discount
        if price is not None:
            if price <= 0:
                raise BadRequest("price must be positive")
            row["next_list_price"] = price
        # recompute every feature that depends on next month's price
        row["next_effective_price"] = row["next_list_price"] * (1 - row["next_discount_pct"])
        row["next_price_change"] = row["next_list_price"] / row["list_price"] - 1
        row["price_ratio_next"] = row["next_effective_price"] / row["effective_price"].replace(0, np.nan)
        row["price_ratio_next"] = row["price_ratio_next"].fillna(1)
        row["demand_price_factor"] = 1 / row["price_ratio_next"]
        row["seasonal_x_price"] = row["seasonal_forecast"] * row["demand_price_factor"]
        row["last_year_x_price"] = row["units_last_year"] * row["demand_price_factor"]
        row = row.reset_index()
        preds = fl.predict_stage(fc["stage"], row)
        units = float(fl.apply_blend(preds, row["category_name"], fc["weights"])[0])
        safety = float(fc["service_z"] * fl.forecast_sigma([units], fc["error_model"])[0])
        stock = float(row["closing_stock"].iloc[0])
        base = self.forecast.loc[pid]
        return {
            **info,
            "forecast_month": row["target_month_label"].iloc[0],
            "planned_discount": round(float(row["next_discount_pct"].iloc[0]), 3),
            "planned_price": round(float(row["next_list_price"].iloc[0]), 2),
            "forecast_units": round(units, 1),
            "baseline_forecast_units": self.clean(base["forecast_units"]),
            "change_vs_baseline_pct": round((units / max(float(base["forecast_units"]), 1e-9) - 1) * 100, 1),
            "units_to_order": int(np.ceil(max(units + safety - stock, 0))),
            "expected_revenue": round(units * float(row["next_effective_price"].iloc[0]), 0),
        }

    # ---------------- recommendations ----------------
    def recommendations(self, cid, k=10):
        m = self.rec
        if cid not in m["cust_index"]:
            raise NotFound(f"unknown customer_id {cid} (use /recommendations/new?gender=... for new customers)")
        row = np.array([m["cust_index"][cid]])
        top, score, parts = rl.recommend(m, row, m["params"], k)
        top = top[0]
        n_int = int(m["profiles"].iloc[row[0]]["n_interactions"])
        strength = np.log1p(m["W"][row[0]])
        out = []
        for rank, it in enumerate(top):
            cf, ct = float(parts["cf"][0, it]), float(parts["content"][0, it])
            if n_int == 0:
                reason = "Trending now"
            elif cf >= 0.6:
                reason = "Similar to " + self.item_name[int(np.argmax(strength * m["S"][:, it]))]
            elif ct >= 0.6:
                reason = f"Matches your style ({self.item_cat[it]})"
            else:
                reason = "Trending now"
            out.append({"rank": rank + 1, **self.product_info(m["item_ids"][it]), "reason": reason})
        return {"customer_id": cid, "recommendations": out}

    def recommendations_new(self, gender, k=10):
        return {"customer_id": None, "gender": gender, "note": "new customer: popular-items fallback",
                "recommendations": [dict(p, reason="Trending now") for p in self.popular(gender, k)["products"]]}

    def popular(self, gender, k=20):
        m = self.rec
        if gender not in m["pop"]:
            raise BadRequest("gender must be Men or Women")
        v = np.where(m["launched"], m["pop"][gender], -1)
        return {"gender": gender, "products": [{"rank": i + 1, **self.product_info(m["item_ids"][j]),
                                                "popularity": round(float(v[j]), 3)}
                                               for i, j in enumerate(np.argsort(-v)[:k])]}

    def similar_to(self, pid, k=10):
        m = self.rec
        if pid not in m["item_index"]:
            raise NotFound(f"unknown product_id {pid}")
        s = self.similar[m["item_index"][pid]]
        return {"product_id": pid, "similar": [{"rank": i + 1, **self.product_info(m["item_ids"][j]),
                                                "similarity": round(float(s[j]), 3)}
                                               for i, j in enumerate(np.argsort(-s)[:k])]}

    def profile(self, cid):
        m = self.rec
        if cid not in m["cust_index"]:
            raise NotFound(f"unknown customer_id {cid}")
        p = m["profiles"].iloc[m["cust_index"][cid]]
        return {k: self.clean(v) if not isinstance(v, str) else v for k, v in p.to_dict().items()}


# --------------------------------------------------------------------------
# HTTP layer
# --------------------------------------------------------------------------
def make_handler(ml):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body):
            data = json.dumps(body, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _route(self, method):
            url = urlparse(self.path)
            parts = [p for p in url.path.split("/") if p]
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            k = int(q.get("k", 10))
            if not 1 <= k <= 100:
                raise BadRequest("k must be between 1 and 100")
            if method == "POST":
                if parts == ["reload"]:
                    with ml.lock:
                        ml.load()
                    return {"status": "reloaded", "loaded_at": ml.loaded_at}
                raise NotFound("unknown endpoint")
            if parts == ["health"]:
                return {"status": "ok", "loaded_at": ml.loaded_at, "products": len(ml.products),
                        "customers": len(ml.rec["cust_ids"]), "forecast_month": ml.forecast["forecast_month"].iloc[0]}
            if len(parts) == 2 and parts[0] == "forecast":
                return ml.forecast_for(parts[1])
            if len(parts) == 3 and parts[0] == "forecast" and parts[2] == "whatif":
                d = float(q["discount"]) if "discount" in q else None
                p = float(q["price"]) if "price" in q else None
                if d is None and p is None:
                    raise BadRequest("give discount=0.3 and/or price=599")
                return ml.whatif(parts[1], d, p)
            if parts == ["forecasts"]:
                return ml.forecasts(q.get("category"), q.get("alert"))
            if parts == ["recommendations", "new"]:
                return ml.recommendations_new(q.get("gender", "Women"), k)
            if len(parts) == 2 and parts[0] == "recommendations":
                return ml.recommendations(parts[1], k)
            if len(parts) == 2 and parts[0] == "similar":
                return ml.similar_to(parts[1], k)
            if parts == ["popular"]:
                return ml.popular(q.get("gender", "Women"), int(q.get("k", 20)))
            if len(parts) == 3 and parts[0] == "customers" and parts[2] == "profile":
                return ml.profile(parts[1])
            raise NotFound("unknown endpoint - see ml_service/README.md")

        def _handle(self, method):
            try:
                self._send(200, self._route(method))
            except NotFound as e:
                self._send(404, {"error": str(e)})
            except (BadRequest, ValueError) as e:
                self._send(400, {"error": str(e)})
            except RuntimeError as e:
                self._send(503, {"error": str(e)})
            except Exception as e:   # keep the service running, report the problem
                self._send(500, {"error": f"{type(e).__name__}: {e}"})

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()

        def log_message(self, fmt, *args):
            print(f"{self.address_string()} - {fmt % args}")

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    ml = ML()
    server = ThreadingHTTPServer((args.host, args.port), make_handler(ml))
    print(f"ML service running on http://{args.host}:{args.port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
