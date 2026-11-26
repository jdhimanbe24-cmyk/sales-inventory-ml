package com.selvo.security;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerInterceptor;

import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;

/** Keeps manager pages for the manager and account pages for logged-in customers. */
@Component
public class AuthInterceptor implements HandlerInterceptor {

    @Override
    public boolean preHandle(HttpServletRequest req, HttpServletResponse res, Object handler) throws Exception {
        String path = req.getRequestURI().substring(req.getContextPath().length());
        SessionUser user = (SessionUser) req.getSession().getAttribute(SessionUser.KEY);
        boolean managerArea = path.startsWith("/manager");
        if (user == null) {
            String back = path + (req.getQueryString() != null && "GET".equals(req.getMethod()) ? "?" + req.getQueryString() : "");
            res.sendRedirect(req.getContextPath() + "/login?next=" + URLEncoder.encode(back, StandardCharsets.UTF_8));
            return false;
        }
        if (managerArea && !user.isManager()) {
            res.sendError(HttpServletResponse.SC_FORBIDDEN, "Manager only");
            return false;
        }
        if (!managerArea && !user.isCustomer()) {
            res.sendRedirect(req.getContextPath() + "/manager");   // the manager has no cart or wallet
            return false;
        }
        return true;
    }
}
