"""
validate_data.py
Checks that the generated raw data contains the patterns built into store_params.py.

Run from the project folder (after generate_data.py):
    python src/data_generation/validate_data.py

Output (reports/data_checks/):
    monthly_units_by_category.png   seasonality + sale months per category
    size_share.png                  actual vs target size share (letter sizes)
    discount_effect.png             average units sold by discount band
    summary.txt                     numeric checks with PASS/CHECK labels
"""
import importlib.util
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("store_params", ROOT / "config" / "store_params.py")
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)
RAW = ROOT / "data" / "raw"
OUT = ROOT / "reports" / "data_checks"
OUT.mkdir(parents=True, exist_ok=True)

BLUE, ORANGE = "#2a78d6", "#eb6834"
INK, INK2, GRID, SALE_BG = "#0b0b0b", "#52514e", "#e6e5e0", "#f3f2ee"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.titlecolor": INK,
                     "axes.spines.top": False, "axes.spines.right": False})

products = pd.read_csv(RAW / "products.csv")
orders = pd.read_csv(RAW / "orders.csv", parse_dates=["order_date"])
likes = pd.read_csv(RAW / "likes.csv", parse_dates=["liked_at"])
inventory = pd.read_csv(RAW / "inventory.csv")

orders["month"] = orders["order_date"].dt.to_period("M")
orders = orders.merge(products[["product_id", "category", "type"]], on="product_id")
months = pd.period_range(P.START_MONTH, periods=P.N_MONTHS, freq="M")
lines = []


def check(label, ok, detail):
    lines.append(f"[{'PASS ' if ok else 'CHECK'}] {label}: {detail}")


# ---------------------------------------------------------------- chart 1
cat_month = orders.groupby(["category", "month"])["quantity"].sum().unstack(fill_value=0)
cat_month = cat_month.reindex(columns=months, fill_value=0)
fig, axes = plt.subplots(3, 3, figsize=(12, 8.5), sharex=True)
x = np.arange(len(months))
sale_idx = [i for i, m in enumerate(months) if m.month in P.SALE_EVENTS]
for ax, cat in zip(axes.flat, P.CATEGORIES):
    for i in sale_idx:
        ax.axvspan(i - 0.5, i + 0.5, color=SALE_BG, lw=0)
    ax.plot(x, cat_month.loc[cat].to_numpy(), color=BLUE, lw=2)
    ax.set_title(cat, fontsize=10, loc="left")
    ax.set_ylim(bottom=0)
    ax.grid(axis="y", color=GRID, lw=0.6)
    step = 6 if len(months) > 24 else 3
    ax.set_xticks(x[::step], [m.strftime("%b %y") for m in months[::step]], rotation=0, fontsize=7)
fig.suptitle("Units sold per month by category (shaded = sale-event months)", x=0.01, ha="left",
             fontsize=12, color=INK)
fig.tight_layout()
fig.savefig(OUT / "monthly_units_by_category.png", dpi=150)
plt.close(fig)

# ---------------------------------------------------------------- chart 2
letter = ["XS", "S", "M", "L", "XL", "XXL"]
apparel = orders[orders["size"].isin(letter)]
actual = apparel.groupby("size")["quantity"].sum().reindex(letter)
actual = actual / actual.sum()
target = pd.Series(P.APPAREL_SIZES)
fig, ax = plt.subplots(figsize=(7, 3.6))
xi = np.arange(len(letter))
ax.bar(xi - 0.2, actual.to_numpy() * 100, width=0.38, color=BLUE, label="Generated data")
ax.bar(xi + 0.2, target.reindex(letter).to_numpy() * 100, width=0.38, color=ORANGE,
       label="Target (unisex/men size set)")
ax.set_xticks(xi, letter)
ax.set_ylabel("% of units sold")
ax.grid(axis="y", color=GRID, lw=0.6)
ax.set_axisbelow(True)
ax.legend(frameon=False)
ax.set_title("Size share, letter-sized products (data mixes men, women and unisex sets)", loc="left")
fig.tight_layout()
fig.savefig(OUT / "size_share.png", dpi=150)
plt.close(fig)

# ---------------------------------------------------------------- chart 3
pm = (orders.groupby(["product_id", "month"])
            .agg(units=("quantity", "sum"), discount=("discount_pct", "first")).reset_index())
bands = pd.cut(pm["discount"], [-0.01, 0.0, 0.2, 0.4, 0.7], labels=["0%", "5-20%", "25-40%", "45-70%"])
by_band = pm.groupby(bands, observed=True)["units"].mean()
fig, ax = plt.subplots(figsize=(6, 3.4))
ax.bar(by_band.index.astype(str), by_band.to_numpy(), color=BLUE, width=0.6)
for i, v in enumerate(by_band.to_numpy()):
    ax.text(i, v, f"{v:.0f}", ha="center", va="bottom", color=INK2)
