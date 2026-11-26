"""
product_photos/cut_gemini_sheets.py
Cuts the Gemini sheets in gemini_sheets/ (5 columns x 3 rows unless the mapping says "_grid": "6x3") into one photo per product,
using photo_mapping.json (which cell holds which product; checked by eye). Then writes
ketro_product_photos.zip and preview.html.

    cd /d K:\\sales-inventory-ml
    python product_photos\\cut_gemini_sheets.py

Fixes: put a better photo in product_photos/single/P0123.png; it always wins. Then run this again.
Needs Pillow (comes with matplotlib).
"""
import csv
import html
import json
import zipfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SIZE = 600
MARGIN = 0.08
COLS, ROWS = 5, 3
EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def cell_box(img, cell, cols=COLS, rows=ROWS):
    """Pixel box of cell 1..15, found from the white gutters between cells."""
    w, h = img.size
    px = img.load()

    def gutters(length, n, along_x):
        cuts = [0]
        for k in range(1, n):
            exp = round(k * length / n)
            best, best_score = exp, -1
            for p in range(max(1, exp - 25), min(length - 1, exp + 25)):
                if along_x:
                    score = sum(min(px[p, y]) >= 252 for y in range(0, h, 4))
                else:
                    score = sum(min(px[x, p]) >= 252 for x in range(0, w, 4))
                if score > best_score:
                    best, best_score = p, score
            cuts.append(best)
        cuts.append(length)
        return cuts

    xs, ys = gutters(w, cols, True), gutters(h, rows, False)
    r, c = divmod(cell - 1, cols)
    return xs[c] + 4, ys[r] + 4, xs[c + 1] - 4, ys[r + 1] - 4


def to_photo(cell):
    cell = cell.convert("RGB")
    bg = cell.getpixel((3, 3))
    level = min(bg) - 10
    mask = cell.convert("L").point(lambda v: 255 if v < level else 0)
    box = mask.getbbox()
    if box is None:
        return None
    pad = 3
    box = (max(0, box[0] - pad), max(0, box[1] - pad), min(cell.size[0], box[2] + pad), min(cell.size[1], box[3] + pad))
    prod = cell.crop(box)
    bw, bh = prod.size
    room = int(SIZE * (1 - 2 * MARGIN))
    scale = min(room / bw, room / bh)
    prod = prod.resize((max(1, round(bw * scale)), max(1, round(bh * scale))), Image.LANCZOS)
    out = Image.new("RGB", (SIZE, SIZE), bg)
    out.paste(prod, ((SIZE - prod.size[0]) // 2, (SIZE - prod.size[1]) // 2))
    return out


def main():
    names = {}
    with open(ROOT / "data" / "raw" / "products.csv", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            names[r["product_id"]] = r["product_name"]
    mapping = json.loads((HERE / "photo_mapping.json").read_text())
    made = {}
    for sheet, cells in mapping.items():
        if sheet.startswith("_"):
            continue
        f = HERE / "gemini_sheets" / sheet
        if not f.exists():
            print("missing sheet:", f)
            continue
        img = Image.open(f).convert("RGB")
        cols, rows = (int(v) for v in cells.get("_grid", f"{COLS}x{ROWS}").split("x"))
        for pid, cell in cells.items():
            if pid.startswith("_"):
                continue
            photo = to_photo(img.crop(cell_box(img, cell, cols, rows)))
            if photo is not None:
                made[pid] = photo
    single = HERE / "single"
    if single.exists():
        for f in single.iterdir():
            if f.suffix.lower() in EXTS and f.stem.upper() in names:
                photo = to_photo(Image.open(f))
                if photo is not None:
                    made[f.stem.upper()] = photo
    for pid, photo in made.items():
        photo.save(HERE / f"{pid}.jpg", quality=92)

    zpath = HERE / "ketro_product_photos.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for pid in sorted(made):
            z.write(HERE / f"{pid}.jpg", f"{pid}.jpg")

    cards = "\n".join(
        f'<figure><img src="{pid}.jpg" loading="lazy"><figcaption><b>{pid}</b> {html.escape(names[pid])}</figcaption></figure>'
        if pid in made else
        f'<figure class="miss"><div>no photo yet</div><figcaption><b>{pid}</b> {html.escape(names[pid])}</figcaption></figure>'
        for pid in sorted(names))
    (HERE / "preview.html").write_text(f"""<!doctype html><meta charset="utf-8"><title>Ketro photos check</title>
<style>body{{font:14px system-ui;margin:20px;background:#f4f3ef}}main{{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:12px}}
figure{{margin:0;background:#fff;border-radius:8px;padding:8px}}img{{width:100%;aspect-ratio:1;object-fit:contain}}
.miss div{{aspect-ratio:1;display:grid;place-items:center;background:#f3e9e9;color:#a33}}figcaption{{font-size:12px;margin-top:4px}}</style>
<h1>Ketro product photos: {len(made)} of {len(names)}</h1><main>{cards}</main>""", encoding="utf-8")
    print(f"Made {len(made)} photos; {len(names) - len(made)} products still use the drawing.")
    print("Zip:", zpath)


if __name__ == "__main__":
    main()
