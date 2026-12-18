"""Debug : trace ce qui se passe DANS ouvrir_app pour le chemin appsearch."""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import appsearch

original = appsearch.recherche


def trace(q, topk=3):
    try:
        r = original(q, topk)
        print("  [appsearch] ok :", [(a["nom"], round(s, 2)) for a, s in r])
        return r
    except Exception:
        traceback.print_exc()
        raise


appsearch.recherche = trace

import actions  # noqa: E402  (après le patch pour que le from import prenne le trace)


class Gardien:
    def __init__(self):
        self.lancés = []

    def startfile(self, chemin, *a, **k):
        self.lancés.append(str(chemin))

    def Popen(self, *a, **k):
        self.lancés.append(" ".join(map(str, a[0])))


g = Gardien()
actions.os.startfile = g.startfile
actions.subprocess.Popen = g.Popen

print("== ouvrir_app('OBS Studio') ==")
print(actions.ouvrir_app("OBS Studio"))
print("lancé :", g.lancés[:1])
