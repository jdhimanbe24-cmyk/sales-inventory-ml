package com.selvo.util;

import java.io.BufferedReader;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;

/** Minimal CSV reader (handles quoted fields) that streams rows, so big files use little memory. */
public final class Csv {

    /** One CSV row, read by column name. */
    public static final class Row {
        private final Map<String, Integer> index;
        private final List<String> values;

        Row(Map<String, Integer> index, List<String> values) {
            this.index = index;
            this.values = values;
        }

        public boolean has(String column) {
            return index.containsKey(column);
        }

        /** Text value, or null if the column is missing or empty. */
        public String str(String column) {
            Integer i = index.get(column);
            if (i == null || i >= values.size()) return null;
            String v = values.get(i);
            return v == null || v.isEmpty() ? null : v;
        }

        public Integer integer(String column) {
            String v = str(column);
            return v == null ? null : (int) Math.round(Double.parseDouble(v));
        }

        public Double dbl(String column) {
            String v = str(column);
            return v == null ? null : Double.parseDouble(v);
        }
    }

    private Csv() {
    }

    public static boolean exists(Path file) {
        return Files.isRegularFile(file);
    }

    /** Calls handler for every data row. Returns the number of rows read. */
    public static long read(Path file, Consumer<Row> handler) throws IOException {
        long n = 0;
        try (BufferedReader in = Files.newBufferedReader(file, StandardCharsets.UTF_8)) {
            String header = in.readLine();
            if (header == null) return 0;
            if (header.startsWith("﻿")) header = header.substring(1);
            Map<String, Integer> index = new HashMap<>();
            List<String> names = split(header);
            for (int i = 0; i < names.size(); i++) index.put(names.get(i).trim(), i);
            String line;
            while ((line = in.readLine()) != null) {
                if (line.isEmpty()) continue;
                handler.accept(new Row(index, split(line)));
                n++;
            }
        }
        return n;
    }

    static List<String> split(String line) {
        List<String> out = new ArrayList<>();
        StringBuilder cur = new StringBuilder();
        boolean quoted = false;
        for (int i = 0; i < line.length(); i++) {
            char c = line.charAt(i);
            if (quoted) {
                if (c == '"' && i + 1 < line.length() && line.charAt(i + 1) == '"') {
                    cur.append('"');
                    i++;
                } else if (c == '"') {
                    quoted = false;
                } else {
                    cur.append(c);
                }
            } else if (c == '"') {
                quoted = true;
            } else if (c == ',') {
                out.add(cur.toString());
                cur.setLength(0);
            } else {
                cur.append(c);
            }
        }
        out.add(cur.toString());
        return out;
    }
}
