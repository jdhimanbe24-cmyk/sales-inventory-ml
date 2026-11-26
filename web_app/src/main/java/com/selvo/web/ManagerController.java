package com.selvo.web;

import com.selvo.data.DataExporter;
import com.selvo.data.MlRepository;
import com.selvo.data.MlResultsLoader;
import com.selvo.data.ProductRepository;
import com.selvo.data.RatingCache;
import com.selvo.data.StatsRepository;
import com.selvo.service.MlClient;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Controller;
import org.springframework.ui.Model;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.mvc.support.RedirectAttributes;

import java.time.Month;
import java.time.format.TextStyle;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** The site manager side: dashboard, products with forecasts, one-page product report, what-if, stock. */
@Controller
public class ManagerController {
    private final ProductRepository products;
    private final StatsRepository stats;
    private final MlRepository ml;
    private final MlResultsLoader mlLoader;
    private final MlClient mlClient;
    private final DataExporter exporter;
    private final RatingCache ratings;

    public ManagerController(ProductRepository products, StatsRepository stats, MlRepository ml, MlResultsLoader mlLoader,
                             MlClient mlClient, DataExporter exporter, RatingCache ratings) {
        this.products = products;
        this.stats = stats;
        this.ml = ml;
        this.mlLoader = mlLoader;
        this.mlClient = mlClient;
        this.exporter = exporter;
        this.ratings = ratings;
    }

    private static String monthLabel(Object yr, Object mo) {
        return Month.of(((Number) mo).intValue()).getDisplayName(TextStyle.SHORT, Locale.ENGLISH) + " "
                + String.valueOf(yr).substring(2);
    }

    // ---------------- dashboard ----------------
    @GetMapping("/manager")
    public String dashboard(Model model) {
        List<Map<String, Object>> monthly = new ArrayList<>(stats.monthlySales());
        Map<String, Object> forecastSummary = ml.forecastSummary();
        // The dashboard compares against the last full month the forecast was built from. Orders placed live
        // after that month (a partly filled month) are counted separately so they do not distort the chart.
        Object fm = forecastSummary.get("forecast_month");
        long liveUnits = 0;
        if (fm != null && fm.toString().matches("\\d{4}-\\d{2}")) {
            int cutoff = Integer.parseInt(fm.toString().substring(0, 4)) * 12 + Integer.parseInt(fm.toString().substring(5)) - 1;
            for (java.util.Iterator<Map<String, Object>> it = monthly.iterator(); it.hasNext(); ) {
                Map<String, Object> m = it.next();
                int key = ((Number) m.get("yr")).intValue() * 12 + ((Number) m.get("mo")).intValue();
                if (key > cutoff) {
                    liveUnits += ((Number) m.get("units")).longValue();
                    it.remove();
                }
            }
        }
        model.addAttribute("liveUnits", liveUnits);
        List<String> labels = new ArrayList<>();
        List<Number> units = new ArrayList<>();
        List<Number> revenue = new ArrayList<>();
        for (Map<String, Object> m : monthly) {
            labels.add(monthLabel(m.get("yr"), m.get("mo")));
            units.add((Number) m.get("units"));
            revenue.add((Number) m.get("revenue"));
        }
        model.addAttribute("chartLabels", labels);
        model.addAttribute("chartUnits", units);
        model.addAttribute("chartRevenue", revenue);
        if (!monthly.isEmpty()) {
            Map<String, Object> last = monthly.get(monthly.size() - 1);
            model.addAttribute("lastMonth", last);
            model.addAttribute("lastMonthLabel", monthLabel(last.get("yr"), last.get("mo")));
            if (monthly.size() > 1) model.addAttribute("prevMonth", monthly.get(monthly.size() - 2));
            if (monthly.size() > 12) model.addAttribute("lastYearMonth", monthly.get(monthly.size() - 13));
            model.addAttribute("categorySales", stats.categorySales(((Number) last.get("yr")).intValue(),
                    ((Number) last.get("mo")).intValue()));
        }
        model.addAttribute("forecast", forecastSummary);
        model.addAttribute("forecastByCategory", ml.forecastByCategory());
        List<Map<String, Object>> rising = ml.productsWithForecast("rising", null);
        model.addAttribute("alerts", rising.subList(0, Math.min(10, rising.size())));
        model.addAttribute("totals", stats.storeTotals());
        return "manager/dashboard";
    }

