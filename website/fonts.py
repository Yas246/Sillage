from pathlib import Path
from tempfile import TemporaryDirectory

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

HERE = Path(__file__).parent
SOURCE = HERE / "node_modules" / "@fontsource-variable"
LETTERS = {*range(0x20, 0x7F), *range(0xA0, 0x100), 0x152, 0x153, 0x178, 0x202F, 0x20AC}
LETTERS |= {0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2026, 0x2039, 0x203A}


def shrink(name: str, weight: float | tuple[float, float], output: str) -> None:
    source = SOURCE / name / "files" / f"{name}-latin-wght-normal.woff2"
    with TemporaryDirectory() as folder:
        source_ttf = Path(folder) / "source.ttf"
        font = instancer.instantiateVariableFont(TTFont(source), {"wght": weight})
        font.flavor = None
        font.save(source_ttf)
        font = TTFont(source_ttf)
        options = subset.Options(hinting=False, layout_features=["kern", "mark", "mkmk", "ccmp", "locl", "liga"])
        subsetter = subset.Subsetter(options)
        subsetter.populate(unicodes=LETTERS)
        subsetter.subset(font)
        font.flavor = "woff2"
        font.save(HERE / "src" / "fonts" / output)


shrink("gabarito", 900, "gabarito.woff2")
shrink("figtree", (500, 700), "figtree.woff2")
