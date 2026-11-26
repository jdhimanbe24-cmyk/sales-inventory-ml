# Intelligent Sales & Inventory Management System

Sales forecasting and product recommendation for an online clothing store.
Team: Jiwan Dhiman, Deepansh Mehta

## Folder structure

```
sales-inventory-ml/
├── config/
│   ├── store_params.py      # researched parameters for the synthetic dataset
│   └── colour_families.py   # colour -> colour family (lets models handle new colours)
├── data/
│   ├── raw/                 # generated orders, products, customers, likes, cart adds
│   └── processed/           # product x month table with features + next-month target
├── notebooks/               # Colab notebooks (generation, EDA, training)
├── src/
│   ├── data_generation/     # synthetic data generator
│   ├── preprocessing/       # aggregation, feature engineering, encoding, train/test split
│   ├── forecasting/         # per-category Linear Regression, Random Forest, XGBoost + blend
│   └── recommendation/      # item-based collaborative filtering + content matching
├── models/                  # saved trained models
├── ml_service/              # Python REST API (forecasts and recommendations)
├── web_app/                 # Spring Boot web app (site manager + customer)
└── reports/                 # charts, evaluation results, project report
```

## Key decisions
- Forecast next-month units sold per product (each colour/print variant is its own product),
  then split across sizes using historical size share.
- Data: synthetic, generated from `config/store_params.py` (every value tagged SOURCE / DERIVED / ESTIMATE).
- 36 months of history (Oct 2023 - Sep 2026); models are tested on the last 12 months.

## How to (re)generate the data
```
pip install -r requirements.txt
python src/data_generation/generate_data.py    # writes data/raw/*.csv (about 1 minute)
python src/data_generation/validate_data.py    # writes reports/data_checks/ (charts + summary.txt)
python src/preprocessing/build_features.py     # writes data/processed/ + reports/preprocessing_summary.txt
python src/forecasting/train_models.py         # trains models -> models/forecasting/, results -> reports/forecasting/
python src/forecasting/evaluate_models.py      # deeper evaluation (5-8 min; add --every 3 for a faster run)
python src/recommendation/train_recommender.py # recommender -> models/recommendation/, reports/recommendation/
```
The generator is seeded (RANDOM_SEED in store_params.py), so it gives the same data every run.

## Raw data (data/raw/)
| File | One row is | Main columns |
|---|---|---|
| products.csv | one product (colour/print variant) | product_id, style_id, category, type, gender, product_name, colour, pattern, fit, fabric, sizes, base_price, launch_month |
| customers.csv | one customer | customer_id, gender, age_group, city, city_tier, region, signup_date |
| orders.csv | one order line | order_id, order_item_id, order_date, customer_id, product_id, size, quantity, unit_price, discount_pct, price_paid, returned, rating |
| likes.csv | one customer liking one product | customer_id, product_id, liked_at |
| cart_adds.csv | one add-to-cart event | customer_id, product_id, size, added_at |
| inventory.csv | one product's stock in one month | product_id, month, opening_stock, restocked_units, closing_stock, stockout |
| pricing.csv | one product's price in one month | product_id, month, list_price, discount_pct |

## Processed data (data/processed/)
Row = product P in month M; target = units P sells in month M+1.

| File | What it is |
|---|---|
| product_month.csv | every product-month with all features and the target, readable (text kept as text) |
| train.csv | model-ready rows (one-hot encoded), target months Jan 2024 - Sep 2025 |
| test.csv | same columns, target months Oct 2025 - Sep 2026 (held out: a full year of seasons) |
| predict.csv | latest month per product: input for forecasting Oct 2026 |
| size_share.csv | share of each size per product, to split a forecast into sizes |
| features.json | lists of id columns, features and target |

Features: sales history (this month, lags, 3/6-month averages, same month last year), likes and
cart adds, price and discount now and planned for next month, stock and stockouts, rating and
return rate so far, months since launch, next month's calendar (month, sale event, festival,
category season index), and product attributes (category, type, gender, colour family, pattern,
fit, fabric). New products with no history borrow the average of similar products (cold start).
Scaling for Linear Regression is done inside the model pipeline, fitted on train only.

