"""Exécuteur d'actions : lance d'apps, UIA (clic/remplissage), clavier global.

Les actions sensibles renvoient un statut "confirmation_requise" : le main
demande alors validation à l'utilisateur (console) avant d'exécuter.
"""
import ctypes
import json
import os
import re
import subprocess
import time
from pathlib import Path

from pywinauto import Desktop
from pywinauto import keyboard

# Lanceur d'apps basé sur le VRAI inventaire de la machine
# (docs/apps-installees.txt, registre + Store). Quatre formes de cible :
#   chemin absolu .exe    -> os.startfile direct
#   shell:AppsFolder\..!App (app Store) -> cmd start
#   nom court (msedge, explorer.exe…)  -> alias WindowsApps / PATH
#   inconnu               -> essai générique puis message propre
ALIAS_DIR = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WindowsApps")

APPS = {
    "spotify": r"C:\Users\Administrator\AppData\Roaming\Spotify\Spotify.exe",
    "vlc": r"C:\Program Files\VideoLAN\VLC\vlc.exe",
    "obs": r"C:\Program Files\obs-studio\bin\64bit\obs64.exe",
    "chrome": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "brave": r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    "zen": r"C:\Program Files\Zen Browser\zen.exe",
    "discord": r"C:\Users\Administrator\AppData\Local\Discord\Discord.exe",
    "whatsapp": r"shell:AppsFolder\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App",
    "libreoffice": r"C:\Program Files\LibreOffice\program\soffice.exe",
    "audacity": r"C:\Program Files\Audacity\Audacity.exe",
    "gestionnaire des taches": r"C:\Windows\System32\taskmgr.exe", "gestionnaire": r"C:\Windows\System32\taskmgr.exe",
    "task manager": r"C:\Windows\System32\taskmgr.exe", "taches": r"C:\Windows\System32\taskmgr.exe",
    "parametres": "ms-settings:", "parametres windows": "ms-settings:",
    "reglages": "ms-settings:", "settings": "ms-settings:",
    "bloc-notes": "notepad.exe", "notepad": "notepad.exe",
    "peinture": "mspaint.exe", "paint": "mspaint.exe",
    "calculatrice": "calc.exe", "calculette": "calc.exe", "calculator": "calc.exe",
    "explorateur": "explorer.exe", "explorer": "explorer.exe", "fichiers": "explorer.exe",
    "invite": "cmd.exe", "terminal": "cmd.exe", "cmd": "cmd.exe",
    "edge": "msedge", "bord": "msedge",
    "word": "winword", "excel": "excel",
}

SENSIBLE = re.compile(r"envoy|supprim|effac|post|tweet|mail|message|delete|send|format|vire|achète|acheter|paie|payer", re.I)
# clic sur un bouton destructeur : confirmation au moment du clic, pas de la commande
DANGEREUX = re.compile(r"désinstall|desinstall|supprim|delete|remove|uninstall|formater|format\b|effacer|"
                       r"vider|réinitialis|reinitiali|quitter définitif|sign out|déconnecter|retirer|"
                       r"^modifie[rz]$|^modify$|réparer|^repair$", re.I)
DEMANDER_CONFIRMATION = None  # fonction(message) -> bool, posée par main.py

# Mode tests (--text / --wav) : jamais de repli sur « la fenêtre de l'utilisateur »
# pour taper ou naviguer, sinon un test écrirait dans la fenêtre au premier plan.
MODE_TEST = False


# Mode répétition : si True, les lancements sont ENREGISTRÉS dans LANCEMENTS
# au lieu d'être exécutés (tests de résolution sans lancer d'apps).
DRY_RUN = False
LANCEMENTS: list[str] = []


def _ouvrir_chemin(chemin: str):
    if DRY_RUN:
        LANCEMENTS.append(chemin)
        return
    os.startfile(chemin)


def sans_accents(s: str) -> str:
    import unicodedata
    n = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in n if unicodedata.category(c) != "Mn").lower().strip()


# Catalogue VIVI des apps installées (docs/apps-installees.json, généré par
# scripts/generateur_catalogue_apps.py depuis registre + menu démarrer + Store).
# Rechargé à chaque appel si le fichier a changé : nouvelle app installée =
# lancable sans toucher au code.
_CATALOGUE: dict = {"mtime": 0.0, "apps": []}


def _charger_catalogue() -> list:
    chemin = Path(__file__).resolve().parent.parent / "docs" / "apps-installees.json"
    try:
        mtime = chemin.stat().st_mtime
    except OSError:
        return []
    if mtime != _CATALOGUE["mtime"]:
        try:
            données = json.loads(chemin.read_text(encoding="utf-8"))
            _CATALOGUE["apps"] = données.get("apps", [])
            _CATALOGUE["mtime"] = mtime
        except Exception:
            pass
    return _CATALOGUE["apps"]


def _chercher_catalogue(nom: str) -> dict | None:
    """Trouve une app du catalogue par nom normalisé (exact puis contient)."""
    clé = sans_accents(nom)
    if len(clé) < 3:
        return None
    matches = []
    for a in _charger_catalogue():
        n = sans_accents(a.get("nom", ""))
        if n == clé:
            return a
        if clé in n or n in clé:
            matches.append(a)
    if len(matches) == 1:
        return matches[0]
    if matches:
        matches.sort(key=lambda a: abs(len(sans_accents(a["nom"])) - len(clé)))
        return matches[0]
    return None


def _attendre_fenetre(exe: str, ancien_premier_plan: int, delai: float = 5.0) -> int:
    """Attend la fenêtre de l'app qu'on vient de lancer : par son processus si on
    le connaît, sinon (apps Store) par le changement de premier plan."""
    import win32gui

    t0 = time.time()
    while time.time() - t0 < delai:
        if exe:
            hs = _hwnds_de_process(exe)
        else:
            fg = win32gui.GetForegroundWindow()
            hs = [fg] if (fg and fg != ancien_premier_plan and win32gui.IsWindowVisible(fg)
                          and win32gui.GetWindowText(fg)) else []
        if hs:
            time.sleep(0.5)  # laisser l'interface se dessiner
            return hs[-1]
        time.sleep(0.15)
    return 0


def _demarrer(cible: str, exe: str, nom_affiche: str) -> dict:
    """Lance la cible et renvoie {ok, message, exe, hwnd}."""
    import win32gui

    if DRY_RUN:
        LANCEMENTS.append(cible)
        return {"ok": True, "message": f"j'ouvre {nom_affiche}", "exe": exe, "hwnd": 0}
    ancien = win32gui.GetForegroundWindow()
    for essai in (1, 2):
        try:
            if cible.lower().startswith("shell:"):
                subprocess.Popen(["cmd", "/c", "start", "", cible], shell=False)
            else:
                os.startfile(cible)
            break
        except OSError as e:
            if essai == 1:
                time.sleep(0.8)  # l'app se fermait encore (mesuré le 18/12 : Windows Error 0x80040904) : on retente
                continue
            # Windows peut refuser le lancement (processus de l'app bloqué, alias
            # cassé…) : l'assistant le dit au lieu de planté
            return {"ok": False, "message": f"je n'ai pas réussi à lancer {nom_affiche} ({e.strerror or e})",
                    "exe": "", "hwnd": 0}
    hwnd = _attendre_fenetre(exe, ancien)
    if exe and not hwnd:
        return {"ok": False, "message": f"« {nom_affiche} » a été lancée mais sa fenêtre n'est pas apparue",
                "exe": exe, "hwnd": 0}
    OUVERTURES[hwnd] = time.time()  # la frappe attendra que cette fenêtre soit prête
    return {"ok": True, "message": f"j'ouvre {nom_affiche}", "exe": exe, "hwnd": hwnd}


def _nom_exe(cible: str) -> str:
    """Nom d'exécutable attendu pour une cible de lancement ('' si inconnu)."""
    if not cible or cible.lower().startswith("shell:"):
        return ""
    return os.path.basename(cible)


def ouvrir_app(nom: str) -> str:
    return ouvrir_app_detail(nom)["message"]


