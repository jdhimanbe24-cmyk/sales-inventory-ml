package com.selvo.service;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.web.client.HttpStatusCodeException;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

import java.util.HashMap;
import java.util.Map;

/**
 * Calls the Python ML service (ml_service/app.py) for live results: the what-if tool and
 * reloading the models after a retrain. Everything else comes from the database.
 */
@Service
public class MlClient {
    private final RestTemplate rest;
    private final String baseUrl;

    public MlClient(RestTemplate rest, @Value("${selvo.ml-service-url}") String baseUrl) {
        this.rest = rest;
        this.baseUrl = baseUrl;
    }

    /** Forecast for next month with a different discount and/or price. Contains "error" if it failed. */
    @SuppressWarnings("unchecked")
    public Map<String, Object> whatIf(String productId, Double discount, Double price) {
        StringBuilder url = new StringBuilder(baseUrl + "/forecast/" + productId + "/whatif?");
        if (discount != null) url.append("discount=").append(discount).append('&');
        if (price != null) url.append("price=").append(price);
        try {
            return rest.getForObject(url.toString(), Map.class);
        } catch (HttpStatusCodeException e) {
            return error("The ML service answered: " + e.getResponseBodyAsString());
        } catch (RestClientException e) {
            return error("The ML service is not running. Start it with: python ml_service\\app.py");
        }
    }

    /** Asks the ML service to reload its model files. Returns a status message. */
    public String reload() {
        try {
            rest.postForObject(baseUrl + "/reload", null, Map.class);
            return "ML service reloaded.";
        } catch (RestClientException e) {
            return "ML service not running (it will load the new models when started).";
        }
    }

    private static Map<String, Object> error(String message) {
        Map<String, Object> m = new HashMap<>();
        m.put("error", message);
        return m;
    }
}
