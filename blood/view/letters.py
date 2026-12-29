import math
import re
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
CODES = [*range(32, 127), *range(160, 256)]


def widths(weight):
    f = TTFont(HERE.parent / "app/assets/fonts" / f"Inter-{weight}.ttf")
    glyphs, h, u = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    return [h[glyphs[c if c in glyphs else 0x2D]][0] * 1000 / u for c in CODES]


table = [math.ceil(max(x)) for x in zip(*(widths(w) for w in ("Regular", "Medium", "SemiBold")))]
target = HERE / "letters.blood"
source = target.read_text()
found = re.search(r"(INTER: \[f32; 191\] = \[\n)(.*?)(\n\])", source, re.S)
before = [round(float(x)) for x in re.findall(r"[\d.]+", found[2])]
if "--write" in sys.argv:
    rows = ["    " + ", ".join(f"{x}.0" for x in table[i : i + 16]) + "," for i in range(0, len(table), 16)]
    target.write_text(source[: found.start(2)] + "\n".join(rows) + source[found.end(2) :])
    print("table réécrite")
else:
    changes = [f"{chr(c)} {a} -> {b}" for c, a, b in zip(CODES, before, table) if a != b]
    print("\n".join(changes) or f"rien n'a changé ({len(table)} lettres)")
    sys.exit(bool(changes))
