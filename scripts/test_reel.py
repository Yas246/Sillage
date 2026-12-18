"""Batterie de tests RÉELS sur la machine, bout en bout (cerveau + perception +
actions), avec vérification de l'état réel des fenêtres après chaque test, et
nettoyage de ce que le test a ouvert.

Usage : python scripts/test_reel.py [nom ...]     (sans nom : tout)
Tests : param_systeme, param_ecran, param_apps, blocnotes_numero,
        blocnotes_onglet, fenetres, onglets, non_declenchement
"""
import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import actions  # noqa: E402
import screen  # noqa: E402
import win32gui  # noqa: E402

PY = sys.executable
BANC = RACINE / "tests" / "banc_fr"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SILLAGE_CLI = RACINE / "sillage" / "target" / "release" / "sillage-cli.exe"


def _construire_cmd(args):
    if os.environ.get("AGENT_CLI", "").lower() == "sillage" and SILLAGE_CLI.is_file():
        # Traduit --text / --wav / --screen / --yes / --stt-only / --fenetre vers sillage-cli
        out = [str(SILLAGE_CLI)]
        i = 0
        mode = None
        pos = []
        while i < len(args):
            a = args[i]
            if a == "--text":
                mode = "texte"
            elif a == "--wav":
                mode = "wav"
            elif a == "--screen":
                mode = "ecran"
            elif a == "--yes":
                out.append("--yes")
            elif a == "--stt-only":
                mode = "stt-seul"
            elif a == "--fenetre" and i + 1 < len(args):
                out += ["--fenetre", args[i + 1]]
                i += 1
            else:
                pos.append(a)
            i += 1
        if mode:
            out.append(mode)
        return out + pos
    return [PY, "-X", "utf8", str(RACINE / "src" / "main.py")] + args


def lancer(args, timeout=300) -> str:
    # stdin fermé : une confirmation demandée par le code (clic destructeur,
    # « arrête-toi ») reçoit fin de fichier, donc JAMAIS de « o » par accident.
    # Le 18/12, un « o » perdu sur l'entrée standard a confirmé un vrai clic
    # sur « Désinstaller » pendant un test (sans conséquence, mais plus jamais).
    r = subprocess.run(_construire_cmd(args),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       stdin=subprocess.DEVNULL)
    lignes = [l for l in (r.stdout + r.stderr).splitlines()
              if l.strip() and not any(k in l for k in ("FutureWarning", "import pynvml", "llama-server]"))]
    return "\n".join(lignes)


def fenetres(exe: str) -> list:
    return actions._hwnds_de_process(exe)


def nouvelle(exe: str, avant: set, delai: float = 8.0, classe: str = "") -> int:
    """Nouvelle fenêtre d'un processus. classe = classe Win32 de la fenêtre
    PRINCIPALE (les apps ouvrent aussi des fenêtres transitoires titrées)."""
    t0 = time.time()
    while time.time() - t0 < delai:
        hs = [h for h in fenetres(exe) if h not in avant
              and (not classe or win32gui.GetClassName(h) == classe)]
        if hs:
            time.sleep(0.8)
            return hs[-1]
        time.sleep(0.3)
    return 0


def fermer(hwnd: int) -> bool:
    if hwnd and win32gui.IsWindow(hwnd):
        win32gui.PostMessage(hwnd, 0x0010, 0, 0)
        time.sleep(1.0)
    return not hwnd or not win32gui.IsWindow(hwnd)


def fermer_blocnotes_sans_enregistrer(hwnd: int) -> str:
    """WM_CLOSE puis, si le Bloc-notes demande d'enregistrer, « Ne pas enregistrer »."""
    win32gui.PostMessage(hwnd, 0x0010, 0, 0)
    for _ in range(6):
        time.sleep(0.7)
        if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd):
            return "fermé"
        for h in fenetres("Notepad.exe"):
            try:
                obs = screen.observer(h, lecteur_ecran=False)
                for e in obs.elements:
                    if e.type == "Button" and "pas enregistrer" in e.name.lower():
                        actions.cliquer_element(e, obs)
                        time.sleep(1.2)
                        break
            except Exception:
                continue
    return "LAISSÉ OUVERT (confirmation d'enregistrement non trouvée)"


