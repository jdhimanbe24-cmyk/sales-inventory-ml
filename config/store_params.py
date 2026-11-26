"""
store_params.py
Realistic parameters for generating the synthetic sales dataset
Project: Intelligent Sales & Inventory Management System (Indian online clothing store)

Each value is tagged:
  [SOURCE] = based on a published report or article (listed at the bottom)
  [DERIVED] = calculated from a sourced fact
  [ESTIMATE] = reasonable assumption for a small online store; say so in your report

Months are 1 = Jan ... 12 = Dec.

HOW PRODUCTS ARE DEFINED
------------------------
Category  ->  type  ->  product  ->  size
  Summer Tops -> Graphic Tee -> "Black Graphic Cotton Graphic Tee" (one product_id) -> S/M/L/XL...

* One product = one unique combination of type + its attribute values (colour/shade,
  print/style, fit...). Each variant has its own product_id and stock, like separate
  listings on Myntra.
* Every type has a gender (Men / Women / Unisex), a price range, a size set and the
  fabrics it can be made of. The fabric is picked at random from that list.
* "attributes" are the default attribute sets for a category. "type_attributes" REPLACES
  them completely for that type (e.g. jeans use denim shades instead of colours).
* style_id groups variants of the same design (same type + print/style + fabric,
  different colour). Used for "also available in..." and recommendations.
* Forecasts are made per product; the size split comes from the size share.
* Product demand = base units x type weight x attribute weights x random popularity
  x category seasonality x type seasonality x sale-event uplift x discount effect x noise.
* Categories are season-based, so products in one category share a seasonal pattern.
  That helps the per-category forecasting models.
"""

# --------------------------------------------------------------------------
# 1. Simulation settings
# --------------------------------------------------------------------------
START_MONTH = "2023-10"      # 36 months of history: Oct 2023 to Sep 2026 (three full seasonal cycles)
N_MONTHS = 36
N_CUSTOMERS = 25000          # [ESTIMATE] small/medium store; gives ~6 orders per active customer per year
RANDOM_SEED = 42
MIN_PRODUCTS_PER_TYPE = 2    # generator makes sure every type has at least this many products

# --------------------------------------------------------------------------
# 2. Size sets and size share  (used to split product forecast across sizes)
# --------------------------------------------------------------------------
# [SOURCE] M, L, XL are the best sellers; S and XXL sell much less (sources 6, 7)
# [ESTIMATE] exact split blended from those sources
APPAREL_SIZES       = {"XS": 0.04, "S": 0.14, "M": 0.27, "L": 0.28, "XL": 0.18, "XXL": 0.09}
WOMEN_APPAREL_SIZES = {"XS": 0.08, "S": 0.22, "M": 0.30, "L": 0.24, "XL": 0.12, "XXL": 0.04}  # [ESTIMATE]
MEN_WAIST_SIZES     = {"28": 0.08, "30": 0.20, "32": 0.30, "34": 0.24, "36": 0.12, "38": 0.06}  # [ESTIMATE]
UNISEX_WAIST_SIZES  = {"28": 0.10, "30": 0.20, "32": 0.27, "34": 0.22, "36": 0.14, "38": 0.07}  # [ESTIMATE]
SHOE_SIZES_UK       = {"5": 0.08, "6": 0.14, "7": 0.20, "8": 0.22, "9": 0.18, "10": 0.12, "11": 0.06}  # [ESTIMATE]
FREE_SIZE           = {"Free Size": 1.00}

# --------------------------------------------------------------------------
# 3. Shared attribute sets and seasonal patterns
# --------------------------------------------------------------------------
# Colour/print weights are demand multipliers (1.0 = average) [ESTIMATE]:
#   basics (black, white, navy, solid) sell more; bright or niche options sell less.
SUMMER_COLOURS = {"White": 1.25, "Black": 1.15, "Navy": 1.10, "Sky Blue": 1.05, "Beige": 1.00,
                  "Mint Green": 0.90, "Yellow": 0.85, "Coral": 0.85}
WINTER_COLOURS = {"Black": 1.30, "Navy": 1.15, "Grey Melange": 1.10, "Charcoal": 1.05,
                  "Olive": 1.00, "Maroon": 0.95, "Camel": 0.90, "Bottle Green": 0.85}
DENIM_SHADES   = {"Dark Blue": 1.25, "Mid Blue": 1.15, "Black": 1.15, "Light Blue": 0.95, "Grey": 0.85}

