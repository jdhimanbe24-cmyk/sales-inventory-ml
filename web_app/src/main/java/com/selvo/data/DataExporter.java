package com.selvo.data;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;

/**
 * Writes everything in the database (including new shop orders, likes and cart adds) as CSV files
 * with exactly the same columns as data/raw, so the Python ML pipeline can retrain on live data:
 * copy the exported files into data/raw, then run the monthly update (see ml_service/README.md).
 */
@Component
public class DataExporter {
    private final JdbcTemplate jdbc;
    private final Path exportDir;

    public DataExporter(JdbcTemplate jdbc, @Value("${selvo.export-dir}") String exportDir) {
        this.jdbc = jdbc;
        this.exportDir = Path.of(exportDir);
    }

    public String export() throws IOException {
        Files.createDirectories(exportDir);
        List<String> done = new ArrayList<>();
        String thisMonth = LocalDate.now().toString().substring(0, 7);
        done.add(write("products.csv", "product_id,style_id,category,type,gender,product_name,colour,pattern,fit,fabric,"
                + "sizes,base_price,launch_month", "SELECT product_id, style_id, category, product_type, gender, product_name, "
                + "colour, pattern, fit, fabric, sizes, base_price, launch_month FROM product ORDER BY product_id"));
        done.add(write("customers.csv", "customer_id,gender,age_group,city,city_tier,region,signup_date",
                "SELECT customer_id, gender, age_group, city, city_tier, region, signup_date FROM customer ORDER BY customer_id"));
        done.add(write("orders.csv", "order_id,order_item_id,order_date,customer_id,product_id,size,quantity,unit_price,"
                + "discount_pct,price_paid,returned,rating", "SELECT o.order_id, CONCAT('OI', i.id), "
                + "o.order_date, o.customer_id, i.product_id, i.size_label, i.quantity, i.unit_price, i.discount_pct, "
                + "i.price_paid, CASE WHEN i.returned THEN 1 ELSE 0 END, i.rating FROM orders o "
                + "JOIN order_item i ON i.order_id = o.order_id ORDER BY o.order_date, o.order_id, i.id"));
        done.add(write("likes.csv", "customer_id,product_id,liked_at",
                "SELECT customer_id, product_id, liked_at FROM product_like ORDER BY liked_at"));
        done.add(write("cart_adds.csv", "customer_id,product_id,size,added_at",
                "SELECT customer_id, product_id, size_label, added_at FROM cart_event ORDER BY added_at, id"));
        // monthly price and stock: save this month's snapshot (so history builds up month by month), then export
        snapshotThisMonth(thisMonth);
        done.add(write("pricing.csv", "product_id,month,list_price,discount_pct",
                "SELECT product_id, month_label, list_price, discount_pct FROM product_month_status ORDER BY product_id, month_label"));
        done.add(write("inventory.csv", "product_id,month,opening_stock,restocked_units,closing_stock,stockout",
                "SELECT product_id, month_label, opening_stock, restocked_units, closing_stock, "
                        + "CASE WHEN stockout THEN 1 ELSE 0 END FROM product_month_status ORDER BY product_id, month_label"));
        return "Exported to " + exportDir.toAbsolutePath() + ": " + String.join(", ", done);
    }

    /** Price, discount and stock of every product this month (opening stock = stock now + units sold this month). */
    private void snapshotThisMonth(String month) {
        int y = Integer.parseInt(month.substring(0, 4)), m = Integer.parseInt(month.substring(5, 7));
        jdbc.update("DELETE FROM product_month_status WHERE month_label = ?", month);
        jdbc.update("INSERT INTO product_month_status (product_id, month_label, list_price, discount_pct, opening_stock, "
                + "restocked_units, closing_stock, stockout) SELECT p.product_id, ?, p.base_price, p.discount_pct, "
                + "p.stock + COALESCE((SELECT SUM(i.quantity) FROM order_item i JOIN orders o ON o.order_id = i.order_id "
                + "WHERE i.product_id = p.product_id AND YEAR(o.order_date) = ? AND MONTH(o.order_date) = ?), 0), "
                + "0, p.stock, CASE WHEN p.stock <= 0 THEN TRUE ELSE FALSE END FROM product p", month, y, m);
    }

    private String write(String file, String header, String sql, Object... args) throws IOException {
        Path path = exportDir.resolve(file);
        long[] n = {0};
        try (BufferedWriter out = Files.newBufferedWriter(path, StandardCharsets.UTF_8)) {
            out.write(header);
            out.newLine();
            jdbc.query(sql, rs -> {
                int cols = rs.getMetaData().getColumnCount();
                StringBuilder line = new StringBuilder();
                for (int c = 1; c <= cols; c++) {
                    if (c > 1) line.append(',');
                    String v = rs.getString(c);
                    if (v != null) line.append(v.contains(",") || v.contains("\"") ? "\"" + v.replace("\"", "\"\"") + "\"" : v);
                }
                try {
                    out.write(line.toString());
                    out.newLine();
                } catch (IOException e) {
                    throw new IllegalStateException(e);
                }
                n[0]++;
            }, args);
        }
        return file + " (" + n[0] + " rows)";
    }
}
