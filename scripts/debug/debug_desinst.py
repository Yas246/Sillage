"""Sonde : page « Applications installées » des Paramètres, recherche « VLC »
tapée dans le champ de la page, puis le bouton « ⋯ » de la ligne (c'est LUI qui
mène à « Désinstaller » : un simple clic sur la ligne ne fait rien). On regarde
ce que la lecture d'écran voit : sous-arbre de la ligne, menu qui s'ouvre,
fenêtres nouvelles. Rien n'est désinstallé : on ne clique jamais
« Désinstaller », on referme le menu avec Échap et on referme la fenêtre.

Usage : python scripts/debug_desinst.py [image]
"""
import sys
import time
import win32process
from collections import deque
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import actions  # noqa: E402
import screen  # noqa: E402
import win32gui  # noqa: E402

EXE = "SystemSettings.exe"
SORTIE = RACINE / "tests" / "snapshots"


def cadre(delai=10.0):
    """Fenêtre-cadre visible des Paramètres (son titre n'apparaît que quelques
    instants après l'ouverture : on attend)."""
    t0 = time.time()
    while True:
        hs = [h for h in actions._hwnds_de_process(EXE)
              if win32gui.GetClassName(h) == "ApplicationFrameWindow" and win32gui.IsWindowVisible(h)
              and win32gui.GetWindowText(h)]
        if hs or time.time() - t0 > delai:
            return hs
        time.sleep(0.2)


def fenetres_pid(pid):
    out = []
    win32gui.EnumWindows(lambda h, a: a.append(h) if win32process.GetWindowThreadProcessId(h)[1] == pid else None, out)
    return out


def decrire(h):
    try:
        return (h, win32gui.GetClassName(h), "visible" if win32gui.IsWindowVisible(h) else "cachée",
                win32gui.GetWindowRect(h), win32gui.GetWindowText(h))
    except Exception as e:
        return (h, "?", str(e))


def descendants(info, max_n=400):
    """Sous-arbre d'un élément, en largeur : (profondeur, type, nom, classe, rect)."""
    file = deque([(info, 0)])
    n = 0
    while file and n < max_n:
        cur, prof = file.popleft()
        n += 1
        try:
            enfants = cur.children
            if callable(enfants):
                enfants = enfants()
        except Exception:
            continue
        for e in enfants or []:
            try:
                yield (prof + 1, e.control_type or "", screen._nom_propre(e.name)[:80], e.class_name or "", screen._rect(e))
                file.append((e, prof + 1))
            except Exception:
                continue


def montrer(obs, titre, filtre=True):
    print(f"\n--- {titre} | fenêtre « {obs.titre} » | {len(obs.elements)} éléments (total {obs.total}) ---")
    for ligne in obs.texte(max_lignes=200).splitlines():
        if filtre and "] Hyperlink" in ligne:
            continue
        print(ligne)


def chercher_menu(hwnd, pid, mot):
    """Tout ce qui ressemble à un menu (éléments de menu, ou nom contenant le
    mot), dans la fenêtre-cadre, sa fenêtre de contenu et les fenêtres nouvelles."""
    vus = []
    racines = [("cadre", hwnd)]
    enfants = []
    win32gui.EnumChildWindows(hwnd, lambda c, a: a.append(c), enfants)
    racines += [("contenu", c) for c in enfants if win32gui.GetClassName(c) == "Windows.UI.Core.CoreWindow"]
    from pywinauto import Desktop
    for nom, h in racines:
        try:
            racine = Desktop(backend="uia").window(handle=h).wrapper_object().element_info
        except Exception as e:
            print(f"  {nom} {h} : illisible ({e})")
            continue
        n = 0
        for prof, ctype, nom_el, classe, rect in descendants(racine, max_n=2500):
            n += 1
            if ctype in ("Menu", "MenuItem") or mot in nom_el.lower():
                vus.append((nom, prof, ctype, nom_el, classe, rect))
        print(f"  {nom} {h} : {n} nœuds balayés")
    for ligne in vus:
        print("   ", ligne)
    return vus


def main():
    image = "image" in sys.argv
    avant = set(cadre(delai=0.5))
    actions.ouvrir_app_detail("paramètres")
    hs = [h for h in cadre() if h not in avant]
    hwnd = (hs or cadre())[0]
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    try:
        t0 = time.time()
        while time.time() - t0 < 10:
            obs = screen.observer(hwnd)
            el = next((e for e in obs.elements if e.name == "Applications installées" and e.type == "ListItem"), None)
            if el is not None:
                break
            time.sleep(0.3)
        print("clic sur la page :", actions.cliquer_element(el, obs))
        time.sleep(3.5)
        obs = screen.observer(hwnd)
        champ = next((e for e in obs.elements if e.type == "Edit" and e.name == "Rechercher"), None)
        print(actions.cliquer_element(champ, obs))
        print(actions.clavier_vers(hwnd, texte="VLC", cible_nom=obs.titre))
        time.sleep(2.5)
        obs = screen.observer(hwnd)
        montrer(screen.observer(hwnd), "après la frappe de VLC")
        ligne = next((e for e in obs.elements if e.type == "ListItem" and "VLC" in e.name), None)
        if ligne is None:
            print("aucune ligne VLC visible")
            return
        print("\nSOUS-ARBRE DE LA LIGNE VLC :")
        for d in descendants(ligne.info, max_n=60):
            print("   ", d)

        bouton = next((e for e in obs.elements if e.type == "Button" and e.name in ("Autres options", "Plus", " Davantage")), None)
        print("\nbouton candidat dans la liste numérotée :", bouton and (bouton.index, bouton.type, bouton.name, bouton.rect))
        if bouton is None:
            return
        print("\nfenêtres du processus avant le clic :")
        avantclic = fenetres_pid(pid)
        for h in avantclic:
            print("  ", decrire(h))
        print("clic sur « ⋯ » :", actions.cliquer_element(bouton, obs))
        time.sleep(2.0)
        print("fenêtres NOUVELLES du processus :", [decrire(h) for h in fenetres_pid(pid) if h not in avantclic])
        print("\nÉLÉMENTS DE MENU vus :")
        chercher_menu(hwnd, pid, "installer")
        montrer(screen.observer(hwnd), "après le clic sur « ⋯ »")
        if image:
            from PIL import ImageGrab
            SORTIE.mkdir(parents=True, exist_ok=True)
            g, h, d, b = win32gui.GetWindowRect(hwnd)
            g, h = max(g, 0), max(h, 0)
            chemin = SORTIE / "desinst_menu.png"
            ImageGrab.grab(bbox=(g, h, d, b)).save(chemin)  # la fenêtre des Paramètres seulement
            print("image :", chemin)
        print("Échap pour refermer le menu :", actions.clavier_vers(hwnd, touches="{ESC}", cible_nom=obs.titre))
        time.sleep(1.0)
        print("menu encore présent :", bool(chercher_menu(hwnd, pid, "désinstaller")))
    finally:
        for h in cadre():
            if h not in avant:
                win32gui.PostMessage(h, 0x0010, 0, 0)
        time.sleep(1.5)
        rest = [h for h in cadre() if h not in avant]
        print("\nfenêtres de test fermées :", not rest)
        if rest:
            for h in rest:
                win32gui.PostMessage(h, 0x0010, 0, 0)


if __name__ == "__main__":
    main()
