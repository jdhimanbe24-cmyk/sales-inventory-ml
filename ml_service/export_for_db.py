"""
ml_service/export_for_db.py
Writes the ML results as a MySQL script, so the Spring Boot app can read them from its own
database (fast pages, no ML code in Java). Run it after each monthly retrain:

    python ml_service/export_for_db.py
    mysql -u root -p selvo < ml_service/exports/ml_tables.sql      (or run the file in MySQL Workbench)

Tables (re-created each time; the web app only reads them):
    product_forecast          next-month forecast, safety stock, units to order, alert per product
    product_forecast_size     the same split into sizes
    customer_recommendation   top 10 products per customer, with the reason to show
    similar_product           top 10 "you may also like" per product
    popular_product           popular-items fallback per gender (new customers, home page)
    customer_profile          favourite category, average spend, usual sizes (size suggestion)
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FC = ROOT / "reports" / "forecasting"
RC = ROOT / "reports" / "recommendation"
OUT = ROOT / "ml_service" / "exports"
OUT.mkdir(parents=True, exist_ok=True)
BATCH = 1000

TABLES = {
    "product_forecast": (
        FC / "forecast_next_month.csv",
        {"product_id": "product_id", "forecast_month": "forecast_month", "units_this_month": "units_this_month",
         "forecast_units": "forecast_units", "demand_change": "demand_change", "safety_stock": "safety_stock",
         "stock_now": "stock_now", "units_to_order": "units_to_order", "alert": "alert"},
        """CREATE TABLE product_forecast (
  product_id        VARCHAR(10)  NOT NULL,
  forecast_month    CHAR(7)      NOT NULL,          -- e.g. 2026-10
  units_this_month  INT,
  forecast_units    DECIMAL(8,1) NOT NULL,
  demand_change     DECIMAL(8,3),                   -- 0.25 = +25% vs this month
  safety_stock      DECIMAL(8,1),
  stock_now         INT,
  units_to_order    INT          NOT NULL,
  alert             VARCHAR(40),                    -- 'Demand rising - order early' / 'Normal reorder' / 'Enough stock'
  PRIMARY KEY (product_id, forecast_month)
)"""),
    "product_forecast_size": (
        FC / "forecast_by_size.csv",
        {"product_id": "product_id", "forecast_month": "forecast_month", "size": "size_label", "share": "share",
         "forecast_units": "forecast_units", "units_to_order": "units_to_order"},
        """CREATE TABLE product_forecast_size (
  product_id      VARCHAR(10)  NOT NULL,
  forecast_month  CHAR(7)      NOT NULL,
  size_label      VARCHAR(10)  NOT NULL,
  share           DECIMAL(6,4),
  forecast_units  DECIMAL(8,1),
  units_to_order  INT,
  PRIMARY KEY (product_id, forecast_month, size_label)
)"""),
    "customer_recommendation": (
        RC / "recommendations_top10.csv",
        {"customer_id": "customer_id", "rank": "rank_no", "product_id": "product_id", "reason": "reason"},
        """CREATE TABLE customer_recommendation (
  customer_id  VARCHAR(10)  NOT NULL,
  rank_no      TINYINT      NOT NULL,               -- 1 = best
  product_id   VARCHAR(10)  NOT NULL,
  reason       VARCHAR(200),                        -- text to show, e.g. 'Similar to ...'
  PRIMARY KEY (customer_id, rank_no)
)"""),
    "similar_product": (
        RC / "similar_products.csv",
        {"product_id": "product_id", "rank": "rank_no", "similar_product_id": "similar_product_id",
         "similarity": "similarity"},
        """CREATE TABLE similar_product (
  product_id          VARCHAR(10) NOT NULL,
  rank_no             TINYINT     NOT NULL,
  similar_product_id  VARCHAR(10) NOT NULL,
  similarity          DECIMAL(6,4),
  PRIMARY KEY (product_id, rank_no)
)"""),
    "popular_product": (
        RC / "popular_now.csv",
        {"gender": "gender", "rank": "rank_no", "product_id": "product_id", "popularity": "popularity"},
        """CREATE TABLE popular_product (
  gender      VARCHAR(10) NOT NULL,                 -- Men / Women
  rank_no     TINYINT     NOT NULL,
  product_id  VARCHAR(10) NOT NULL,
  popularity  DECIMAL(6,4),
  PRIMARY KEY (gender, rank_no)
)"""),
    "customer_profile": (
        RC / "customer_profiles.csv",
        {"customer_id": "customer_id", "favourite_category": "favourite_category", "avg_spend": "avg_spend",
         "usual_size_letter": "usual_size_letter", "usual_size_waist": "usual_size_waist",
         "usual_size_shoe": "usual_size_shoe", "n_interactions": "n_interactions"},
        """CREATE TABLE customer_profile (
  customer_id         VARCHAR(10) NOT NULL PRIMARY KEY,
  favourite_category  VARCHAR(40),
  avg_spend           DECIMAL(10,0),
  usual_size_letter   VARCHAR(5),                   -- suggested size for tops (XS..XXL)
  usual_size_waist    VARCHAR(5),                   -- suggested waist size (26..38)
  usual_size_shoe     VARCHAR(5),                   -- suggested UK shoe size
  n_interactions      INT
)"""),
}


def sql_value(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "NULL"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    if isinstance(v, (float, np.floating)):
        return repr(round(float(v), 4))
    return "'" + str(v).replace("\\", "\\\\").replace("'", "''") + "'"


def main():
    lines = ["-- ML results for the Selvo web app. Generated by ml_service/export_for_db.py",
             "-- Re-run after every monthly retrain; tables are dropped and re-created.",
             "SET NAMES utf8mb4;", ""]
    counts = {}
    for table, (src, cols, ddl) in TABLES.items():
        df = pd.read_csv(src, dtype={"size": str, "usual_size_letter": str, "usual_size_waist": str,
                                     "usual_size_shoe": str})
        df = df[list(cols)].rename(columns=cols)
        df = df.astype(object).where(df.notna(), None)
        lines += [f"DROP TABLE IF EXISTS {table};", ddl + ";"]
        names = ", ".join(df.columns)
        rows = df.to_numpy()
        for start in range(0, len(rows), BATCH):
            values = ",\n".join("(" + ", ".join(sql_value(v) for v in r) + ")" for r in rows[start:start + BATCH])
            lines.append(f"INSERT INTO {table} ({names}) VALUES\n{values};")
        lines.append("")
        counts[table] = len(df)
    path = OUT / "ml_tables.sql"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {path} ({path.stat().st_size / 1e6:.1f} MB)")
    for t, n in counts.items():
        print(f"  {t:25s} {n:>8,} rows")


if __name__ == "__main__":
    main()
