"""Debug : pourquoi une fenêtre donne 0 élément ? Affiche les premiers nœuds bruts."""
import sys
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import win32gui  # noqa: E402
from pywinauto import Desktop  # noqa: E402

hwnd = int(sys.argv[1]) if len(sys.argv) > 1 else win32gui.GetForegroundWindow()
print("hwnd", hwnd, "rect fenêtre", win32gui.GetWindowRect(hwnd), "iconic", win32gui.IsIconic(hwnd),
      "titre", win32gui.GetWindowText(hwnd))
fen = Desktop(backend="uia").window(handle=hwnd)
w = fen.wrapper_object()
print("framework racine :", w.element_info.framework_id, "| classe :", w.element_info.class_name)
file = [w.element_info]
vus, types, vides = 0, Counter(), 0
premiers = []
while file and vus < 400:
    cur = file.pop(0)
    vus += 1
    try:
        t = cur.control_type or "?"
        n = (cur.name or "")[:50]
        r = tuple(cur.rectangle)
        types[t] += 1
        if r[2] - r[0] <= 0:
            vides += 1
        if n and len(premiers) < 25:
            premiers.append((vus, t, n, r))
        enf = cur.children
        if callable(enf):
            enf = enf()
        file.extend(enf or [])
    except Exception as e:
        pass
print("nœuds visités", vus, "| rectangles vides", vides)
print(dict(types.most_common(15)))
for p in premiers:
    print("  ", p)