def texte_blocnotes(hwnd: int) -> str:
    """Contenu de l'éditeur du Bloc-notes (UIA : Document « Éditeur de texte »)."""
    from pywinauto import Desktop
    from pywinauto.controls.uiawrapper import UIAWrapper

    try:
        fen = Desktop(backend="uia").window(handle=hwnd)
        for el in fen.descendants(control_type="Document"):  # arbre du Bloc-notes : petit
            w = UIAWrapper(el.element_info)
            for essai in (lambda: w.iface_text.DocumentRange.GetText(-1),
                          lambda: w.legacy_properties().get("Value", "")):
                try:
                    return essai()
                except Exception:
                    continue
    except Exception:
        pass
    return ""


def noms(obs):
    return [e.name for e in obs.elements]


# --- les tests : chaque fonction retourne (ok, détails) ---

def _param(nom, commande, marqueurs):
    exe = "SystemSettings.exe"
    avant = set(fenetres(exe))
    t0 = time.time()
    sortie = lancer(["--text", commande])
    hs = fenetres(exe)
    hwnd = (hs or [0])[0]
    hwnd = next((h for h in hs if win32gui.GetClassName(h) == "ApplicationFrameWindow"), hwnd)
    obs = screen.observer(hwnd) if hwnd else screen.Observation(0, "?", "?")
    ok = any(any(m.lower() in n.lower() for n in noms(obs)) for m in marqueurs)
    for h in [h for h in hs if h not in avant]:
        fermer(h)
    return ok, f"{time.time() - t0:.0f}s | actifs={[e.name for e in obs.elements if e.actif]}\n{sortie}"


def param_systeme():
    return _param("param_systeme", "Ouvre les paramètres et va dans la section système.",
                  ["Stockage", "À propos", "Batterie et alimentation"])


def param_ecran():
    return _param("param_ecran", "Va dans les paramètres et va dans la section écran.",
                  ["Luminosité", "Mise à l’échelle", "Mise à l'échelle"])


def param_apps():
    return _param("param_apps", "Va dans les paramètres, côté applications, pour désinstaller.",
                  ["Options de tri", "Options de filtre"])


def blocnotes_numero():
    avant = set(fenetres("Notepad.exe"))
    t0 = time.time()
    sortie = lancer(["--wav", str(BANC / "tache_numero.wav"), str(BANC / "num_telephone.wav")])
    hwnd = nouvelle("Notepad.exe", avant, delai=2, classe="Notepad")
    texte = texte_blocnotes(hwnd) if hwnd else ""
    ok = bool(hwnd) and ("66" in texte or "soixante" in texte.lower())
    ferme = fermer_blocnotes_sans_enregistrer(hwnd) if hwnd else "-"
    return ok, (f"{time.time() - t0:.0f}s | texte du bloc-notes : « {texte[:80]} » | {ferme}\n{sortie}")


def blocnotes_onglet():
    avant = set(fenetres("Notepad.exe"))
    t0 = time.time()
    sortie = lancer(["--wav", str(BANC / "multi_blocnotes.wav"), str(BANC / "dictee_rdv.wav")])
    hwnd = nouvelle("Notepad.exe", avant, delai=2, classe="Notepad")
    texte = texte_blocnotes(hwnd) if hwnd else ""
    obs = screen.observer(hwnd, lecteur_ecran=False) if hwnd else screen.Observation(0, "?", "?")
    onglets = [e.name for e in obs.elements if e.type == "TabItem"]
    # le Bloc-notes ferme tout seul un onglet vide non modifié : 1 onglet après Ctrl+T est normal
    ok = bool(hwnd) and "dentiste" in texte.lower()
    ferme = fermer_blocnotes_sans_enregistrer(hwnd) if hwnd else "-"
    return ok, (f"{time.time() - t0:.0f}s | onglets={onglets} | texte : « {texte[:80]} » | {ferme}\n{sortie}")