def ouvrir_app_detail(nom: str) -> dict:
    """Lance (ou réactive) une app par son nom, tel que dicté. Résolution en
    cascade : table curée -> PAGE DES PARAMÈTRES (embeddings, API d'abord) ->
    catalogue sémantique (>= 0,72) -> fuzzy de la table -> proposition
    (0,55-0,72) -> refus avec une piste."""
    nom = (nom or "").strip().lower()
    clé = sans_accents(nom)
    if not clé:
        return {"ok": False, "message": "aucune application demandée", "exe": "", "hwnd": 0}
    cible = APPS.get(clé)
    if cible:
        if cible == "ms-settings:":
            return _demarrer(cible, "SystemSettings.exe", "les Paramètres")
        if os.path.isabs(cible):
            if not os.path.isfile(cible):
                return {"ok": False, "message": f"« {nom} » est dans la table mais l'exécutable est introuvable",
                        "exe": "", "hwnd": 0}
            return _demarrer(cible, os.path.basename(cible), nom)
        alias = Path(ALIAS_DIR) / cible
        if alias.is_file():
            return _demarrer(str(alias), cible, nom)
        return _demarrer(cible, cible, nom)
    if nom.startswith(("http", "www")):
        return _demarrer(nom if nom.startswith("http") else "https://" + nom, "", nom)
    alias = Path(ALIAS_DIR) / f"{nom}.exe"
    if alias.is_file():
        return _demarrer(str(alias), f"{nom}.exe", nom)
    page = _page_paramètres(nom)
    if page is not None:
        return _demarrer(page[1], "SystemSettings.exe", f"les Paramètres ({page[0]})")
    trouvée, score = None, 0.0
    try:
        from appsearch import recherche

        résultats = recherche(nom)
        if résultats:
            trouvée, score = résultats[0]
    except Exception:
        pass  # la recherche ne doit jamais casser le lancement
    if trouvée is not None and score >= 0.72:
        exe = trouvée.get("exe", "")
        appid = trouvée.get("appid", "")
        if exe:
            return _demarrer(exe, _nom_exe(exe), trouvée["nom"])
        if appid:
            return _demarrer("shell:AppsFolder\\" + appid, "", trouvée["nom"])
        return {"ok": False, "message": f"« {trouvée['nom']} » est installée mais sans exécutable identifiable",
                "exe": "", "hwnd": 0}
    try:
        from rapidfuzz import fuzz

        meilleur, score_c = None, 0.0
        for clé_app in APPS:
            r = fuzz.ratio(clé, sans_accents(clé_app)) / 100.0
            if r > score_c:
                meilleur, score_c = clé_app, r
        if meilleur and score_c >= 0.75:
            return ouvrir_app_detail(meilleur)
    except Exception:
        pass
    if trouvée is not None and score >= 0.55:
        return {"ok": False, "exe": "", "hwnd": 0,
                "message": f"tu veux dire « {trouvée['nom']} » ? Redise-le ou précise, je ne lance pas en dessous de 72 % de confiance"}
    proche = trouvée.get("nom", "") if trouvée else ""
    indice = f" (tu pensais à « {proche} » ?)" if proche else ""
    return {"ok": False, "message": f"je ne connais pas l'app « {nom} »{indice}", "exe": "", "hwnd": 0}


PAGES_PARAMÈTRES: list | None = None   # docs/pages-parametres.json, chargée une fois


def _charger_pages_paramètres() -> list:
    global PAGES_PARAMÈTRES
    if PAGES_PARAMÈTRES is None:
        chemin = Path(RACINE_PROJET) / "docs" / "pages-parametres.json"
        try:
            PAGES_PARAMÈTRES = json.loads(chemin.read_text(encoding="utf-8")).get("pages", [])
        except Exception:
            PAGES_PARAMÈTRES = []
    return PAGES_PARAMÈTRES


def _page_paramètres(nom: str) -> tuple | None:
    """La page des Paramètres (nom, uri) que « nom » désigne, par EMBEDDINGS
    sur les noms et alias de docs/pages-parametres.json (point 8 « API
    d'abord » : « ouvre les paramètres bluetooth » va DIRECTEMENT à la page,
    sans navigation à l'aveugle, et SANS toucher au prompt gelé : l'action
    reste open_app). Égalité exacte d'abord (après nettoyage des mots
    génériques : « paramètres », « réglage », « page », « ouvre »), puis
    similarité ; None si rien ne colle assez (seuil 0,62)."""
    pages = _charger_pages_paramètres()
    if not pages:
        return None
    mot = sans_accents(nom or "").replace("’", "'").strip()
    # élision française : « l'écran » -> « écran » (l'article part AVEC l'apostrophe)
    mot = re.sub(r"\b([ldnjs])\s*'", "", mot).replace("'", "").strip()

    def jetons(t):
        return " ".join(x for x in t.split()
                        if x not in ("de", "du", "des", "le", "la", "les", "et", "mon", "ma", "mes", "ton"))

    mot = jetons(mot)
    for vrac in ("ouvre ", "ouvrir ", "va dans ", "aller dans ", "parametres ", "reglages ", "reglage ",
                 "parametre ", "page ", "windows "):
        if mot.startswith(vrac):
            mot = jetons(mot[len(vrac):].strip())
    if not mot:
        return None
    for p in pages:
        noms = [p["nom"]] + p.get("alias", [])
        if mot in (sans_accents(c).strip() for c in noms):
            return p["nom"], p["uri"]
    try:
        from appsearch import _modele

        encoder = _modele()
        if encoder is None:
            return None
        import numpy as np

        clés, paires = [], []
        for p in pages:
            for c in [p["nom"]] + p.get("alias", []):
                clés.append(c)
                paires.append((p["nom"], p["uri"]))
        Y = np.array(encoder([sans_accents(c) for c in clés]))
        x = encoder([mot])
        scores = (Y @ x.T).ravel()
        i = int(scores.argmax())
        if float(scores[i]) < 0.72:
            return None
        # recoupement lexical avec la CLÉ qui a servi au match (« mode sombre »
        # a pour clé son alias ; « toto » et « pense-bête » n'en ont aucune)
        mots_query = [t for t in mot.split() if len(t) >= 3]
        clé_match = sans_accents(clés[i])
        if mots_query and not any(t in clé_match for t in mots_query):
            return None
        return paires[i]
    except Exception:
        return None


def regler_element(el, valeur) -> str:
    """Fixe un curseur (Slider) à une valeur. RangeValuePattern quand le contrôle
    le propose (valeur exacte), sinon focus + flèches. Retour (message, a_réussi)."""
    from pywinauto.controls.uiawrapper import UIAWrapper

    w = UIAWrapper(el.info)
    cible = float(valeur)
    try:
        rv = w.iface_range_value
        bas, haut = float(rv.CurrentMinimum), float(rv.CurrentMaximum)
        actuel = float(rv.CurrentValue)
        cible = max(bas, min(haut, cible))
        if actuel >= haut >= cible or actuel <= bas <= cible:
            # déjà en butée : on ne touche à rien et on le DIT (mesuré le 18/12 :
            # « augmente » proposait 110 à un curseur qui s'arrête à 100)
            bord = "maximum" if actuel >= haut else "minimum"
            return f"déjà à {actuel:g} : « {el.name[:40]} » ({bord})"
        rv.SetValue(cible)
        time.sleep(0.15)
        obtenu = float(rv.CurrentValue)
        if abs(obtenu - cible) <= 1.0:
            return f"réglage de « {el.name[:40]} » à {obtenu:g}"
    except Exception:
        pass
    # repli : focus (fenêtre vérifiée au premier plan) puis flèches
    try:
        haut = w.top_level_parent()
        hwnd = haut.handle if haut is not None else 0
        w.set_focus()
        if hwnd and not _est_devant(hwnd) and not _mettre_avant(hwnd):
            return f"impossible de cibler « {el.name[:40]} » pour le régler"
        keyboard.send_keys("{HOME}")
        for _ in range(int(cible)):
            keyboard.send_keys("{RIGHT}")
        return f"réglage de « {el.name[:40]} » à {cible:g} (flèches)"
    except Exception as e:
        return f"échec du réglage de « {el.name[:40]} » : {e}"


def cliquer_element(el, obs=None, force_souris: bool = False, contexte: str = "") -> str:
    """Clique un élément VU à l'écran (le cerveau choisit son NUMÉRO, jamais
    un nom à retrouver). D'abord l'action sémantique UIA (Invoke / Select /
    Toggle : sans souris, sans focus), puis en repli un vrai clic souris au
    centre de l'élément. force_souris = on SAIT que le clic sémantique ne fait
    rien sur cet élément (certaines lignes des Paramètres ne réagissent qu'au
    pointeur). contexte = la ligne dont l'élément est issu (« Désinstaller »
    dans le menu de quelle application ?), montré dans la confirmation.
    Retour : (message, a_réussi)."""
    import win32con
    import win32gui
    from pywinauto import mouse
    from pywinauto.controls.uiawrapper import UIAWrapper

    if el is None:
        return "élément inconnu dans la fenêtre"
    if getattr(el, "type", "") == "Slider":
        return "refusé : un curseur se RÈGLE (regler), un clic au centre changerait sa valeur"
    if DANGEREUX.search(el.name or ""):
        # Convention : SEUL un message « clic (…) sur … » veut dire « cliqué ».
        # Le refus commence autrement : le 18/12, « clic refusé : … » a été lu
        # comme une réussite par la boucle de navigation (faux « lancé »).
        quoi = f"clic sur « {el.name[:50]} »" + (f" (pour « {contexte[:40]} »)" if contexte else "")
        if not (DEMANDER_CONFIRMATION and DEMANDER_CONFIRMATION(quoi)):
            return f"refusé : clic sur « {el.name[:40]} », action destructrice à confirmer"
    if obs is not None and obs.hwnd and win32gui.IsIconic(obs.hwnd):
        win32gui.ShowWindow(obs.hwnd, win32con.SW_RESTORE)
        time.sleep(0.3)
    w = UIAWrapper(el.info)
    fait = ""
    if not force_souris:
        for methode in ("invoke", "select", "toggle"):
            try:
                getattr(w, methode)()
                fait = methode
                break
            except Exception:
                continue
    if not fait:
        # repli : clic souris réel (l'élément est visible : on l'a lu avec son
        # rectangle) ; forcé quand on sait que le clic sémantique ne fait rien.
        # Un clic à l'écran atteint la fenêtre qui est DESSUS : on met la bonne
        # au premier plan et on le vérifie avant de cliquer.
        fait = "souris"
        if obs is not None and obs.hwnd and not _est_devant(obs.hwnd):
            if not _mettre_avant(obs.hwnd):
                return f"« {el.name[:40]} » : la fenêtre refuse de passer au premier plan, clic abandonné"
        gauche, haut, droit, bas = el.rect
        x, y = (gauche + droit) // 2, (haut + bas) // 2
        if x < 0 or y < 0:
            return f"« {el.name[:40]} » est hors écran, clic impossible"
        try:
            pos = mouse.get_cursor_pos()
        except Exception:
            pos = None
        mouse.click(coords=(x, y))
        if pos is not None:
            try:
                mouse.move(coords=pos)  # on rend le pointeur là où l'utilisateur l'avait laissé
            except Exception:
                pass
    global CIBLE_CLAVIER
    if obs is not None:
        CIBLE_CLAVIER = obs.hwnd
    return f"clic ({fait}) sur « {el.name[:40]} »"


