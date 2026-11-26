package com.selvo.web;

import com.selvo.data.MlRepository;
import com.selvo.data.ProductRepository;
import com.selvo.data.StatsRepository;
import com.selvo.security.SessionUser;
import com.selvo.service.ShopService;
import com.selvo.service.ShopService.ShopException;
import jakarta.servlet.http.HttpSession;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Controller;
import org.springframework.ui.Model;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.servlet.mvc.support.RedirectAttributes;

import java.util.List;
import java.util.Map;

/** The customer side: home, shop, product pages, likes, cart, checkout, orders, account. */
@Controller
public class ShopController {
    private static final int PAGE_SIZE = 24;

    private final ProductRepository products;
    private final MlRepository ml;
    private final StatsRepository stats;
    private final ShopService shop;

    public ShopController(ProductRepository products, MlRepository ml, StatsRepository stats, ShopService shop) {
        this.products = products;
        this.ml = ml;
        this.stats = stats;
        this.shop = shop;
    }

    private static SessionUser user(HttpSession session) {
        return (SessionUser) session.getAttribute(SessionUser.KEY);
    }

    // ---------------- browsing ----------------
    @GetMapping("/")
    public String home(@RequestParam(required = false) String gender, HttpSession session, Model model) {
        SessionUser u = user(session);
        if (u != null && u.isCustomer()) {
            List<Map<String, Object>> recs = ml.recommendations(u.getCustomerId(), 10);
            boolean personal = !recs.isEmpty();
            if (!personal) recs = ml.popular(u.getGender() == null ? "Women" : u.getGender(), 10);
            model.addAttribute("recs", recs);
            model.addAttribute("personal", personal);
            model.addAttribute("profile", ml.profile(u.getCustomerId()));
        } else {
            String g = "Men".equals(gender) ? "Men" : "Women";
            model.addAttribute("recs", ml.popular(g, 10));
            model.addAttribute("personal", false);
            model.addAttribute("gender", g);
        }
        List<Map<String, Object>> newest = products.search(null, null, null, "new", true);
        model.addAttribute("newArrivals", newest.subList(0, Math.min(5, newest.size())));
        return "shop/home";
    }

    @GetMapping("/shop")
    public String shop(@RequestParam(required = false) String category, @RequestParam(required = false) String gender,
                       @RequestParam(required = false) String q, @RequestParam(defaultValue = "popular") String sort,
                       @RequestParam(defaultValue = "1") int page, Model model) {
        List<Map<String, Object>> all = products.search(category, gender, q, sort, true);
        int pages = Math.max(1, (all.size() + PAGE_SIZE - 1) / PAGE_SIZE);
        page = Math.max(1, Math.min(page, pages));
        model.addAttribute("products", all.subList((page - 1) * PAGE_SIZE, Math.min(page * PAGE_SIZE, all.size())));
        model.addAttribute("total", all.size());
        model.addAttribute("page", page);
        model.addAttribute("pages", pages);
        model.addAttribute("category", category);
        model.addAttribute("gender", gender);
        model.addAttribute("q", q);
        model.addAttribute("sort", sort);
        return "shop/list";
    }

    @GetMapping("/product/{id}")
    public String product(@PathVariable String id, HttpSession session, Model model) {
        Map<String, Object> p = products.find(id);
        if (p == null || !Boolean.TRUE.equals(p.get("active"))) throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        SessionUser u = user(session);
        String system = ShopService.sizeSystem((String[]) p.get("size_list"));
        model.addAttribute("p", p);
        model.addAttribute("sizeSystem", system);
        model.addAttribute("similar", ml.similar(id, 5));
        model.addAttribute("reviews", stats.reviews(id, 6));
        model.addAttribute("breakdown", stats.ratingBreakdown(id));
        if (u != null && u.isCustomer()) {
            model.addAttribute("liked", shop.isLiked(u.getCustomerId(), id));
            Map<String, Object> prof = ml.profile(u.getCustomerId());
            Object suggested = prof == null ? null : prof.get("usual_size_" + system);
            if (suggested != null && List.of((String[]) p.get("size_list")).contains(suggested.toString())) {
                model.addAttribute("suggestedSize", suggested.toString());
            }
        }
        return "shop/product";
    }

