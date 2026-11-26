package com.selvo.data;

import com.selvo.util.Colours;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** Products: catalogue, search, adding products, stock and discounts. */
@Repository
public class ProductRepository {
    public static final String COLUMNS = "p.product_id, p.product_name, p.category, p.product_type, p.gender, p.colour, "
            + "p.pattern, p.fit, p.fabric, p.sizes, p.base_price, p.discount_pct, "
            + "ROUND(p.base_price * (1 - p.discount_pct)) AS sale_price, p.stock, p.launch_month, p.style_id, p.active";

    private final JdbcTemplate jdbc;
    private final RatingCache ratings;

    public ProductRepository(JdbcTemplate jdbc, RatingCache ratings) {
        this.jdbc = jdbc;
        this.ratings = ratings;
    }

    public Map<String, Object> find(String id) {
        List<Map<String, Object>> r = jdbc.queryForList("SELECT " + COLUMNS + " FROM product p WHERE p.product_id = ?", id);
        return r.isEmpty() ? null : decorate(r).get(0);
    }

    public List<String> categories() {
        return jdbc.queryForList("SELECT DISTINCT category FROM product WHERE active = TRUE ORDER BY category", String.class);
    }

    /**
     * Shop search. gender "Men"/"Women" also shows Unisex products. sort: popular, new, price_asc, price_desc.
     * The catalogue is small (hundreds of products), so filtering by text and sorting happen in Java.
     */
    public List<Map<String, Object>> search(String category, String gender, String q, String sort, boolean onlyActive) {
        StringBuilder sql = new StringBuilder("SELECT " + COLUMNS + " FROM product p WHERE 1=1");
        List<Object> args = new ArrayList<>();
        if (onlyActive) sql.append(" AND p.active = TRUE");
        if (category != null && !category.isBlank()) {
            sql.append(" AND p.category = ?");
            args.add(category);
        }
        if (gender != null && !gender.isBlank()) {
            sql.append(" AND (p.gender = ? OR p.gender = 'Unisex')");
            args.add(gender);
        }
        List<Map<String, Object>> rows = decorate(jdbc.queryForList(sql.toString(), args.toArray()));
        if (q != null && !q.isBlank()) {
            String[] words = q.toLowerCase(Locale.ROOT).trim().split("\\s+");
            rows.removeIf(r -> {
                String text = (r.get("product_name") + " " + r.get("category") + " " + r.get("product_type") + " "
                        + r.get("fabric") + " " + r.get("product_id")).toLowerCase(Locale.ROOT);
                for (String w : words) if (!text.contains(w)) return true;
                return false;
            });
        }
        Comparator<Map<String, Object>> order = switch (sort == null ? "popular" : sort) {
            case "new" -> Comparator.comparing((Map<String, Object> r) -> String.valueOf(r.get("launch_month"))).reversed();
            case "price_asc" -> Comparator.comparingDouble(r -> num(r.get("sale_price")));
            case "price_desc" -> Comparator.comparingDouble((Map<String, Object> r) -> num(r.get("sale_price"))).reversed();
            case "rating" -> Comparator.comparingDouble((Map<String, Object> r) -> num(r.get("rating"))).reversed();
            default -> Comparator.comparingDouble((Map<String, Object> r) -> num(r.get("recent_units"))).reversed();
        };
        rows.sort(order);
        return rows;
    }

    public String nextId() {
        String max = jdbc.queryForObject("SELECT MAX(product_id) FROM product", String.class);
        int next = max == null ? 1 : Integer.parseInt(max.substring(1)) + 1;
        return String.format("P%04d", next);
    }

    public String insert(String category, String type, String gender, String name, String colour, String pattern,
                         String fit, String fabric, String sizes, int price, int stock) {
        String id = nextId();
        String month = LocalDate.now().toString().substring(0, 7);
        jdbc.update("INSERT INTO product (product_id, style_id, category, product_type, gender, product_name, colour, "
                        + "pattern, fit, fabric, sizes, base_price, discount_pct, stock, launch_month, active) "
                        + "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0,?,?,TRUE)",
                id, "S" + id.substring(1), category, type, gender, name, colour, blank(pattern), blank(fit), blank(fabric),
                sizes, price, stock, month);
        return id;
    }

    public void addStock(String id, int units) {
        jdbc.update("UPDATE product SET stock = stock + ? WHERE product_id = ?", units, id);
    }

    public void setDiscount(String id, double discount) {
        jdbc.update("UPDATE product SET discount_pct = ? WHERE product_id = ?", discount, id);
    }

    public void setPrice(String id, int price) {
        jdbc.update("UPDATE product SET base_price = ? WHERE product_id = ?", price, id);
    }

    public void setActive(String id, boolean active) {
        jdbc.update("UPDATE product SET active = ? WHERE product_id = ?", active, id);
    }

    /** Distinct values of a column, for the "add product" form. */
    public List<String> distinct(String column) {
        if (!List.of("product_type", "colour", "pattern", "fit", "fabric", "sizes").contains(column)) {
            throw new IllegalArgumentException(column);
        }
        return jdbc.queryForList("SELECT DISTINCT " + column + " FROM product WHERE " + column + " IS NOT NULL ORDER BY "
                + column, String.class);
    }

    /** Adds rating, colour swatch and recent sales to product rows (for cards and sorting). */
    public List<Map<String, Object>> decorate(List<Map<String, Object>> rows) {
        Map<String, double[]> r = ratings.ratings();
        Map<String, Integer> recent = ratings.recentUnits();
        for (Map<String, Object> row : rows) {
            String id = (String) row.get("product_id");
            double[] rt = r.getOrDefault(id, new double[]{0, 0});
            row.put("rating", rt[1] > 0 ? Math.round(rt[0] * 10) / 10.0 : null);
            row.put("rating_count", (int) rt[1]);
            row.put("recent_units", recent.getOrDefault(id, 0));
            row.put("colour_hex", Colours.hex(row.get("colour")));
            row.put("colour_text", Colours.textOn(row.get("colour")));
            row.put("size_list", String.valueOf(row.get("sizes")).split("\\|"));
        }
        return rows;
    }

    public static Map<String, Object> mutable(Map<String, Object> m) {
        return m == null ? null : new HashMap<>(m);
    }

    private static double num(Object o) {
        return o == null ? 0 : ((Number) o).doubleValue();
    }

    private static String blank(String s) {
        return s == null || s.isBlank() ? null : s.trim();
    }
}