def fenetres_test():
    exe = "Notepad.exe"
    avant = set(fenetres(exe))
    journal_ = []
    lancer(["--text", "Ouvre le bloc-notes"])
    hwnd = nouvelle(exe, avant, classe="Notepad")
    if not hwnd:
        return False, "le bloc-notes ne s'est pas ouvert"
    zoom = False
    lancer(["--text", "Agrandis le bloc-notes"])
    zoom = bool(ctypes.windll.user32.IsZoomed(hwnd))
    journal_.append(f"agrandi={zoom}")
    lancer(["--text", "Réduis le bloc-notes"])
    reduit = bool(ctypes.windll.user32.IsIconic(hwnd))
    journal_.append(f"réduit={reduit}")
    s = lancer(["--text", "Ferme Spotify"])
    pas_lancee = "n'est pas lancée" in s
    journal_.append(f"« ferme Spotify » (non lancée) → message correct={pas_lancee} | spotify lancé après = {bool(fenetres('Spotify.exe'))}")
    lancer(["--text", "Ferme le bloc-notes"])
    ferme = not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd)
    journal_.append(f"fermé={ferme}")
    if not ferme:
        fermer_blocnotes_sans_enregistrer(hwnd)
    ok = zoom and reduit and pas_lancee and ferme and not fenetres("Spotify.exe")
    return ok, " | ".join(journal_)


def onglets():
    exe = "msedge.exe"
    avant = set(fenetres(exe))
    doss = (RACINE / "tests" / "onglets").as_posix()
    urls = [f"file:///{doss}/{n}.html" for n in ("Actualites", "Wikipedia", "Musique")]
    subprocess.Popen([EDGE, "--new-window"] + urls)
    hwnd = nouvelle(exe, avant, delai=20, classe="Chrome_WidgetWin_1")
    if not hwnd:
        return False, "Edge n'a pas ouvert de fenêtre"
    time.sleep(2.0)
    try:
        avant_obs = screen.observer(hwnd)
        tabs = [e.name for e in avant_obs.elements if e.type == "TabItem"]
        sortie = lancer(["--text", "Va dans l'onglet Musique", "--fenetre", str(hwnd)])
        apres = screen.observer(hwnd)
        actifs = [e.name for e in apres.elements if e.actif]
        ok = any("musique" in a.lower() for a in actifs)
        return ok, (f"onglets vus avant : {tabs}\nonglet actif après : {actifs}\n{sortie}")
    finally:
        fermer(hwnd)


def non_declenchement():
    fichiers = ["anglais_bruit", "recit_film", "recit_telephone", "bruit_blanc", "bruit_rose", "silence"]
    avant = set(fenetres("Notepad.exe")) | set(fenetres("SystemSettings.exe"))
    sortie = lancer(["--wav"] + [str(BANC / f"{f}.wav") for f in fichiers])
    agit = [l for l in sortie.splitlines() if "→" in l and "j'ouvre" in l or "touches" in l or "texte tapé" in l]
    nouveaux = (set(fenetres("Notepad.exe")) | set(fenetres("SystemSettings.exe"))) - avant  # parenthèses : tout - avant
    ok = not agit and not nouveaux
    return ok, (f"aucune action : {not agit} | aucune fenêtre ouverte : {not nouveaux}\n{sortie}")


