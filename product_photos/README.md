# Ketro product photos

The web app shows `product_photos/P0001.jpg` (or .png / .webp) for each product. A product with
no photo gets a simple drawing instead. New photos appear without restarting the app; refresh the
page with Ctrl+F5.

## Make all 280 photos with Gemini

1. Open `gemini_prompts.txt` and follow "HOW TO USE" at the top. In short:
   - Paste the big prompt into a new Gemini chat. You get Sheet 1, a picture of 9 products.
   - Type `next` for each further sheet. There are 32 sheets.
   - Download each picture into `product_photos\sheets\`.
2. Run the cutting script:
   ```
   cd /d K:\sales-inventory-ml
   python product_photos\make_photos.py
   ```
   It makes:
   - `P0001.jpg` … `P0280.jpg`;
   - `ketro_product_photos.zip` with all the photos;
   - `preview.html` for checking.
3. Open `preview.html` and check each photo against its product name.

To fix one wrong photo:
1. Make just that product with Part 3 of the prompts.
2. Save it as `single\P0123.png`.
3. Run the script again.

## Files

| File | What it is |
|---|---|
| `gemini_prompts.txt` | The main prompt (all sheets), a backup prompt per sheet, and a one-product prompt |
| `sheets_layout.json` | Which 9 products are in which sheet, in what order |
| `make_photos.py` | Cuts the sheets into one photo per product and makes the zip and preview |
| `sheets\` | The Gemini pictures go here |
| `single\` | Fixes for single products (`P0123.png`) |
