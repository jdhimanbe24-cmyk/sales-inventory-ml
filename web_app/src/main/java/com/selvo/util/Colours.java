package com.selvo.util;

import java.util.HashMap;
import java.util.Map;

/** Colour name -> hex code, used to draw a colour swatch for each product (there are no photos). */
public final class Colours {
    private static final Map<String, String> HEX = new HashMap<>();

    static {
        String[][] pairs = {
                {"Black", "#1f1f1f"}, {"White", "#f4f3ef"}, {"Grey", "#8f9296"}, {"Grey Melange", "#a7a9ac"},
                {"Charcoal", "#3b3f45"}, {"Silver", "#c0c3c7"}, {"Transparent", "#e8eef2"}, {"Skin", "#e3b892"},
                {"Nude", "#d7a98c"}, {"Beige", "#d9c7a7"}, {"Brown", "#6f4a2f"}, {"Tan", "#b9875a"},
                {"Khaki", "#a89a6e"}, {"Camel", "#c19a6b"}, {"Olive", "#6b6b3a"}, {"Tortoise", "#7a4b28"},
                {"Mustard", "#d4a017"}, {"Gold", "#c9a227"}, {"Navy", "#1f2f56"}, {"Maroon", "#6d1f2c"},
                {"Bottle Green", "#1f4d36"}, {"Dark Blue", "#24365e"}, {"Mid Blue", "#4a6fa5"},
                {"Light Blue", "#9cbbd9"}, {"Denim Blue", "#3f5f8a"}, {"Sky Blue", "#8ec5e8"}, {"Red", "#c0392b"},
                {"Yellow", "#f1c40f"}, {"Coral", "#f27b6b"}, {"Turquoise", "#2bb3a8"}, {"Green", "#3c8d4a"},
                {"Mint Green", "#a8e0c5"}, {"Lavender", "#b9a7dd"}, {"Peach", "#f6c1a1"}, {"Pink", "#ef9ab5"},
        };
        for (String[] p : pairs) HEX.put(p[0], p[1]);
    }

    private Colours() {
    }

    public static String hex(Object colour) {
        return colour == null ? "#cfcfcf" : HEX.getOrDefault(colour.toString(), "#cfcfcf");
    }

    /** Dark text on light swatches, light text on dark ones. */
    public static String textOn(Object colour) {
        String h = hex(colour);
        int r = Integer.parseInt(h.substring(1, 3), 16), g = Integer.parseInt(h.substring(3, 5), 16),
                b = Integer.parseInt(h.substring(5, 7), 16);
        return (0.299 * r + 0.587 * g + 0.114 * b) > 150 ? "#1f1f1f" : "#ffffff";
    }
}