# --- clavier : JAMAIS de frappe à l'aveugle ---
#
# Au moment où l'utilisateur dicte, la fenêtre au premier plan est la console
# de l'agent. Taper « à l'aveugle » y envoyait le texte (Live #13 : Ctrl+T et
# « ce numéro » sont partis dans le terminal). Toute frappe vise donc une
# fenêtre PRÉCISE, mise au premier plan ET vérifiée avant la première touche.

CIBLE_CLAVIER = 0  # hwnd de la fenêtre visée par la dernière action (open_app, focus, clic…)


def _racine(hwnd: int) -> int:
    import win32gui

    try:
        return win32gui.GetAncestor(hwnd, 2) or hwnd  # GA_ROOT
    except Exception:
        return hwnd


def _fenetre_valide(hwnd: int) -> bool:
    import win32gui

    try:
        return bool(hwnd) and win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd)
    except Exception:
        return False


def _mettre_avant(hwnd: int, delai: float = 2.5) -> bool:
    """Met la fenêtre au premier plan et LE VÉRIFIE (racine de la fenêtre active)."""
    import win32con
    import win32gui
    import win32process

    if not _fenetre_valide(hwnd):
        return False
    try:
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            time.sleep(0.25)
        actuelle = win32gui.GetForegroundWindow()
        if _racine(actuelle) != hwnd:
            try:
                # lier les files d'entrée : contourne la protection anti-vol de focus
                veille = win32process.GetWindowThreadProcessId(actuelle)[0] if actuelle else 0
                cible = win32process.GetWindowThreadProcessId(hwnd)[0]
                if veille and veille != cible:
                    win32process.AttachThreadInput(veille, cible, True)
                    try:
                        win32gui.SetForegroundWindow(hwnd)
                        win32gui.BringWindowToTop(hwnd)
                    finally:
                        win32process.AttachThreadInput(veille, cible, False)
                else:
                    win32gui.SetForegroundWindow(hwnd)
            except Exception:
                win32gui.SetForegroundWindow(hwnd)
        t0 = time.time()
        while time.time() - t0 < delai:
            actuelle = win32gui.GetForegroundWindow()
            if actuelle and _racine(actuelle) == hwnd:
                return True
            time.sleep(0.05)
        # ruse classique : une pression sur Alt autorise le changement de premier plan
        import ctypes

        ctypes.windll.user32.keybd_event(0x12, 0, 0, 0)
        ctypes.windll.user32.keybd_event(0x12, 0, 2, 0)
        win32gui.SetForegroundWindow(hwnd)
        win32gui.BringWindowToTop(hwnd)
        t0 = time.time()
        while time.time() - t0 < 0.8:
            actuelle = win32gui.GetForegroundWindow()
            if actuelle and _racine(actuelle) == hwnd:
                return True
            time.sleep(0.05)
        # dernier recours : ce que fait Alt+Tab. La méthode douce est refusée
        # quand l'utilisateur travaille dans une autre fenêtre (mesuré le 18/12 :
        # « la fenêtre refuse de passer au premier plan » en pleine batterie).
        ctypes.windll.user32.SwitchToThisWindow(hwnd, True)
        t0 = time.time()
        while time.time() - t0 < 1.0:
            actuelle = win32gui.GetForegroundWindow()
            if actuelle and _racine(actuelle) == hwnd:
                return True
            time.sleep(0.05)
    except Exception:
        pass
    return False


# instant où l'agent a vu apparaître chaque fenêtre qu'il a ouverte : une
# application qui DÉMARRE n'est pas encore prête à recevoir une frappe
OUVERTURES: dict[int, float] = {}


def _zone_de_texte_focus():
    """Le contrôle qui a le focus clavier est-il une zone de texte ? None = illisible
    (on ne bloque jamais là-dessus)."""
    try:
        from pywinauto.uia_defines import IUIA
        from pywinauto.uia_element_info import UIAElementInfo

        return UIAElementInfo(IUIA().ui_automation.GetFocusedElement()).control_type in ("Edit", "Document")
    except Exception:
        return None


def _texte_focus():
    """Contenu de la zone de texte qui a le focus (None si la zone ne se lit pas
    par UIA : on ne vérifie alors pas). Sert à VÉRIFIER la frappe, jamais à la
    deviner."""
    try:
        from pywinauto.controls.uiawrapper import UIAWrapper
        from pywinauto.uia_defines import IUIA
        from pywinauto.uia_element_info import UIAElementInfo

        w = UIAWrapper(UIAElementInfo(IUIA().ui_automation.GetFocusedElement()))
        if w.element_info.control_type not in ("Edit", "Document"):
            return None  # un bouton, une liste : ce n'est pas une zone de texte
        for lire in (lambda: w.iface_text.DocumentRange.GetText(-1), lambda: w.iface_value.CurrentValue):
            try:
                return lire()
            except Exception:
                continue
    except Exception:
        return None
    return None


def _attendre_pret(hwnd: int, delai: float = 8.0) -> float:
    """Fenêtre toute juste ouverte : on attend qu'une zone de texte ait le focus,
    de façon stable, puis un temps de repos. Une application qui démarre (le
    Bloc-notes restaure ses onglets, une page se charge) perd ou dédouble les
    caractères envoyés trop tôt (mesuré le 18/12 : « Zero sept soixante-six… »
    tapé 4 s après l'ouverture est arrivé « Zero pppt iiixante-six… »). Retour :
    le temps attendu."""
    apparue = OUVERTURES.get(hwnd, 0.0)
    if time.time() - apparue > delai:  # fenêtre déjà là depuis longtemps
        time.sleep(0.15)
        return 0.0
    t0, stables = time.time(), 0
    while time.time() - t0 < delai:
        zone = _zone_de_texte_focus()
        stables = stables + 1 if zone in (True, None) else 0
        if stables >= 4 and time.time() - apparue >= 4.5:  # mesuré le 18/12 : à 4 s, la frappe arrivait en charabia
            break
        time.sleep(0.15)
    time.sleep(0.6)
    return time.time() - t0


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_void_p)]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_void_p)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT), ("ki", _KEYBDINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("union", _INPUTUNION)]


def _envoyer_texte(texte: str) -> str:
    """Le texte dicté part en UN SEUL envoi SendInput, caractère par caractère en
    paquets unicode : chaque signe arrive tel quel (^ % + ~ { } compris, que
    pywinauto prendrait pour des touches de modification), et rien ne s'intercale
    entre les caractères. Retour : '' ou l'erreur."""
    bruts = texte.encode("utf-16-le")
    unités = [int.from_bytes(bruts[i:i + 2], "little") for i in range(0, len(bruts), 2)]
    événements = [_INPUT(type=1, union=_INPUTUNION(ki=_KEYBDINPUT(0, u, drapeau, 0, None)))
                  for u in unités for drapeau in (4, 4 | 2)]  # KEYEVENTF_UNICODE, appui puis relâchement
    tableau = (_INPUT * len(événements))(*événements)
    envoyés = ctypes.windll.user32.SendInput(len(événements), tableau, ctypes.sizeof(_INPUT))
    return "" if envoyés == len(événements) else f"SendInput a inséré {envoyés} événements sur {len(événements)}"


def est_blocnotes(hwnd: int) -> bool:
    """Cette fenêtre est-elle celle du Bloc-notes (Windows 11, à onglets) ?"""
    from screen import get_process_name

    try:
        return get_process_name(hwnd).lower() == "notepad.exe"
    except Exception:
        return False


BLOCNOTES_ONGLET: dict[int, str] = {}  # hwnd -> contenu de l'onglet créé par l'agent (c'est le sien)


