package com.selvo.service;

import com.selvo.security.Passwords;
import com.selvo.security.SessionUser;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.sql.Date;
import java.time.LocalDate;
import java.util.List;
import java.util.Map;

/** Login and registration. */
@Service
public class AuthService {
    private final JdbcTemplate jdbc;
    private final String demoPassword;
    private final BigDecimal startingWallet;

    public AuthService(JdbcTemplate jdbc, @Value("${selvo.demo-password}") String demoPassword,
                       @Value("${selvo.starting-wallet}") BigDecimal startingWallet) {
        this.jdbc = jdbc;
        this.demoPassword = demoPassword;
        this.startingWallet = startingWallet;
    }

    /** Returns the user, or null if the username/password is wrong. */
    @Transactional
    public SessionUser login(String username, String password) {
        if (username == null || password == null) return null;
        username = username.trim();
        if (username.matches("(?i)c\\d{5}")) username = username.toUpperCase();   // customer ids: c00003 = C00003
        List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT username, password_hash, role, customer_id FROM app_user WHERE username = ?", username);
        if (rows.isEmpty()) {
            // imported customers (C00001 ...) have no account yet: first login with the demo password creates it
            String id = username.toUpperCase();
            Integer exists = jdbc.queryForObject("SELECT COUNT(*) FROM customer WHERE customer_id = ?", Integer.class, id);
            if (exists != null && exists == 1 && demoPassword.equals(password)) {
                jdbc.update("INSERT INTO app_user (username, password_hash, role, customer_id) VALUES (?, ?, 'CUSTOMER', ?)",
                        id, Passwords.hash(password), id);
                return toUser(id, "CUSTOMER", id);
            }
            return null;
        }
        Map<String, Object> u = rows.get(0);
        if (!Passwords.matches(password, (String) u.get("password_hash"))) return null;
        return toUser((String) u.get("username"), (String) u.get("role"), (String) u.get("customer_id"));
    }

    /** Creates a new customer and account. Returns an error message, or null on success. */
    @Transactional
    public String register(String name, String email, String password, String gender, String city) {
        if (name == null || name.isBlank() || email == null || !email.contains("@")) return "Please enter your name and a valid email.";
        if (password == null || password.length() < 6) return "The password needs at least 6 characters.";
        if (!"Men".equals(gender) && !"Women".equals(gender)) return "Please choose Men or Women.";
        Integer taken = jdbc.queryForObject("SELECT COUNT(*) FROM app_user WHERE username = ?", Integer.class, email.trim());
        if (taken != null && taken > 0) return "An account with this email already exists.";
        String max = jdbc.queryForObject("SELECT MAX(customer_id) FROM customer", String.class);
        int next = max == null ? 1 : Integer.parseInt(max.substring(1)) + 1;
        String id = String.format("C%05d", next);
        jdbc.update("INSERT INTO customer (customer_id, full_name, email, gender, city, signup_date, wallet_balance) "
                + "VALUES (?,?,?,?,?,?,?)", id, name.trim(), email.trim(), gender, city, Date.valueOf(LocalDate.now()), startingWallet);
        jdbc.update("INSERT INTO app_user (username, password_hash, role, customer_id) VALUES (?, ?, 'CUSTOMER', ?)",
                email.trim(), Passwords.hash(password), id);
        return null;
    }

    public SessionUser userFor(String username) {
        Map<String, Object> u = jdbc.queryForMap("SELECT username, role, customer_id FROM app_user WHERE username = ?", username);
        return toUser((String) u.get("username"), (String) u.get("role"), (String) u.get("customer_id"));
    }

    private SessionUser toUser(String username, String role, String customerId) {
        if (customerId == null) return new SessionUser(username, role, null, "Store manager", null);
        try {
            Map<String, Object> c = jdbc.queryForMap("SELECT full_name, gender FROM customer WHERE customer_id = ?", customerId);
            return new SessionUser(username, role, customerId, (String) c.get("full_name"), (String) c.get("gender"));
        } catch (EmptyResultDataAccessException e) {
            return new SessionUser(username, role, customerId, customerId, null);
        }
    }
}
