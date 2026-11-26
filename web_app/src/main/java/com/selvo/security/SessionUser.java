package com.selvo.security;

import java.io.Serializable;

/** The logged-in user, kept in the HTTP session. */
public class SessionUser implements Serializable {
    public static final String KEY = "user";

    private final String username;
    private final String role;          // MANAGER or CUSTOMER
    private final String customerId;    // null for the manager
    private final String displayName;
    private final String gender;

    public SessionUser(String username, String role, String customerId, String displayName, String gender) {
        this.username = username;
        this.role = role;
        this.customerId = customerId;
        this.displayName = displayName;
        this.gender = gender;
    }

    public String getUsername() { return username; }
    public String getRole() { return role; }
    public String getCustomerId() { return customerId; }
    public String getDisplayName() { return displayName; }
    public String getGender() { return gender; }
    public boolean isManager() { return "MANAGER".equals(role); }
    public boolean isCustomer() { return "CUSTOMER".equals(role); }
}
