package com.selvo.web;

import com.selvo.data.ProductRepository;
import com.selvo.security.SessionUser;
import com.selvo.service.ShopService;
import jakarta.servlet.http.HttpSession;
import org.springframework.web.bind.annotation.ControllerAdvice;
import org.springframework.web.bind.annotation.ModelAttribute;

import java.util.List;

/** Values every page needs: the logged-in user, cart count and category menu. */
@ControllerAdvice
public class GlobalModel {
    private final ShopService shop;
    private final ProductRepository products;

    public GlobalModel(ShopService shop, ProductRepository products) {
        this.shop = shop;
        this.products = products;
    }

    @ModelAttribute("me")
    public SessionUser me(HttpSession session) {
        return (SessionUser) session.getAttribute(SessionUser.KEY);
    }

    @ModelAttribute("cartCount")
    public int cartCount(HttpSession session) {
        SessionUser u = (SessionUser) session.getAttribute(SessionUser.KEY);
        return u != null && u.isCustomer() ? shop.cartCount(u.getCustomerId()) : 0;
    }

    @ModelAttribute("menuCategories")
    public List<String> menuCategories() {
        return products.categories();
    }
}
