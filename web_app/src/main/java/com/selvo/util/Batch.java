package com.selvo.util;

import org.springframework.jdbc.core.JdbcTemplate;

import java.util.ArrayList;
import java.util.List;

/** Collects rows and inserts them in batches of 5000 (fast bulk loading with JdbcTemplate). */
public final class Batch implements AutoCloseable {
    private static final int SIZE = 5000;
    private final JdbcTemplate jdbc;
    private final String sql;
    private final List<Object[]> rows = new ArrayList<>(SIZE);
    private long total = 0;

    public Batch(JdbcTemplate jdbc, String sql) {
        this.jdbc = jdbc;
        this.sql = sql;
    }

    public void add(Object... values) {
        rows.add(values);
        if (rows.size() >= SIZE) flush();
    }

    public void flush() {
        if (!rows.isEmpty()) {
            jdbc.batchUpdate(sql, rows);
            total += rows.size();
            rows.clear();
        }
    }

    public long total() {
        return total;
    }

    @Override
    public void close() {
        flush();
    }
}
