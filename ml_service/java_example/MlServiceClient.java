package com.selvo.ml;

import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

/**
 * Calls the Python ML service (ml_service/app.py) from the Spring Boot app.
 *
 * Put this in application.properties:
 *     ml.service.url=http://127.0.0.1:8000
 *
 * Every method returns the JSON as a Jackson JsonNode (Spring Boot already includes Jackson),
 * or null if the ML service is not running - so a page still loads without ML data.
 *
 * Example in a controller:
 *     JsonNode f = mlService.forecast("P0012");
 *     model.addAttribute("forecastUnits", f.get("forecast_units").asDouble());
 *     model.addAttribute("unitsToOrder", f.get("units_to_order").asInt());
 *     model.addAttribute("alert", f.get("alert").asText());
 */
@Service
public class MlServiceClient {

    private final RestTemplate rest = new RestTemplate();
    private final String baseUrl;

    public MlServiceClient(@Value("${ml.service.url:http://127.0.0.1:8000}") String baseUrl) {
        this.baseUrl = baseUrl;
    }

    private JsonNode get(String path) {
        try {
            return rest.getForObject(baseUrl + path, JsonNode.class);
        } catch (RestClientException e) {
            return null;   // service down or product/customer unknown -> show the page without ML data
        }
    }

    /** Site manager: next-month forecast, sizes, units to order, alert, last 12 months of sales. */
    public JsonNode forecast(String productId) {
        return get("/forecast/" + productId);
    }

    /** Site manager: "what if I set a 30% discount / a new price?" (discount 0.30 = 30%). */
    public JsonNode whatIf(String productId, Double discount, Double price) {
        StringBuilder q = new StringBuilder("/forecast/" + productId + "/whatif?");
        if (discount != null) q.append("discount=").append(discount).append("&");
        if (price != null) q.append("price=").append(price);
        return get(q.toString());
    }

    /** Site manager dashboard: all forecasts, optionally one category and/or alert ("rising"). */
    public JsonNode forecasts(String category, String alert) {
        StringBuilder q = new StringBuilder("/forecasts?");
        if (category != null) q.append("category=").append(category.replace(" ", "%20")).append("&");
        if (alert != null) q.append("alert=").append(alert);
        return get(q.toString());
    }

    /** Customer home page: personalised products with a reason to show. */
    public JsonNode recommendations(String customerId, int k) {
        return get("/recommendations/" + customerId + "?k=" + k);
    }

    /** Brand-new customer (no history yet): popular items for their gender ("Men" / "Women"). */
    public JsonNode recommendationsForNewCustomer(String gender, int k) {
        return get("/recommendations/new?gender=" + gender + "&k=" + k);
    }

    /** Product page: "You may also like". */
    public JsonNode similar(String productId, int k) {
        return get("/similar/" + productId + "?k=" + k);
    }

    /** Size guide: the customer's usual sizes, favourite category and average spend. */
    public JsonNode customerProfile(String customerId) {
        return get("/customers/" + customerId + "/profile");
    }
}
