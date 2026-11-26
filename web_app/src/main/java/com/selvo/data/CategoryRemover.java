package com.selvo.data;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.core.annotation.Order;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * Removes whole categories from the store (setting selvo.removed-categories, e.g. "Swimwear").
 * Runs on every start, after the data import and the ML results are loaded, and deletes the
 * category's products and everything that points to them: order lines (order totals are corrected,
 * orders left empty are deleted), likes, cart items, cart history, monthly stock rows, forecasts,
 * recommendations and "you may also like" rows. The ML rows are cleaned on every start, because
 * they are re-loaded from the report files.
 */
@Component
@Order(3)
public class CategoryRemover implements ApplicationRunner {
    private static final Logger log = LoggerFactory.getLogger(CategoryRemover.class);

    private final JdbcTemplate jdbc;
    private final List<String> categories;

    public CategoryRemover(JdbcTemplate jdbc, @Value("${selvo.removed-categories:}") String removed) {
        this.jdbc = jdbc;
        this.categories = removed == null || removed.isBlank() ? Collections.emptyList()
                : Arrays.stream(removed.split(",")).map(String::trim).filter(s -> !s.isEmpty()).toList();
    }

    @Override
    @Transactional
    public void run(ApplicationArguments args) {
        if (categories.isEmpty()) return;
        // the ML results are re-loaded from the report files on every start: drop rows for products that no longer exist
        for (String table : new String[]{"product_forecast", "product_forecast_size", "customer_recommendation",
                "popular_product"}) {
            jdbc.update("DELETE FROM " + table + " WHERE product_id NOT IN (SELECT product_id FROM product)");
        }
        jdbc.update("DELETE FROM similar_product WHERE product_id NOT IN (SELECT product_id FROM product) "
                + "OR similar_product_id NOT IN (SELECT product_id FROM product)");
        for (String category : categories) {
            jdbc.update("UPDATE customer_profile SET favourite_category = NULL WHERE favourite_category = ?", category);
            Integer n = jdbc.queryForObject("SELECT COUNT(*) FROM product WHERE category = ?", Integer.class, category);
            if (n == null || n == 0) continue;
            String ids = "SELECT product_id FROM product WHERE category = ?";

            // order totals: take off what was paid for this category's products, then drop those lines
            jdbc.update("UPDATE orders SET total_amount = total_amount - (SELECT COALESCE(SUM(i.price_paid * i.quantity), 0) "
                    + "FROM order_item i WHERE i.order_id = orders.order_id AND i.product_id IN (" + ids + ")) "
                    + "WHERE order_id IN (SELECT i2.order_id FROM order_item i2 WHERE i2.product_id IN (" + ids + "))",
                    category, category);
            int lines = jdbc.update("DELETE FROM order_item WHERE product_id IN (" + ids + ")", category);
            int orders = jdbc.update("DELETE FROM orders WHERE NOT EXISTS "
                    + "(SELECT 1 FROM order_item i WHERE i.order_id = orders.order_id)");

            for (String table : new String[]{"product_like", "cart_item", "cart_event", "product_month_status",
                    "product_forecast", "product_forecast_size", "customer_recommendation", "popular_product"}) {
                jdbc.update("DELETE FROM " + table + " WHERE product_id IN (" + ids + ")", category);
            }
            jdbc.update("DELETE FROM similar_product WHERE product_id IN (" + ids + ") OR similar_product_id IN ("
                    + ids + ")", category, category);
            jdbc.update("UPDATE customer_profile SET favourite_category = NULL WHERE favourite_category = ?", category);
            int products = jdbc.update("DELETE FROM product WHERE category = ?", category);
            log.info("Removed category '{}': {} products, {} order lines, {} empty orders", category, products, lines, orders);
        }
    }
}