# Seasonality: demand multiplier per month; every pattern averages 1.0 over the year.
# Summer peak Mar-Jun (Indian summer), low Nov-Jan  [ESTIMATE]
SUMMER_SEASON = {1: 0.70, 2: 0.80, 3: 1.05, 4: 1.30, 5: 1.40, 6: 1.30,
                 7: 1.05, 8: 0.95, 9: 0.95, 10: 1.00, 11: 0.80, 12: 0.70}
# [DERIVED] Oct-Jan bring in about as much as the other 8 months together (source 4):
#   Oct-Jan sum 6.4 vs other months 5.6. Used for lighter winter clothes (hoodies, sweaters).
WINTER_SEASON = {1: 1.40, 2: 1.00, 3: 0.75, 4: 0.60, 5: 0.55, 6: 0.55,
                 7: 0.60, 8: 0.70, 9: 0.85, 10: 1.30, 11: 1.85, 12: 1.85}
# Heavy outerwear depends most on the weather, so it has a sharper peak  [ESTIMATE]
OUTERWEAR_SEASON = {1: 1.90, 2: 0.90, 3: 0.50, 4: 0.25, 5: 0.15, 6: 0.15,
                    7: 0.25, 8: 0.40, 9: 0.80, 10: 1.60, 11: 2.50, 12: 2.60}

# --------------------------------------------------------------------------
# 4. Categories and types
# --------------------------------------------------------------------------
# Type fields:
#   gender, weight (demand multiplier), price (INR min-max), sizes (size set), fabrics
# Price ranges [SOURCE]-guided: online fashion growth is concentrated below ~Rs 800 ASP
#   (source 8); value brands price clothing Rs 99-999 (source 9), mid brands Rs 149-1,499
#   (source 10). Outerwear, swimwear and leather go higher [ESTIMATE].
# base_monthly_units: units an average product sells in an average month at full price [ESTIMATE]
# n_products: how many unique variants the generator samples from all combinations

def T(gender, weight, price, sizes, fabrics):
    return {"gender": gender, "weight": weight, "price": price, "sizes": sizes, "fabrics": fabrics}

