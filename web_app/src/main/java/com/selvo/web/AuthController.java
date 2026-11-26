package com.selvo.web;

import com.selvo.security.SessionUser;
import com.selvo.service.AuthService;
import jakarta.servlet.http.HttpSession;
import org.springframework.stereotype.Controller;
import org.springframework.ui.Model;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestParam;

@Controller
public class AuthController {
    private final AuthService auth;

    public AuthController(AuthService auth) {
        this.auth = auth;
    }

    @GetMapping("/login")
    public String loginPage(@RequestParam(required = false) String next, Model model) {
        model.addAttribute("next", next);
        return "login";
    }

    @PostMapping("/login")
    public String login(@RequestParam String username, @RequestParam String password,
                        @RequestParam(required = false) String next, HttpSession session, Model model) {
        SessionUser user = auth.login(username, password);
        if (user == null) {
            model.addAttribute("error", "Wrong username or password.");
            model.addAttribute("next", next);
            model.addAttribute("username", username);
            return "login";
        }
        session.setAttribute(SessionUser.KEY, user);
        if (next != null && next.startsWith("/") && !next.startsWith("//")) return "redirect:" + next;
        return user.isManager() ? "redirect:/manager" : "redirect:/";
    }

    @GetMapping("/register")
    public String registerPage() {
        return "register";
    }

    @PostMapping("/register")
    public String register(@RequestParam String name, @RequestParam String email, @RequestParam String password,
                           @RequestParam(required = false) String gender, @RequestParam(required = false) String city,
                           HttpSession session, Model model) {
        String error = auth.register(name, email, password, gender, city);
        if (error != null) {
            model.addAttribute("error", error);
            model.addAttribute("name", name);
            model.addAttribute("email", email);
            model.addAttribute("city", city);
            return "register";
        }
        session.setAttribute(SessionUser.KEY, auth.userFor(email.trim()));
        return "redirect:/?welcome=1";
    }

    @PostMapping("/logout")
    public String logout(HttpSession session) {
        session.invalidate();
        return "redirect:/";
    }
}
