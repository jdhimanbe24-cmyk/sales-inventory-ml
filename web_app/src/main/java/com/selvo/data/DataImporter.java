package com.selvo.data;

import com.selvo.security.Passwords;
import com.selvo.util.Batch;
import com.selvo.util.Csv;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.core.annotation.Order;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.math.BigDecimal;
import java.nio.file.Path;
import java.sql.Date;
import java.time.LocalDate;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * On the FIRST start (empty database) loads the dataset from data/raw/*.csv:
 * products, customers, orders, likes, cart adds, monthly price/stock.
 * On every start makes sure the manager account and the store account exist.
 */
@Component
@Order(1)
public class DataImporter implements ApplicationRunner {
    private static final Logger log = LoggerFactory.getLogger(DataImporter.class);

    private final JdbcTemplate jdbc;
    private final Path rawDir;
    private final String managerUser;
    private final String managerPassword;
    private final BigDecimal startingWallet;
    private final boolean importHistory;

    public DataImporter(JdbcTemplate jdbc,
                        @Value("${selvo.raw-data-dir}") String rawDir,
                        @Value("${selvo.manager.username}") String managerUser,
                        @Value("${selvo.manager.password}") String managerPassword,
                        @Value("${selvo.starting-wallet}") BigDecimal startingWallet,
                        @Value("${selvo.import-history-events}") boolean importHistory) {
        this.jdbc = jdbc;
        this.rawDir = Path.of(rawDir);
        this.managerUser = managerUser;
        this.managerPassword = managerPassword;
        this.startingWallet = startingWallet;
        this.importHistory = importHistory;
    }

    @Override
    public void run(ApplicationArguments args) throws Exception {
        Integer products = jdbc.queryForObject("SELECT COUNT(*) FROM product", Integer.class);
        if (products != null && products == 0) {
            if (!Csv.exists(rawDir.resolve("products.csv"))) {
                log.warn("No data found in {} - starting with an empty shop. Set selvo.raw-data-dir.", rawDir.toAbsolutePath());
            } else {
                importAll();
            }
        }
        Integer managers = jdbc.queryForObject("SELECT COUNT(*) FROM app_user WHERE role = 'MANAGER'", Integer.class);
        if (managers != null && managers == 0) {
            jdbc.update("INSERT INTO app_user (username, password_hash, role, customer_id) VALUES (?, ?, 'MANAGER', NULL)",
                    managerUser, Passwords.hash(managerPassword));
            log.info("Created manager account '{}'", managerUser);
        } else {
            // keep the manager password in step with selvo.manager.password (so it can be changed in the settings)
            jdbc.update("UPDATE app_user SET password_hash = ? WHERE username = ? AND role = 'MANAGER'",
                    Passwords.hash(managerPassword), managerUser);
        }
        Integer store = jdbc.queryForObject("SELECT COUNT(*) FROM store_account", Integer.class);
        if (store != null && store == 0) {
            BigDecimal revenue = jdbc.queryForObject("SELECT COALESCE(SUM(total_amount), 0) FROM orders", BigDecimal.class);
            jdbc.update("INSERT INTO store_account (id, balance) VALUES (1, ?)", revenue);
        }
    }

