package com.selvo.data;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.Map;

/** Sales figures for the manager: per month, per category, per product, per size. */
@Repository
public class StatsRepository {
    private final JdbcTemplate jdbc;

    public StatsRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    /** Units, revenue and orders per month for the whole store (oldest first). */
    public List<Map<String, Object>> monthlySales() {
        return jdbc.queryForList("SELECT YEAR(o.order_date) AS yr, MONTH(o.order_date) AS mo, SUM(i.quantity) AS units, "
                + "SUM(i.price_paid * i.quantity) AS revenue, COUNT(DISTINCT o.order_id) AS order_count "
                + "FROM orders o JOIN order_item i ON i.order_id = o.order_id "
                + "GROUP BY YEAR(o.order_date), MONTH(o.order_date) ORDER BY yr, mo");
    }

    /** Units and revenue per category in one month. */
    public List<Map<String, Object>> categorySales(int yr, int mo) {
        return jdbc.queryForList("SELECT p.category, SUM(i.quantity) AS units, SUM(i.price_paid * i.quantity) AS revenue "
                + "FROM orders o JOIN order_item i ON i.order_id = o.order_id JOIN product p ON p.product_id = i.product_id "
                + "WHERE YEAR(o.order_date) = ? AND MONTH(o.order_date) = ? GROUP BY p.category ORDER BY units DESC", yr, mo);
    }

    /** Units and revenue per month for one product (oldest first). */
    public List<Map<String, Object>> productMonthly(String productId) {
        return jdbc.queryForList("SELECT YEAR(o.order_date) AS yr, MONTH(o.order_date) AS mo, SUM(i.quantity) AS units, "
                + "SUM(i.price_paid * i.quantity) AS revenue FROM orders o JOIN order_item i ON i.order_id = o.order_id "
                + "WHERE i.product_id = ? GROUP BY YEAR(o.order_date), MONTH(o.order_date) ORDER BY yr, mo", productId);
    }

    /** Units sold per size for one product, all time. */
    public List<Map<String, Object>> productSizes(String productId) {
        return jdbc.queryForList("SELECT size_label, SUM(quantity) AS units FROM order_item WHERE product_id = ? "
                + "GROUP BY size_label", productId);
    }

    /** Totals for one product: units, revenue, returns, likes, cart adds. */
    public Map<String, Object> productTotals(String productId) {
        return jdbc.queryForMap("SELECT "
                + "(SELECT COALESCE(SUM(quantity), 0) FROM order_item WHERE product_id = ?) AS units, "
                + "(SELECT COALESCE(SUM(price_paid * quantity), 0) FROM order_item WHERE product_id = ?) AS revenue, "
                + "(SELECT COALESCE(SUM(CASE WHEN returned THEN quantity ELSE 0 END), 0) FROM order_item WHERE product_id = ?) AS returned_units, "
                + "(SELECT COUNT(*) FROM product_like WHERE product_id = ?) AS likes, "
                + "(SELECT COUNT(*) FROM cart_event WHERE product_id = ?) AS cart_adds",
                productId, productId, productId, productId, productId);
    }

    /** Latest ratings for a product (reviews). */
    public List<Map<String, Object>> reviews(String productId, int limit) {
        return jdbc.queryForList("SELECT i.rating, i.size_label, o.order_date, o.customer_id FROM order_item i "
                + "JOIN orders o ON o.order_id = i.order_id WHERE i.product_id = ? AND i.rating IS NOT NULL "
                + "ORDER BY o.order_date DESC, i.id DESC LIMIT ?", productId, limit);
    }

    /** Number of reviews per star (5 down to 1). */
    public List<Map<String, Object>> ratingBreakdown(String productId) {
        return jdbc.queryForList("SELECT FLOOR(rating) AS stars, COUNT(*) AS n FROM order_item "
                + "WHERE product_id = ? AND rating IS NOT NULL GROUP BY FLOOR(rating) ORDER BY stars DESC", productId);
    }

    public Map<String, Object> storeTotals() {
        return jdbc.queryForMap("SELECT (SELECT COUNT(*) FROM product WHERE active = TRUE) AS products, "
                + "(SELECT COUNT(*) FROM customer) AS customers, (SELECT COUNT(*) FROM orders) AS order_count, "
                + "(SELECT balance FROM store_account WHERE id = 1) AS store_balance");
    }

    public List<Map<String, Object>> recentOrders(int limit) {
        return jdbc.queryForList("SELECT o.order_id, o.customer_id, o.order_date, o.total_amount, "
                + "(SELECT SUM(quantity) FROM order_item WHERE order_id = o.order_id) AS items "
                + "FROM orders o ORDER BY o.order_date DESC, o.order_id DESC LIMIT ?", limit);
    }
}
