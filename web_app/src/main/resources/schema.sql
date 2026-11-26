-- Selvo database. Runs on every start. IF NOT EXISTS keeps existing data.
-- Works on H2 (MySQL mode) and MySQL 8.

CREATE TABLE IF NOT EXISTS product (
  product_id    VARCHAR(10)  NOT NULL PRIMARY KEY,
  style_id      VARCHAR(10),
  category      VARCHAR(40)  NOT NULL,
  product_type  VARCHAR(40)  NOT NULL,
  gender        VARCHAR(10)  NOT NULL,              -- Men / Women / Unisex
  product_name  VARCHAR(150) NOT NULL,
  colour        VARCHAR(30),
  pattern       VARCHAR(30),
  fit           VARCHAR(30),
  fabric        VARCHAR(40),
  sizes         VARCHAR(60)  NOT NULL,              -- e.g. XS|S|M|L|XL|XXL
  base_price    INT          NOT NULL,              -- list price in INR
  discount_pct  DECIMAL(4,2) NOT NULL DEFAULT 0,    -- current discount, 0.20 = 20%
  stock         INT          NOT NULL DEFAULT 0,
  launch_month  CHAR(7),
  active        BOOLEAN      NOT NULL DEFAULT TRUE,
  INDEX idx_product_category (category)
);

CREATE TABLE IF NOT EXISTS customer (
  customer_id     VARCHAR(10)   NOT NULL PRIMARY KEY,
  full_name       VARCHAR(100),
  email           VARCHAR(120),
  gender          VARCHAR(10)   NOT NULL,
  age_group       VARCHAR(10),
  city            VARCHAR(40),
  city_tier       INT,
  region          VARCHAR(10),
  signup_date     DATE,
  wallet_balance  DECIMAL(12,2) NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS app_user (
  id             INT          NOT NULL AUTO_INCREMENT PRIMARY KEY,
  username       VARCHAR(100) NOT NULL UNIQUE,
  password_hash  VARCHAR(200) NOT NULL,
  role           VARCHAR(20)  NOT NULL,             -- MANAGER / CUSTOMER
  customer_id    VARCHAR(10)
);

-- the store owner's account, credited when customers pay
CREATE TABLE IF NOT EXISTS store_account (
  id       INT           NOT NULL PRIMARY KEY,
  balance  DECIMAL(14,2) NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orders (
  order_id      VARCHAR(12)   NOT NULL PRIMARY KEY,
  customer_id   VARCHAR(10)   NOT NULL,
  order_date    DATE          NOT NULL,
  total_amount  DECIMAL(12,2) NOT NULL,
  INDEX idx_orders_customer (customer_id),
  INDEX idx_orders_date (order_date)
);

CREATE TABLE IF NOT EXISTS order_item (
  id            BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
  order_id      VARCHAR(12)  NOT NULL,
  product_id    VARCHAR(10)  NOT NULL,
  size_label    VARCHAR(10)  NOT NULL,
  quantity      INT          NOT NULL,
  unit_price    INT          NOT NULL,
  discount_pct  DECIMAL(4,2) NOT NULL,
  price_paid    INT          NOT NULL,             -- per unit, after discount
  returned      BOOLEAN      NOT NULL DEFAULT FALSE,
  rating        DECIMAL(2,1),                      -- 1-5, null if not rated
  INDEX idx_item_order (order_id),
  INDEX idx_item_product (product_id)
);

CREATE TABLE IF NOT EXISTS product_like (
  customer_id  VARCHAR(10) NOT NULL,
  product_id   VARCHAR(10) NOT NULL,
  liked_at     DATE        NOT NULL,
  PRIMARY KEY (customer_id, product_id),
  INDEX idx_like_product (product_id)
);

-- every add-to-cart ever made (a signal for the ML models)
CREATE TABLE IF NOT EXISTS cart_event (
  id           BIGINT      NOT NULL AUTO_INCREMENT PRIMARY KEY,
  customer_id  VARCHAR(10) NOT NULL,
  product_id   VARCHAR(10) NOT NULL,
  size_label   VARCHAR(10),
  added_at     DATE        NOT NULL,
  INDEX idx_cart_event_product (product_id)
);

-- what is in each customer's cart right now
CREATE TABLE IF NOT EXISTS cart_item (
  id           BIGINT      NOT NULL AUTO_INCREMENT PRIMARY KEY,
  customer_id  VARCHAR(10) NOT NULL,
  product_id   VARCHAR(10) NOT NULL,
  size_label   VARCHAR(10) NOT NULL,
  quantity     INT         NOT NULL,
  UNIQUE (customer_id, product_id, size_label)
);

-- price, discount and stock of each product per month (history for the ML models)
CREATE TABLE IF NOT EXISTS product_month_status (
  product_id       VARCHAR(10)  NOT NULL,
  month_label      CHAR(7)      NOT NULL,
  list_price       INT          NOT NULL,
  discount_pct     DECIMAL(4,2) NOT NULL,
  opening_stock    INT,
  restocked_units  INT,
  closing_stock    INT,
  stockout         BOOLEAN,
  PRIMARY KEY (product_id, month_label)
);

-- ---------- ML results (loaded from the reports/ folder by MlResultsLoader) ----------
CREATE TABLE IF NOT EXISTS product_forecast (
  product_id        VARCHAR(10)  NOT NULL PRIMARY KEY,
  forecast_month    CHAR(7)      NOT NULL,
  units_this_month  INT,
  forecast_units    DECIMAL(8,1) NOT NULL,
  demand_change     DECIMAL(8,3),
  safety_stock      DECIMAL(8,1),
  stock_at_forecast INT,
  units_to_order    INT          NOT NULL,
  alert             VARCHAR(40)
);

CREATE TABLE IF NOT EXISTS product_forecast_size (
  product_id      VARCHAR(10)  NOT NULL,
  size_label      VARCHAR(10)  NOT NULL,
  share           DECIMAL(6,4),
  forecast_units  DECIMAL(8,1),
  units_to_order  INT,
  PRIMARY KEY (product_id, size_label)
);

CREATE TABLE IF NOT EXISTS customer_recommendation (
  customer_id  VARCHAR(10)  NOT NULL,
  rank_no      INT          NOT NULL,
  product_id   VARCHAR(10)  NOT NULL,
  reason       VARCHAR(200),
  PRIMARY KEY (customer_id, rank_no)
);

CREATE TABLE IF NOT EXISTS similar_product (
  product_id          VARCHAR(10) NOT NULL,
  rank_no             INT         NOT NULL,
  similar_product_id  VARCHAR(10) NOT NULL,
  similarity          DECIMAL(6,4),
  PRIMARY KEY (product_id, rank_no)
);

CREATE TABLE IF NOT EXISTS popular_product (
  gender      VARCHAR(10) NOT NULL,
  rank_no     INT         NOT NULL,
  product_id  VARCHAR(10) NOT NULL,
  popularity  DECIMAL(6,4),
  PRIMARY KEY (gender, rank_no)
);

CREATE TABLE IF NOT EXISTS customer_profile (
  customer_id         VARCHAR(10) NOT NULL PRIMARY KEY,
  favourite_category  VARCHAR(40),
  avg_spend           DECIMAL(10,0),
  usual_size_letter   VARCHAR(5),
  usual_size_waist    VARCHAR(5),
  usual_size_shoe     VARCHAR(5),
  n_interactions      INT
);
