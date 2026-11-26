"""
forecast_lib.py
Model code shared by train_models.py and evaluate_models.py, so both use exactly the
same models.

The forecaster is a BLEND of six models:
    per-category models (one set per category, learn that category's own behaviour)
        linear          Linear Regression (Ridge: linear regression with a small penalty that
                        stops it overfitting the many one-hot columns; inputs standardised)
        random_forest   Random Forest
        xgboost         XGBoost (falls back to scikit-learn's HistGradientBoosting if xgboost
                        is not installed - the same kind of model)
    shared models (one set trained on ALL categories, learn patterns common to every product,
                   e.g. how discounts and likes drive sales, from 8x more data)
        shared_linear, shared_random_forest, shared_xgboost

Each category gets its own blend weights, chosen on a validation period: models with a lower
error get a bigger weight (weight proportional to 1 / MAE).
"""
import re

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

try:
    from xgboost import XGBRegressor
    BOOSTER = "XGBoost"
except ImportError:
    from sklearn.ensemble import HistGradientBoostingRegressor
    BOOSTER = "Gradient Boosting (fallback)"   # xgboost not installed

SEED = 42
BASE = ["linear", "random_forest", "xgboost"]
MEMBERS = BASE + [f"shared_{b}" for b in BASE]
LABELS = {
    "linear": "Linear Regression (Ridge)", "random_forest": "Random Forest", "xgboost": BOOSTER,
    "shared_linear": "Shared Linear", "shared_random_forest": "Shared Random Forest",
    "shared_xgboost": f"Shared {BOOSTER.split(' (')[0]}", "blend": "Blend (weighted)",
    "baseline_seasonal": "Baseline: 3-month avg x season",
    "baseline_last_month": "Baseline: same as this month",
}


def make_models():
    linear = make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-2, 3, 20)))
    forest = RandomForestRegressor(n_estimators=300, min_samples_leaf=3, max_features=0.5,
                                   n_jobs=-1, random_state=SEED)
    if BOOSTER == "XGBoost":
        boost = XGBRegressor(n_estimators=500, learning_rate=0.05, max_depth=4, subsample=0.8,
                             colsample_bytree=0.8, min_child_weight=3, reg_lambda=1.0,
                             objective="reg:squarederror", random_state=SEED, n_jobs=-1)
    else:
        boost = HistGradientBoostingRegressor(max_iter=500, learning_rate=0.05, max_depth=4,
                                              min_samples_leaf=10, l2_regularization=1.0,
                                              random_state=SEED)
    return {"linear": linear, "random_forest": forest, "xgboost": boost}


def usable_columns(df, features):
    """Drop columns that never change in these rows (they carry no information)."""
    return [f for f in features if df[f].nunique() > 1]


def fit_stage(df, features, target):
    """Train the per-category models and the shared models on the rows in df."""
    stage = {"category": {}, "shared": None}
    for cat, part in df.groupby("category_name"):
        cols = usable_columns(part, features)
        models = make_models()
        for m in models.values():
            m.fit(part[cols], part[target])
        stage["category"][cat] = {"cols": cols, "models": models}
    cols = usable_columns(df, features)
    models = make_models()
    for m in models.values():
        m.fit(df[cols], df[target])
    stage["shared"] = {"cols": cols, "models": models}
    return stage


def predict_stage(stage, df):
    """Predictions of all six members for the rows in df (one column per member)."""
    out = pd.DataFrame(index=df.index, columns=MEMBERS, dtype=float)
    for cat, part in df.groupby("category_name"):
        c = stage["category"].get(cat)
        if c is None:
            continue
        for name, m in c["models"].items():
            out.loc[part.index, name] = np.clip(m.predict(part[c["cols"]]), 0, None)
    s = stage["shared"]
    for name, m in s["models"].items():
        out[f"shared_{name}"] = np.clip(m.predict(df[s["cols"]]), 0, None)
    return out


def blend_weights(preds, y, categories):
    """Per-category weights proportional to 1 / MAE on the validation rows."""
    weights = {}
    for cat in categories.unique():
        mask = (categories == cat).to_numpy()
        mae = {k: np.mean(np.abs(y[mask] - preds.loc[mask, k])) for k in MEMBERS}
        inv = {k: 1 / max(v, 1e-9) for k, v in mae.items()}
        total = sum(inv.values())
        weights[cat] = {k: inv[k] / total for k in MEMBERS}
    return weights


def apply_blend(preds, categories, weights):
    w = np.array([[weights[c][k] for k in MEMBERS] for c in categories])
    return np.sum(preds[MEMBERS].to_numpy(dtype=float) * w, axis=1)


def fit_error_model(y, pred):
    """How big forecast errors are for a given forecast size.
    Fits  variance(error) = a * forecast + b * forecast^2  (small sellers vary relatively more,
    big sellers vary roughly in proportion). Used to size safety stock."""
    f = np.clip(np.asarray(pred, float), 0.5, None)
    r2 = (np.asarray(y, float) - f) ** 2
    coef, *_ = np.linalg.lstsq(np.column_stack([f, f ** 2]), r2, rcond=None)
    return {"a": float(max(coef[0], 0.0)), "b": float(max(coef[1], 0.0))}


def forecast_sigma(pred, err):
    f = np.clip(np.asarray(pred, float), 0.5, None)
    return np.sqrt(err["a"] * f + err["b"] * f ** 2)


def stock_target(pred, err, z):
    """Order-up-to level = forecast + z x expected error (textbook safety stock).
    z = 1.65 aims to cover demand in about 95% of cases if errors were normal."""
    return np.asarray(pred, float) + z * forecast_sigma(pred, err)


def seasonal_baseline(df):
    s = df["avg_3m"] * df["season_index_next"] / df["season_index_now"].replace(0, np.nan)
    return s.fillna(df["avg_3m"]).to_numpy()


def metrics(y, p):
    y, p = np.asarray(y, float), np.asarray(p, float)
    err = y - p
    ss_tot = np.sum((y - y.mean()) ** 2)
    return {
        "MAE": float(np.mean(np.abs(err))),
        "RMSE": float(np.sqrt(np.mean(err ** 2))),
        "WAPE": float(np.sum(np.abs(err)) / np.sum(y)) if np.sum(y) > 0 else np.nan,
        "bias": float(np.sum(p - y) / np.sum(y)) if np.sum(y) > 0 else np.nan,   # + = over-forecast
        "R2": float(1 - np.sum(err ** 2) / ss_tot) if ss_tot > 0 else np.nan,
    }


def slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