CATEGORIES = {

    # ======================= SUMMER =======================
    "Summer Tops": {
        "n_products": 45,
        "base_monthly_units": (15, 45),
        "types": {
            "T-Shirt":        T("Unisex", 1.25, (299, 699),  APPAREL_SIZES, ["Cotton", "Cotton Blend"]),
            "Graphic Tee":    T("Unisex", 1.15, (349, 799),  APPAREL_SIZES, ["Cotton"]),
            "Tank Top":       T("Unisex", 0.80, (249, 599),  APPAREL_SIZES, ["Cotton", "Cotton Blend"]),
            "Polo Shirt":     T("Men",    1.00, (499, 999),  APPAREL_SIZES, ["Cotton Pique"]),
            "Henley Shirt":   T("Men",    0.80, (399, 899),  APPAREL_SIZES, ["Cotton", "Waffle Knit"]),
            "Hawaiian Shirt": T("Men",    0.70, (599, 1199), APPAREL_SIZES, ["Rayon", "Cotton"]),
            "Men Kurta":      T("Men",    0.85, (599, 1499), APPAREL_SIZES, ["Cotton", "Linen"]),
            "Crop Top":       T("Women",  1.00, (299, 699),  WOMEN_APPAREL_SIZES, ["Cotton", "Rib Knit"]),
            "Camisole":       T("Women",  0.75, (249, 599),  WOMEN_APPAREL_SIZES, ["Cotton", "Viscose"]),
            "Tube Top":       T("Women",  0.60, (299, 649),  WOMEN_APPAREL_SIZES, ["Rib Knit", "Cotton Blend"]),
        },
        "attributes": {
            "colour": SUMMER_COLOURS,
            "print": {"Solid": 1.20, "Graphic": 1.05, "Floral": 1.00, "Striped": 0.90, "Tropical": 0.80},
        },
        "type_attributes": {
            "Graphic Tee": {"colour": SUMMER_COLOURS,
                            "print": {"Graphic": 1.15, "Typography": 1.05, "Anime": 0.95, "Abstract": 0.90}},
            "Hawaiian Shirt": {"colour": SUMMER_COLOURS,
                               "print": {"Tropical": 1.20, "Floral": 1.10, "Leaf": 0.95}},
            "Men Kurta": {"colour": {"White": 1.25, "Beige": 1.10, "Sky Blue": 1.00, "Mustard": 1.00,
                                     "Maroon": 1.00, "Navy": 0.95},
                          "print": {"Solid": 1.20, "Chikankari": 1.10, "Block Print": 1.00, "Self Design": 0.95}},
        },
        "seasonality": SUMMER_SEASON,
        "type_seasonality": {"Hawaiian Shirt": {4: 1.2, 5: 1.3, 6: 1.2, 12: 0.6, 1: 0.6}},
    },

    "Summer Bottoms": {
        "n_products": 30,
        "base_monthly_units": (10, 35),
        "types": {
            "Cargo Shorts":   T("Men",    1.10, (499, 999),  MEN_WAIST_SIZES,    ["Cotton Twill"]),
            "Denim Shorts":   T("Unisex", 1.05, (599, 1199), UNISEX_WAIST_SIZES, ["Denim"]),
            "Linen Trousers": T("Unisex", 0.90, (799, 1599), UNISEX_WAIST_SIZES, ["Linen", "Linen Blend"]),
            "Mini Skirt":     T("Women",  0.85, (399, 899),  WOMEN_APPAREL_SIZES, ["Denim", "Cotton"]),
            "A-Line Skirt":   T("Women",  0.95, (449, 999),  WOMEN_APPAREL_SIZES, ["Cotton", "Viscose"]),
        },
        "attributes": {
            "colour": {"Beige": 1.20, "Black": 1.15, "Navy": 1.10, "White": 1.05, "Olive": 1.00,
                       "Khaki": 0.95, "Light Blue": 0.95},
            "fit": {"Regular": 1.15, "Relaxed": 1.05, "Slim": 1.00},
        },
        "type_attributes": {
            "Denim Shorts": {"shade": DENIM_SHADES, "fit": {"Regular": 1.10, "Relaxed": 1.05, "Slim": 1.00}},
            "Mini Skirt":   {"colour": {"Black": 1.20, "White": 1.05, "Beige": 1.00, "Denim Blue": 1.10},
                             "print": {"Solid": 1.15, "Checked": 0.95, "Pleated": 1.00}},
            "A-Line Skirt": {"colour": SUMMER_COLOURS,
                             "print": {"Solid": 1.10, "Floral": 1.15, "Polka Dot": 0.90, "Pleated": 1.00}},
        },
        "seasonality": SUMMER_SEASON,
    },

    "Dresses": {
        "n_products": 25,
        "base_monthly_units": (10, 30),
        "types": {
            "Sundress":   T("Women", 1.10, (599, 1299), WOMEN_APPAREL_SIZES, ["Cotton", "Rayon"]),
            "Maxi Dress": T("Women", 1.00, (799, 1799), WOMEN_APPAREL_SIZES, ["Rayon", "Georgette"]),
            "Romper":     T("Women", 0.80, (599, 1199), WOMEN_APPAREL_SIZES, ["Cotton", "Linen Blend"]),
        },
        "attributes": {
            "colour": SUMMER_COLOURS,
            "print": {"Floral": 1.25, "Solid": 1.10, "Striped": 0.90, "Polka Dot": 0.90, "Tie-Dye": 0.80},
        },
        "seasonality": SUMMER_SEASON,
    },

    "Swimwear": {
        "n_products": 20,
        "base_monthly_units": (4, 15),   # [ESTIMATE] niche category in India
        "types": {
            "Bikini":       T("Women",  0.90, (799, 1799), WOMEN_APPAREL_SIZES, ["Nylon Spandex"]),
            "Swimsuit":     T("Women",  1.00, (999, 2199), WOMEN_APPAREL_SIZES, ["Nylon Spandex", "Polyester"]),
            "Rash Guard":   T("Unisex", 0.90, (699, 1499), APPAREL_SIZES, ["Polyester Spandex"]),
            "Board Shorts": T("Men",    1.10, (599, 1199), APPAREL_SIZES, ["Polyester"]),
        },
        "attributes": {
            "colour": {"Black": 1.25, "Navy": 1.10, "Turquoise": 1.00, "Red": 0.95, "Coral": 0.95, "White": 0.85},
            "print": {"Solid": 1.20, "Tropical": 1.05, "Striped": 0.95, "Colour-block": 0.90},
        },
        # sharp summer peak, small December bump for beach holidays  [ESTIMATE]
        "seasonality": {1: 0.50, 2: 0.60, 3: 1.10, 4: 1.70, 5: 1.80, 6: 1.60,
                        7: 0.90, 8: 0.60, 9: 0.70, 10: 0.80, 11: 0.80, 12: 0.90},
    },

    "Summer Accessories": {
        "n_products": 25,
        "base_monthly_units": (10, 35),
        "types": {
            "Sandals":    T("Unisex", 1.15, (499, 1499), SHOE_SIZES_UK, ["Synthetic", "Leather"]),
            "Cap":        T("Unisex", 1.00, (249, 699),  FREE_SIZE, ["Cotton", "Polyester"]),
            "Sunglasses": T("Unisex", 1.05, (399, 1499), FREE_SIZE, ["Polycarbonate", "Metal"]),
        },
        "attributes": {
            "colour": {"Black": 1.30, "Brown": 1.10, "Tan": 1.00, "Navy": 1.00, "White": 0.95, "Grey": 0.90},
        },
        "type_attributes": {
            "Sandals": {"colour": {"Black": 1.30, "Brown": 1.15, "Tan": 1.05, "Navy": 0.95, "White": 0.90},
                        "style": {"Slide": 1.15, "Flip-Flop": 1.05, "Strappy": 1.00, "Sports": 0.95}},
            "Cap": {"colour": {"Black": 1.30, "Navy": 1.10, "White": 1.05, "Beige": 1.00, "Olive": 0.90},
                    "style": {"Baseball": 1.20, "Snapback": 1.00, "Bucket Hat": 0.90, "Trucker": 0.85}},
            "Sunglasses": {"frame_colour": {"Black": 1.30, "Tortoise": 1.05, "Gold": 1.00, "Silver": 0.90,
                                            "Transparent": 0.85},
                           "style": {"Aviator": 1.20, "Wayfarer": 1.15, "Round": 1.00, "Cat-Eye": 0.90,
                                     "Sports Wrap": 0.85}},
        },
        # milder summer pattern: caps and sunglasses sell all year  [ESTIMATE]
        "seasonality": {1: 0.80, 2: 0.90, 3: 1.05, 4: 1.20, 5: 1.30, 6: 1.20,
                        7: 0.95, 8: 0.90, 9: 0.95, 10: 1.00, 11: 0.90, 12: 0.85},
    },

    # ======================= WINTER =======================
    "Winter Knitwear & Tops": {
        "n_products": 45,
        "base_monthly_units": (10, 35),
        "types": {
            "Hoodie":             T("Unisex", 1.20, (699, 1499), APPAREL_SIZES, ["Fleece", "Cotton Fleece"]),
            "Sweatshirt":         T("Unisex", 1.25, (599, 1299), APPAREL_SIZES, ["Fleece", "French Terry"]),
            "Pullover":           T("Unisex", 0.95, (699, 1499), APPAREL_SIZES, ["Acrylic", "Wool Blend"]),
            "Turtleneck":         T("Unisex", 0.80, (599, 1299), APPAREL_SIZES, ["Acrylic", "Wool Blend"]),
            "Flannel Shirt":      T("Men",    0.95, (699, 1399), APPAREL_SIZES, ["Cotton Flannel"]),
            "Heavy Knit Sweater": T("Men",    0.85, (999, 1999), APPAREL_SIZES, ["Wool", "Wool Blend"]),
            "Long Cardigan":      T("Women",  0.90, (799, 1699), WOMEN_APPAREL_SIZES, ["Acrylic", "Wool Blend"]),
            "Knit Dress":         T("Women",  0.75, (899, 1799), WOMEN_APPAREL_SIZES, ["Wool Blend", "Rib Knit"]),
        },
        "attributes": {
            "colour": WINTER_COLOURS,
            "print": {"Solid": 1.25, "Graphic": 1.05, "Typography": 1.00, "Striped": 0.85},
        },
        "type_attributes": {
            "Flannel Shirt": {"colour": {"Red": 1.15, "Navy": 1.10, "Green": 1.00, "Grey": 0.95, "Brown": 0.90},
                              "print": {"Checked": 1.30, "Buffalo Check": 1.05, "Solid": 0.85}},
            "Heavy Knit Sweater": {"colour": WINTER_COLOURS,
                                   "print": {"Solid": 1.15, "Cable Knit": 1.10, "Fair Isle": 0.85}},
            "Pullover":   {"colour": WINTER_COLOURS, "print": {"Solid": 1.20, "Cable Knit": 1.00, "Striped": 0.90}},
            "Turtleneck": {"colour": WINTER_COLOURS, "print": {"Solid": 1.25, "Rib Knit": 1.05}},
            "Long Cardigan": {"colour": WINTER_COLOURS, "print": {"Solid": 1.20, "Cable Knit": 1.00, "Open Knit": 0.90}},
            "Knit Dress": {"colour": WINTER_COLOURS, "print": {"Solid": 1.20, "Rib Knit": 1.05, "Striped": 0.90}},
        },
        "seasonality": WINTER_SEASON,
    },

    "Winter Bottoms": {
        "n_products": 35,
        "base_monthly_units": (10, 35),
        "types": {
            "Jeans":             T("Unisex", 1.35, (799, 1799), UNISEX_WAIST_SIZES, ["Denim", "Stretch Denim"]),
            "Joggers":           T("Unisex", 1.10, (499, 999),  APPAREL_SIZES, ["Cotton Fleece", "French Terry"]),
            "Tracksuit":         T("Unisex", 0.90, (999, 1999), APPAREL_SIZES, ["Polyester", "Cotton Fleece"]),
            "Corduroy Trousers": T("Men",    0.70, (899, 1699), MEN_WAIST_SIZES, ["Corduroy"]),
            "Leggings":          T("Women",  1.10, (299, 699),  WOMEN_APPAREL_SIZES, ["Cotton Lycra", "Fleece-lined"]),
            "Jeggings":          T("Women",  0.95, (399, 899),  WOMEN_APPAREL_SIZES, ["Stretch Denim"]),
        },
        "attributes": {
            "colour": {"Black": 1.30, "Navy": 1.10, "Grey": 1.05, "Charcoal": 1.00, "Olive": 0.95,
                       "Brown": 0.90, "Maroon": 0.85},
            "fit": {"Slim": 1.15, "Regular": 1.10, "Straight": 1.00, "Relaxed": 0.95},
        },
        "type_attributes": {
            "Jeans":    {"shade": DENIM_SHADES,
                         "fit": {"Slim": 1.15, "Straight": 1.10, "Regular": 1.05, "Relaxed": 0.95, "Skinny": 0.90}},
            "Jeggings": {"shade": DENIM_SHADES, "fit": {"High-Rise Skinny": 1.15, "Skinny": 1.05}},
            "Leggings": {"colour": {"Black": 1.35, "Navy": 1.05, "Grey": 1.00, "Maroon": 0.95, "Beige": 0.90},
                         "fit": {"Ankle Length": 1.15, "Full Length": 1.05}},
        },
        # jeans and leggings sell all year, so the category pattern is mild  [ESTIMATE]
        "seasonality": {1: 1.15, 2: 1.05, 3: 0.95, 4: 0.85, 5: 0.80, 6: 0.85,
                        7: 0.95, 8: 1.00, 9: 1.00, 10: 1.10, 11: 1.15, 12: 1.15},
        # warm bottoms have a stronger winter peak  [ESTIMATE]
        "type_seasonality": {
            "Corduroy Trousers": {11: 1.4, 12: 1.5, 1: 1.4, 4: 0.5, 5: 0.4, 6: 0.4, 7: 0.6},
            "Joggers":           {11: 1.2, 12: 1.3, 1: 1.2, 5: 0.8, 6: 0.8},
            "Tracksuit":         {11: 1.3, 12: 1.4, 1: 1.3, 5: 0.7, 6: 0.7},
        },
    },

    "Winter Innerwear & Hosiery": {
        "n_products": 20,
        "base_monthly_units": (12, 40),
        "types": {
            "Thermal Top":    T("Unisex", 1.10, (299, 699),  APPAREL_SIZES, ["Thermal Knit", "Wool Blend"]),
            "Thermal Bottom": T("Unisex", 1.00, (299, 649),  APPAREL_SIZES, ["Thermal Knit"]),
            "Thermal Set":    T("Unisex", 1.05, (549, 1199), APPAREL_SIZES, ["Thermal Knit", "Wool Blend"]),
            "Stockings":      T("Women",  0.85, (199, 499),  WOMEN_APPAREL_SIZES, ["Nylon", "Wool Blend"]),
        },
        "attributes": {
            "colour": {"Black": 1.25, "Skin": 1.15, "Grey": 1.00, "Navy": 0.95, "Maroon": 0.85},
            "warmth": {"Medium": 1.10, "Light": 1.00, "Heavy": 0.95},
        },
        "type_attributes": {
            "Stockings": {"colour": {"Black": 1.30, "Skin": 1.20, "Nude": 1.10, "Navy": 0.85},
                          "denier": {"80D": 1.10, "120D": 1.05, "40D": 1.00}},
        },
        # thermals are almost only bought in deep winter  [ESTIMATE]
        "seasonality": {1: 2.30, 2: 0.80, 3: 0.30, 4: 0.15, 5: 0.10, 6: 0.10,
                        7: 0.10, 8: 0.20, 9: 0.45, 10: 1.50, 11: 2.90, 12: 3.10},
    },

    "Winter Outerwear": {
        "n_products": 35,
        "base_monthly_units": (6, 25),
        "types": {
            "Bomber Jacket":  T("Unisex", 1.15, (1299, 2499), APPAREL_SIZES, ["Polyester", "Nylon"]),
            "Fleece Jacket":  T("Unisex", 1.10, (999, 1999),  APPAREL_SIZES, ["Polar Fleece"]),
            "Puffer Coat":    T("Unisex", 1.05, (1799, 3499), APPAREL_SIZES, ["Polyester Quilted"]),
            "Denim Jacket":   T("Unisex", 0.95, (1199, 2299), APPAREL_SIZES, ["Denim"]),
            "Parka":          T("Unisex", 0.75, (1999, 3999), APPAREL_SIZES, ["Polyester", "Nylon"]),
            "Leather Jacket": T("Unisex", 0.70, (2499, 4999), APPAREL_SIZES, ["Faux Leather", "Genuine Leather"]),
            "Trench Coat":    T("Women",  0.70, (1999, 3999), WOMEN_APPAREL_SIZES, ["Cotton Gabardine", "Polyester"]),
        },
        "attributes": {
            "colour": {"Black": 1.35, "Olive": 1.10, "Navy": 1.10, "Tan": 1.00, "Charcoal": 1.00,
                       "Beige": 0.90, "Maroon": 0.85},
            "fit": {"Regular": 1.15, "Oversized": 1.05, "Slim": 1.00},
        },
        "type_attributes": {
            "Denim Jacket":   {"shade": DENIM_SHADES, "fit": {"Regular": 1.15, "Oversized": 1.05, "Slim": 1.00}},
            "Leather Jacket": {"colour": {"Black": 1.40, "Brown": 1.10, "Tan": 0.95},
                               "fit": {"Slim": 1.15, "Regular": 1.05}},
            "Trench Coat":    {"colour": {"Beige": 1.30, "Camel": 1.15, "Black": 1.10, "Olive": 0.90},
                               "fit": {"Regular": 1.10, "Belted": 1.05}},
        },
        "seasonality": OUTERWEAR_SEASON,
    },
}