    // ---------------- likes ----------------
    @PostMapping("/likes/toggle")
    public String toggleLike(@RequestParam String productId, @RequestParam(defaultValue = "/likes") String back,
                             HttpSession session) {
        shop.toggleLike(user(session).getCustomerId(), productId);
        return "redirect:" + safe(back);
    }

    @GetMapping("/likes")
    public String likes(HttpSession session, Model model) {
        model.addAttribute("products", shop.likes(user(session).getCustomerId()));
        return "shop/likes";
    }

    // ---------------- cart and checkout ----------------
    @PostMapping("/cart/add")
    public String addToCart(@RequestParam String productId, @RequestParam(required = false) String size,
                            @RequestParam(defaultValue = "1") int quantity, HttpSession session, RedirectAttributes flash) {
        try {
            shop.addToCart(user(session).getCustomerId(), productId, size, quantity);
            flash.addFlashAttribute("message", "Added to your cart.");
            return "redirect:/cart";
        } catch (ShopException e) {
            flash.addFlashAttribute("error", e.getMessage());
            return "redirect:/product/" + productId;
        }
    }

    @GetMapping("/cart")
    public String cart(HttpSession session, Model model) {
        String cid = user(session).getCustomerId();
        List<Map<String, Object>> lines = shop.cart(cid);
        double total = lines.stream().mapToDouble(l -> ((Number) l.get("line_total")).doubleValue()).sum();
        model.addAttribute("lines", lines);
        model.addAttribute("total", total);
        model.addAttribute("customer", shop.customer(cid));
        return "shop/cart";
    }

    @PostMapping("/cart/update")
    public String updateCart(@RequestParam long cartId, @RequestParam int quantity, HttpSession session) {
        shop.updateCartLine(user(session).getCustomerId(), cartId, quantity);
        return "redirect:/cart";
    }

    @PostMapping("/checkout")
    public String checkout(HttpSession session, RedirectAttributes flash) {
        try {
            String orderId = shop.checkout(user(session).getCustomerId());
            flash.addFlashAttribute("message", "Thank you! Order " + orderId + " is placed and paid from your wallet.");
            return "redirect:/orders";
        } catch (ShopException e) {
            flash.addFlashAttribute("error", e.getMessage());
            return "redirect:/cart";
        }
    }

    // ---------------- orders, ratings, account ----------------
    @GetMapping("/orders")
    public String orders(HttpSession session, Model model) {
        model.addAttribute("orders", shop.orders(user(session).getCustomerId(), 30));
        return "shop/orders";
    }

    @PostMapping("/orders/rate")
    public String rate(@RequestParam long itemId, @RequestParam int stars, HttpSession session, RedirectAttributes flash) {
        try {
            shop.rate(user(session).getCustomerId(), itemId, stars);
            flash.addFlashAttribute("message", "Thanks for your rating.");
        } catch (ShopException e) {
            flash.addFlashAttribute("error", e.getMessage());
        }
        return "redirect:/orders";
    }

    @GetMapping("/account")
    public String account(HttpSession session, Model model) {
        String cid = user(session).getCustomerId();
        model.addAttribute("customer", shop.customer(cid));
        model.addAttribute("profile", ml.profile(cid));
        return "shop/account";
    }

    @PostMapping("/account/topup")
    public String topUp(@RequestParam int amount, HttpSession session, RedirectAttributes flash) {
        try {
            shop.topUp(user(session).getCustomerId(), amount);
            flash.addFlashAttribute("message", "Rs " + amount + " added to your wallet.");
        } catch (ShopException e) {
            flash.addFlashAttribute("error", e.getMessage());
        }
        return "redirect:/account";
    }

    /** Only allow redirects to pages of this site. */
    private static String safe(String path) {
        return path != null && path.startsWith("/") && !path.startsWith("//") ? path : "/";
    }
}
