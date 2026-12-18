"""Fige les éléments d'une fenêtre dans tests/snapshots/<nom>.json pour régler
le tri sémantique hors ligne (sans rouvrir la fenêtre à chaque essai).

Usage : python scripts/snap_fenetre.py <nom> --settings | --notepad | --fg | --exe X.exe
"""
import argparse
import json
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

SORTIE = RACINE / "tests" / "snapshots"
SORTIE.mkdir(parents=True, exist_ok=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("nom")
    ap.add_argument("--settings", action="store_true")
    ap.add_argument("--notepad", action="store_true")
    ap.add_argument("--fg", action="store_true")
    ap.add_argument("--exe")
    ap.add_argument("--cliquer", type=int, default=0, help="numéro d'élément à cliquer avant de figer")
    a = ap.parse_args()

    import actions
    import screen
    import win32gui

    hwnd, ouvert = 0, False
    if a.settings:
        actions._ouvrir_chemin("ms-settings:")
        ouvert = True
        exe = "SystemSettings.exe"
    elif a.notepad:
        actions._ouvrir_chemin("notepad.exe")
        ouvert = True
        exe = "Notepad.exe"
    elif a.exe:
        exe = a.exe
    else:
        hwnd = screen.get_foreground_hwnd()
        exe = None
    if exe:
        t0 = time.time()
        while time.time() - t0 < 8 and not hwnd:
            hs = actions._hwnds_de_process(exe)
            hwnd = hs[-1] if hs else 0
            time.sleep(0.3)
        time.sleep(1.5)
    if not hwnd:
        print("aucune fenêtre")
        return
    try:
        obs = screen.observer(hwnd)
        if a.cliquer:
            el = obs.element(a.cliquer)
            print("clic :", actions.cliquer_element(el, obs))
            time.sleep(1.2)
            obs = screen.observer(hwnd)
        donnees = {"app": obs.app, "titre": obs.titre, "total": obs.total,
                   "elements": [{"index": e.index, "type": e.type, "name": e.name, "rect": list(e.rect),
                                 "actif": e.actif} for e in obs.elements]}
        chemin = SORTIE / f"{a.nom}.json"
        chemin.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{chemin.name} : {len(obs.elements)} éléments en {obs.duree:.2f}s")
        print(obs.texte(max_lignes=60))
    finally:
        if ouvert and hwnd:
            win32gui.PostMessage(hwnd, 0x0010, 0, 0)  # WM_CLOSE : fenêtre de test uniquement
            time.sleep(0.6)
            print("(fenêtre de test refermée)")


if __name__ == "__main__":
    main()
