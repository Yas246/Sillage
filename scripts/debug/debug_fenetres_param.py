"""Sonde : fenêtres du processus Paramètres (cadre ApplicationFrameWindow et
fenêtre de contenu CoreWindow), leur parent / racine, et ce qu'elles deviennent
pendant le changement de page (la lecture d'écran est parfois vide plusieurs
secondes après un clic). La fenêtre de test est refermée à la fin.

Usage : python scripts/debug_fenetres_param.py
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


def info(h):
    try:
        return {"hwnd": h, "classe": win32gui.GetClassName(h), "racine": win32gui.GetAncestor(h, 2),
                "parent": win32gui.GetParent(h), "titre": win32gui.GetWindowText(h)[:30],
                "visible": bool(win32gui.IsWindowVisible(h))}
    except Exception as e:
        return {"hwnd": h, "erreur": str(e)[:60]}


def main():
    r = actions.ouvrir_app_detail("paramètres")
    print("ouvrir_app_detail ->", r)
    hs = actions._hwnds_de_process(EXE)
    for h in hs:
        print("  ", info(h))
    t0 = time.time()
    cadre = next((h for h in hs if win32gui.GetClassName(h) == "ApplicationFrameWindow"), 0)
    while not cadre and time.time() - t0 < 8:
        time.sleep(0.3)
        hs = actions._hwnds_de_process(EXE)
        cadre = next((h for h in hs if win32gui.GetClassName(h) == "ApplicationFrameWindow"), 0)
        print(f"  +{time.time() - t0:.1f}s :", [info(h) for h in hs])
    try:
        time.sleep(2.0)
        hs = actions._hwnds_de_process(EXE)
        print("à maturité :", [info(h) for h in hs])
        print("cible_navigation('paramètres') ->", actions.cible_navigation("paramètres"))
        contenu = [h for h in hs if win32gui.GetClassName(h) == "Windows.UI.Core.CoreWindow"]
        for h in hs:
            o = screen.observer(h)
            print(f"observation de {h} ({win32gui.GetClassName(h)}) : {len(o.elements)} éléments, erreur={o.erreur!r}, {o.duree:.2f}s")

        obs = screen.observer(cadre)
        el = next((e for e in obs.elements if e.name == "Applications installées" and e.type == "ListItem"), None) \
            or next((e for e in obs.elements if e.name == "Système" and e.type == "ListItem"), None)
        print("clic sur :", el and el.name, "->", actions.cliquer_element(el, obs) if el else None)
        for i in range(14):
            time.sleep(0.5)
            ligne = f"  +{0.5 * (i + 1):.1f}s :"
            for h in [cadre] + contenu:
                try:
                    o = screen.observer(h)
                    ligne += f" | {win32gui.GetClassName(h)[:14]} {'OK' if win32gui.IsWindow(h) else 'MORTE'} {len(o.elements)}el {o.erreur[:30]!r} {o.duree:.2f}s"
                except Exception as e:
                    ligne += f" | exception {e}"
            hs = actions._hwnds_de_process(EXE)
            ligne += f" | fenêtres du processus : {[(win32gui.GetClassName(h)[:14], h) for h in hs]}"
            print(ligne, flush=True)
    finally:
        for h in actions._hwnds_de_process(EXE):
            win32gui.PostMessage(h, 0x0010, 0, 0)
        time.sleep(1.2)
        reste = [(win32gui.GetClassName(h), win32gui.IsWindowVisible(h)) for h in actions._hwnds_de_process(EXE)]
        print("fenêtres restant ouvertes :", reste)


if __name__ == "__main__":
    main()
