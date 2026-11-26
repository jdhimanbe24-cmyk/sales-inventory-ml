package com.selvo.util;

import java.util.Locale;

/**
 * Draws a product picture as SVG from the product's data: a garment shape for the product type,
 * filled with its colour and pattern (stripes, checks, floral, prints, knit...), with seams and
 * details. Every product - including ones the manager adds later - gets a picture automatically.
 *
 * All drawing is in a 240 x 240 box. Pure Java: no files, no internet.
 */
public final class ProductImage {

    private ProductImage() {
    }

    /** Silhouette (filled with colour + pattern), detail lines, and where a chest print goes. */
    private record Shape(String body, String details, double printX, double printY, double printScale) {
    }

    // ------------------------------------------------------------------ garment shapes
    private static final String TEE = "M88 40Q120 58 152 40L196 62L182 100L162 92L162 206L78 206L78 92L58 100L44 62Z";
    private static final String TEE_DETAILS = "M88 40Q120 62 152 40M78 92L78 206M162 92L162 206";
    private static final String LONG = "M88 40Q120 58 152 40L184 50Q198 58 201 76L212 172L190 176L172 100L164 102L164 206"
            + "L76 206L76 102L68 100L50 176L28 172L39 76Q42 58 56 50Z";
    private static final String LONG_CUFFS = "M190 168L211 165M50 168L29 165M76 196L164 196";
    private static final String TANK = "M92 36L104 36Q120 72 136 36L148 36Q150 72 166 86L166 206L74 206L74 86Q90 72 92 36Z";
    private static final String CAMI = "M78 84Q120 96 162 84L168 206L72 206Z";
    private static final String CROP = "M88 40Q120 58 152 40L196 62L182 100L162 92L162 142L78 142L78 92L58 100L44 62Z";
    private static final String TUBE = "M74 80Q120 92 166 80L168 158Q120 166 72 158Z";
    private static final String KURTA = "M90 38Q120 50 150 38L184 50Q198 58 201 76L212 172L190 176L172 100L166 102L172 228"
            + "L68 228L74 102L68 100L50 176L28 172L39 76Q42 58 56 50Z";
    private static final String COAT = "M88 40Q120 58 152 40L184 50Q198 58 201 76L212 172L190 176L172 100L166 102L170 228"
            + "L70 228L74 102L68 100L50 176L28 172L39 76Q42 58 56 50Z";
    private static final String SUNDRESS = "M92 34L100 34L104 66Q120 72 136 66L140 34L148 34L150 78Q152 100 144 112"
            + "L182 214Q120 226 58 214L96 112Q88 100 90 78Z";
    private static final String MAXI = "M92 24L100 24L104 56Q120 62 136 56L140 24L148 24L150 68Q152 90 144 102"
            + "L170 230Q120 236 70 230L96 102Q88 90 90 68Z";
    private static final String KNIT_DRESS = "M90 30Q120 46 150 30L182 42Q196 50 199 68L208 160L188 164L172 92L160 96"
            + "Q156 130 166 228L74 228Q84 130 80 96L68 92L52 164L32 160L41 68Q44 50 58 42Z";
    private static final String ROMPER = "M88 34Q120 52 152 34L190 54L178 88L160 82L162 150L170 206L126 206L120 172"
            + "L114 206L70 206L78 150L80 82L62 88L50 54Z";
    private static final String MINI_SKIRT = "M82 64L158 64L174 168Q120 176 66 168Z";
    private static final String ALINE = "M88 50L152 50L186 206Q120 216 54 206Z";
    private static final String SHORTS = "M70 56L170 56L180 154L128 154L120 104L112 154L60 154Z";
    private static final String TROUSERS = "M78 26L162 26L168 222L130 222L120 84L110 222L72 222Z";
    private static final String JOGGERS = "M76 26L164 26L166 196L162 222L130 222L128 196L120 84L112 196L110 222L78 222L74 196Z";
    private static final String LEGGINGS = "M86 26L154 26L150 222L128 222L120 82L112 222L90 222Z";
    private static final String STOCKINGS = "M88 18L118 18L114 196Q114 214 98 216L76 216Q70 206 84 198Z"
            + "M122 18L152 18L156 198Q170 206 164 216L142 216Q126 214 126 196Z";
    private static final String SWIMSUIT = "M92 38L102 38Q120 68 138 38L148 38Q150 92 156 112L160 152Q138 158 128 182"
            + "L112 182Q102 158 80 152L84 112Q90 92 92 38Z";
    private static final String BIKINI = "M74 70Q98 58 116 86Q100 104 76 98Z M166 70Q142 58 124 86Q140 104 164 98Z"
            + "M82 136L158 136Q156 156 132 176L108 176Q84 156 82 136Z";