# --------------------------------------------------------------------------
# 5. Sale events / festival flag  (multiplier on top of seasonality)
# --------------------------------------------------------------------------
# [SOURCE] Festive season runs Sep-Oct (Navratri, Dussehra, Diwali) and fashion is the
#   top festive category (sources 1, 2, 3). Diwali-season e-commerce orders grew ~24% YoY (source 2).
# [SOURCE] End-of-season sales: late May/June and December, advertised "up to 50-70% off" (source 5),
#   but the AVERAGE festive markdown was ~34% in 2025 (source 1), so discount ranges below are averages.
# sales_uplift = extra traffic during the event, ON TOP of the discount effect in section 6.
#   Combined, a sale month sells ~1.5-2x a normal month and Diwali ~2x, in line with
#   "fashion sales more than doubling" at Diwali (source 3). Uplift values are [ESTIMATE].
SALE_EVENTS = {
    # month: (event_name, traffic_uplift, typical_discount_range)
    1:  ("Republic Day / winter clearance", 1.05, (0.20, 0.40)),
    6:  ("End of season sale (summer)",     1.15, (0.30, 0.50)),
    8:  ("Independence Day sale",           1.05, (0.15, 0.30)),
    9:  ("Navratri / festive start",        1.15, (0.20, 0.35)),
    10: ("Diwali festive sale",             1.35, (0.25, 0.45)),
    12: ("End of season sale (winter)",     1.10, (0.30, 0.50)),
}
# Ethnic wear gets an extra boost in festive months, keyed "Category|Type"
# [SOURCE] traditional wear sales jump sharply around Diwali (source 3); exact values [ESTIMATE]
FESTIVE_EXTRA_UPLIFT = {
    "Summer Tops|Men Kurta": {9: 1.30, 10: 1.70, 11: 1.20},
}