def plan_onglet(contenu, stocké) -> str:
    """Décision de frappe dans le Bloc-notes, sur des FAITS de lecture :
    "direct" (onglet actif VIDE : on écrit dedans, il n'a rien à perdre),
    "réutiliser" (c'est l'onglet créé par l'agent dans cette session : on
    poursuite), "neuf" (contenu d'un autre ou inconnu : Ctrl+T d'abord),
    "refuser" (illisible). Pure : testable hors ligne."""
    if contenu is None:
        return "refuser"
    if not contenu.strip():
        return "direct"
    if stocké and contenu.strip() == stocké.strip():
        return "réutiliser"
    return "neuf"


def blocnotes_touche_refusée(hwnd: int, keys: str) -> str:
    """Garde pour press_keys vers le Bloc-notes : sur un onglet qui n'est NI
    vide NI le nôtre, refus de toute touche qui modifie ou ferme (Ctrl+W,
    Ctrl+A puis Suppr, Entrée…) ; Ctrl+T et les déplacements passent.
    Retour "" si permis, sinon la raison."""
    if not est_blocnotes(hwnd):
        return ""
    contenu = _texte_focus()
    if contenu is not None and (not contenu.strip() or contenu.strip() == BLOCNOTES_ONGLET.get(hwnd, "").strip()):
        return ""  # onglet vide, ou le nôtre
    k = (keys or "").upper()
    interdites = ("{ENTER}", "{DEL}", "{DELETE}", "{BS}", "{BACKSPACE}",
                  "^A", "^X", "^V", "^W", "^S", "^P", "^F", "^H", "^Z", "^Y", "^K", "^N")
    if any(x in k for x in interdites):
        return f"touches « {keys} » refusées dans le Bloc-notes : l'onglet actif n'est ni vide ni le nôtre"
    texte_nu = re.sub(r"(\^\{?[A-Z]+\}?|\{[^{}]*\}|[+%~^])", "", keys)
    if re.search(r"[A-Za-z0-9]", texte_nu):
        return f"touches « {keys} » refusées dans le Bloc-notes : l'onglet actif n'est ni vide ni le nôtre"
    return ""


def préparer_blocnotes(hwnd: int) -> tuple:
    """Avant de taper dans le Bloc-notes (il ROUVRE à chaque lancement les
    onglets non enregistrés de la session précédente ; incident du 18/12 :
    douze onglets de l'utilisateur fermés par erreur, plus jamais) : lire la
    zone active et suivre plan_onglet — écrire direct si c'est vide, continuer
    l'onglet créé par l'agent (fin de texte), ou ouvrir un onglet NEUF vérifié
    vide. Retour (ok, message, décision, contenu_lu) : ok False = rien tapé."""
    contenu = _texte_focus()
    décision = plan_onglet(contenu, BLOCNOTES_ONGLET.get(hwnd, ""))
    if décision == "refuser":
        return False, "la zone de saisie du Bloc-notes ne se laisse pas lire : rien tapé", décision, None
    if décision == "direct":
        return True, "", décision, contenu or ""
    if décision == "réutiliser":
        # poursuivre À LA FIN de notre onglet (jamais au milieu du texte)
        if clavier_vers(hwnd, touches="^{END}", cible_nom="Bloc-notes"):
            return False, "impossible d'atteindre la fin de l'onglet de l'agent : rien tapé", décision, None
        return True, "", décision, contenu
    if clavier_vers(hwnd, touches="^t", cible_nom="Bloc-notes"):
        return False, "impossible d'ouvrir un onglet neuf dans le Bloc-notes : rien tapé", décision, None
    time.sleep(0.4)
    vérifiée = _texte_focus()
    if vérifiée is None or vérifiée.strip():
        return False, "le nouvel onglet n'est pas vide (ou ne se laisse pas lire) : rien tapé", décision, None
    return True, "", décision, ""


def clavier_vers(hwnd: int, texte: str = "", touches: str = "", cible_nom: str = "", entree: bool = False) -> str:
    """Tape dans une fenêtre PRÉCISE. Si on ne peut pas la mettre au premier plan
    et le vérifier, on ne tape RIEN (mieux vaut un échec visible qu'une frappe
    perdue dans une autre application). Le texte est ensuite VÉRIFIÉ quand la
    zone de saisie se laisse lire : une frappe incomplète est dite, jamais
    annoncée comme faite."""
    from screen import CONSOLE_HWND

    if not hwnd or not _fenetre_valide(hwnd) or hwnd == CONSOLE_HWND:
        nom = cible_nom or "la fenêtre ciblée"
        return f"je n'ai pas de fenêtre valide pour taper ({nom}) : rien tapé, ouvre l'app et redis-le"
    if not _mettre_avant(hwnd):
        return f"impossible de mettre « {cible_nom or hwnd} » au premier plan : rien tapé"
    attendu = _attendre_pret(hwnd)
    try:
        if touches:
            keyboard.send_keys(normaliser_touches(touches), pause=0.05)
        if texte:
            import win32gui

            if _racine(win32gui.GetForegroundWindow()) != hwnd:
                return f"« {cible_nom or hwnd} » a perdu le premier plan juste avant la frappe : rien tapé"
            avant = _texte_focus()
            err = _envoyer_texte(texte)
            if err:
                return f"frappe échouée : {err}"
            if avant is not None and texte not in avant:  # vérification sur l'écran, pas sur la bonne intention
                time.sleep(0.3)
                après = _texte_focus()
                if après is not None and texte not in après:
                    return (f"frappe douteuse : « {texte[:30]} » n'apparaît pas en entier dans la zone de saisie "
                            f"(lu : « {après[-40:]} »)")
        if entree:
            keyboard.send_keys("{ENTER}", pause=0.02)
    except Exception as e:
        return f"frappe échouée : {e}"
    return ""


# --- contrôle d'app à la voix : focus + raccourcis média (Spotify d'abord) ---

# Connexions pywinauto mises en cache par app : Application().connect coûte
# 0,5 à 2 s (énumération de processus + COM) ; on ne paie qu'une fois.
_CONNEXIONS: dict[str, object] = {}


# Chromium/CEF (Spotify) n'expose son arbre d'accessibilité que si un lecteur
# d'écran est détecté : on lève le drapeau OS UNIQUEMENT le temps du clic.
SPI_SETSCREENREADER = 0x0047
NOMS_CHROME_FENETRE = {"réduire", "agrandir", "restaurer", "fermer", "minimiser",
                       "maximiser", "maximize", "minimize", "close", "réduire "}


def _lever_lecteur_ecran(on: bool):
    from screen import lever_lecteur_ecran

    lever_lecteur_ecran(on)


def _cliquer_bouton_lecture(max_visites: int = 300) -> bool:
    """Clic sur le bouton « Jouer/Lecture » du premier résultat (parcours UIA
    plafonné : pas de collecte complète de l'arbre). Retourne True si cliqué."""
    import win32gui
    from collections import deque

    from pywinauto import mouse
    from pywinauto import Desktop

    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return False
    try:
        fen = Desktop(backend="uia").window(handle=hwnd)
        w = fen.wrapper_object()
    except Exception:
        return False
    file = deque([w.element_info])
    vus = 0
    while file and vus < max_visites:
        cur = file.popleft()
        vus += 1
        try:
            ctype = cur.control_type or ""
            name = (cur.name or "").strip()
            bas = name.lower()
            if ctype == "Button" and bas and bas not in NOMS_CHROME_FENETRE \
                    and any(k in bas for k in ("jouer", "lecture", "play")):
                rect = cur.rect
                x = (rect.left + rect.right) // 2
                y = (rect.top + rect.bottom) // 2
                if rect.left > -100 and rect.top > -100:  # visible
                    mouse.click(coords=(int(x), int(y)))
                    return True
            enfants = cur.children
            if callable(enfants):
                enfants = enfants()
            for e in (enfants or []):
                file.append(e)
        except Exception:
            continue
    return False


def _app_deja_au_premier_plan(nom_app: str) -> bool:
    """Vrai si le processus au premier plan EST l'app visée : alors zéro overhead."""
    import win32gui
    exe_cible = os.path.basename(APPS.get(nom_app, "")).lower()
    if not exe_cible:
        return False
    try:
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return False
        import ctypes
        import ctypes.wintypes as wt
        pid = wt.DWORD(0)
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid.value)
        if not h:
            return False
        try:
            buf = ctypes.create_unicode_buffer(512)
            size = wt.DWORD(512)
            if ctypes.windll.kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return buf.value.replace("\\", "/").split("/")[-1].lower() == exe_cible
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    except Exception:
        return False
    return False


TOUCHES_CONNUES = {"ENTER": "{ENTER}", "TAB": "{TAB}", "ESC": "{ESC}", "ESCAPE": "{ESC}",
                   "SPACE": "{SPACE}", "SUPPR": "{DELETE}", "DELETE": "{DELETE}",
                   "BACKSPACE": "{BACKSPACE}", "RETURN": "{ENTER}"}


def normaliser_touches(keys: str) -> str:
    k = (keys or "").strip()
    if k.upper() in TOUCHES_CONNUES:
        return TOUCHES_CONNUES[k.upper()]
    return k