ax.set_ylabel("Avg units per product-month")
ax.set_xlabel("Discount")
ax.grid(axis="y", color=GRID, lw=0.6)
ax.set_axisbelow(True)
ax.set_title("Bigger discounts sell more units", loc="left")
fig.tight_layout()
fig.savefig(OUT / "discount_effect.png", dpi=150)
plt.close(fig)

# ---------------------------------------------------------------- numeric checks
cal = orders.groupby([orders["category"], orders["order_date"].dt.month])["quantity"].sum().unstack()

peak = cal.loc["Winter Outerwear"].idxmax()
check("Winter outerwear peaks in Nov-Jan", peak in (11, 12, 1), f"peak month = {peak}")
kn = cal.loc["Winter Knitwear & Tops"]
share = kn[[10, 11, 12, 1]].sum() / kn.sum()
check("Knitwear: Oct-Jan about half of yearly sales (source 4)", 0.45 <= share <= 0.70, f"{share:.0%}")
sw = cal.loc["Swimwear"]
check("Swimwear peaks Apr-Jun", sw.idxmax() in (4, 5, 6), f"peak month = {sw.idxmax()}")
st = cal.loc["Summer Tops"]
check("Summer tops sell more in Apr-Jun than Nov-Jan", st[[4, 5, 6]].sum() > st[[11, 12, 1]].sum(),
      f"Apr-Jun {st[[4, 5, 6]].sum():,} vs Nov-Jan {st[[11, 12, 1]].sum():,}")

kurta = orders[orders["type"] == "Men Kurta"].groupby(orders["order_date"].dt.month)["quantity"].sum()
uplift = kurta[10] / kurta.drop([9, 10, 11]).mean()
check("Men's kurtas spike at Diwali (Oct)", uplift > 1.5, f"Oct = {uplift:.1f}x a normal month")
total = orders.groupby("month")["quantity"].sum()
oct_ratio = total[total.index.month == 10].mean() / total[total.index.month.isin([8, 11])].mean()
check("Store-wide October spike", oct_ratio > 1.2, f"Oct = {oct_ratio:.2f}x Aug/Nov average")

mid = actual[["M", "L"]].sum()
check("M + L are the top sizes", actual.idxmax() in ("M", "L") and mid > 0.45, f"M+L = {mid:.0%} of units")
check("Discount raises units", by_band.is_monotonic_increasing, " / ".join(f"{k}: {v:.0f}" for k, v in by_band.items()))

active = pm.groupby("month")["product_id"].nunique().reindex(months, fill_value=0)   # new products launch over time
n_years = len(months) // 12
per_prod = [total.iloc[12 * i:12 * i + 12].sum() / active.iloc[12 * i:12 * i + 12].sum() for i in range(n_years)]
growth = [per_prod[i + 1] / per_prod[i] - 1 for i in range(n_years - 1)]
check("Year-on-year growth per active product (~15% target)", all(0.05 < g < 0.30 for g in growth),
      " / ".join(f"year {i + 2}: {g:+.0%}" for i, g in enumerate(growth)))

ret = orders["returned"].mean()
check("Return rate between 5% and 30%", 0.05 < ret < 0.30, f"{ret:.1%}")
rated = orders["rating"].notna().mean()
check("Share of items rated", abs(rated - P.SHARE_WHO_RATE) < 0.03, f"{rated:.1%}")
so = inventory["stockout"].mean()
check("Stockout months between 3% and 15%", 0.03 <= so <= 0.15, f"{so:.1%}")

likes["month"] = likes["liked_at"].dt.to_period("M")
lk = likes.groupby(["product_id", "month"]).size().rename("likes")
df = pm.set_index(["product_id", "month"]).join(lk, how="left").fillna({"likes": 0}).reset_index()
df = df.sort_values(["product_id", "month"])
df["next_units"] = df.groupby("product_id")["units"].shift(-1)
c_now = df[["likes", "units"]].corr().iloc[0, 1]
c_next = df[["likes", "next_units"]].corr().iloc[0, 1]
check("Likes correlate with sales (useful forecasting feature)", c_next > 0.5,
      f"corr with this month {c_now:.2f}, with next month {c_next:.2f}")

ppm = df.groupby("product_id")["units"].mean()
check("Every product sells", (ppm > 0).all(), f"avg units per product-month min {ppm.min():.1f}, "
      f"median {ppm.median():.1f}, max {ppm.max():.1f}")

text = "DATA CHECKS\n" + "\n".join(lines) + "\n"
(OUT / "summary.txt").write_text(text)
print(text)
print(f"Charts saved to {OUT}")
