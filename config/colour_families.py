"""
colour_families.py
Groups every colour into a colour family.

Why: the forecasting models learn from the colour FAMILY, not the exact colour name.
When the site manager adds a product in a colour the models have never seen
(e.g. "Lavender"), it only needs a family here and the models can still use it.
Colours not listed fall into "Other".

To add a new colour: add one line to COLOUR_FAMILY below (the web app can use the
same mapping for its "colour" dropdown).
"""

FAMILIES = ["Neutral", "Earth", "Dark", "Blue", "Bright", "Pastel"]

COLOUR_FAMILY = {
    # Neutral: black, white and greys
    "Black": "Neutral", "White": "Neutral", "Grey": "Neutral", "Grey Melange": "Neutral",
    "Charcoal": "Neutral", "Silver": "Neutral", "Transparent": "Neutral",
    "Skin": "Neutral", "Nude": "Neutral",
    # Earth: browns, beiges and olive
    "Beige": "Earth", "Brown": "Earth", "Tan": "Earth", "Khaki": "Earth", "Camel": "Earth",
    "Olive": "Earth", "Tortoise": "Earth", "Mustard": "Earth", "Gold": "Earth",
    # Dark: deep colours
    "Navy": "Dark", "Maroon": "Dark", "Bottle Green": "Dark",
    # Blue: denim shades and light blues
    "Dark Blue": "Blue", "Mid Blue": "Blue", "Light Blue": "Blue", "Denim Blue": "Blue",
    "Sky Blue": "Blue",
    # Bright: strong, saturated colours
    "Red": "Bright", "Yellow": "Bright", "Coral": "Bright", "Turquoise": "Bright", "Green": "Bright",
    # Pastel: soft light colours (room for new ones like Lavender, Peach, Lilac)
    "Mint Green": "Pastel", "Lavender": "Pastel", "Peach": "Pastel", "Lilac": "Pastel",
    "Pink": "Pastel", "Baby Pink": "Pastel",
}


def colour_family(colour):
    """Family for a colour name; unknown colours return 'Other'."""
    return COLOUR_FAMILY.get(str(colour).strip(), "Other")
