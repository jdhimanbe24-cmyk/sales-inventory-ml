package com.selvo.service;

import com.selvo.data.ProductRepository;
import com.selvo.data.RatingCache;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.sql.Date;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;

/** Customer actions: likes, cart, checkout (wallet payment), orders, ratings, wallet. */
@Service
public class ShopService {
    private final JdbcTemplate jdbc;
    private final ProductRepository products;
    private final RatingCache ratings;

    public ShopService(JdbcTemplate jdbc, ProductRepository products, RatingCache ratings) {
        this.jdbc = jdbc;
        this.products = products;
        this.ratings = ratings;
    }

    /** Thrown when something the customer asked for cannot be done; the message is shown to them. */
    public static class ShopException extends RuntimeException {
        public ShopException(String message) {
            super(message);
        }
    }

    // ---------------- likes ----------------
    /** Likes or un-likes a product. Returns true if it is now liked. */
    @Transactional
    public boolean toggleLike(String customerId, String productId) {
        int removed = jdbc.update("DELETE FROM product_like WHERE customer_id = ? AND product_id = ?", customerId, productId);
        if (removed > 0) return false;
        jdbc.update("INSERT INTO product_like (customer_id, product_id, liked_at) VALUES (?,?,?)",
                customerId, productId, Date.valueOf(LocalDate.now()));
        return true;
    }

    public boolean isLiked(String customerId, String productId) {
        Integer n = jdbc.queryForObject("SELECT COUNT(*) FROM product_like WHERE customer_id = ? AND product_id = ?",
                Integer.class, customerId, productId);
        return n != null && n > 0;
    }

    public List<Map<String, Object>> likes(String customerId) {
        return products.decorate(jdbc.queryForList("SELECT " + ProductRepository.COLUMNS + ", l.liked_at FROM product_like l "
                + "JOIN product p ON p.product_id = l.product_id WHERE l.customer_id = ? ORDER BY l.liked_at DESC", customerId));
    }

    // ---------------- cart ----------------
    @Transactional
    public void addToCart(String customerId, String productId, String size, int quantity) {
        Map<String, Object> p = products.find(productId);
        if (p == null || !Boolean.TRUE.equals(p.get("active"))) throw new ShopException("This product is not available.");
        if (size == null || !Arrays.asList((String[]) p.get("size_list")).contains(size)) {
            throw new ShopException("Please choose a size.");
        }
        if (quantity < 1 || quantity > 10) throw new ShopException("Quantity must be between 1 and 10.");
        int updated = jdbc.update("UPDATE cart_item SET quantity = quantity + ? WHERE customer_id = ? AND product_id = ? "
                + "AND size_label = ?", quantity, customerId, productId, size);
        if (updated == 0) {
            jdbc.update("INSERT INTO cart_item (customer_id, product_id, size_label, quantity) VALUES (?,?,?,?)",
                    customerId, productId, size, quantity);
        }
        // every add-to-cart is also a signal for the ML models
        jdbc.update("INSERT INTO cart_event (customer_id, product_id, size_label, added_at) VALUES (?,?,?,?)",
                customerId, productId, size, Date.valueOf(LocalDate.now()));
    }

    public List<Map<String, Object>> cart(String customerId) {
        return products.decorate(jdbc.queryForList("SELECT " + ProductRepository.COLUMNS + ", c.id AS cart_id, c.size_label, "
                + "c.quantity, ROUND(p.base_price * (1 - p.discount_pct)) * c.quantity AS line_total FROM cart_item c "
                + "JOIN product p ON p.product_id = c.product_id WHERE c.customer_id = ? ORDER BY c.id", customerId));
    }

    public int cartCount(String customerId) {
        Integer n = jdbc.queryForObject("SELECT COALESCE(SUM(quantity), 0) FROM cart_item WHERE customer_id = ?",
                Integer.class, customerId);
        return n == null ? 0 : n;
    }

    public void updateCartLine(String customerId, long cartId, int quantity) {
        if (quantity <= 0) {
            jdbc.update("DELETE FROM cart_item WHERE id = ? AND customer_id = ?", cartId, customerId);
        } else {
            jdbc.update("UPDATE cart_item SET quantity = ? WHERE id = ? AND customer_id = ?", Math.min(quantity, 10), cartId, customerId);
        }
    }