    // ---------------- products ----------------
    @GetMapping("/manager/products")
    public String productList(@RequestParam(required = false) String category, @RequestParam(required = false) String filter,
                              @RequestParam(required = false) String q, Model model) {
        List<Map<String, Object>> rows = ml.productsWithForecast(filter, category);
        if (q != null && !q.isBlank()) {
            String needle = q.toLowerCase(Locale.ROOT);
            rows.removeIf(r -> !(r.get("product_name") + " " + r.get("product_id")).toLowerCase(Locale.ROOT).contains(needle));
        }
        model.addAttribute("rows", rows);
        model.addAttribute("category", category);
        model.addAttribute("filter", filter);
        model.addAttribute("q", q);
        return "manager/products";
    }

    /** One-page report for a product. With wiDiscount / wiPrice it also runs the what-if forecast. */
    @GetMapping("/manager/products/{id}")
    public String report(@PathVariable String id, @RequestParam(required = false) Double wiDiscount,
                         @RequestParam(required = false) Double wiPrice, Model model) {
        Map<String, Object> p = products.find(id);
        if (p == null) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        model.addAttribute("p", p);
        model.addAttribute("totals", stats.productTotals(id));

        List<Map<String, Object>> monthly = stats.productMonthly(id);
        List<String> labels = new ArrayList<>();
        List<Number> units = new ArrayList<>();
        for (Map<String, Object> m : monthly.subList(Math.max(0, monthly.size() - 24), monthly.size())) {
            labels.add(monthLabel(m.get("yr"), m.get("mo")));
            units.add((Number) m.get("units"));
        }
        Map<String, Object> forecast = ml.forecast(id);
        model.addAttribute("forecast", forecast);
        model.addAttribute("forecastSizes", ml.forecastSizes(id));
        model.addAttribute("chartLabels", labels);
        model.addAttribute("chartUnits", units);

        // units sold per size, in the product's own size order
        Map<String, Number> bySize = new java.util.HashMap<>();
        for (Map<String, Object> s : stats.productSizes(id)) bySize.put(String.valueOf(s.get("size_label")), (Number) s.get("units"));
        List<String> sizeLabels = new ArrayList<>(List.of((String[]) p.get("size_list")));
        List<Number> sizeUnits = new ArrayList<>();
        for (String s : sizeLabels) sizeUnits.add(bySize.getOrDefault(s, 0));
        model.addAttribute("sizeLabels", sizeLabels);
        model.addAttribute("sizeUnits", sizeUnits);

        model.addAttribute("reviews", stats.reviews(id, 5));
        model.addAttribute("breakdown", stats.ratingBreakdown(id));
        model.addAttribute("similar", ml.similar(id, 5));
        if (wiDiscount != null || wiPrice != null) {
            Double d = wiDiscount == null ? null : wiDiscount / 100.0;
            model.addAttribute("whatIf", mlClient.whatIf(id, d, wiPrice));
            model.addAttribute("wiDiscount", wiDiscount);
            model.addAttribute("wiPrice", wiPrice);
        }
        return "manager/product";
    }

    @PostMapping("/manager/products/{id}/restock")
    public String restock(@PathVariable String id, @RequestParam int units, RedirectAttributes flash) {
        if (units < 1 || units > 10000) {
            flash.addFlashAttribute("error", "Restock between 1 and 10,000 units.");
        } else {
            products.addStock(id, units);
            flash.addFlashAttribute("message", units + " units added to stock.");
        }
        return "redirect:/manager/products/" + id;
    }

