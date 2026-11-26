"""
product_photos/make_photos.py
Cuts the Gemini grid pictures ("sheets") into one photo per product, P0001.jpg ... P0280.jpg,
then makes ketro_product_photos.zip and preview.html (to check every photo matches its product).

    cd /d K:\\sales-inventory-ml
    python product_photos\\make_photos.py

Input
    product_photos/sheets/   the Gemini pictures. Named sheet01.png, sheet02.png ... OR left with
                             Gemini's own names - then they are taken in the order you downloaded them.
    product_photos/single/   optional fixes: P0123.png etc. These always replace the sheet cut.
    product_photos/sheets_layout.json   which products are in which sheet (made with the prompts).
Output (in product_photos/)
    P0001.jpg ...            800x800 white-background photos, used by the web app automatically
    ketro_product_photos.zip all photos in one zip
    preview.html             every photo with its product name - open it and check

Needs only Pillow (comes with matplotlib; otherwise: pip install pillow).
"""
import csv
import html
import json
import re
import sys
import zipfile
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SHEETS = HERE / "sheets"
SINGLE = HERE / "single"
SIZE = 800          # output photo size (square)
MARGIN = 0.07       # white space around the product in the output photo
EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def content_mask(img, threshold=236):
    """Pixels that are not (near) white."""
    g = img.convert("L")
    return g.point(lambda v: 255 if v < threshold else 0)


def find_cuts(mask, n, axis):
    """Positions of the n-1 white gaps between grid cells (searched near the equal-split positions)."""
    w, h = mask.size
    length = w if axis == 0 else h
    other = h if axis == 0 else w
    data = mask.load()
    step = 2
    profile = []
    for p in range(length):
        s = 0
        for q in range(0, other, step):
            if (data[p, q] if axis == 0 else data[q, p]):
                s += 1
        profile.append(s)
    cuts = [0]
    for k in range(1, n):
        exp = round(k * length / n)
        win = int(0.07 * length)
        lo, hi = max(1, exp - win), min(length - 1, exp + win)
        best = min(range(lo, hi), key=lambda p: (profile[p], abs(p - exp)))
        cuts.append(best)
    cuts.append(length)
    return cuts


def to_photo(cell):
    """Trim white around the product and place it centred on an 800x800 white square."""
    cell = cell.convert("RGB")
    w, h = cell.size
    inset = int(min(w, h) * 0.015)
    cell = cell.crop((inset, inset, w - inset, h - inset))
    box = content_mask(cell).getbbox()
    if box is None:
        return None
    bw, bh = box[2] - box[0], box[3] - box[1]
    if bw * bh < 0.01 * cell.size[0] * cell.size[1]:
        return None                                     # almost empty cell
    prod = cell.crop(box)
    room = int(SIZE * (1 - 2 * MARGIN))
    scale = min(room / bw, room / bh)
    prod = prod.resize((max(1, int(bw * scale)), max(1, int(bh * scale))), Image.LANCZOS)
    out = Image.new("RGB", (SIZE, SIZE), "white")
    out.paste(prod, ((SIZE - prod.size[0]) // 2, (SIZE - prod.size[1]) // 2))
    return out


def sheet_files():
    files = [f for f in SHEETS.iterdir() if f.suffix.lower() in EXTS] if SHEETS.exists() else []
    numbered = {}
    for f in files:
        m = re.fullmatch(r"sheet[ _-]?0*(\d+)", f.stem, re.I)
        if m:
            numbered[int(m.group(1))] = f
    if numbered and len(numbered) == len(files):
        return numbered, "file names (sheet01, sheet02 ...)"
    files.sort(key=lambda f: f.stat().st_mtime)
    return {i + 1: f for i, f in enumerate(files)}, "download order (oldest file = sheet 1)"


def main():
    layout = json.loads((HERE / "sheets_layout.json").read_text())
    names = {}
    with open(ROOT / "data" / "raw" / "products.csv", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            names[r["product_id"]] = r["product_name"]

    files, how = sheet_files()
    print(f"Found {len(files)} sheet pictures in {SHEETS} (order taken from {how}); expected {len(layout)}.")
    made, missing = {}, []
    for s in layout:
        f = files.get(s["sheet"])
        if f is None:
            missing += s["products"]
            continue
        img = Image.open(f).convert("RGB")
        mask = content_mask(img)
        xs = find_cuts(mask, s["cols"], 0) if s["cols"] > 1 else [0, img.size[0]]
        ys = find_cuts(mask, s["rows"], 1) if s["rows"] > 1 else [0, img.size[1]]
        for k, pid in enumerate(s["products"]):
            r, c = divmod(k, s["cols"])
            photo = to_photo(img.crop((xs[c], ys[r], xs[c + 1], ys[r + 1])))
            if photo is None:
                missing.append(pid)
            else:
                made[pid] = photo
        print(f"  sheet {s['sheet']:2d}  {f.name}")

    fixes = 0
    if SINGLE.exists():
        for f in SINGLE.iterdir():
            pid = f.stem.upper()
            if f.suffix.lower() in EXTS and pid in names:
                photo = to_photo(Image.open(f))
                if photo is not None:
                    made[pid] = photo
                    fixes += 1
                    if pid in missing:
                        missing.remove(pid)

    for pid, photo in made.items():
        photo.save(HERE / f"{pid}.jpg", quality=90, optimize=True)

    zpath = HERE / "ketro_product_photos.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for pid in sorted(made):
            z.write(HERE / f"{pid}.jpg", f"{pid}.jpg")

    cards = "\n".join(
        f'<figure><img src="{pid}.jpg" loading="lazy"><figcaption><b>{pid}</b> {html.escape(names[pid])}</figcaption></figure>'
        if pid in made else
        f'<figure class="miss"><div>missing</div><figcaption><b>{pid}</b> {html.escape(names[pid])}</figcaption></figure>'
        for pid in sorted(names))
    (HERE / "preview.html").write_text(f"""<!doctype html><meta charset="utf-8"><title>Ketro photos check</title>
<style>body{{font:14px system-ui;margin:20px;background:#f4f3ef}}main{{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:12px}}
figure{{margin:0;background:#fff;border-radius:8px;padding:8px}}img{{width:100%;aspect-ratio:1;object-fit:contain}}
.miss div{{aspect-ratio:1;display:grid;place-items:center;background:#fde8e8;color:#b00}}figcaption{{font-size:12px;margin-top:4px}}</style>
<h1>Ketro product photos: {len(made)} of {len(names)}</h1>
<p>Check that each picture matches its name. To fix one: make it in Gemini (Part 3 of gemini_prompts.txt),
save it as product_photos/single/P0123.png, run make_photos.py again.</p><main>{cards}</main>""", encoding="utf-8")

    print(f"\nMade {len(made)} photos ({fixes} from single/), {len(missing)} missing.")
    if missing:
        print("Missing:", ", ".join(sorted(missing)[:40]) + (" ..." if len(missing) > 40 else ""))
    print(f"Zip:     {zpath}")
    print(f"Check:   {HERE / 'preview.html'}")
    print("The web app shows these photos straight away (refresh the page with Ctrl+F5).")


if __name__ == "__main__":
    sys.exit(main())
