"""Sonde la perception sur une vraie fenêtre : temps, nombre d'éléments, vue.

Usage :
  python scripts/sonde_ecran.py --fg                 # fenêtre au premier plan
  python scripts/sonde_ecran.py --settings           # ouvre les Paramètres, observe, referme
  python scripts/sonde_ecran.py --notepad
  python scripts/sonde_ecran.py --exe NAME.exe       # fenêtre d'un processus déjà lancé
Options : --but "aller dans la section écran" (vue filtrée)  --lignes 30
"""
import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import actions  # noqa: E402
import screen  # noqa: E402


def ouvrir_et_trouver(cible: str, exe: str, attente: float = 3.0) -> int:
    actions._ouvrir_chemin(cible)
    hwnd = 0
    t0 = time.time()
    while time.time() - t0 < attente + 5:
        hs = actions._hwnds_de_process(exe)
        if hs:
            hwnd = hs[-1]
            break
        time.sleep(0.3)
    time.sleep(attente)  # laisser l'interface se dessiner
    return hwnd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fg", action="store_true")
    ap.add_argument("--settings", action="store_true")
    ap.add_argument("--notepad", action="store_true")
    ap.add_argument("--exe")
    ap.add_argument("--but", default="")
    ap.add_argument("--lignes", type=int, default=60)
    a = ap.parse_args()

    hwnd, ouvert = 0, False
    if a.settings:
        hwnd, ouvert = ouvrir_et_trouver("ms-settings:", "SystemSettings.exe"), True
    elif a.notepad:
        hwnd, ouvert = ouvrir_et_trouver("notepad.exe", "Notepad.exe"), True
    elif a.exe:
        hwnd = (actions._hwnds_de_process(a.exe) or [0])[0]
    else:
        hwnd = screen.get_foreground_hwnd()
    if not hwnd:
        print("aucune fenêtre trouvée")
        return
    try:
        t0 = time.perf_counter()
        obs = screen.observer(hwnd)
        print(f"\n=== {obs.app} « {obs.titre} » | {obs.duree:.2f}s | {len(obs.elements)} éléments "
              f"({obs.total} trouvés) | erreur : {obs.erreur or 'aucune'}")
        print(dict(Counter(e.type for e in obs.elements)))
        if a.but:
            t1 = time.perf_counter()
            tri = screen.trier_pertinents(obs, a.but, garde=a.lignes)
            print(f"(tri sémantique « {a.but} » : {(time.perf_counter()-t1)*1000:.0f} ms)")
            vue = [e for e in obs.elements if e in tri]
            obs_vue = screen.Observation(obs.hwnd, obs.app, obs.titre, vue, 0, "", obs.total)
            print(obs_vue.texte(max_lignes=a.lignes))
        else:
            print(obs.texte(max_lignes=a.lignes))
    finally:
        if ouvert and hwnd:
            import win32con
            import win32gui

            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            print("(fenêtre de test refermée)")


if __name__ == "__main__":
    main()
