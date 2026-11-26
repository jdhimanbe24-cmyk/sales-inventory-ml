package com.selvo.data;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.util.HashMap;
import java.util.Map;

/**
 * Average rating and recent units sold per product. Computed from all order lines, so it is
 * cached for a few minutes instead of being recalculated on every page.
 */
@Component
public class RatingCache {
    private static final long MAX_AGE_MS = 5 * 60 * 1000;

    private final JdbcTemplate jdbc;
    private Map<String, double[]> ratings = new HashMap<>();
    private Map<String, Integer> recentUnits = new HashMap<>();
    private long loadedAt = 0;

    public RatingCache(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public synchronized Map<String, double[]> ratings() {
        refreshIfOld();
        return ratings;
    }

    /** Units sold in the last 90 days of data (used for "popular" sorting). */
    public synchronized Map<String, Integer> recentUnits() {
        refreshIfOld();
        return recentUnits;
    }

    public synchronized void invalidate() {
        loadedAt = 0;
    }

    private void refreshIfOld() {
        if (System.currentTimeMillis() - loadedAt < MAX_AGE_MS) return;
        Map<String, double[]> r = new HashMap<>();
        jdbc.query("SELECT product_id, AVG(rating) AS avg_rating, COUNT(rating) AS n FROM order_item "
                + "WHERE rating IS NOT NULL GROUP BY product_id", rs -> {
            r.put(rs.getString("product_id"), new double[]{rs.getDouble("avg_rating"), rs.getInt("n")});
        });
        Map<String, Integer> u = new HashMap<>();
        java.sql.Date last = jdbc.queryForObject("SELECT MAX(order_date) FROM orders", java.sql.Date.class);
        if (last != null) {
            java.sql.Date from = java.sql.Date.valueOf(last.toLocalDate().minusDays(90));
            jdbc.query("SELECT i.product_id, SUM(i.quantity) AS units FROM order_item i JOIN orders o ON o.order_id = i.order_id "
                    + "WHERE o.order_date >= ? GROUP BY i.product_id", rs -> {
                u.put(rs.getString("product_id"), rs.getInt("units"));
            }, from);
        }
        ratings = r;
        recentUnits = u;
        loadedAt = System.currentTimeMillis();
    }
}
