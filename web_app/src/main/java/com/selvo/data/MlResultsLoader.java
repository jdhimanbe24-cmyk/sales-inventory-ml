package com.selvo.data;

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
import org.springframework.transaction.annotation.Transactional;

import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

/**
 * Loads the results of the Python ML scripts (reports/forecasting, reports/recommendation) into the
 * database, so pages can show forecasts and recommendations quickly. Runs on start and when the
 * manager presses "Refresh ML results" after the monthly retrain.
 */
@Component
@Order(2)
public class MlResultsLoader implements ApplicationRunner {
    private static final Logger log = LoggerFactory.getLogger(MlResultsLoader.class);

    private final JdbcTemplate jdbc;
    private final Path forecasting;
    private final Path recommendation;

    public MlResultsLoader(JdbcTemplate jdbc, @Value("${selvo.reports-dir}") String reportsDir) {
        this.jdbc = jdbc;
        this.forecasting = Path.of(reportsDir, "forecasting");
        this.recommendation = Path.of(reportsDir, "recommendation");
    }

    @Override
    public void run(ApplicationArguments args) {
        try {
            log.info("ML results: {}", reload());
        } catch (Exception e) {
            log.warn("Could not load ML results: {}", e.getMessage());
        }
    }

    /** Replaces all ML tables with the current files. Returns a short summary. */
    @Transactional
    public String reload() throws Exception {
        List<String> done = new ArrayList<>();

        Path f = forecasting.resolve("forecast_next_month.csv");
        if (Csv.exists(f)) {
            jdbc.update("DELETE FROM product_forecast");
            try (Batch b = new Batch(jdbc, "INSERT INTO product_forecast (product_id, forecast_month, units_this_month, "
                    + "forecast_units, demand_change, safety_stock, stock_at_forecast, units_to_order, alert) VALUES (?,?,?,?,?,?,?,?,?)")) {
                Csv.read(f, r -> b.add(r.str("product_id"), r.str("forecast_month"), r.integer("units_this_month"),
                        r.dbl("forecast_units"), r.dbl("demand_change"), r.dbl("safety_stock"), r.integer("stock_now"),
                        r.integer("units_to_order"), r.str("alert")));
                b.flush();
                done.add(b.total() + " forecasts");
            }
        }
        f = forecasting.resolve("forecast_by_size.csv");
        if (Csv.exists(f)) {
            jdbc.update("DELETE FROM product_forecast_size");
            try (Batch b = new Batch(jdbc, "INSERT INTO product_forecast_size (product_id, size_label, share, forecast_units, "
                    + "units_to_order) VALUES (?,?,?,?,?)")) {
                Csv.read(f, r -> b.add(r.str("product_id"), r.str("size"), r.dbl("share"), r.dbl("forecast_units"),
                        r.integer("units_to_order")));
                b.flush();
                done.add(b.total() + " size forecasts");
            }
        }
        f = recommendation.resolve("recommendations_top10.csv");
        if (Csv.exists(f)) {
            jdbc.update("DELETE FROM customer_recommendation");
            try (Batch b = new Batch(jdbc, "INSERT INTO customer_recommendation (customer_id, rank_no, product_id, reason) VALUES (?,?,?,?)")) {
                Csv.read(f, r -> b.add(r.str("customer_id"), r.integer("rank"), r.str("product_id"), r.str("reason")));
                b.flush();
                done.add(b.total() + " recommendations");
            }
        }
        f = recommendation.resolve("similar_products.csv");
        if (Csv.exists(f)) {
            jdbc.update("DELETE FROM similar_product");
            try (Batch b = new Batch(jdbc, "INSERT INTO similar_product (product_id, rank_no, similar_product_id, similarity) VALUES (?,?,?,?)")) {
                Csv.read(f, r -> b.add(r.str("product_id"), r.integer("rank"), r.str("similar_product_id"), r.dbl("similarity")));
                b.flush();
                done.add(b.total() + " similar-product links");
            }
        }
        f = recommendation.resolve("popular_now.csv");
        if (Csv.exists(f)) {
            jdbc.update("DELETE FROM popular_product");
            try (Batch b = new Batch(jdbc, "INSERT INTO popular_product (gender, rank_no, product_id, popularity) VALUES (?,?,?,?)")) {
                Csv.read(f, r -> b.add(r.str("gender"), r.integer("rank"), r.str("product_id"), r.dbl("popularity")));
                b.flush();
                done.add(b.total() + " popular items");
            }
        }
        f = recommendation.resolve("customer_profiles.csv");
        if (Csv.exists(f)) {
            jdbc.update("DELETE FROM customer_profile");
            try (Batch b = new Batch(jdbc, "INSERT INTO customer_profile (customer_id, favourite_category, avg_spend, "
                    + "usual_size_letter, usual_size_waist, usual_size_shoe, n_interactions) VALUES (?,?,?,?,?,?,?)")) {
                Csv.read(f, r -> b.add(r.str("customer_id"), r.str("favourite_category"), r.dbl("avg_spend"),
                        sizeText(r.str("usual_size_letter")), sizeText(r.str("usual_size_waist")),
                        sizeText(r.str("usual_size_shoe")), r.integer("n_interactions")));
                b.flush();
                done.add(b.total() + " customer profiles");
            }
        }
        return done.isEmpty() ? "no ML result files found in " + forecasting.getParent().toAbsolutePath() : String.join(", ", done);
    }

    /** "32.0" -> "32" (pandas may write numeric sizes as decimals). */
    private static String sizeText(String s) {
        if (s == null) return null;
        return s.endsWith(".0") ? s.substring(0, s.length() - 2) : s;
    }
}
