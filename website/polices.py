"""Les deux polices du site, réduites aux graisses et aux lettres qu'il utilise.

    uv run --with fonttools --with brotli python polices.py

Gabarito : 900 seulement, pour les titres. Figtree : de 500 à 700. Les originaux viennent
de `@fontsource-variable`, sous licence SIL OFL. À relancer si une graisse change.
"""

from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ICI = Path(__file__).parent
SOURCE = ICI / "node_modules" / "@fontsource-variable"
LETTRES = {*range(0x20, 0x7F), *range(0xA0, 0x100), 0x152, 0x153, 0x178, 0x202F, 0x20AC}
LETTRES |= {0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2026, 0x2039, 0x203A}


def reduire(nom: str, graisse: float | tuple[float, float], sortie: str) -> None:
    source = SOURCE / nom / "files" / f"{nom}-latin-wght-normal.woff2"
    with TemporaryDirectory() as dossier:
        entre = Path(dossier) / "entre.ttf"
        police = instancer.instantiateVariableFont(TTFont(source), {"wght": graisse})
        police.flavor = None
        police.save(entre)
        police = TTFont(entre)
        options = subset.Options(hinting=False, layout_features=["kern", "mark", "mkmk", "ccmp", "locl", "liga"])
        choix = subset.Subsetter(options)
        choix.populate(unicodes=LETTRES)
        choix.subset(police)
        police.flavor = "woff2"
        police.save(ICI / "src" / "fonts" / sortie)


reduire("gabarito", 900, "gabarito.woff2")
reduire("figtree", (500, 700), "figtree.woff2")