    private void importAll() throws Exception {
        long t0 = System.currentTimeMillis();
        log.info("First start: importing the dataset from {} (takes 1-3 minutes) ...", rawDir.toAbsolutePath());

        // latest stock and discount per product, from the monthly files
        Map<String, Integer> stock = new HashMap<>();
        Map<String, Double> discount = new HashMap<>();
        Map<String, String[]> monthRows = new LinkedHashMap<>();
        if (Csv.exists(rawDir.resolve("pricing.csv"))) {
            Csv.read(rawDir.resolve("pricing.csv"), r -> {
                String key = r.str("product_id") + "|" + r.str("month");
                monthRows.put(key, new String[]{r.str("product_id"), r.str("month"), r.str("list_price"),
                        r.str("discount_pct"), null, null, null, null});
                discount.put(r.str("product_id"), r.dbl("discount_pct"));
            });
        }
        if (Csv.exists(rawDir.resolve("inventory.csv"))) {
            Csv.read(rawDir.resolve("inventory.csv"), r -> {
                String[] row = monthRows.get(r.str("product_id") + "|" + r.str("month"));
                if (row != null) {
                    row[4] = r.str("opening_stock");
                    row[5] = r.str("restocked_units");
                    row[6] = r.str("closing_stock");
                    row[7] = r.str("stockout");
                }
                // start the shop with the stock level held in the latest month (rows are in month order)
                stock.put(r.str("product_id"), r.integer("opening_stock"));
            });
        }

        try (Batch b = new Batch(jdbc, "INSERT INTO product (product_id, style_id, category, product_type, gender, "
                + "product_name, colour, pattern, fit, fabric, sizes, base_price, discount_pct, stock, launch_month, active) "
                + "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,TRUE)")) {
            Csv.read(rawDir.resolve("products.csv"), r -> b.add(r.str("product_id"), r.str("style_id"), r.str("category"),
                    r.str("type"), r.str("gender"), r.str("product_name"), r.str("colour"), r.str("pattern"), r.str("fit"),
                    r.str("fabric"), r.str("sizes"), r.integer("base_price"),
                    discount.getOrDefault(r.str("product_id"), 0.0), stock.getOrDefault(r.str("product_id"), 50),
                    r.str("launch_month")));
            b.flush();
            log.info("  products: {}", b.total());
        }

        try (Batch b = new Batch(jdbc, "INSERT INTO customer (customer_id, full_name, email, gender, age_group, city, "
                + "city_tier, region, signup_date, wallet_balance) VALUES (?,?,?,?,?,?,?,?,?,?)")) {
            Csv.read(rawDir.resolve("customers.csv"), r -> b.add(r.str("customer_id"), "Customer " + r.str("customer_id"),
                    null, r.str("gender"), r.str("age_group"), r.str("city"), r.integer("city_tier"), r.str("region"),
                    date(r.str("signup_date")), startingWallet));
            b.flush();
            log.info("  customers: {}", b.total());
        }

        // orders.csv has one row per order line; the order header (date, customer, total) is built here
        Map<String, Object[]> headers = new LinkedHashMap<>();
        try (Batch b = new Batch(jdbc, "INSERT INTO order_item (order_id, product_id, size_label, quantity, unit_price, "
                + "discount_pct, price_paid, returned, rating) VALUES (?,?,?,?,?,?,?,?,?)")) {
            Csv.read(rawDir.resolve("orders.csv"), r -> {
                int qty = r.integer("quantity");
                int paid = r.integer("price_paid");
                Object[] h = headers.computeIfAbsent(r.str("order_id"),
                        k -> new Object[]{k, r.str("customer_id"), date(r.str("order_date")), BigDecimal.ZERO});
                h[3] = ((BigDecimal) h[3]).add(BigDecimal.valueOf((long) paid * qty));
                b.add(r.str("order_id"), r.str("product_id"), r.str("size"), qty, r.integer("unit_price"),
                        r.dbl("discount_pct"), paid, "1".equals(r.str("returned")), r.dbl("rating"));
            });
            b.flush();
            log.info("  order lines: {}", b.total());
        }
        try (Batch b = new Batch(jdbc, "INSERT INTO orders (order_id, customer_id, order_date, total_amount) VALUES (?,?,?,?)")) {
            for (Object[] h : headers.values()) b.add(h);
            b.flush();
            log.info("  orders: {}", b.total());
        }

        try (Batch b = new Batch(jdbc, "INSERT INTO product_month_status (product_id, month_label, list_price, discount_pct, "
                + "opening_stock, restocked_units, closing_stock, stockout) VALUES (?,?,?,?,?,?,?,?)")) {
            for (String[] m : monthRows.values()) {
                b.add(m[0], m[1], Integer.parseInt(m[2]), Double.parseDouble(m[3]), intOrNull(m[4]), intOrNull(m[5]),
                        intOrNull(m[6]), m[7] == null ? null : "1".equals(m[7]));
            }
            b.flush();
            log.info("  product-month price/stock rows: {}", b.total());
        }

        if (importHistory) {
            try (Batch b = new Batch(jdbc, "INSERT INTO product_like (customer_id, product_id, liked_at) VALUES (?,?,?)")) {
                Csv.read(rawDir.resolve("likes.csv"), r -> b.add(r.str("customer_id"), r.str("product_id"), date(r.str("liked_at"))));
                b.flush();
                log.info("  likes: {}", b.total());
            }
            try (Batch b = new Batch(jdbc, "INSERT INTO cart_event (customer_id, product_id, size_label, added_at) VALUES (?,?,?,?)")) {
                Csv.read(rawDir.resolve("cart_adds.csv"), r -> b.add(r.str("customer_id"), r.str("product_id"), r.str("size"),
                        date(r.str("added_at"))));
                b.flush();
                log.info("  cart adds: {}", b.total());
            }
        }
        log.info("Import finished in {} s", (System.currentTimeMillis() - t0) / 1000);
    }

    private static Date date(String s) {
        return s == null ? null : Date.valueOf(LocalDate.parse(s.substring(0, 10)));
    }

    private static Integer intOrNull(String s) {
        return s == null ? null : (int) Math.round(Double.parseDouble(s));
    }
}
