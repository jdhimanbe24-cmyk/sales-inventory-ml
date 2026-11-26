# Selvo ML service

A small REST API that gives the Spring Boot web app its forecasts and recommendations.
It uses only Python's standard library for the web part (no Flask or FastAPI to install).

## Start it

From the project folder:

```
cd /d K:\sales-inventory-ml
python ml_service\app.py
```

It runs on **http://127.0.0.1:8000** (`--port 8090` for another port). Leave the window open
while the web app runs. Check it in a browser: http://127.0.0.1:8000/health

## Two ways for the web app to use the ML results

| | How | Best for |
|---|---|---|
| **A. Database tables** (recommended for pages) | `python ml_service\export_for_db.py` writes `ml_service\exports\ml_tables.sql`; run it in MySQL once a month | dashboard, product pages, home page: fast, no ML service needed at page time |
| **B. Live API** | Spring Boot calls the endpoints below with `MlServiceClient.java` | what-if tool, brand-new customers, anything that must be live |

Use both: tables for normal pages, the API for the what-if tool and new customers.

## Endpoints

| Method | URL | Used for |
|---|---|---|
| GET | `/health` | is the service up, which forecast month |
| GET | `/forecast/{product_id}` | product page (manager): forecast, sizes, order, alert, 12-month history |
| GET | `/forecast/{product_id}/whatif?discount=0.3&price=599` | what-if tool: forecast with another discount / price |
| GET | `/forecasts?category=Swimwear&alert=rising` | manager dashboard: all forecasts, optional filters |
| GET | `/recommendations/{customer_id}?k=10` | customer home page: personalised products + reason |
| GET | `/recommendations/new?gender=Women&k=10` | new customer with no history: popular fallback |
| GET | `/similar/{product_id}?k=10` | product page: "You may also like" |
| GET | `/popular?gender=Men&k=20` | home page for visitors |
| GET | `/customers/{customer_id}/profile` | size guide: usual sizes, favourite category, average spend |
| POST | `/reload` | reload the models after the monthly retrain (no restart needed) |

Errors come back as JSON with a status code: `404 {"error": "unknown product_id P9999"}`,
`400` for a bad parameter, `503` if the what-if packages are missing.

### Example: `GET /forecast/P0012`
```json
{
  "product_id": "P0012", "product_name": "Mint Green Floral Rayon Sundress",
  "category": "Dresses", "type": "Sundress", "gender": "Women", "price": 799,
  "forecast_month": "2026-10", "units_this_month": 70, "forecast_units": 101.3,
  "demand_change_pct": 44.7, "safety_stock": 30.2, "stock_now": 20, "units_to_order": 112,
  "alert": "Demand rising - order early",
  "by_size": [{"size": "XS", "share": 0.09, "forecast_units": 9.3, "units_to_order": 11}, "..."],
  "history": [{"month": "2026-08", "units": 85}, {"month": "2026-09", "units": 70}]
}
```

### Example: `GET /forecast/P0012/whatif?discount=0.4`
```json
{
  "product_id": "P0012", "planned_discount": 0.4, "planned_price": 799.0,
  "forecast_units": 107.8, "baseline_forecast_units": 101.3, "change_vs_baseline_pct": 6.4,
  "units_to_order": 120, "expected_revenue": 51657
}
```

### Example: `GET /recommendations/C00003?k=3`
```json
{
  "customer_id": "C00003",
  "recommendations": [
    {"rank": 1, "product_id": "P0066", "product_name": "Beige Tropical Rayon Hawaiian Shirt",
     "price": 699, "sizes": ["XS","S","M","L","XL","XXL"],
     "reason": "Similar to Yellow Tropical Rayon Hawaiian Shirt"},
    "..."
  ]
}
```

## Spring Boot

1. Copy `java_example/MlServiceClient.java` into your project (change the package name).
2. Add to `application.properties`: `ml.service.url=http://127.0.0.1:8000`
3. Inject it where needed:

```java
@Autowired MlServiceClient ml;

JsonNode f = ml.forecast("P0012");
if (f != null) {                       // null = ML service not running; page still works
    model.addAttribute("forecast", f.get("forecast_units").asDouble());
    model.addAttribute("toOrder", f.get("units_to_order").asInt());
    model.addAttribute("alert", f.get("alert").asText());
}
```

For the database tables (option A) the column names are in `exports/ml_tables.sql`; map them with
JPA entities or read them with `JdbcTemplate`. Join on `product_id` / `customer_id` with your own
products and customers tables.

## Monthly update

```
python src\preprocessing\build_features.py
python src\forecasting\train_models.py
python src\recommendation\train_recommender.py
python ml_service\export_for_db.py
```
then run `ml_tables.sql` in MySQL and call `POST /reload` (or restart the service).
When real shop data is used, the web app writes new orders, likes and cart adds into the
`data/raw` files (same columns) before this runs.

## Notes
- The what-if endpoint loads the forecasting models on first use (about 1-2 s) and needs the
  training packages (`pip install -r requirements.txt`); everything else needs only numpy and pandas.
- The service listens on 127.0.0.1 only, so it is reachable from the same computer (where the
  web app runs), not from the internet.