def focus_app(nom: str) -> dict:
    """Met une app EN COURS au premier plan (la lance sinon). Retour {ok, message, hwnd}."""
    global CIBLE_CLAVIER
    nom = (nom or "").strip().lower()
    hs = fenetres_de_app(nom)
    if hs and _mettre_avant(hs[0]):
        CIBLE_CLAVIER = hs[0]
        return {"ok": True, "message": f"{nom} est au premier plan", "hwnd": hs[0]}
    r = ouvrir_app_detail(nom)
    CIBLE_CLAVIER = r.get("hwnd", 0)
    return r


# --- réglages de Windows, faits DIRECTEMENT par Windows ---
# Aucune fenêtre au premier plan, aucun écran à lire : la commande marche où que
# soit l'utilisateur (demandé le 19/12). Le cerveau CHOISIT le réglage et le
# sens ; ici on lit l'état, on agit seulement s'il diffère, et on VÉRIFIE.
RACINE_PROJET = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RADIO_PS = os.path.join(RACINE_PROJET, "tools", "radio.ps1")
INTERRUPTEUR_MODE_AVION = "SystemSettings_Radio_IsAirplaneModeEnabl"  # préfixe de l'AutomationId (stable)
PAS_LUMINOSITÉ = 10
_GENRES_RADIO = {"wifi": "WiFi", "bluetooth": "Bluetooth"}
_NOMS_RADIO = {"wifi": "Wi-Fi", "bluetooth": "Bluetooth"}


def luminosite_ecran():
    """Luminosité de l'écran intégré, en % (WMI). None si aucun écran ne la
    publie (écran externe, station d'accueil…)."""
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    wmi = win32com.client.GetObject(r"winmgmts:root\WMI")
    écrans = wmi.ExecQuery("SELECT * FROM WmiMonitorBrightness")
    return int(écrans.ItemIndex(0).CurrentBrightness) if écrans.Count else None


def fixer_luminosite(pourcentage: int):
    """Fixe la luminosité de tous les écrans qui la publient, puis RELIT ; si
    la relecture ne colle pas (la luminosité adaptative peut réécrire la
    valeur juste après), on re-pose une fois avant de conclure. Retour : la
    valeur lue ensuite (ou None)."""
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    wmi = win32com.client.GetObject(r"winmgmts:root\WMI")
    cible = int(pourcentage)

    def poser():
        méthodes = wmi.ExecQuery("SELECT * FROM WmiMonitorBrightnessMethods")
        for i in range(méthodes.Count):
            # par ExecMethod, avec les paramètres typés du MOF : l'appel direct de la
            # méthode échoue (« Paramètre non valide », mesuré le 19/12)
            params = wmi.Get("WmiMonitorBrightnessMethods").Methods_("WmiSetBrightness").InParameters.SpawnInstance_()
            params.Properties_("Timeout").Value = 1
            params.Properties_("Brightness").Value = cible
            wmi.ExecMethod(méthodes.ItemIndex(i).Path_.RelPath, "WmiSetBrightness", params)

    poser()
    time.sleep(0.25)
    obtenue = luminosite_ecran()
    if obtenue is None or abs(obtenue - cible) > 2:
        poser()
        time.sleep(0.5)
        obtenue = luminosite_ecran()
    return obtenue


def radios(état: str = "", genre: str = "") -> tuple:
    """États des interrupteurs radio de Windows (Wi-Fi, Bluetooth). état vide =
    lecture seule ; sinon on demande « On » ou « Off » au genre donné.
    Retour (statut d'accès de la demande ou "", {genre: « On » | « Off »})."""
    cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", RADIO_PS]
    if genre:
        cmd += ["-Kind", genre]
    if état:
        cmd += ["-State", état]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=40, stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    statut, états = "", {}
    for ligne in (r.stdout or "").splitlines():
        ligne = ligne.strip()
        if ligne.startswith("statut|"):
            statut = ligne[7:]
        elif ligne.count("|") == 2:
            g, _, e = ligne.split("|")
            états[g] = e
    return statut, états


def basculer_radio(genre: str, voulu: bool) -> tuple:
    """Active (voulu = True) ou coupe (False) le Wi-Fi ou le Bluetooth. Retour
    (ok, message)."""
    nom = _NOMS_RADIO[genre]
    clé = _GENRES_RADIO[genre].lower()

    def états_de(genre_lu):
        return [e for g, e in genre_lu.items() if g.lower() == clé]

    _, avant = radios()
    présents = états_de(avant)
    if not présents:
        return False, f"aucun {nom} sur cet appareil : rien changé"
    if all(e == ("On" if voulu else "Off") for e in présents):
        return True, f"le {nom} est déjà {'activé' if voulu else 'désactivé'}"
    statut, après = radios("On" if voulu else "Off", _GENRES_RADIO[genre])
    if statut and statut != "Allowed":
        return False, f"le {nom} : Windows a refusé le changement ({statut})"
    obtenus = états_de(après)
    if not obtenus or not all(e == ("On" if voulu else "Off") for e in obtenus):
        return False, f"le {nom} n'a pas changé d'état (lu : {', '.join(obtenus) or 'rien'})"
    return True, f"{nom} {'activé' if voulu else 'désactivé'}"


def _interrupteur_mode_avion(delai: float = 10.0):
    """L'interrupteur « Mode avion » de sa page des Paramètres, retrouvé par son
    identifiant d'automation (identique dans toutes les langues : son NOM, lui,
    est le même que celui du fil d'Ariane, et le lecteur d'écran le confondait
    avec lui, mesuré le 19/12). Retour (contrôle, état activé ?) ou (None, None)."""
    from pywinauto.controls.uiawrapper import UIAWrapper

    t0 = time.time()
    while time.time() - t0 < delai:
        for hwnd in _hwnds_de_process("SystemSettings.exe"):
            try:
                for el in Desktop(backend="uia").window(handle=hwnd).descendants(control_type="Button"):
                    if (el.element_info.automation_id or "").startswith(INTERRUPTEUR_MODE_AVION):
                        w = UIAWrapper(el.element_info)
                        return w, w.iface_toggle.CurrentToggleState == 1
            except Exception:
                continue
        time.sleep(0.4)
    return None, None


def mode_avion(voulu=None) -> tuple:
    """Active (True), désactive (False) ou bascule (None) le mode avion. La page
    de l'interrupteur s'ouvre un instant ; si les Paramètres n'étaient pas
    ouverts, elle est refermée ensuite. Retour (ok, message)."""
    import win32gui

    ouverts = _hwnds_de_process("SystemSettings.exe")
    os.startfile("ms-settings:network-airplanemode")
    interrupteur, état = _interrupteur_mode_avion()
    if interrupteur is None:
        _refermer_parametres(ouverts)
        return False, "l'interrupteur du mode avion est introuvable dans les Paramètres : rien changé"
    try:
        cible = (not état) if voulu is None else bool(voulu)
        if état == cible:
            return True, f"le mode avion est déjà {'activé' if état else 'désactivé'}"
        interrupteur.iface_toggle.Toggle()
        t0 = time.time()
        while time.time() - t0 < 6:
            time.sleep(0.4)
            if interrupteur.iface_toggle.CurrentToggleState == (1 if cible else 0):
                return True, f"mode avion {'activé' if cible else 'désactivé'}"
        return False, "le mode avion n'a pas basculé"
    finally:
        _refermer_parametres(ouverts)


def _refermer_parametres(ouverts: list):
    """Referme les Paramètres seulement si NOUS venons de les ouvrir."""
    import win32gui

    time.sleep(0.6)
    for h in _hwnds_de_process("SystemSettings.exe"):
        if h not in ouverts and win32gui.IsWindow(h):
            win32gui.PostMessage(h, 0x0010, 0, 0)  # WM_CLOSE


_CLÉ_THÈME = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Themes\Personalize"


def thème_sombre_actif() -> bool:
    """Le mode sombre des applications est-il actif (registre) ?"""
    import winreg

    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _CLÉ_THÈME)
        v, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
        return v == 0
    except Exception:
        return False


def _poser_thème(sombre: bool) -> bool:
    """Écrit AppsUseLightTheme et SystemUsesLightTheme (0 = sombre), puis
    diffuse le changement de couleurs SANS redémarrer l'explorateur."""
    import winreg

    try:
        k = winreg.CreateKey(winreg.HKEY_CURRENT_USER, _CLÉ_THÈME)
        for v in ("AppsUseLightTheme", "SystemUsesLightTheme"):
            winreg.SetValueEx(k, v, 0, winreg.REG_DWORD, 0 if sombre else 1)
        winreg.CloseKey(k)
    except Exception:
        return False
    import ctypes

    HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG = 0xFFFF, 0x001A, 0x0002
    ctypes.windll.user32.SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0,
                                             "ImmersiveColorSet", SMTO_ABORTIFHUNG, 3000, None)
    return True