# --------------------------------------------------------------------------
# 6. Discounts
# --------------------------------------------------------------------------
# [SOURCE] Average festive markdowns in Indian online fashion fell from 44% to 34% in 2025 (source 1)
NORMAL_MONTH_DISCOUNT = (0.00, 0.20)   # [ESTIMATE] outside sale events
# Discount effect on units: units *= (1 - discount) ** (-ELASTICITY)
#   [ESTIMATE] 1.0 means "half price sells twice as many":
#   10% off -> +11%, 20% -> +25%, 30% -> +43%, 50% -> +100%
ELASTICITY = 1.0

# --------------------------------------------------------------------------
# 7. Engagement, ratings, returns
# --------------------------------------------------------------------------
LIKES_PER_SALE = (2.0, 5.0)         # [ESTIMATE]
CART_ADDS_PER_SALE = (2.5, 4.0)     # [ESTIMATE] most carts are abandoned
RATING_RANGE = (3.2, 4.7)           # [ESTIMATE] typical marketplace ratings
SHARE_WHO_RATE = 0.15               # [ESTIMATE]
# [SOURCE] 30-40% of clothes bought online in India are returned due to size issues (source 7).
#   Use a lower base for a store WITH a size guide (supports your size-guide feature).
RETURN_RATE_NO_SIZE_GUIDE = 0.30
RETURN_RATE_WITH_SIZE_GUIDE = 0.18  # [ESTIMATE]
RETURN_RATE_FREE_SIZE = 0.05        # [ESTIMATE] caps/sunglasses rarely returned for fit