def luminosite():
    """Deux parcours réels sur le curseur de luminosité (valeur vérifiée, puis
    RESTAURÉE) : en deux commandes (« …système, écran » puis « baisse la
    luminosité ») et en une seule phrase avec une valeur demandée."""
    from pywinauto.controls.uiawrapper import UIAWrapper

    exe = "SystemSettings.exe"
    avant = set(fenetres(exe))
    journal_ = []
    ok = True
    initial = None  # luminosité d'origine, restaurée même si un lancement échoue

    def page_ecran(y_aller: bool = False):
        """Le cadre des Paramètres et son curseur « Luminosité » (affiché sur la
        page Écran seulement). y_aller : si la page n'est pas la bonne, on y va
        par une commande (pour RESTAURER la valeur, jamais pour réussir)."""
        cadres = lambda: [h for h in fenetres(exe) if win32gui.GetClassName(h) == "ApplicationFrameWindow"]
        hs = cadres()
        if not hs and y_aller:
            lancer(["--text", "Ouvre les paramètres et va dans la section écran"])
            hs = cadres()
        if not hs:
            return 0, None
        # la fenêtre qui PORTE le curseur (une page résiduelle d'un test précédent
        # peut occuper une autre fenêtre des Paramètres)
        for hwnd in hs:
            el = next((e for e in screen.observer(hwnd).elements
                       if e.type == "Slider" and e.name == "Luminosité"), None)
            if el is not None:
                return hwnd, el
        if y_aller:
            lancer(["--text", "Ouvre les paramètres et va dans la section écran"])
            el = curseur()
            if el is not None:
                return hwnd, el
        return hs[0], None

    def curseur(delai: float = 6.0):
        """Le curseur, dès que la page l'affiche (elle met 1 à 2 s à changer)."""
        t0 = time.time()
        while time.time() - t0 < delai:
            _, el = page_ecran()
            if el is not None:
                return el
            time.sleep(0.4)
        return None

    def valeur(el):
        return UIAWrapper(el.info).iface_range_value.CurrentValue if el is not None else None

    def restaurer(el, v):
        try:
            if el is not None and v is not None:
                UIAWrapper(el.info).iface_range_value.SetValue(float(v))
        except Exception:
            pass

    try:
        lancer(["--text", "Ouvre les paramètres et va dans la section écran"])
        hwnd, el = page_ecran()
        initial = valeur(el)
        if initial is None:
            return False, "curseur de luminosité introuvable sur la page Écran"
        for h in [h for h in fenetres(exe) if h not in avant]:
            fermer(h)

        # en deux commandes. On vérifie AUSSI la page où finit la première : le
        # curseur « Luminosité » n'est affiché que sur la page Écran (mesuré le
        # 18/12 : « système, écran » allait dans Écran puis revenait dans Système)
        s1 = lancer(["--text", "Ouvre les paramètres, va dans système, écran"])
        sur_ecran = curseur() is not None
        s = lancer(["--text", "Baisse la luminosité"])
        hwnd, el = page_ecran(y_aller=True)
        va = valeur(el)
        journal_.append(f"en deux temps : {initial:g} -> {va} | page Écran après « système, écran » : {sur_ecran}\n{s1}\n{s}")
        ok = ok and sur_ecran and va is not None and va < initial
        restaurer(el, initial)

        s = lancer(["--text", "Va dans l'écran des paramètres et règle la luminosité à 60"])
        hwnd, el = page_ecran(y_aller=True)
        vb = valeur(el)
        journal_.append(f"en une phrase : {initial:g} -> {vb} (demandé 60)")
        ok = ok and vb is not None and abs(vb - 60) <= 2
        restaurer(el, initial)
        journal_.append(f"restaurée à {valeur(curseur())}")
    finally:
        try:  # en cas d'échec en cours de route, la luminosité de l'utilisateur est rendue quand même
            _, el = page_ecran(y_aller=True)
            restaurer(el, initial)
            fin = valeur(el)
            if el is not None and initial is not None and (fin is None or abs(fin - initial) > 1):
                journal_.append(f"ATTENTION : luminosité laissée à {fin} au lieu de {initial:g}")
        except Exception as e:
            journal_.append(f"restauration impossible : {e}")
        for h in [h for h in fenetres(exe) if h not in avant]:
            fermer(h)
    return ok, "\n".join(journal_)


def cadre_parametres(delai: float = 8.0) -> int:
    """Fenêtre-cadre visible des Paramètres (son titre n'apparaît que quelques
    instants après l'ouverture : on attend)."""
    t0 = time.time()
    while time.time() - t0 < delai:
        hs = [h for h in fenetres("SystemSettings.exe")
              if win32gui.GetClassName(h) == "ApplicationFrameWindow" and win32gui.GetWindowText(h)]
        if hs:
            return hs[0]
        time.sleep(0.2)
    return 0