def system(setting: str, op: str, valeur=None, pas=1) -> tuple:
    """Un réglage de Windows, quelle que soit la fenêtre au premier plan.
    Le cerveau a choisi le réglage (setting) et l'opération (op) ; le code lit
    l'état, n'agit que s'il diffère, et VÉRIFIE le résultat. Retour (ok, message)."""
    setting = (setting or "").strip().lower()
    op = (op or "").strip().lower()
    try:
        pas = max(1, min(10, int(pas or 1)))
    except (TypeError, ValueError):
        pas = 1
    if setting == "brightness":
        actuelle = luminosite_ecran()
        if actuelle is None:
            return False, "cet écran ne publie pas sa luminosité (écran externe ?) : rien changé"
        if op == "set":
            if not isinstance(valeur, (int, float)):
                return False, "aucune valeur demandée pour la luminosité : rien changé"
            cible = max(0, min(100, int(valeur)))
        elif op == "up":
            cible = min(100, actuelle + PAS_LUMINOSITÉ * pas)
        elif op == "down":
            cible = max(0, actuelle - PAS_LUMINOSITÉ * pas)
        elif op == "toggle":
            cible = 0 if actuelle > 0 else 100
        else:
            return False, f"opération inconnue pour la luminosité : « {op} »"
        if cible == actuelle:
            bord = " (au maximum)" if actuelle >= 100 else " (au minimum)" if actuelle <= 0 else ""
            return True, f"la luminosité est déjà à {actuelle}{bord}"
        obtenue = fixer_luminosite(cible)
        if obtenue is None or abs(obtenue - cible) > 2:
            return False, f"la luminosité n'a pas pu être réglée à {cible} (lue : {obtenue})"
        return True, f"luminosité de {actuelle} à {obtenue}"
    if setting == "dark_mode":
        if op not in ("on", "off", "toggle"):
            return False, f"opération inconnue pour le mode sombre : « {op} »"
        sombre_actuel = thème_sombre_actif()
        voulu_sombre = (not sombre_actuel) if op == "toggle" else (op == "on")
        if voulu_sombre == sombre_actuel:
            return True, f"le mode {'sombre' if sombre_actuel else 'clair'} est déjà actif"
        if not _poser_thème(voulu_sombre):
            return False, "le registre des thèmes n'a pas pu être modifié"
        if thème_sombre_actif() != voulu_sombre:
            return False, "le mode sombre n'a pas pu être confirmé dans le registre"
        return True, f"mode {'sombre' if voulu_sombre else 'clair'} activé"
    if setting in _GENRES_RADIO:
        if op not in ("on", "off", "toggle"):
            return False, f"opération inconnue pour le {_NOMS_RADIO[setting]} : « {op} »"
        voulu = op == "on"
        if op == "toggle":
            _, états = radios()
            présents = [e for g, e in états.items() if g.lower() == _GENRES_RADIO[setting].lower()]
            voulu = not all(e == "On" for e in présents)
        return basculer_radio(setting, voulu)
    if setting == "airplane_mode":
        if op not in ("on", "off", "toggle"):
            return False, f"opération inconnue pour le mode avion : « {op} »"
        return mode_avion(None if op == "toggle" else op == "on")
    return False, f"réglage inconnu : « {setting} »"


def _sourdine(muet: bool) -> str:
    """Sourdine VRAIE (le niveau est conservé), vérifiée en la relisant."""
    import winaudio

    try:
        déjà, état, _ = winaudio.mettre_en_sourdine(muet)
    except Exception as e:
        return f"impossible de {'couper' if muet else 'rétablir'} le son : {e}"
    if état != muet:
        return f"la sourdine n'a pas pu être {'mise' if muet else 'retirée'}"
    if déjà:
        return "le son est déjà coupé" if muet else "le son n'était pas coupé"
    return "je coupe le son (sourdine)" if muet else "je remets le son"


APPS_SYSTEME_VOLUME = {"windows", "systeme", "système", "pc", "ordinateur", "global"}
APPS_MEDIA = {"spotify", ""}  # lecteurs pilotables au clavier (vide = spotify, la valeur par défaut)
VK_VOLUME_UP = 0xAF
VK_VOLUME_DOWN = 0xAE
VK_MUTE = 0xAD


def _touches_volume_systeme(vk: int, n: int):
    """Touches volume GLOBALES Windows (keybd_event) : pas besoin de focus."""
    import ctypes
    for _ in range(max(1, n)):
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)  # KEYUP
        time.sleep(0.08)


def media(op: str, query: str = "", app: str = "spotify", steps: int = 3):
    """Commandes lecteur : app au premier plan puis clavier.

    Raccourcis Spotify desktop : Espace play/pause · Ctrl+→/← piste suivante/
    précédente · Ctrl+↑/↓ volume · Ctrl+K recherche.
    app = « windows/système/pc » -> touches volume GLOBALES (sans focus)."""
    import win32gui

    op = (op or "").strip().lower()
    app = (app or "spotify").strip().lower()

    # volume système : global, aucun focus nécessaire
    if op in ("volume_up", "volume_down") and app in APPS_SYSTEME_VOLUME:
        vk = {"volume_up": VK_VOLUME_UP, "volume_down": VK_VOLUME_DOWN}[op]
        _touches_volume_systeme(vk, max(1, int(steps)))
        return {"volume_up": "j'augmente le volume Windows",
                "volume_down": "je baisse le volume Windows"}[op]
    if op in ("sound_off", "sound_on") and app in APPS_SYSTEME_VOLUME:
        # sourdine VRAIE : les touches volume descendaient le son au minimum et
        # perdaient le niveau de l'utilisateur (mesuré le 19/12)
        return _sourdine(op == "sound_off")

    # raccourcis clavier d'un lecteur : Spotify est le SEUL lecteur câblé. Un
    # autre nom (« windows », « vlc »…) ne doit JAMAIS amener à chercher une
    # fenêtre au hasard pour y taper Ctrl+K et du texte.
    if app not in APPS_MEDIA:
        return f"je ne sais piloter que Spotify au clavier (demandé : {app}) : rien envoyé"

    # Toutes les commandes ci-dessous sont des raccourcis clavier : on les
    # envoie à l'app visée, au premier plan ET vérifiée. Sinon rien (Ctrl+K +
    # texte + Entrée dans un terminal = catastrophe).
    if not _app_deja_au_premier_plan(app):
        hs = fenetres_de_app(app)
        if hs:
            hwnd = hs[0]
        else:
            hwnd = ouvrir_app_detail(app).get("hwnd", 0)  # lance l'app si absente
            time.sleep(1.0)
        if not hwnd or not _mettre_avant(hwnd):
            return f"{app} n'est pas au premier plan : je n'envoie pas de touches à l'aveugle"
        time.sleep(0.25)
    hwnd = win32gui.GetForegroundWindow()

    def touches(seq: str, pause=0.05):
        if not _est_devant(hwnd):
            raise RuntimeError("le focus a changé pendant la commande, frappe interrompue")
        keyboard.send_keys(seq, with_spaces=True, pause=pause)

    try:
        if op == "search":
            q = (query or "").strip()
            if not q:
                return "recherche vide"
            # « joue cette chanson / cette musique » : on rejoue la DERNIÈRE recherche
            global DERNIERE_RECHERCHE
            if q.lower() in ("cette chanson", "cette musique", "la chanson", "ça", "ca") and DERNIERE_RECHERCHE:
                q = DERNIERE_RECHERCHE
            # 1) recherche clavier dans Spotify (Ctrl+K)
            touches("^k")
            time.sleep(0.3)
            touches(q, pause=0.03)
            time.sleep(0.7)
            touches("{ENTER}")     # commite la recherche
            time.sleep(1.2)
            # 2) validation par CLIC sur le bouton lecture du premier résultat :
            #    on lève le drapeau lecteur d'écran juste le temps du parcours UIA
            #    (arbre plafonné à 300 visites : quelques dixièmes de seconde)
            _lever_lecteur_ecran(True)
            time.sleep(0.8)
            try:
                if _cliquer_bouton_lecture():
                    DERNIERE_RECHERCHE = q
                    return f"je cherche et lance « {q} » dans {app}"
            finally:
                _lever_lecteur_ecran(False)
            # 3) secours : deuxième Entrée (premier résultat)
            touches("{ENTER}")
            DERNIERE_RECHERCHE = q
            return f"je cherche et lance « {q} » dans {app}"
        if op in ("play", "pause", "toggle"):
            touches("{ESC}")      # sort d'un champ de saisie
            time.sleep(0.2)
            touches("{SPACE}")
            return "lecture / pause"
        if op == "next":
            touches("^{RIGHT}")
            return "piste suivante"
        if op == "prev":
            touches("^{LEFT}")
            return "piste précédente"
        if op == "volume_up":
            for _ in range(max(1, int(steps))):
                touches("^{UP}")
                time.sleep(0.12)
            return "j'augmente le volume"
        if op == "volume_down":
            for _ in range(max(1, int(steps))):
                touches("^{DOWN}")
                time.sleep(0.12)
            return "je baisse le volume"
        if op == "sound_off":
            for _ in range(20):
                touches("^{DOWN}")
                time.sleep(0.08)
            return "volume au minimum"
    except RuntimeError as e:
        return f"commande interrompue : {e}"
    return f"commande média inconnue : {op}"


DERNIERE_RECHERCHE = ""  # mémoire : « joue cette chanson » -> rejoue la dernière


