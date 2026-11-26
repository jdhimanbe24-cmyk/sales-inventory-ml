package com.selvo.data;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

import java.util.List;
import java.util.Map;

/** Reads the ML results (forecasts and recommendations) loaded by MlResultsLoader. */
@Repository
public class MlRepository {
    private final JdbcTemplate jdbc;
    private final ProductRepository products;

    public MlRepository(JdbcTemplate jdbc, ProductRepository products) {
        this.jdbc = jdbc;
        this.products = products;
    }

    /**
     * Forecast for one product. units_to_order is recalculated with the CURRENT stock
     * (forecast + safety stock - stock now), so it updates as soon as the manager restocks.
     */
    public Map<String, Object> forecast(String productId) {
        List<Map<String, Object>> r = jdbc.queryForList("SELECT f.*, p.stock AS stock_now, "
                + "GREATEST(0, CEIL(f.forecast_units + COALESCE(f.safety_stock, 0) - p.stock)) AS order_now "
                + "FROM product_forecast f JOIN product p ON p.product_id = f.product_id WHERE f.product_id = ?", productId);
        return r.isEmpty() ? null : r.get(0);
    }

    public List<Map<String, Object>> forecastSizes(String productId) {
        return jdbc.queryForList("SELECT size_label, share, forecast_units, units_to_order FROM product_forecast_size "
                + "WHERE product_id = ?", productId);
    }

    /** Store-wide forecast totals for the dashboard. */
    public Map<String, Object> forecastSummary() {
        return jdbc.queryForMap("SELECT MAX(f.forecast_month) AS forecast_month, COALESCE(SUM(f.forecast_units), 0) AS units, "
                + "COALESCE(SUM(f.units_this_month), 0) AS units_this_month, "
                + "COALESCE(SUM(GREATEST(0, CEIL(f.forecast_units + COALESCE(f.safety_stock, 0) - p.stock))), 0) AS to_order, "
                + "SUM(CASE WHEN f.alert LIKE 'Demand rising%' THEN 1 ELSE 0 END) AS rising, COUNT(*) AS products "
                + "FROM product_forecast f JOIN product p ON p.product_id = f.product_id");
    }

    /** Next-month forecast per category (dashboard chart). */
    public List<Map<String, Object>> forecastByCategory() {
        return jdbc.queryForList("SELECT p.category, SUM(f.forecast_units) AS units, SUM(f.units_this_month) AS units_this_month "
                + "FROM product_forecast f JOIN product p ON p.product_id = f.product_id GROUP BY p.category ORDER BY units DESC");
    }

    /**
     * All products with their forecast (manager product list), most urgent first.
     * filter: "rising" (demand rising), "order" (stock below forecast + safety stock), "new" (no forecast yet), or null.
     * Products added after the last retrain have no forecast yet (cold start) and show empty forecast columns.
     */
    public List<Map<String, Object>> productsWithForecast(String filter, String category) {
        String where = " WHERE 1=1";
        if ("rising".equals(filter)) where += " AND f.alert LIKE 'Demand rising%'";
        if ("order".equals(filter)) where += " AND f.forecast_units + COALESCE(f.safety_stock, 0) > p.stock";
        if ("new".equals(filter)) where += " AND f.product_id IS NULL";
        Object[] args = new Object[0];
        if (category != null && !category.isBlank()) {
            where += " AND p.category = ?";
            args = new Object[]{category};
        }
        return products.decorate(jdbc.queryForList("SELECT " + ProductRepository.COLUMNS + ", f.forecast_units, "
                + "f.units_this_month, f.demand_change, f.safety_stock, f.alert, "
                + "CASE WHEN f.product_id IS NULL THEN NULL "
                + "ELSE GREATEST(0, CEIL(f.forecast_units + COALESCE(f.safety_stock, 0) - p.stock)) END AS order_now "
                + "FROM product p LEFT JOIN product_forecast f ON f.product_id = p.product_id" + where
                + " ORDER BY COALESCE(GREATEST(0, CEIL(f.forecast_units + COALESCE(f.safety_stock, 0) - p.stock)), 0) DESC, "
                + "p.product_id", args));
    }

    /** A customer's recommendations with the reason to show, leaving out products they bought since. */
    public List<Map<String, Object>> recommendations(String customerId, int limit) {
        return products.decorate(jdbc.queryForList("SELECT " + ProductRepository.COLUMNS + ", r.reason, r.rank_no "
                + "FROM customer_recommendation r JOIN product p ON p.product_id = r.product_id "
                + "WHERE r.customer_id = ? AND p.active = TRUE AND p.product_id NOT IN ("
                + "  SELECT i.product_id FROM order_item i JOIN orders o ON o.order_id = i.order_id WHERE o.customer_id = ?) "
                + "ORDER BY r.rank_no LIMIT ?", customerId, customerId, limit));
    }

    /** Popular now for a gender (new customers, visitors). */
    public List<Map<String, Object>> popular(String gender, int limit) {
        return products.decorate(jdbc.queryForList("SELECT " + ProductRepository.COLUMNS + ", 'Trending now' AS reason "
                + "FROM popular_product pp JOIN product p ON p.product_id = pp.product_id "
                + "WHERE pp.gender = ? AND p.active = TRUE ORDER BY pp.rank_no LIMIT ?", gender, limit));
    }

    /** "You may also like" for a product page. */
    public List<Map<String, Object>> similar(String productId, int limit) {
        return products.decorate(jdbc.queryForList("SELECT " + ProductRepository.COLUMNS + ", s.similarity "
                + "FROM similar_product s JOIN product p ON p.product_id = s.similar_product_id "
                + "WHERE s.product_id = ? AND p.active = TRUE ORDER BY s.rank_no LIMIT ?", productId, limit));
    }

    /** Favourite category, average spend and usual sizes of a customer (null if unknown). */
    public Map<String, Object> profile(String customerId) {
        List<Map<String, Object>> r = jdbc.queryForList("SELECT * FROM customer_profile WHERE customer_id = ?", customerId);
        return r.isEmpty() ? null : r.get(0);
    }
}
