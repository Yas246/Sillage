"""Sonde : où part le temps de lecture de la page « Applications installées »
des Paramètres. On balaye l'arbre UIA avec un gros budget en chronométrant
chaque nœud, et on imprime les sous-arbres les plus lents. La fenêtre de test
est refermée à la fin.

Usage : python scripts/debug_lentecture_page.py
"""
import sys
import time
from collections import deque
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import actions  # noqa: E402
import screen  # noqa: E402
import win32gui  # noqa: E402
from pywinauto import Desktop  # noqa: E402


def cadre(delai=10.0):
    t0 = time.time()
    while True:
        hs = [h for h in actions.fenetres_de_app("paramètres")
              if win32gui.GetClassName(h) == "ApplicationFrameWindow" and win32gui.IsWindowVisible(h)]
        if hs or time.time() - t0 > delai:
            return hs
        time.sleep(0.2)


def balayer(hwnd, budget=20.0, max_noeuds=5000):
    """BFS chronométré : liste de (profondeur, type, nom, classe, durée_cumulée_du_nœud)."""
    t0 = time.perf_counter()
    racine = Desktop(backend="uia").window(handle=hwnd).wrapper_object().element_info
    file = deque([(racine, 0, None)])
    lignes = []
    n = 0
    while file and n < max_noeuds and time.perf_counter() - t0 < budget:
        cur, prof, parent = file.popleft()
        n += 1
        t = time.perf_counter()
        try:
            ctype = cur.control_type or ""
            nom = screen._nom_propre(cur.name)[:60]
            enfants = cur.children
            if callable(enfants):
                enfants = enfants()
        except Exception as e:
            lignes.append((prof, "?", f"ERREUR {type(e).__name__}", "", time.perf_counter() - t))
            continue
        d = time.perf_counter() - t
        try:
            classe = cur.class_name or ""
        except Exception:
            classe = ""
        lignes.append((prof, ctype, nom, classe, d))
        for e in enfants or []:
            file.append((e, prof + 1, (ctype, nom[:30])))
    return lignes, n, time.perf_counter() - t0


def main():
    avant = set(cadre(delai=0.5))
    actions.ouvrir_app_detail("paramètres")
    hwnd = (cadre() or [0])[0]
    try:
        time.sleep(4.0)
        print("fenêtre :", hwnd, win32gui.GetWindowText(hwnd))
        o = screen.observer(hwnd)
        print(f"observer() : {len(o.elements)} éléments (total {o.total}) en {o.duree:.2f}s, erreur={o.erreur!r}")
        for essai in range(2):
            lignes, n, duree = balayer(hwnd)
            print(f"\nbalayage {essai + 1} : {n} nœuds en {duree:.2f}s")
            lents = sorted(lignes, key=lambda l: -l[4])[:12]
            print("  nœuds les plus lents (profondeur, type, nom, classe, secondes) :")
            for l in lents:
                print("   ", l)
            par_prof = {}
            for prof, ctype, nom, classe, d in lignes:
                par_prof.setdefault(prof, [0, 0.0])
                par_prof[prof][0] += 1
                par_prof[prof][1] += d
            print("  par profondeur (nb, secondes) :", {p: (v[0], round(v[1], 2)) for p, v in sorted(par_prof.items())})
            print("  30 premiers nœuds :")
            for l in lignes[:30]:
                print("   ", l[0], l[1], repr(l[2][:40]), l[3][:28], f"{l[4]:.3f}")
            time.sleep(1.0)
    finally:
        for h in cadre():
            if h not in avant:
                win32gui.PostMessage(h, 0x0010, 0, 0)
        time.sleep(1.2)
        print("\nfenêtres de test fermées :", not [h for h in cadre() if h not in avant])


if __name__ == "__main__":
    main()
