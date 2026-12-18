"""Audit UIA d'une fenêtre par titre (indépendant du foreground).

Usage : conda run -n thoth python scripts/audit_uia.py "Téléchargements" [max_noeuds]
Liste l'arbre des contrôles comme le verrait l'agent vocal.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import win32gui
from pywinauto import Desktop

KEEP_TYPES = {"Button", "Edit", "Document", "MenuItem", "ListItem", "TabItem",
              "ComboBox", "CheckBox", "RadioButton", "Hyperlink", "TreeItem",
              "DataItem", "Slider", "List", "Menu", "Tab"}


def trouver_hwnd(morceau: str) -> int:
    resultat = []

    def cb(h, _):
        t = win32gui.GetWindowText(h)
        if morceau.lower() in t.lower() and win32gui.IsWindowVisible(h):
            resultat.append((h, t))

    win32gui.EnumWindows(cb, None)
    if not resultat:
        return 0
    return resultat[0][0]


def dump(morceau: str, max_nodes: int = 120):
    hwnd = trouver_hwnd(morceau)
    if not hwnd:
        print(f"aucune fenêtre visible dont le titre contient « {morceau} »")
        return
    print(f"HWND {hwnd} : {win32gui.GetWindowText(hwnd)}")
    fen = Desktop(backend="uia").window(handle=hwnd)
    w = fen.wrapper_object()
    compte = 0
    for c in w.descendants():
        try:
            ei = c.element_info
            ctype = ei.control_type or "?"
            name = (ei.name or "").strip()
            if ctype not in KEEP_TYPES or not name:
                continue
            ligne = f"{ctype}: '{name}'"
            if ctype in ("Edit", "Document"):
                try:
                    valeur = c.get_value()
                    if valeur not in (None, ""):
                        ligne += f" = '{str(valeur)[:60]}'"
                except Exception:
                    pass
            print(ligne)
            compte += 1
            if compte >= max_nodes:
                break
        except Exception:
            continue
    print(f"({compte} contrôles listés)")


if __name__ == "__main__":
    dump(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 120)