    private static Shape shapeFor(String type) {
        String t = type == null ? "" : type.toLowerCase(Locale.ROOT);
        switch (t) {
            case "polo shirt":
                return new Shape(TEE, TEE_DETAILS + "M120 50L120 92M104 46L120 66L136 46", 120, 120, 1);
            case "henley shirt":
                return new Shape(TEE, TEE_DETAILS + "M120 52L120 96", 120, 128, 1);
            case "hawaiian shirt":
                return new Shape(TEE, "M78 92L78 206M162 92L162 206M98 42L120 80L142 42M120 80L120 206", 120, 130, 1);
            case "tank top":
                return new Shape(TANK, "M104 36Q120 72 136 36", 120, 130, 0.9);
            case "camisole":
                return new Shape(CAMI, "M86 86L96 30M154 86L144 30", 120, 130, 0.8);
            case "crop top":
                return new Shape(CROP, "M88 40Q120 62 152 40", 120, 96, 0.8);
            case "tube top":
                return new Shape(TUBE, "M74 90Q120 102 166 90", 120, 122, 0.7);
            case "men kurta":
                return new Shape(KURTA, "M108 40L108 34L132 34L132 40M120 44L120 108M190 168L211 165M50 168L29 165"
                        + "M74 190L68 228M166 190L172 228", 120, 140, 1);
            case "flannel shirt":
                return new Shape(LONG, LONG_CUFFS + "M98 42L120 72L142 42M120 72L120 206M90 104L108 104L108 122L90 122Z",
                        120, 130, 1);
            case "hoodie":
                return new Shape("M92 44Q90 12 120 10Q150 12 148 44Z" + LONG,
                        LONG_CUFFS + "M98 46Q120 30 142 46M112 58L110 92M128 58L130 92M90 150L150 150L156 190L84 190Z",
                        120, 118, 0.9);
            case "turtleneck":
                return new Shape("M100 24L140 24L142 46L98 46Z" + LONG, LONG_CUFFS + "M100 32L140 32M99 40L141 40", 120, 126, 1);
            case "sweatshirt": case "pullover": case "heavy knit sweater": case "thermal top": case "rash guard":
            case "thermal set":
                return new Shape(LONG, LONG_CUFFS + "M88 40Q120 62 152 40", 120, 124, 1);
            case "long cardigan":
                return new Shape(COAT, "M190 168L211 165M50 168L29 165M88 40L120 130L120 228M152 40L120 130"
                        + "M126 140L126 140M126 160L126 160M126 180L126 180", 120, 150, 0.8);
            case "bomber jacket": case "fleece jacket":
                return new Shape(LONG, "M190 168L211 165M50 168L29 165M76 194L164 194M120 46L120 206"
                        + "M96 40Q120 54 144 40", 96, 120, 0.6);
            case "puffer coat":
                return new Shape(COAT, "M190 168L211 165M50 168L29 165M120 46L120 228M74 100L166 100M74 132L166 132"
                        + "M72 164L168 164M70 196L170 196M50 110L66 112M48 140L62 142M174 112L190 110M178 142L192 140",
                        96, 116, 0.5);
            case "parka":
                return new Shape("M90 46Q86 10 120 8Q154 10 150 46Z" + COAT, "M190 168L211 165M50 168L29 165"
                        + "M120 46L120 228M84 150L104 150L104 176L84 176ZM136 150L156 150L156 176L136 176Z", 96, 116, 0.5);
            case "trench coat":
                return new Shape(COAT, "M190 168L211 165M50 168L29 165M88 40L110 96L120 228M152 40L130 96M74 140L166 140"
                        + "M74 150L166 150M108 120L108 120M132 120L132 120M108 172L108 172M132 172L132 172", 96, 116, 0.5);
            case "denim jacket":
                return new Shape(LONG, LONG_CUFFS + "M98 42L120 66L142 42M120 66L120 206M86 92L110 92L108 118L88 118Z"
                        + "M130 92L154 92L152 118L132 118ZM76 132L164 132", 120, 120, 0);
            case "leather jacket":
                return new Shape(LONG, LONG_CUFFS + "M96 42L112 80L104 92M144 42L128 70L136 84M128 70L132 206"
                        + "M84 150L104 140M156 150L138 140", 120, 120, 0);
            case "sundress":
                return new Shape(SUNDRESS, "M104 66Q120 72 136 66M96 112Q120 120 144 112", 120, 160, 0);
            case "maxi dress":
                return new Shape(MAXI, "M104 56Q120 62 136 56M96 102Q120 110 144 102", 120, 160, 0);
            case "knit dress":
                return new Shape(KNIT_DRESS, "M90 30Q120 50 150 30M188 156L207 153M52 156L33 153", 120, 130, 0);
            case "romper":
                return new Shape(ROMPER, "M88 34Q120 56 152 34M80 120L160 120M120 172L120 150", 120, 100, 0.6);
            case "mini skirt":
                return new Shape(MINI_SKIRT, "M82 64L158 64L159 76L81 76Z", 120, 0, 0);
            case "a-line skirt":
                return new Shape(ALINE, "M88 50L152 50L153 62L87 62Z", 120, 0, 0);
            case "cargo shorts":
                return new Shape(SHORTS, "M70 56L170 56L171 68L69 68ZM120 68L120 104M64 100L84 100L86 130L62 130Z"
                        + "M176 100L156 100L154 130L178 130Z", 120, 0, 0);
            case "denim shorts":
                return new Shape(SHORTS, "M70 56L170 56L171 68L69 68ZM120 68L120 104M78 70Q86 90 100 70M162 70Q154 90 140 70",
                        120, 0, 0);
            case "board shorts":
                return new Shape(SHORTS, "M70 56L170 56L171 70L69 70ZM114 70L110 92M126 70L130 92", 120, 0, 0);
            case "jeans": case "jeggings": case "linen trousers": case "corduroy trousers":
                return new Shape(t.equals("jeggings") ? LEGGINGS : TROUSERS,
                        "M78 26L162 26L163 38L77 38ZM120 38L120 84M84 40Q92 60 106 40M156 40Q148 60 134 40", 120, 0, 0);
            case "joggers": case "tracksuit":
                return new Shape(JOGGERS, "M76 26L164 26L165 40L75 40ZM112 40L110 62M128 40L130 62M74 196L112 196"
                        + "M128 196L166 196" + (t.equals("tracksuit") ? "M80 44L78 190M160 44L162 190" : ""), 120, 0, 0);
            case "leggings": case "thermal bottom":
                return new Shape(LEGGINGS, "M86 26L154 26L154 38L86 38Z", 120, 0, 0);
            case "stockings":
                return new Shape(STOCKINGS, "M88 30L118 30M122 30L152 30", 120, 0, 0);
            case "swimsuit":
                return new Shape(SWIMSUIT, "M102 38Q120 68 138 38", 120, 0, 0);
            case "bikini":
                return new Shape(BIKINI, "M76 98L66 62M164 98L174 62M116 86Q120 82 124 86", 120, 0, 0);
            case "board shorts ":
            default:
                return new Shape(TEE, TEE_DETAILS, 120, 124, 1);
        }
    }