def _hwnds_de_process(exe: str) -> list[int]:
    """Fenêtres visibles de CE processus. La casse est ignorée (bug : « Spotify.exe »
    ne matchait jamais « spotify.exe »). Les apps hébergées dans un cadre
    ApplicationFrameHost (Paramètres, Calculatrice, apps Store) sont retrouvées
    par la fenêtre de CONTENU : le cadre appartient à un autre processus."""
    import win32gui
    from screen import get_process_name

    cible = (exe or "").strip().lower()
    if not cible:
        return []
    trouvées = []

    def appartient(h) -> bool:
        try:
            if get_process_name(h).lower() == cible:
                return True
            if win32gui.GetClassName(h) == "ApplicationFrameWindow":
                enfants = []
                win32gui.EnumChildWindows(h, lambda c, a: a.append(c), enfants)
                return any(get_process_name(c).lower() == cible for c in enfants)
        except Exception:
            pass
        return False

    def cb(h, _):
        try:
            if win32gui.IsWindowVisible(h) and win32gui.GetWindowText(h) and appartient(h):
                trouvées.append(h)
        except Exception:
            pass

    win32gui.EnumWindows(cb, None)
    return trouvées


def _entree_catalogue(nom_app: str) -> dict | None:
    """Entrée du catalogue correspondant à un nom d'app dicté (exact puis sémantique)."""
    clé = sans_accents(nom_app)
    if not clé:
        return None
    exact = _chercher_catalogue(nom_app)
    if exact is not None and sans_accents(exact.get("nom", "")) == clé:
        return exact
    try:
        from appsearch import recherche

        # Seuil HAUT (0,80) : cette entrée sert à viser une FENÊTRE (fermer,
        # agrandir…). À 0,55, « gestionnaire des tâches » (absent du catalogue)
        # renvoyait « ZapFast » (mesuré le 18/12) : on aurait fermé une autre app.
        résultats = recherche(nom_app, topk=1)
        if résultats and résultats[0][1] >= 0.80:
            return résultats[0][0]
    except Exception:
        pass
    return exact if exact is not None and sans_accents(exact.get("nom", "")) == clé else None


def app_installee(nom: str) -> str:
    """Nom officiel de l'application installée que « nom » désigne clairement
    (nom exact, ou premier mot de son nom), sinon ''. Sert à redonner ce FAIT
    au cerveau quand il prend une application pour un titre de musique."""
    clé = sans_accents(nom or "")
    if len(clé) < 3 or " " in clé:
        return ""
    for a in _charger_catalogue():
        n = sans_accents(a.get("nom", ""))
        if n == clé or n.startswith(clé + " "):
            return a.get("nom", "")
    return ""


def _exe_de_app(nom_app: str) -> str:
    """Nom d'exécutable d'une app : table curée puis catalogue vivant."""
    clé = sans_accents(nom_app)
    cible = APPS.get(clé, "")
    if cible:
        if cible == "ms-settings:":
            return "SystemSettings.exe"  # process réel des Paramètres Windows
        if os.path.isabs(cible):
            return os.path.basename(cible)
        return cible if "." in cible else cible + ".exe"  # alias « msedge » -> msedge.exe
    entrée = _entree_catalogue(nom_app)
    if entrée:
        exe = entrée.get("exe", "")
        if exe:
            return os.path.basename(exe)
    return ""


def _principales(hs: list[int]) -> list[int]:
    """Une seule fenêtre par arbre, le CADRE d'abord. Les apps Store (Paramètres…)
    exposent parfois à la fois leur cadre ApplicationFrameWindow et leur fenêtre
    de CONTENU CoreWindow (mesuré le 18/12 : au lancement, la liste ne contient
    même QUE le CoreWindow pendant un instant). Le cadre est la bonne cible pour
    les clics, le clavier et la lecture ; naviguer sur le contenu donnait un
    écran vide."""
    import win32gui

    racines = []
    for h in hs:
        try:
            r = win32gui.GetAncestor(h, 2) or h  # GA_ROOT
        except Exception:
            r = h
        if r not in racines:
            racines.append(r)
    cadres = [h for h in racines if win32gui.GetClassName(h) == "ApplicationFrameWindow"]
    return cadres + [h for h in racines if h not in cadres] if cadres else racines


def fenetres_de_app(nom: str) -> list[int]:
    """Fenêtres visibles d'une app désignée par son nom, qu'elle soit ou non au
    premier plan. Repli : fenêtre dont le TITRE contient le nom (apps Store)."""
    import win32gui

    from screen import CONSOLE_HWND

    exe = _exe_de_app(nom)
    hs = _hwnds_de_process(exe) if exe else []
    if hs:
        return _principales(hs)
    clé = sans_accents(nom)
    if len(clé) >= 3:
        titres = []

        def cb(h, _):
            try:
                if h != CONSOLE_HWND and win32gui.IsWindowVisible(h) and clé in sans_accents(win32gui.GetWindowText(h)):
                    titres.append(h)
            except Exception:
                pass

        win32gui.EnumWindows(cb, None)
        return titres
    return []


def _est_devant(hwnd: int) -> bool:
    """La fenêtre visée (ou une fenêtre sœur du même processus) est-elle au premier plan ?"""
    import win32process
    import win32gui

    if not hwnd:
        return False
    actuelle = win32gui.GetForegroundWindow()
    if not actuelle:
        return False
    if _racine(actuelle) == hwnd:
        return True
    try:
        # même processus, même classe : une fenêtre sœur de la même app (popup, onglet détaché…)
        return (win32process.GetWindowThreadProcessId(actuelle)[1] == win32process.GetWindowThreadProcessId(hwnd)[1]
                and win32gui.GetClassName(actuelle) == win32gui.GetClassName(hwnd)
                and win32gui.GetClassName(hwnd) != "ApplicationFrameWindow")
    except Exception:
        return False


def cible_clavier() -> int:
    """Fenêtre visée par le clavier : celle de la dernière action si elle existe
    encore, sinon la fenêtre de travail de l'utilisateur (jamais en mode test)."""
    import screen

    if _fenetre_valide(CIBLE_CLAVIER) and CIBLE_CLAVIER != screen.CONSOLE_HWND:
        return CIBLE_CLAVIER
    return 0 if MODE_TEST else screen.fenetre_utilisateur()


def cible_navigation(app: str) -> int:
    """Fenêtre dans laquelle naviguer : l'app nommée si on la donne (on la lance
    si besoin), sinon la fenêtre visée par la dernière action, sinon celle de
    l'utilisateur (jamais en mode test). Retour (hwnd, message_erreur)."""
    import screen

    app = (app or "").strip()
    if app:
        hs = fenetres_de_app(app)
        if hs:
            return hs[0], ""
        if _exe_de_app(app):  # app connue mais pas lancée : on l'ouvre, puis on navigue
            r = ouvrir_app_detail(app)
            return r.get("hwnd", 0), "" if r.get("hwnd") else r.get("message", "")
        # app inconnue (un onglet, une section…) : il s'agit de la fenêtre courante
    if _fenetre_valide(CIBLE_CLAVIER) and CIBLE_CLAVIER != screen.CONSOLE_HWND:
        return CIBLE_CLAVIER, ""
    if MODE_TEST:
        return 0, "aucune fenêtre visée pour naviguer (mode test : nomme l'app)"
    return screen.fenetre_utilisateur(), ""


def gerer_fenetre(op: str, app: str = ""):
    """Opérations de fenêtre en win32 NATIF (ShowWindow/PostMessage) :
    marche même sur les fenêtres élevées pour agrandir/réduire, et cible
    l'app NOMMÉE même si elle n'est pas au premier plan."""
    import win32con
    import win32gui

    op = (op or "").strip().lower()
    hwnd = None
    if app:
        hwnds = fenetres_de_app(app)
        if not hwnds:
            if op == "close":
                return f"« {app} » n'est pas lancée"
            hwnd = ouvrir_app_detail(app).get("hwnd", 0)
            hwnds = [hwnd] if hwnd else []
        hwnd = hwnds[0] if hwnds else None
    else:
        from screen import fenetre_utilisateur

        hwnd = fenetre_utilisateur()
    if not hwnd or not win32gui.IsWindow(hwnd):
        return "aucune fenêtre trouvée"

    if op == "close":
        try:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        except Exception as e:
            return f"fermeture en échec : {e}"
        time.sleep(0.6)
        if win32gui.IsWindow(hwnd):
            if est_blocnotes(hwnd) and _boite_enregistrement(hwnd):
                # faux diagnostic évité : ce n'est pas un processus administrateur,
                # c'est la boîte « enregistrer ? » (on ne clique JAMAIS dedans :
                # « ne pas enregistrer » pourrait toucher les onglets de l'utilisateur)
                return "le Bloc-notes demande d'enregistrer avant de fermer : je n'ai rien fermé ni enregistré"
            return "la fenêtre refuse la fermeture (processus administrateur ?)"
        return "fenêtre fermée"
    drapeaux = {"maximize": 3, "minimize": 6, "restore": 9}
    if op in drapeaux:
        try:
            win32gui.ShowWindow(hwnd, drapeaux[op])
            return {"maximize": "fenêtre agrandie", "minimize": "fenêtre réduite",
                    "restore": "fenêtre restaurée"}[op]
        except Exception as e:
            return f"opération de fenêtre en échec : {e}"
    return f"opération de fenêtre inconnue : {op}"