# --------------------------------------------------------------------------
# 8. Product-level variation and noise
# --------------------------------------------------------------------------
YEARLY_GROWTH = 0.15                # [ESTIMATE] below the ~20%+ market growth in source 3
PRODUCT_POPULARITY = (0.6, 1.6)     # [ESTIMATE] extra random factor per product (design appeal)
MONTHLY_NOISE_SD = 0.15             # [ESTIMATE] +/-15% random noise so models can't be perfect
STOCKOUT_PROB = 0.05                # [ESTIMATE] chance a product runs out mid-month (caps sales)
NEW_PRODUCT_SHARE = 0.20            # [ESTIMATE] 20% of products launch partway through the history
                                    #   (gives realistic cold-start cases)
PRICE_CHANGE_SHARE = 0.15           # [ESTIMATE] share of products whose list price changes once
PRICE_CHANGE_SIZE = (0.05, 0.15)    # [ESTIMATE] size of that change (a cut or a rise of 5-15%)

# Hidden design taste [ESTIMATE]: shoppers like some designs more than others for reasons no
# attribute column captures (a streetwear vs classic vs minimal look). Every design (style_id)
# gets a hidden style, every customer a hidden taste; a good match makes a purchase more likely.
# Only collaborative filtering can learn this, from who buys what together.
TASTE_DIMENSIONS = 4                # number of hidden style directions
TASTE_STRENGTH = 1.0                # best match ~2.7x more likely than average, worst ~0.37x

# --------------------------------------------------------------------------
# Sources
# --------------------------------------------------------------------------
# 1. Fynd Festive Season Report 2025 (via Apparel Resources / CXOToday)
# 2. Unicommerce Diwali 2025 data (via Outlook Business)
# 3. Wright Research, festive demand 2025; Fibre2Fashion Diwali 2025 guide
# 4. India Retailing, winterwear market buying trends
# 5. Myntra sale calendar 2026 (Zoutons); exchange4media on EORS timing
# 6. clothes2order size-share data; Alibaba seller blog size distribution guide
# 7. NPR, "Is there a 'standard' Indian body?" (May 2026); Zudio sales dashboard summary
# 8. Redseer, India fashion growth below Rs 800 ASP
# 9. Zudio online price ranges
# 10. India Retailing, Snapdeal x Arvind price range