    @PostMapping("/manager/products/{id}/pricing")
    public String pricing(@PathVariable String id, @RequestParam double discountPercent,
                          @RequestParam(required = false) Integer price, RedirectAttributes flash) {
        if (discountPercent < 0 || discountPercent > 90) {
            flash.addFlashAttribute("error", "Discount must be between 0 and 90%.");
        } else if (price != null && (price < 50 || price > 100000)) {
            flash.addFlashAttribute("error", "Price must be between Rs 50 and Rs 1,00,000.");
        } else {
            products.setDiscount(id, discountPercent / 100.0);
            if (price != null) products.setPrice(id, price);
            flash.addFlashAttribute("message", "Price and discount updated.");
        }
        return "redirect:/manager/products/" + id;
    }

    @PostMapping("/manager/products/{id}/active")
    public String active(@PathVariable String id, @RequestParam boolean active, RedirectAttributes flash) {
        products.setActive(id, active);
        flash.addFlashAttribute("message", active ? "Product is visible in the shop again." : "Product hidden from the shop.");
        return "redirect:/manager/products/" + id;
    }

    @GetMapping("/manager/products/new")
    public String newProduct(Model model) {
        model.addAttribute("types", products.distinct("product_type"));
        model.addAttribute("colours", products.distinct("colour"));
        model.addAttribute("fabrics", products.distinct("fabric"));
        model.addAttribute("sizeSets", products.distinct("sizes"));
        return "manager/product_form";
    }

    @PostMapping("/manager/products")
    public String addProduct(@RequestParam String category, @RequestParam String productType, @RequestParam String gender,
                             @RequestParam String colour, @RequestParam(required = false) String pattern,
                             @RequestParam(required = false) String fit, @RequestParam(required = false) String fabric,
                             @RequestParam String sizes, @RequestParam int price, @RequestParam int stock,
                             RedirectAttributes flash) {
        if (price < 50 || stock < 0 || colour.isBlank() || productType.isBlank()) {
            flash.addFlashAttribute("error", "Please fill in type, colour, a price of at least Rs 50 and stock.");
            return "redirect:/manager/products/new";
        }
        String name = String.join(" ", colour.trim(),
                pattern == null || pattern.isBlank() || "Solid".equalsIgnoreCase(pattern) ? "" : pattern.trim(),
                fit == null ? "" : fit.trim(), fabric == null ? "" : fabric.trim(), productType.trim()).replaceAll("\\s+", " ").trim();
        String id = products.insert(category, productType.trim(), gender, name, colour.trim(), pattern, fit, fabric,
                sizes, price, stock);
        flash.addFlashAttribute("message", "Product " + id + " added. It gets a forecast at the next monthly retrain; "
                + "until then the ML models treat it as a new product (cold start).");
        return "redirect:/manager/products/" + id;
    }

    // ---------------- orders and ML ----------------
    @GetMapping("/manager/orders")
    public String orders(Model model) {
        model.addAttribute("orders", stats.recentOrders(100));
        model.addAttribute("totals", stats.storeTotals());
        return "manager/orders";
    }

    @PostMapping("/manager/ml/refresh")
    public String refreshMl(RedirectAttributes flash) {
        try {
            String loaded = mlLoader.reload();
            ratings.invalidate();
            flash.addFlashAttribute("message", "ML results reloaded: " + loaded + ". " + mlClient.reload());
        } catch (Exception e) {
            flash.addFlashAttribute("error", "Could not reload ML results: " + e.getMessage());
        }
        return "redirect:/manager";
    }

    @PostMapping("/manager/ml/export")
    public String exportData(RedirectAttributes flash) {
        try {
            flash.addFlashAttribute("message", exporter.export());
        } catch (Exception e) {
            flash.addFlashAttribute("error", "Export failed: " + e.getMessage());
        }
        return "redirect:/manager";
    }
}