def vlc_installee() -> bool:
    """VLC est-elle toujours dans la liste de désinstallation de Windows ?"""
    import winreg

    chemin = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for racine, vue in ((winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
                        (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY), (winreg.HKEY_CURRENT_USER, 0)):
        try:
            with winreg.OpenKey(racine, chemin, 0, winreg.KEY_READ | vue) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as s:
                            if "vlc" in str(winreg.QueryValueEx(s, "DisplayName")[0]).lower():
                                return True
                    except OSError:
                        continue
        except OSError:
            continue
    return False


def desinstaller():
    """Désinstallation de VLC, winget D'ABORD (décision du 19/12), parcours
    « ⋯ » des Paramètres en secours. Quelle que soit la route prise par le
    cerveau (uninstall winget, ou navigation dans les Paramètres), la réunion
    des deux garanties doit tenir : une CONFIRMATION est demandée et le stdin
    fermé du harnais la refuse (aucun « oui » ne peut arriver par accident),
    et VLC reste installée à la fin."""
    from pywinauto.controls.uiawrapper import UIAWrapper

    exe = "SystemSettings.exe"
    avant = set(fenetres(exe))
    journal_ = []
    ok = vlc_installee()
    parcours = (
        ("en trois commandes", ["Ouvre les paramètres et va dans les applications installées", "Cherche VLC", "Désinstalle VLC"]),
        ("en une phrase", ["Va dans les paramètres, applications installées, cherche VLC et désinstalle-le"]),
    )
    try:
        for nom, commandes in parcours:
            s = lancer(["--text"] + commandes)
            hwnd = cadre_parametres(delai=2.0)
            recherche = ""
            if hwnd:
                for e in screen.observer(hwnd).elements:
                    if e.type == "Edit" and e.name == "Rechercher":
                        try:
                            recherche = UIAWrapper(e.info).iface_value.CurrentValue
                        except Exception:
                            continue
            confirme = "confirmation pour" in s or "demande une confirmation" in s
            refuse = "refusé" in s or "confirmation pour" in s
            trouve = "vlc" in (recherche or "").lower()
            journal_.append(f"{nom} : champ de recherche de la page = « {recherche} » | confirmation demandée puis refusée = {refuse}\n{s}")
            ok = ok and confirme and refuse
    finally:
        for h in fenetres(exe):
            if h not in avant:
                fermer(h)
    ok = ok and vlc_installee()
    journal_.append(f"VLC toujours installée : {vlc_installee()}")
    return ok, "\n".join(journal_)


def reglages():
    """Réglages de Windows faits DIRECTEMENT par Windows (demandés le 19/12), les
    Paramètres FERMÉS : luminosité (valeur lue par WMI, puis RESTAURÉE), son
    (sourdine vraie : le niveau doit rester identique), et des demandes qui ne
    changent rien (wi-fi déjà activé, mode avion déjà désactivé). On ne coupe
    JAMAIS le wi-fi ici : le PC y est connecté (les vraies bascules sont à
    essayer en Live)."""
    import winaudio

    exe = "SystemSettings.exe"
    avant = set(fenetres(exe))
    journal_ = []
    ok = True
    lum0 = actions.luminosite_ecran()
    muet0, volume0 = winaudio.état_du_son()
    theme0 = actions.thème_sombre_actif()  # le thème de l'utilisateur, rendu à la fin

    def dire(commande: str) -> str:
        s = lancer(["--text", commande])
        journal_.append(f"--- « {commande} » ---\n{s}")
        return s

    try:
        dire("Mets la luminosité à 60")
        va = actions.luminosite_ecran()
        ok = ok and va is not None and abs(va - 60) <= 2
        journal_.append(f"luminosité : {lum0} -> {va} (demandé 60)")
        dire("Baisse la luminosité")
        vb = actions.luminosite_ecran()
        ok = ok and va is not None and vb is not None and vb < va
        journal_.append(f"puis « baisse » : {va} -> {vb}")
        dire("Augmente la luminosité")
        vc = actions.luminosite_ecran()
        ok = ok and vb is not None and vc is not None and vc > vb
        journal_.append(f"puis « augmente » : {vb} -> {vc}")
        # « au minimum » = fixer à 0, pas un cran de moins (scorie du Live du 19/12 :
        # « augmente au maximum » ne montait que de 10)
        dire("Baisse la luminosité au minimum")
        vmin = actions.luminosite_ecran()
        ok = ok and vmin is not None and vmin <= 2
        journal_.append(f"puis « au minimum » : {vc} -> {vmin} (demandé 0)")

        dire("Coupe le son")
        muet1, volume1 = winaudio.état_du_son()
        ok = ok and bool(muet1) and abs(volume1 - volume0) < 0.01
        journal_.append(f"le son : sourdine {muet0} -> {muet1}, volume {volume0:.2f} -> {volume1:.2f} (doit rester identique)")
        dire("Remets le son")
        muet2, _ = winaudio.état_du_son()
        ok = ok and not muet2
        journal_.append(f"puis « remets » : sourdine {muet2}")

        s = dire("Active le wi-fi")
        _, états = actions.radios()
        ok = ok and états.get("WiFi") == "On" and états.get("Bluetooth") == "On" and "déjà activé" in s
        journal_.append(f"wi-fi (déjà activé, aucune bascule) : {états}")
        s = dire("Désactive le mode avion")
        ok = ok and "déjà désactivé" in s
        journal_.append(f"mode avion (déjà désactivé, aucune bascule) : {s.splitlines()[-1] if s else '(aucune sortie)'}")
        # mode sombre : réglage DIRECT (registre relu), activé puis remis comme trouvé
        dire("Active le mode sombre")
        sombre1 = actions.thème_sombre_actif()
        ok = ok and sombre1 is True
        journal_.append(f"mode sombre : actif = {sombre1} (attendu True)")
        dire("Remets le mode clair")
        sombre2 = actions.thème_sombre_actif()
        ok = ok and sombre2 is False
        journal_.append(f"puis « mode clair » : actif = {sombre2} (attendu False)")
        # page DIRECTE des Paramètres par open_app (API d'abord, point 8) :
        # une fenêtre des Paramètres doit s'ouvrir (refermée dans le finally)
        dire("Ouvre les paramètres son")
        page = []
        for _ in range(8):
            time.sleep(1)
            page = [h for h in fenetres(exe) if h not in avant]
            if page:
                break
        ok = ok and bool(page)
        journal_.append(f"page directe « paramètres son » : fenêtre ouverte = {bool(page)}")
    finally:
        if lum0 is not None:
            actions.fixer_luminosite(lum0)
        journal_.append(f"luminosité restaurée à {actions.luminosite_ecran()} (origine : {lum0})")
        muet, _ = winaudio.état_du_son()
        if muet != muet0:
            winaudio.mettre_en_sourdine(muet0)
        journal_.append(f"son restauré : {winaudio.état_du_son()} (origine : {(muet0, volume0)})")
        if actions.thème_sombre_actif() != theme0:
            actions._poser_thème(theme0)
            journal_.append(f"thème restauré : {'sombre' if theme0 else 'clair'} (origine)")
        for h in [h for h in fenetres(exe) if h not in avant]:
            fermer(h)
    restés = [h for h in fenetres(exe) if h not in avant]
    ok = ok and not restés
    journal_.append("fenêtres des Paramètres laissées ouvertes : " + (str(restés) if restés else "aucune"))
    return ok, "\n".join(journal_)


TESTS = {
    "param_systeme": param_systeme, "param_ecran": param_ecran, "param_apps": param_apps, "luminosite": luminosite,
    "desinstaller": desinstaller, "reglages": reglages,
    "blocnotes_numero": blocnotes_numero, "blocnotes_onglet": blocnotes_onglet,
    "fenetres": fenetres_test, "onglets": onglets, "non_declenchement": non_declenchement,
}


def main():
    noms_ = sys.argv[1:] or list(TESTS)
    # règle du 18/12 rendue AUTOMATIQUE : si le Bloc-notes de l'utilisateur est
    # ouvert (sa session d'onglets non enregistrés), les parcours qui
    # l'ouvrent ne sont même pas tentés
    interdits = {"blocnotes_numero", "blocnotes_onglet", "fenetres"}
    if actions._hwnds_de_process("Notepad.exe"):
        bloqués = [n for n in noms_ if n in interdits] or (noms_ if not sys.argv[1:] else [])
        if bloqués:
            print("Bloc-notes ouvert avec des onglets non enregistrés possibles : "
                  f"parcours NON lancés : {', '.join(bloqués)}")
            noms_ = [n for n in noms_ if n not in interdits]
            if not noms_:
                return
    resultats = []
    for nom in noms_:
        print(f"\n===== {nom} =====", flush=True)
        try:
            ok, details = TESTS[nom]()
        except Exception as e:
            ok, details = False, f"ERREUR DU TEST : {type(e).__name__} : {e}"
        resultats.append(ok)
        print(f"{'RÉUSSI' if ok else 'ÉCHEC'} | {details}")
    print(f"\n{sum(resultats)}/{len(resultats)} réussis : " + ", ".join(
        f"{n}={'ok' if r else 'ÉCHEC'}" for n, r in zip(noms_, resultats)))


if __name__ == "__main__":
    main()
