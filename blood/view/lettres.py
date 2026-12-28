"""Refait la table INTER de `letters.blood` depuis les polices livrées.

    python3 view/lettres.py            compare, et dit ce qui a changé
    python3 view/lettres.py --ecris    réécrit la table

Il faut `fonttools`."""
import math
import re
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

ICI = Path(__file__).resolve().parent
CODES = [*range(32, 127), *range(160, 256)]


def largeurs(graisse):
    f = TTFont(ICI.parent / "app/assets/fonts" / f"Inter-{graisse}.ttf")
    noms, h, u = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    # Le trait d'union conditionnel (0xAD) n'est pas dans Inter : comme un tiret.
    return [h[noms[c if c in noms else 0x2D]][0] * 1000 / u for c in CODES]


table = [math.ceil(max(x)) for x in zip(*(largeurs(g) for g in ("Regular", "Medium", "SemiBold")))]
fichier = ICI / "letters.blood"
texte = fichier.read_text()
trouve = re.search(r"(INTER: \[f32; 191\] = \[\n)(.*?)(\n\])", texte, re.S)
avant = [round(float(x)) for x in re.findall(r"[\d.]+", trouve[2])]
if "--ecris" in sys.argv:
    lignes = ["    " + ", ".join(f"{x}.0" for x in table[i : i + 16]) + "," for i in range(0, len(table), 16)]
    fichier.write_text(texte[: trouve.start(2)] + "\n".join(lignes) + texte[trouve.end(2) :])
    print("table réécrite")
else:
    ecarts = [f"{chr(c)} {a} -> {b}" for c, a, b in zip(CODES, avant, table) if a != b]
    print("\n".join(ecarts) or f"rien n'a changé ({len(table)} lettres)")
    sys.exit(bool(ecarts))
