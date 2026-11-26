# Selvo web app (Spring Boot)

The online store for the project: a **shop** for customers and a **dashboard** for the site manager,
with the ML forecasts and recommendations built in.

## Run it (IntelliJ IDEA, easiest)

1. Install **IntelliJ IDEA Community** (free). It can download Java for you.
2. *File -> Open* and choose the `web_app` folder (the one with `pom.xml`). Choose *Trust project*.
   IntelliJ reads `pom.xml` and downloads Spring Boot (needs internet the first time; 1-3 minutes).
   If it asks for a JDK: *Download JDK* -> version 17 or 21.
3. Open `src/main/java/com/selvo/SelvoApplication.java` and press the green Run arrow.
4. **First start only:** the app imports the dataset from `../data/raw` (about 2.5 million rows) into its
   built-in database. Watch the Run window: it says *Import finished in ... s* (about 1-3 minutes).
   Later starts are quick; the data is kept in `web_app/db/`.
5. Open **http://localhost:8080**

Without IntelliJ: install a JDK 17+ and Maven, then in the `web_app` folder run `mvn spring-boot:run`.

## Log in

| Who | Username | Password |
|---|---|---|
| Site manager | `manager` | `admin123` |
| Any imported customer | their id, e.g. `C00003` | `demo123` |
| New customer | *Sign up* on the site | your own |

(Change these in `src/main/resources/application.properties`.)

## What is in it

**Customer (shop)**
- Home page with **personalised recommendations** and the reason for each ("Similar to ...", "Matches your style",
  "Trending now"); new customers and visitors get **popular items** for their gender.
- Shop by category / gender, search, sort (popular, best rated, newest, price).
- Product page: colour, fabric, fit, price and discount, **size guide** with **your usual size** pre-selected,
  ratings and reviews, **like**, **add to cart**, and **"You may also like"** (similar products).
- Cart and checkout: **pay from your wallet; the store owner's account is credited** (simulated, no real money).
- Orders with **ratings**, liked products, account page with wallet top-up and style profile.

**Site manager**
- Dashboard: units, revenue, owner account, sales chart with **next month's forecast**, forecast by category,
  and **"Demand rising - order early"** alerts.
- Products & forecasts: every product with stock, forecast, **units to order**, status; filters.
- **One-page report per product**: sales per month (chart + forecast), sales per size, forecast split by size,
  rating, returns, likes and cart adds, similar products, **what-if tool** (discount / price), restock,
  change price and discount, hide/show.
- Add products (each colour/print is its own product; new products get a forecast at the next retrain).
- Orders list. **Refresh ML results** and **Export data for retraining** buttons.

## How the ML connects

| Where | What |
|---|---|
| `reports/forecasting/*.csv`, `reports/recommendation/*.csv` | loaded into the database at start and by *Refresh ML results* |
| Python ML service (`python ml_service\app.py`) | only for the live **what-if** tool; everything else works without it |
| *Export data for retraining* | writes all shop data (with new orders, likes, cart adds) to `data/web_export/` in the same format as `data/raw` |

**Monthly update with live data**
1. Manager dashboard -> *Export data for retraining*.
2. Copy the files from `data/web_export/` into `data/raw/` (replace).
   Do not run `generate_data.py` after this - it would overwrite the real data with synthetic data.
3. In the project folder:
   ```
   python src\preprocessing\build_features.py
   python src\forecasting\train_models.py
   python src\recommendation\train_recommender.py
   ```
4. Manager dashboard -> *Refresh ML results*.

## Database

Default: **H2**, built in (file `web_app/db/selvo.mv.db`). Browse it at http://localhost:8080/h2-console
(JDBC URL `jdbc:h2:file:./db/selvo`, user `sa`, no password). Delete the `db` folder to start fresh.

**MySQL instead:** create a database `selvo`, put your password in `application-mysql.properties`, and run with the
`mysql` profile (IntelliJ: *Run configuration -> Active profiles: mysql*). The same tables are created automatically.

## Code map

| Package | Contents |
|---|---|
| `data` | `DataImporter` (first-start import), `MlResultsLoader`, `DataExporter`, repositories with plain SQL (`JdbcTemplate`) |
| `service` | `ShopService` (likes, cart, checkout with wallet, ratings), `AuthService`, `MlClient` (what-if) |
| `security` | password hashing (PBKDF2), session user, access rules (manager pages / customer pages) |
| `web` | controllers for the shop, the manager and login |
| `resources/templates` | Thymeleaf pages; `static/css/style.css` |
| `resources/schema.sql` | all tables |
