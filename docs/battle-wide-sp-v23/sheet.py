"""Stack frames for reading, each stretched to its 16:9 (or 4:3) shape."""
import sys
from PIL import Image
out, *paths = sys.argv[1:]
rows = []
for path in paths:
    ratio, _, name = path.rpartition("@")
    im = Image.open(name).convert("RGB")
    rows.append(im.resize((600 if ratio == "43" else 800, 450), Image.LANCZOS))
cols = 2 if len(rows) > 1 else 1
sheet = Image.new("RGB", (800 * cols + 8, (450 + 8) * ((len(rows) + cols - 1) // cols)), "magenta")
for i, im in enumerate(rows):
    sheet.paste(im, ((i % cols) * 808, (i // cols) * 458))
sheet.save(out)
