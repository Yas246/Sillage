"""Sonde : chronologie du chargement d'une page des Paramètres. Après le clic
sur « Applications installées », on relève toutes les 250 ms le nombre
d'éléments lus et quelques noms, pour savoir combien de temps attendre avant
de montrer la page au cerveau. La fenêtre de test est refermée à la fin.

Usage : python scripts/debug_chargement_page.py
"""
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import actions  # noqa: E402
import screen  # noqa: E402
import win32gui  # noqa: E402

EXE = "SystemSettings.exe"


def cadre(delai=10.0):
    t0 = time.time()
    while True:
        hs = [h for h in actions.fenetres_de_app("paramètres")
              if win32gui.GetClassName(h) == "ApplicationFrameWindow" and win32gui.IsWindowVisible(h)]
        if hs or time.time() - t0 > delai:
            return hs
        time.sleep(0.2)


def releve(hwnd, cible):
    marqueurs = ("VLC", "Applications installées", "Rechercher", "7-Zip", "Luminosité", "Stockage")
    o = screen.observer(hwnd)
    noms = [e.name for e in o.elements]
    return (len(o.elements), o.duree(), tuple(m for m in marqueurs if any(m in n for n in noms))) \
        if callable(o.duree) else (len(o.elements), o.duree, tuple(m for m in marqueurs if any(m in n for n in noms)))


def suivre(hwnd, cible, duree=10.0):
    t0 = time.time()
    dernier = None
    while time.time() - t0 < duree:
        n, d, m = releve(hwnd, cible)
        if (n, m) != dernier:
            print(f"  +{time.time() - t0:5.2f}s : {n:3d} éléments (lecture {d:.2f}s) marqueurs={m}", flush=True)
            dernier = (n, m)
        time.sleep(0.25)


def main():
    avant = set(cadre(delai=0.5))
    actions.ouvrir_app_detail("paramètres")
    hwnd = (cadre() or [0])[0]
    try:
        print("ouverture : chronologie de la page d'accueil")
        suivre(hwnd, "", 6.0)
        for page in ("Applications installées", "Système", "Applications installées"):
            obs = screen.observer(hwnd)
            el = next((e for e in obs.elements if e.name == page and e.type == "ListItem"), None)
            if el is None:
                print(f"« {page} » absent de la page courante :", [e.name[:25] for e in obs.elements][:20])
                continue
            print(f"\nclic sur « {page} » ({el.index}) ->", actions.cliquer_element(el, obs), ": chronologie")
            suivre(hwnd, page, 10.0)
    finally:
        for h in cadre():
            if h not in avant:
                win32gui.PostMessage(h, 0x0010, 0, 0)
        time.sleep(1.2)
        print("\nfenêtres de test fermées :", not [h for h in cadre() if h not in avant])


if __name__ == "__main__":
    main()