## Forecasting (src/forecasting/)
| File | What it does |
|---|---|
| forecast_lib.py | the models, shared by training and evaluation |
| train_models.py | trains, tests, and forecasts next month |
| evaluate_models.py | deeper evaluation: noise floor, walk-forward test, error breakdown, stock simulation, charts |

**Models.** A weighted blend of six models: Linear Regression (Ridge), Random Forest and XGBoost
trained per category, plus the same three trained on all categories together (shared patterns,
8x more data). Each category's blend weights are chosen on the last 6 training months, never on
the test year. Tested on Oct 2025 - Sep 2026, then retrained on all data to forecast next month.

**Ordering.** Units to order = forecast + safety stock - stock on hand, where
safety stock = 1.65 x the expected forecast error for a product of that size (learnt on the
validation months). Then split into sizes with size_share.csv.

| Output | What it is |
|---|---|
| models/forecasting/forecaster.joblib | all trained models, blend weights and error model |
| reports/forecasting/summary.txt | errors vs baselines, per category, top features, forecast summary |
| reports/forecasting/model_comparison.csv | MAE, RMSE, WAPE, bias, R2 per category and model |
| reports/forecasting/test_predictions.csv | actual vs every model on the test year |
| reports/forecasting/feature_importance.csv | top features per category and for the shared model |
| reports/forecasting/forecast_next_month.csv | forecast, safety stock, units to order and alert per product |
| reports/forecasting/forecast_by_size.csv | the same split into sizes |
| reports/forecasting/evaluation/evaluation_summary.txt | the full evaluation write-up |
| reports/forecasting/evaluation/charts/*.png | actual vs forecast, error by category and month, stock trade-off, feature importance |

`data/evaluation_only/true_demand.csv` holds the generator's hidden true demand. It is used only
by evaluate_models.py (noise floor and stock simulation), never for training.

## Recommendation (src/recommendation/)
| File | What it does |
|---|---|
| rec_lib.py | the recommender (shared with the future ML service) |
| train_recommender.py | tunes, tests and builds the final recommendations |

**Method** (as in the project plan). Signals: buys, cart adds and likes, weighted 3 / 2 / 1 and
by recency. Each customer's interactions are turned into *lift* (how much more than an average
customer they engage with a product). Preference = item-based collaborative filtering on lift
(products that the same customers over-like) + content matching (category, type, gender, colour,
colour family, pattern, fabric, price band). Score = preference x what is selling now for the
customer's gender x fit to their average spend; other-gender products are down-weighted, already
bought products are never shown. New customers get the popular-items fallback.

**Testing.** Parameters tuned on Apr-Jun 2026 purchases, tested on Jul-Sep 2026 purchases the
model never saw. Compared with random picks, popular items, each method alone, and the best
possible (using the generator's hidden true tastes in data/evaluation_only/true_affinity.npy).

| Output | What it is |
|---|---|
| models/recommendation/recommender.pkl | final model for the ML service (gzip-compressed pickle) |
| reports/recommendation/summary.txt | results vs baselines, by customer history, new products |
| reports/recommendation/method_comparison.csv | hit rate, precision, recall, NDCG, coverage per method |
| reports/recommendation/recommendations_top10.csv | 10 products per customer with a reason ("Similar to ...") |
| reports/recommendation/similar_products.csv | 10 similar products per product (product page) |
| reports/recommendation/popular_now.csv | popular-items fallback per gender |
| reports/recommendation/customer_profiles.csv | favourite category, average spend, usual sizes |
| reports/recommendation/charts/*.png | method comparison, hit rate by customer history |

## ML service (ml_service/)
REST API for the Spring Boot app: `python ml_service\app.py` (http://127.0.0.1:8000).
Per-product forecasts (with sizes, order quantity, alert, history), a what-if tool for discount and
price, personalised recommendations with reasons, similar products, popular items and customer
profiles. `python ml_service\export_for_db.py` writes all results as a MySQL script
(`ml_service/exports/ml_tables.sql`). Details, examples and a Java client: `ml_service/README.md`.

## Progress
- [x] Research parameters (config/store_params.py)
- [x] Generate raw data + data checks
- [x] Preprocessing: product x month table, features, next-month target, encoding, time split, size-share table
- [x] Forecasting models (per category)
- [x] Recommendation model
- [x] ML service (REST API + database export + Java client)
- [ ] Spring Boot web app