    // ------------------------------------------------------------------ colour helpers
    private static int[] rgb(String hex) {
        return new int[]{Integer.parseInt(hex.substring(1, 3), 16), Integer.parseInt(hex.substring(3, 5), 16),
                Integer.parseInt(hex.substring(5, 7), 16)};
    }

    /** Mix the colour with white (amount > 0) or black (amount < 0). */
    private static String shade(String hex, double amount) {
        int[] c = rgb(hex);
        StringBuilder out = new StringBuilder("#");
        for (int v : c) {
            double r = amount >= 0 ? v + (255 - v) * amount : v * (1 + amount);
            out.append(String.format("%02x", (int) Math.max(0, Math.min(255, Math.round(r)))));
        }
        return out.toString();
    }

    private static boolean isLight(String hex) {
        int[] c = rgb(hex);
        return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2] > 150;
    }

    /** A colour that shows up well on top of the base colour (for prints and stripes). */
    private static String contrast(String hex) {
        return isLight(hex) ? shade(hex, -0.55) : shade(hex, 0.75);
    }

    // ------------------------------------------------------------------ patterns
    /** SVG <pattern> fill for the garment, or null for a plain colour. */
    private static String patternDef(String pattern, String base, String fabric) {
        String p = pattern == null ? "" : pattern.toLowerCase(Locale.ROOT);
        String f = fabric == null ? "" : fabric.toLowerCase(Locale.ROOT);
        String c2 = contrast(base);
        String soft = isLight(base) ? shade(base, -0.12) : shade(base, 0.14);
        switch (p) {
            case "striped":
                return "<pattern id='pt' width='16' height='16' patternUnits='userSpaceOnUse'>"
                        + "<rect width='16' height='16' fill='" + base + "'/><rect y='10' width='16' height='6' fill='" + c2 + "'/></pattern>";
            case "checked": case "buffalo check":
                int s = p.equals("checked") ? 18 : 28;
                return "<pattern id='pt' width='" + s + "' height='" + s + "' patternUnits='userSpaceOnUse'>"
                        + "<rect width='" + s + "' height='" + s + "' fill='" + base + "'/>"
                        + "<rect width='" + s / 2 + "' height='" + s + "' fill='" + c2 + "' opacity='0.45'/>"
                        + "<rect width='" + s + "' height='" + s / 2 + "' fill='" + c2 + "' opacity='0.45'/></pattern>";
            case "floral":
                return "<pattern id='pt' width='34' height='34' patternUnits='userSpaceOnUse'>"
                        + "<rect width='34' height='34' fill='" + base + "'/>" + flower(9, 9, c2) + flower(26, 26, soft.equals(c2) ? c2 : shade(c2, 0.2))
                        + "</pattern>";
            case "polka dot":
                return "<pattern id='pt' width='20' height='20' patternUnits='userSpaceOnUse'>"
                        + "<rect width='20' height='20' fill='" + base + "'/><circle cx='5' cy='5' r='3.2' fill='" + c2 + "'/>"
                        + "<circle cx='15' cy='15' r='3.2' fill='" + c2 + "'/></pattern>";
            case "tropical": case "leaf":
                return "<pattern id='pt' width='44' height='44' patternUnits='userSpaceOnUse'>"
                        + "<rect width='44' height='44' fill='" + base + "'/>"
                        + "<ellipse cx='12' cy='14' rx='10' ry='4' fill='" + shade("#2f8f4e", isLight(base) ? 0 : 0.2) + "' transform='rotate(-35 12 14)'/>"
                        + "<ellipse cx='32' cy='32' rx='10' ry='4' fill='" + shade("#2f8f4e", 0.25) + "' transform='rotate(40 32 32)'/>"
                        + "<circle cx='34' cy='10' r='4' fill='#f27b6b'/><circle cx='10' cy='36' r='3' fill='#f1c40f'/></pattern>";
            case "tie-dye":
                return "<radialGradient id='pt' cx='50%' cy='45%' r='65%'><stop offset='0' stop-color='" + shade(base, 0.6) + "'/>"
                        + "<stop offset='0.25' stop-color='" + base + "'/><stop offset='0.45' stop-color='" + shade(base, 0.45) + "'/>"
                        + "<stop offset='0.7' stop-color='" + shade(base, -0.15) + "'/><stop offset='1' stop-color='" + shade(base, 0.3) + "'/></radialGradient>";
            case "colour-block":
                return "<linearGradient id='pt' x1='0' y1='0' x2='0' y2='1'><stop offset='0.52' stop-color='" + base + "'/>"
                        + "<stop offset='0.52' stop-color='" + c2 + "'/></linearGradient>";
            case "pleated": case "rib knit":
                return "<pattern id='pt' width='8' height='8' patternUnits='userSpaceOnUse'>"
                        + "<rect width='8' height='8' fill='" + base + "'/><rect width='2' height='8' fill='" + soft + "'/></pattern>";
            case "cable knit":
                return "<pattern id='pt' width='22' height='22' patternUnits='userSpaceOnUse'>"
                        + "<rect width='22' height='22' fill='" + base + "'/><path d='M5 0Q16 5.5 5 11Q16 16.5 5 22M17 0Q6 5.5 17 11Q6 16.5 17 22'"
                        + " stroke='" + soft + "' stroke-width='2.5' fill='none'/></pattern>";
            case "fair isle": case "open knit": case "textured":
                return "<pattern id='pt' width='16' height='16' patternUnits='userSpaceOnUse'>"
                        + "<rect width='16' height='16' fill='" + base + "'/><path d='M8 2L14 8L8 14L2 8Z' fill='none' stroke='" + c2
                        + "' stroke-width='1.4' opacity='0.7'/></pattern>";
            case "block print": case "ethnic motif":
                return "<pattern id='pt' width='26' height='26' patternUnits='userSpaceOnUse'>"
                        + "<rect width='26' height='26' fill='" + base + "'/><path d='M13 4Q20 10 13 20Q6 10 13 4Z' fill='" + c2 + "' opacity='0.85'/>"
                        + "<circle cx='3' cy='23' r='1.6' fill='" + c2 + "'/><circle cx='23' cy='23' r='1.6' fill='" + c2 + "'/></pattern>";
            case "chikankari": case "embroidered":
                return "<pattern id='pt' width='22' height='22' patternUnits='userSpaceOnUse'>"
                        + "<rect width='22' height='22' fill='" + base + "'/>" + flower(11, 11, isLight(base) ? "#ffffff" : shade(base, 0.6)) + "</pattern>";
            case "self design":
                return "<pattern id='pt' width='14' height='14' patternUnits='userSpaceOnUse'>"
                        + "<rect width='14' height='14' fill='" + base + "'/><path d='M7 1L13 7L7 13L1 7Z' fill='" + soft + "'/></pattern>";
            default:
                break;
        }
        if (f.contains("denim")) {
            return "<pattern id='pt' width='6' height='6' patternUnits='userSpaceOnUse'>"
                    + "<rect width='6' height='6' fill='" + base + "'/><path d='M0 6L6 0' stroke='" + shade(base, 0.12) + "' stroke-width='1'/></pattern>";
        }
        if (f.contains("corduroy")) {
            return "<pattern id='pt' width='6' height='6' patternUnits='userSpaceOnUse'>"
                    + "<rect width='6' height='6' fill='" + base + "'/><rect width='2' height='6' fill='" + shade(base, -0.12) + "'/></pattern>";
        }
        if (f.contains("waffle") || f.contains("thermal")) {
            return "<pattern id='pt' width='8' height='8' patternUnits='userSpaceOnUse'>"
                    + "<rect width='8' height='8' fill='" + base + "'/><rect x='1' y='1' width='6' height='6' fill='none' stroke='"
                    + soft + "' stroke-width='1'/></pattern>";
        }
        return null;
    }

    private static String flower(double x, double y, String c) {
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < 5; i++) {
            double a = Math.toRadians(i * 72);
            b.append(String.format(Locale.ROOT, "<circle cx='%.1f' cy='%.1f' r='2.8' fill='%s'/>",
                    x + 4 * Math.cos(a), y + 4 * Math.sin(a), c));
        }
        return b.append(String.format(Locale.ROOT, "<circle cx='%.1f' cy='%.1f' r='2' fill='#f6d365'/>", x, y)).toString();
    }

    /** Chest print for graphic / typography / anime / abstract tops. */
    private static String chestPrint(String pattern, String base, Shape s) {
        String p = pattern == null ? "" : pattern.toLowerCase(Locale.ROOT);
        if (s.printScale() <= 0) return "";
        String c = contrast(base);
        String inner;
        switch (p) {
            case "graphic":
                inner = "<circle cx='0' cy='-4' r='20' fill='none' stroke='" + c + "' stroke-width='4'/>"
                        + "<path d='M-14 12L0 -16L14 12Z' fill='" + c + "'/>";
                break;
            case "typography":
                inner = "<text x='0' y='-2' text-anchor='middle' font-family='Arial Black,Arial,sans-serif' font-weight='900' "
                        + "font-size='19' fill='" + c + "'>KETRO</text><text x='0' y='16' text-anchor='middle' "
                        + "font-family='Arial,sans-serif' font-weight='700' font-size='9' letter-spacing='2' fill='" + c + "'>EST. 2026</text>";
                break;
            case "anime":
                inner = "<circle cx='0' cy='0' r='22' fill='" + c + "'/><circle cx='-8' cy='-3' r='5' fill='" + base + "'/>"
                        + "<circle cx='8' cy='-3' r='5' fill='" + base + "'/><path d='M-8 9Q0 15 8 9' stroke='" + base
                        + "' stroke-width='3' fill='none'/><path d='M-22 -8L-30 -26L-12 -18Z M22 -8L30 -26L12 -18Z' fill='" + c + "'/>";
                break;
            case "abstract":
                inner = "<rect x='-22' y='-18' width='22' height='22' fill='" + c + "'/><circle cx='8' cy='4' r='14' fill='none' "
                        + "stroke='" + c + "' stroke-width='4'/><path d='M-24 20L24 -24' stroke='#f27b6b' stroke-width='4'/>";
                break;
            default:
                return "";
        }
        return String.format(Locale.ROOT, "<g transform='translate(%.1f %.1f) scale(%.2f)'>%s</g>",
                s.printX(), s.printY(), s.printScale(), inner);
    }

    // ------------------------------------------------------------------ accessories
    private static String accessory(String type, String base, String style) {
        String t = type.toLowerCase(Locale.ROOT);
        String st = style == null ? "" : style.toLowerCase(Locale.ROOT);
        String line = shade(base, isLight(base) ? -0.45 : 0.35);
        StringBuilder g = new StringBuilder();
        if (t.equals("sandals")) {
            // top view of a pair: footbed wider at the toes, narrower at the heel
            String sole = "M0 0C17 0 26 13 26 33C26 56 20 74 20 96C20 116 13 128 2 128C-9 128 -16 116 -16 96"
                    + "C-16 74 -22 56 -20 33C-18 13 -11 0 0 0Z";
            String bed = shade(base, isLight(base) ? -0.08 : 0.55);
            for (int side = 0; side < 2; side++) {
                double x = side == 0 ? 90 : 150;
                String flip = side == 0 ? "" : " scale(-1 1)";
                g.append("<g transform='translate(").append(x).append(" 50)").append(flip).append("'>");
                g.append("<path d='").append(sole).append("' fill='").append(shade(base, -0.35)).append("' transform='translate(0 3)'/>");
                g.append("<path d='").append(sole).append("' fill='").append(bed).append("' stroke='").append(line)
                        .append("' stroke-width='1.5'/>");
                switch (st) {
                    case "flip-flop":
                        g.append("<path d='M4 14Q-14 30 -18 52M4 14Q22 30 24 50' stroke='").append(base)
                                .append("' stroke-width='6' stroke-linecap='round' fill='none'/><circle cx='4' cy='14' r='4' fill='")
                                .append(base).append("'/>");
                        break;
                    case "strappy":
                        g.append("<path d='M-19 30L25 24M-18 50L24 46M-15 98L19 98' stroke='").append(base)
                                .append("' stroke-width='6' stroke-linecap='round' fill='none'/>");
                        break;
                    case "sports":
                        g.append("<rect x='-21' y='26' width='48' height='16' rx='4' fill='").append(base).append("'/>")
                                .append("<rect x='-19' y='58' width='42' height='16' rx='4' fill='").append(base).append("'/>")
                                .append("<path d='M-15 104Q2 116 19 104' stroke='").append(base).append("' stroke-width='6' fill='none'/>");
                        break;
                    default:   // slide: one wide band over the foot
                        g.append("<path d='M-21 26Q3 18 27 26L25 62Q3 70 -19 62Z' fill='").append(base).append("' stroke='")
                                .append(line).append("' stroke-width='1.5'/>");
                }
                g.append("</g>");
            }
            return g.toString();
        }
        if (t.equals("cap")) {
            if (st.equals("bucket hat")) {
                return "<path d='M48 160Q120 120 192 160Q178 178 120 176Q62 178 48 160Z' fill='" + shade(base, -0.15) + "'/>"
                        + "<path d='M76 152Q76 84 120 82Q164 84 164 152Q120 164 76 152Z' fill='" + base + "' stroke='" + line + "' stroke-width='2'/>"
                        + "<path d='M78 138Q120 150 162 138' stroke='" + line + "' stroke-width='2' fill='none'/>";
            }
            String back = st.equals("trucker") || st.equals("snapback")
                    ? "<path d='M58 146Q58 96 96 80L96 146Z' fill='" + (st.equals("trucker") ? "#f4f3ef" : base) + "' stroke='" + line + "' stroke-width='2'/>"
                    : "";
            return back + "<path d='M62 146Q66 76 128 70Q184 74 186 146Z' fill='" + base + "' stroke='" + line + "' stroke-width='2'/>"
                    + "<path d='M128 70L128 146M96 80Q104 110 102 146' stroke='" + line + "' stroke-width='1.5' fill='none'/>"
                    + "<circle cx='128' cy='70' r='5' fill='" + line + "'/>"
                    + "<path d='M150 140Q204 134 224 154Q196 166 150 152Z' fill='" + shade(base, -0.2) + "' stroke='" + line + "' stroke-width='2'/>";
        }
        // sunglasses: frame colour = base, dark lenses
        String lens = "#2b3440";
        String frame = "stroke='" + base + "' stroke-width='6'";
        String l;
        String r;
        switch (st) {
            case "aviator":
                l = "M44 100Q44 92 74 92Q108 92 108 104Q108 140 82 142Q48 142 44 100Z";
                r = "M196 100Q196 92 166 92Q132 92 132 104Q132 140 158 142Q192 142 196 100Z";
                break;
            case "round":
                l = "M110 118A30 30 0 1 1 50 118A30 30 0 1 1 110 118Z";
                r = "M190 118A30 30 0 1 1 130 118A30 30 0 1 1 190 118Z";
                break;
            case "cat-eye":
                l = "M40 98Q76 92 108 104Q106 136 80 138Q52 138 46 112Z";
                r = "M200 98Q164 92 132 104Q134 136 160 138Q188 138 194 112Z";
                break;
            case "sports wrap":
                return "<path d='M34 104Q120 82 206 104Q204 134 166 138Q138 140 120 124Q102 140 74 138Q36 134 34 104Z' fill='"
                        + lens + "' " + frame + "/><path d='M34 104L18 112M206 104L222 112' " + frame + " stroke-linecap='round'/>"
                        + "<path d='M60 104Q90 98 112 106' stroke='#ffffff' stroke-opacity='0.35' stroke-width='4' fill='none'/>";
            default:   // wayfarer
                l = "M42 96L110 96L104 134Q76 142 52 134Z";
                r = "M198 96L130 96L136 134Q164 142 188 134Z";
        }
        return "<path d='" + l + "' fill='" + lens + "' " + frame + " stroke-linejoin='round'/>"
                + "<path d='" + r + "' fill='" + lens + "' " + frame + " stroke-linejoin='round'/>"
                + "<path d='M108 104Q120 96 132 104' fill='none' " + frame + "/>"
                + "<path d='M44 100L22 96M196 100L218 96' " + frame + " stroke-linecap='round'/>"
                + "<path d='M58 106Q72 100 86 104M148 106Q162 100 176 104' stroke='#ffffff' stroke-opacity='0.35' stroke-width='4' fill='none'/>";
    }

    // ------------------------------------------------------------------ main entry
    /**
     * SVG picture for a product.
     *
     * @param type    product type, e.g. "Graphic Tee"
     * @param colour  colour name, e.g. "Black" (mapped with {@link Colours#hex})
     * @param pattern print / style, e.g. "Striped", "Floral", "Aviator" (may be null)
     * @param fabric  fabric, e.g. "Denim" (adds texture for denim, corduroy, waffle knit)
     */
    public static String svg(String type, String colour, String pattern, String fabric) {
        String base = Colours.hex(colour);
        String t = type == null ? "" : type.toLowerCase(Locale.ROOT);
        StringBuilder svg = new StringBuilder(4000);
        svg.append("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 240 240' width='480' height='480'>")
                .append("<defs><linearGradient id='bg' x1='0' y1='0' x2='0' y2='1'>")
                .append("<stop offset='0' stop-color='#f6f5f1'/><stop offset='1' stop-color='#e9e7e1'/></linearGradient>")
                .append("<linearGradient id='light' x1='0' y1='0' x2='1' y2='1'>")
                .append("<stop offset='0' stop-color='#ffffff' stop-opacity='0.22'/><stop offset='0.55' stop-color='#ffffff' stop-opacity='0'/>")
                .append("<stop offset='1' stop-color='#000000' stop-opacity='0.16'/></linearGradient>");

        boolean accessory = t.equals("sandals") || t.equals("cap") || t.equals("sunglasses");
        Shape shape = accessory ? null : shapeFor(type);
        String pat = accessory ? null : patternDef(pattern, base, fabric);
        if (pat != null) svg.append(pat);
        svg.append("</defs><rect width='240' height='240' fill='url(#bg)'/>")
                .append("<ellipse cx='120' cy='228' rx='70' ry='6' fill='#000' opacity='0.07'/>");

        if (accessory) {
            svg.append(accessory(type, base, pattern));
        } else {
            String outline = shade(base, isLight(base) ? -0.32 : -0.45);
            String fill = pat != null ? "url(#pt)" : base;
            svg.append("<path d='").append(shape.body()).append("' fill='").append(fill).append("'/>");
            svg.append(chestPrint(pattern, base, shape));
            if (fabric != null && fabric.toLowerCase(Locale.ROOT).contains("leather")) {
                svg.append("<path d='M84 70Q96 64 100 120' stroke='#ffffff' stroke-opacity='0.25' stroke-width='6' fill='none' stroke-linecap='round'/>");
            }
            svg.append("<path d='").append(shape.body()).append("' fill='url(#light)'/>");
            svg.append("<path d='").append(shape.details()).append("' fill='none' stroke='").append(outline)
                    .append("' stroke-width='1.6' stroke-linecap='round' stroke-linejoin='round' opacity='0.75'/>");
            svg.append("<path d='").append(shape.body()).append("' fill='none' stroke='").append(outline)
                    .append("' stroke-width='2.2' stroke-linejoin='round'/>");
            if (t.equals("hoodie")) {   // drawstring ends
                svg.append("<circle cx='110' cy='94' r='2.5' fill='").append(outline).append("'/><circle cx='130' cy='94' r='2.5' fill='")
                        .append(outline).append("'/>");
            }
            if (t.contains("polo") || t.contains("henley") || t.contains("hawaiian") || t.contains("flannel")
                    || t.contains("denim jacket") || t.contains("kurta")) {   // buttons
                double top = t.contains("polo") ? 58 : t.contains("henley") ? 62 : t.contains("kurta") ? 56 : 92;
                int n = t.contains("polo") || t.contains("henley") ? 3 : t.contains("kurta") ? 4 : 5;
                double gap = t.contains("polo") || t.contains("henley") ? 13 : 22;
                for (int i = 0; i < n; i++) {
                    svg.append(String.format(Locale.ROOT, "<circle cx='%s' cy='%.1f' r='2.6' fill='%s'/>",
                            t.contains("hawaiian") || t.contains("flannel") || t.contains("denim jacket") ? "125" : "125",
                            top + i * gap, outline));
                }
            }
        }
        return svg.append("</svg>").toString();
    }
}