    // ---------------- checkout ----------------
    /**
     * Pays for the whole cart from the customer's wallet: checks stock and balance, creates the
     * order, takes the money from the customer, credits the store owner's account, reduces stock
     * and empties the cart - all in one transaction (all or nothing). Returns the new order id.
     */
    @Transactional
    public synchronized String checkout(String customerId) {
        List<Map<String, Object>> lines = cart(customerId);
        if (lines.isEmpty()) throw new ShopException("Your cart is empty.");
        BigDecimal total = BigDecimal.ZERO;
        for (Map<String, Object> l : lines) {
            int stock = ((Number) l.get("stock")).intValue();
            int qty = ((Number) l.get("quantity")).intValue();
            if (qty > stock) {
                throw new ShopException("Only " + stock + " left of " + l.get("product_name") + ". Please reduce the quantity.");
            }
            total = total.add(new BigDecimal(l.get("line_total").toString()));
        }
        BigDecimal wallet = jdbc.queryForObject("SELECT wallet_balance FROM customer WHERE customer_id = ?",
                BigDecimal.class, customerId);
        if (wallet == null || wallet.compareTo(total) < 0) {
            throw new ShopException("Not enough money in your wallet (balance Rs " + wallet + ", total Rs " + total
                    + "). Add money on the Account page.");
        }
        String max = jdbc.queryForObject("SELECT MAX(order_id) FROM orders", String.class);
        long next = max == null ? 1 : Long.parseLong(max.substring(1)) + 1;
        String orderId = String.format("O%07d", next);
        Date today = Date.valueOf(LocalDate.now());
        jdbc.update("INSERT INTO orders (order_id, customer_id, order_date, total_amount) VALUES (?,?,?,?)",
                orderId, customerId, today, total);
        for (Map<String, Object> l : lines) {
            int qty = ((Number) l.get("quantity")).intValue();
            int salePrice = ((Number) l.get("sale_price")).intValue();
            jdbc.update("INSERT INTO order_item (order_id, product_id, size_label, quantity, unit_price, discount_pct, "
                            + "price_paid, returned, rating) VALUES (?,?,?,?,?,?,?,FALSE,NULL)",
                    orderId, l.get("product_id"), l.get("size_label"), qty, l.get("base_price"), l.get("discount_pct"), salePrice);
            jdbc.update("UPDATE product SET stock = stock - ? WHERE product_id = ?", qty, l.get("product_id"));
        }
        jdbc.update("UPDATE customer SET wallet_balance = wallet_balance - ? WHERE customer_id = ?", total, customerId);
        jdbc.update("UPDATE store_account SET balance = balance + ? WHERE id = 1", total);
        jdbc.update("DELETE FROM cart_item WHERE customer_id = ?", customerId);
        ratings.invalidate();
        return orderId;
    }

    // ---------------- orders and ratings ----------------
    /** The customer's orders (newest first), each with its items under "items". */
    public List<Map<String, Object>> orders(String customerId, int limit) {
        List<Map<String, Object>> orders = jdbc.queryForList("SELECT order_id, order_date, total_amount FROM orders "
                + "WHERE customer_id = ? ORDER BY order_date DESC, order_id DESC LIMIT ?", customerId, limit);
        for (Map<String, Object> o : orders) {
            o.put("items", products.decorate(jdbc.queryForList("SELECT " + ProductRepository.COLUMNS + ", i.id AS item_id, "
                    + "i.size_label, i.quantity, i.price_paid, i.rating AS my_rating, i.returned FROM order_item i "
                    + "JOIN product p ON p.product_id = i.product_id WHERE i.order_id = ? ORDER BY i.id", o.get("order_id"))));
        }
        return orders;
    }

    @Transactional
    public void rate(String customerId, long itemId, int stars) {
        if (stars < 1 || stars > 5) throw new ShopException("Rating must be 1 to 5 stars.");
        int n = jdbc.update("UPDATE order_item SET rating = ? WHERE id = ? AND order_id IN "
                + "(SELECT order_id FROM orders WHERE customer_id = ?)", stars, itemId, customerId);
        if (n == 0) throw new ShopException("You can only rate products you bought.");
        ratings.invalidate();
    }

    // ---------------- wallet ----------------
    public Map<String, Object> customer(String customerId) {
        return jdbc.queryForMap("SELECT * FROM customer WHERE customer_id = ?", customerId);
    }

    /** Adds money to the wallet (simulated payment; no real money is involved). */
    @Transactional
    public void topUp(String customerId, int amount) {
        if (amount < 100 || amount > 50000) throw new ShopException("Add between Rs 100 and Rs 50,000 at a time.");
        jdbc.update("UPDATE customer SET wallet_balance = wallet_balance + ? WHERE customer_id = ?", amount, customerId);
    }

    /** Which size system a product uses: letter (S/M/L), waist (28/30), shoe (UK 6/7), free. */
    public static String sizeSystem(String[] sizes) {
        List<String> s = new ArrayList<>(Arrays.asList(sizes));
        if (s.contains("Free Size")) return "free";
        if (s.contains("M") || s.contains("S")) return "letter";
        if (s.contains("5") || s.contains("6") || s.contains("11")) return "shoe";
        return "waist";
    }
}