def _boite_enregistrement(hwnd: int) -> bool:
    """Une boîte de dialogue modale (classe #32770, appartenant à la fenêtre)
    est-elle ouverte ? Le Bloc-notes en affiche une quand des onglets ont du
    contenu non enregistré."""
    import win32gui as w32

    trouvés = []

    def voir(h, _):
        try:
            if w32.GetWindow(h, 4) == hwnd and w32.GetClassName(h) == "#32770" and w32.IsWindowVisible(h):
                trouvés.append(h)
        except Exception:
            pass

    try:
        w32.EnumWindows(voir, None)
    except Exception:
        pass
    return bool(trouvés)


def montrer_bureau():
    keyboard.send_keys("#d")  # Win+D : bureau
    return "bureau"


def _winget(arguments: list, timeout: int = 180) -> tuple:
    r = subprocess.run(["winget"] + arguments, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def id_winget(nom_app: str) -> str:
    """L'identifiant winget de l'application nommée, si elle est installée et
    sans ambiguïté. "ambigu" si plusieurs paquets portent ce nom, "" si aucun.
    (lecture seule, ne désinstalle rien)"""
    code, sortie_ = _winget(["list", "--name", nom_app, "--accept-source-agreements"])
    if code != 0:
        return ""
    trouvés = _lignes_winget(sortie_)
    if not trouvés:
        return ""
    exacts = [i for n, i in trouvés if n.strip().lower() == nom_app.strip().lower()]
    if len(exacts) == 1:
        return exacts[0]
    return trouvés[0][1] if len(trouvés) == 1 else "ambigu"


def _lignes_winget(sortie: str) -> list:
    """Les lignes de données de `winget list` : (nom, identifiant). Le tableau
    de winget n'a ni largeur fixe ni colonnes constantes : noms tronqués par
    « … », colonne « Disponible » selon les paquets, en-têtes localisés. On
    repère la SOURCE en fin de ligne ; l'ID est le token juste avant les une
    ou deux versions. Un module PowerShell dédierait plus propre, mais il
    n'est pas installé sur cette machine (19/12) : parseur autonome."""
    lignes = []
    for ligne in (sortie or "").splitlines():
        tokens = ligne.split()
        if len(tokens) < 3 or tokens[-1].lower() not in ("winget", "msstore"):
            continue  # en-tête, séparateur, ligne vide
        i = len(tokens) - 2
        versions = 0
        while i >= 1 and re.fullmatch(r"\d+([.\-]\d+)*", tokens[i]):
            versions += 1
            i -= 1
        if versions == 0 or i < 1:
            continue
        identifiant = tokens[i]
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._\-]{2,}", identifiant) \
                or identifiant.lower() in ("nom", "id", "version", "disponible", "source"):
            continue
        nom = " ".join(tokens[:i]).strip()
        if nom:
            lignes.append((nom, identifiant))
    return lignes


def id_present(identifiant: str) -> bool:
    """Le paquet d'identifiant donné figure-t-il encore dans winget ? (lecture
    seule ; sert à VÉRIFIER une désinstallation, par ID et non par nom)."""
    _, sortie_ = _winget(["list", "--id", identifiant, "--accept-source-agreements"])
    return any(i == identifiant for _, i in _lignes_winget(sortie_))


def desinstaller(nom_app: str) -> tuple:
    """Désinstalle par winget (décision du 19/12 : winget d'abord, parcours
    « ⋯ » des Paramètres en secours SEULEMENT si winget ne connaît pas
    l'application). La confirmation arrive APRÈS la résolution : elle montre
    l'identifiant exact qui va être supprimé. Une ambiguïté ou un échec (un
    refus d'élévation compris) s'arrête et se dit : JAMAIS une autre voie
    derrière. Confirmation TAPÉE obligatoire, jamais la voix.
    Retour (ok, message, secours)."""
    clé = (nom_app or "").strip()
    if not clé:
        return False, "aucune application nommée : rien désinstallé", False
    identifiant = id_winget(clé)
    if identifiant == "ambigu":
        return False, f"plusieurs applications portent « {clé} » dans winget : rien désinstallé, précise laquelle", False
    if not identifiant:
        return False, f"winget ne connaît pas d'application installée « {clé} »", True
    if not (DEMANDER_CONFIRMATION and DEMANDER_CONFIRMATION(f"désinstaller « {identifiant} » (winget) ?")):
        return False, f"refusé : la désinstallation de {identifiant} demande une confirmation tapée", False
    code, sortie_ = _winget(["uninstall", "--id", identifiant, "--disable-interactivity",
                             "--accept-source-agreements"], timeout=600)
    if code != 0:
        return False, f"winget a échoué sur {identifiant} : {sortie_.strip()[:140]} (rien d'autre tenté)", False
    if id_present(identifiant):
        return False, f"{identifiant} figure encore dans la liste de winget après la désinstallation", False
    return True, f"désinstallée : {identifiant} (winget)", False


def executer(decision: dict, commandes_dictées: str) -> dict:
    """Exécute UNE étape. Retour {'ok', 'message', 'a_confirmer', 'hwnd'}."""
    action = decision.get("action", "stop")
    args = decision.get("args", {}) or {}
    a_confirmer = bool(SENSIBLE.search(commandes_dictées or ""))
    sortie = lambda ok, message, hwnd=0: {"ok": ok, "message": message, "a_confirmer": a_confirmer, "hwnd": hwnd}  # noqa: E731

    if action == "open_app":
        r = ouvrir_app_detail(args.get("name", ""))
        global CIBLE_CLAVIER
        CIBLE_CLAVIER = r.get("hwnd", 0)
        return {"ok": r["ok"], "message": r["message"], "a_confirmer": False, "hwnd": r.get("hwnd", 0)}
    if action == "focus_app":
        r = focus_app(args.get("name", ""))
        return {"ok": r["ok"], "message": r["message"], "a_confirmer": False, "hwnd": r.get("hwnd", 0)}
    if action == "window":
        try:
            return sortie(True, gerer_fenetre(args.get("op", ""), args.get("app", "")))
        except Exception as e:
            return sortie(False, f"fenêtre en échec : {e}")
    if action == "show_desktop":
        return sortie(True, montrer_bureau())
    if action == "media":
        try:
            return sortie(True, media(args.get("op", ""), args.get("query", ""), args.get("app", "spotify"),
                                      args.get("steps", 3)))
        except Exception as e:
            return sortie(False, f"commande média en échec : {e}")
    if action == "system":
        try:
            ok, message = system(args.get("setting", ""), args.get("op", ""), args.get("value"), args.get("steps", 1))
            return sortie(bool(ok), message)
        except Exception as e:
            return sortie(False, f"réglage système en échec : {e}")
    if action == "open_url":
        url = args.get("url", "")
        if not url.startswith("http"):
            url = "https://" + url
        os.startfile(url)
        return sortie(True, f"j'ouvre {url}")
    if action in ("type_text", "press_keys"):
        hwnd = cible_clavier()
        décision_onglet, contenu_onglet = None, ""
        if action == "type_text":
            if est_blocnotes(hwnd):
                ok_onglet, msg_onglet, décision_onglet, contenu_onglet = préparer_blocnotes(hwnd)
                if not ok_onglet:
                    return sortie(False, msg_onglet)
            err = clavier_vers(hwnd, texte=args.get("text", ""), entree=bool(args.get("enter")))
            if not err and décision_onglet is not None:
                # l'onglet qu'on vient d'écrire devient LE nôtre (une dictée
                # suivante « ajoute … » y poursuit, sans ouvrir un second onglet)
                BLOCNOTES_ONGLET[hwnd] = contenu_onglet + args.get("text", "") + ("\n" if args.get("enter") else "")
            fait = f"texte tapé dans « {screen_titre(hwnd)} »" + (" et Entrée" if args.get("enter") else "")
        else:
            refus = blocnotes_touche_refusée(hwnd, args.get("keys", ""))
            if refus:
                return sortie(False, refus)
            err = clavier_vers(hwnd, touches=args.get("keys", ""))
            fait = f"touches {args.get('keys')} envoyées à « {screen_titre(hwnd)} »"
        return sortie(not err, err or fait, hwnd)
    if action == "uninstall":
        ok, message, secours = desinstaller(args.get("app", ""))
        return {"ok": ok, "message": message, "a_confirmer": a_confirmer, "hwnd": 0, "secours": secours}
    if action == "stop":
        return {"ok": True, "message": decision.get("say", ""), "a_confirmer": False, "hwnd": 0, "stop": True}
    return sortie(False, f"action inconnue : {action}")


def screen_titre(hwnd: int) -> str:
    import win32gui

    try:
        return (win32gui.GetWindowText(hwnd) or "")[:40] if hwnd else "?"
    except Exception:
        return "?"
