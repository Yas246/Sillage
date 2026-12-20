"""Vérifie l'application de bureau Sillage compilée (`sillage.exe`), comme un
utilisateur s'en servirait, mais sans jamais parler au micro à sa place :

  - démarrage : fenêtre principale, serveur cérébral lancé puis préchauffé (mesurés) ;
  - capsule : affichée par le raccourci global SANS jamais prendre le focus, le micro
    s'ouvre à l'appui (journal) et se libère au relâchement ;
  - commande texte envoyée à l'instance ouverte, comme le formulaire Accueil, y
    compris pendant le préchauffage à froid du cerveau ;
  - confirmation demandée puis refusée par défaut (délai écoulé) ;
  - fermeture propre, même pendant le préchauffage : application et serveur s'arrêtent.

Capture chaque page en thème sombre et clair, et la capsule dans ses états
(écoute, réflexion, intention, plan, confirmation) dans sillage/sorties/captures/.

Usage : python sillage/scripts/verifier_focus.py
"""
import ctypes
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import win32con
import win32gui
import win32process
import win32ui
from PIL import Image, ImageChops

ctypes.windll.shcore.SetProcessDpiAwareness(2)

RACINE = Path(__file__).resolve().parent.parent.parent
EXE = RACINE / "sillage" / "target" / "release" / "sillage.exe"
SORTIE = RACINE / "sillage" / "sorties" / "captures"
JOURNAL = Path(os.environ["APPDATA"]) / "fr.sillage.agent" / "sillage.log"
JOURNAL_LLAMA = RACINE / "logs" / "llama-server-sillage.log"
PAGES = ["accueil", "historique", "modeles", "micro", "raccourcis", "securite", "diagnostic", "parametres"]
COMMANDE = "Ouvre les paramètres et va dans la section système"
THEMES = {"sombre": "dark", "clair": "light"}
GWL_EXSTYLE, WS_EX_NOACTIVATE = -20, 0x08000000
VK_CTRL, VK_ALT, VK_ESPACE = 0x11, 0x12, 0x20


# --- fenêtres, fichiers et captures --------------------------------------------

def fenetres_de(pid: int) -> list:
    """Fenêtres visibles du processus : (hwnd, titre, classe, rect, exstyle)."""
    trouvees = []

    def callback(h, _):
        if not win32gui.IsWindowVisible(h):
            return
        if win32process.GetWindowThreadProcessId(h)[1] != pid:
            return
        trouvees.append((h, win32gui.GetWindowText(h) or "", win32gui.GetClassName(h) or "",
                         win32gui.GetWindowRect(h), win32gui.GetWindowLong(h, GWL_EXSTYLE)))

    win32gui.EnumWindows(callback, None)
    return trouvees


def fenetres_visibles() -> list:
    """Toutes les fenêtres visibles de premier plan : (hwnd, titre, classe, rect, exstyle)."""
    trouvees = []

    def callback(h, _):
        if win32gui.IsWindowVisible(h):
            trouvees.append((h, win32gui.GetWindowText(h) or "", win32gui.GetClassName(h) or "",
                             win32gui.GetWindowRect(h), win32gui.GetWindowLong(h, GWL_EXSTYLE)))

    win32gui.EnumWindows(callback, None)
    return trouvees


def principale(pid: int):
    """Fenêtre principale : grande fenêtre Tauri activable."""
    for h, t, c, r, ex in fenetres_de(pid):
        if c == "Tauri Window" and not (ex & WS_EX_NOACTIVATE) and r[2] - r[0] >= 700:
            return h
    return 0


def capsule(pid: int):
    """La capsule, par sa classe et son style « sans activation » : les fenêtres techniques
    du processus (instance unique, cible d'événements) portent le même style, en 18 px."""
    for h, t, c, r, ex in fenetres_de(pid):
        if c == "Tauri Window" and (ex & WS_EX_NOACTIVATE):
            return h
    return 0


def fenetres_parametres() -> list:
    """Fenêtres visibles des Paramètres Windows : la cadre appartient à ApplicationFrameHost
    ou à SystemSettings selon la version de Windows."""
    import re
    pids = set()
    for nom in ("SystemSettings.exe", "ApplicationFrameHost.exe"):
        r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {nom}", "/NH", "/FO", "CSV"],
                           capture_output=True, text=True, errors="replace")
        pids |= {int(x) for x in re.findall(r'"' + nom + r'","(\d+)"', r.stdout, re.I)}

    def est(parametres):
        return parametres[2] == "ApplicationFrameWindow" or parametres[3][2] - parametres[3][0] > 300
    return [p[0] for pid in pids for p in fenetres_de(pid) if est(p)]


def fermer_parametres(avant: list):
    """Referme les cadres des Paramètres ouverts par une commande, et rien d'autre."""
    import re
    for h, _, classe, _, _ in fenetres_visibles():
        if classe == "ApplicationFrameWindow" and h not in avant and h in fenetres_parametres():
            win32gui.PostMessage(h, 0x0010, 0, 0)


def capturer(hwnd: int, chemin: Path | None = None):
    """Copie d'écran de la fenêtre (le fond Mica est composé par Windows : une copie
    de la fenêtre seule le rendrait en noir)."""
    l, h_, r, b = win32gui.GetWindowRect(hwnd)
    w, h = r - l, b - h_
    if w <= 0 or h <= 0:
        return None
    ecran = win32gui.GetDC(0)
    mfc = win32ui.CreateDCFromHandle(ecran)
    sauve = mfc.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(mfc, w, h)
    sauve.SelectObject(bmp)
    ctypes.windll.gdi32.BitBlt(sauve.GetSafeHdc(), 0, 0, w, h, mfc.GetSafeHdc(), l, h_, win32con.SRCCOPY)
    info = bmp.GetInfo()
    img = Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]), bmp.GetBitmapBits(True), "raw", "BGRX", 0, 1)
    if chemin:
        chemin.parent.mkdir(parents=True, exist_ok=True)
        img.save(chemin)
    win32gui.DeleteObject(bmp.GetHandle())
    sauve.DeleteDC()
    mfc.DeleteDC()
    win32gui.ReleaseDC(0, ecran)
    return img


def pids(nom: str) -> set:
    r = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {nom}", "/NH", "/FO", "CSV"],
                       capture_output=True, text=True, errors="replace")
    return {l.split(",")[1].strip('"') for l in r.stdout.splitlines() if l.lower().startswith(f'"{nom}"')}


def taille(chemin: Path) -> int:
    try:
        return chemin.stat().st_size
    except OSError:
        return 0


def lire_depuis(chemin: Path, offset: int) -> str:
    """Contenu d'un journal ajouté après `offset` octets."""
    try:
        with open(chemin, "rb") as f:
            f.seek(offset)
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def sante() -> bool:
    try:
        return urllib.request.urlopen("http://127.0.0.1:8317/health", timeout=1).status == 200
    except Exception:
        return False


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def repos_depuis() -> float:
    """Secondes depuis la dernière entrée (clavier, souris) sur cette session."""
    info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return max(0.0, (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000)


def attendre_repos(duree: float = 15.0, maximum: float = 1800.0) -> bool:
    """La vérification envoie des touches et bouge la souris : elle attend que personne
    n'utilise la machine. Retour : Faux si la machine est restée active pendant `maximum`."""
    debut = time.time()
    annonce = None
    while time.time() - debut < maximum:
        repos = repos_depuis()
        if repos >= duree:
            return True
        if annonce is None or time.time() - annonce > 60:
            print(f"attente : la machine est utilisée (dernière entrée il y a {repos:.0f} s) ; "
                  f"la vérification démarre après {duree:.0f} s sans entrée", flush=True)
            annonce = time.time()
        time.sleep(1)
    return False


# --- déroulé -------------------------------------------------------------------

class Verif:
    def __init__(self):
        self.rapport: dict = {"controles": {}, "erreurs": [], "mesures": {}}
        self.tk = None
        self.root = None
        self.llama_avant: set = set()

    def controle(self, nom: str, ok: bool, detail: str = ""):
        self.rapport["controles"][nom] = {"ok": bool(ok), "detail": detail}
        print(f"{'OK  ' if ok else 'ÉCHEC'} | {nom}" + (f" | {detail}" if detail else ""), flush=True)

    def mesurer(self, nom: str, valeur: float):
        self.rapport["mesures"][nom] = round(valeur, 1)

    def pomper(self, secondes: float):
        fin = time.time() + secondes
        while time.time() < fin:
            if self.root is not None:
                self.root.update()
            time.sleep(0.04)

    def attendre(self, fonction, delai: float):
        fin = time.time() + delai
        while time.time() < fin:
            v = fonction()
            if v:
                return v
            self.pomper(0.25)
        return 0

    def attendre_disparition(self, delai: float = 30.0) -> set:
        """Attend (au plus `delai` secondes) que plus aucun serveur lancé pendant la
        vérification ne reste ; retour : ceux qui restent (vide s'ils sont partis)."""
        fin = time.time() + delai
        restants = pids("llama-server.exe") - self.llama_avant
        while restants and time.time() < fin:
            self.pomper(0.25)
            restants = pids("llama-server.exe") - self.llama_avant
        return restants

    def lancer(self, theme: str):
        # l'application attend light ou dark ; le nom du thème sert aux fichiers de capture
        env = dict(os.environ, SILLAGE_THEME=THEMES[theme], SILLAGE_RACINE=str(RACINE))
        return subprocess.Popen([str(EXE)], cwd=str(RACINE), env=env)

    def parler(self, *args: str, delai: float = 25.0):
        """Second lancement : l'argument part à l'instance ouverte, qui seule agit."""
        return subprocess.run([str(EXE), *args], cwd=str(RACINE), capture_output=True, timeout=delai)

    def toucher(self, vk: int, relacher: bool = False):
        import win32api
        win32api.keybd_event(vk, 0, win32con.KEYEVENTF_KEYUP if relacher else 0, 0)

    def temoin(self):
        """Fenêtre qui garde le focus clavier : la capsule ne doit jamais le lui prendre.
        En bas à gauche : loin de la fenêtre principale et de la capsule (bas, au centre)."""
        import tkinter as tk
        self.root = tk.Tk()
        self.root.title("Témoin de focus (Sillage ne doit jamais le prendre)")
        hauteur = ctypes.windll.user32.GetSystemMetrics(1)
        self.root.geometry(f"520x140+16+{hauteur - 200}")
        champ = tk.Entry(self.root)
        champ.pack(fill="x", padx=14, pady=36)
        self.root.update()
        champ.focus_set()
        self.root.update()
        self.tk = win32gui.GetAncestor(champ.winfo_id(), 2)
        # toujours au-dessus : elle doit rester cliquable même sous une fenêtre Sillage
        win32gui.SetWindowPos(self.tk, -1, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
        self.pomper(0.4)
        self.clic_temoin()
        return win32gui.GetForegroundWindow() == self.tk

    def clic_temoin(self):
        """Un vrai clic sur la barre de titre du témoin le ramène au premier plan (Windows
        refuse SetForegroundWindow à un processus qui ne l'a pas déjà)."""
        import win32api
        l, h, _r, _b = win32gui.GetWindowRect(self.tk)
        ancien = win32api.GetCursorPos()
        win32api.SetCursorPos((l + 70, h + 14))
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        win32api.mouse_event(win32con.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        win32api.SetCursorPos(ancien)
        self.pomper(0.5)

    # --- les étapes -------------------------------------------------------------

    def fermeture_pendant_prechauffage(self):
        """Quitter pendant le préchauffage à froid (près d'une minute) : l'application ne
        doit pas en attendre la fin, et son serveur part avec elle."""
        proc = self.lancer("clair")
        try:
            self.attendre(lambda: principale(proc.pid), 40.0)
            self.attendre(sante, 150.0)
            self.pomper(2.0)   # le préchauffage bat son plein
            t = time.time()
            self.parler("--quitter", delai=20)
            while proc.poll() is None and time.time() - t < 15:
                self.pomper(0.25)
            delai = time.time() - t
            self.mesurer("fermeture_pendant_prechauffage_s", delai)
            self.controle("fermeture pendant le préchauffage : moins de 5 s",
                          proc.poll() is not None and delai < 5, f"{delai:.1f} s")
        finally:
            if proc.poll() is None:
                proc.kill()
        t = time.time()
        restants = self.attendre_disparition()
        self.controle("le serveur part avec l'application fermée pendant le préchauffage", not restants,
                      f"disparu {time.time() - t:.1f} s après la fermeture, restants={sorted(restants)}")

    def pages(self, pid: int, theme: str) -> list:
        captures = []
        for page in PAGES:
            if self.tk is not None:
                self.parler(delai=20)   # la principale revient devant (la témoin reste au-dessus)
            self.parler("--page", page, delai=20)
            self.pomper(1.1)
            h = principale(pid)
            chemin = SORTIE / f"page-{theme}-{page}.png"
            if h and capturer(h, chemin) is not None:
                captures.append(chemin)
        self.controle(f"pages capturées ({theme})", len(captures) == len(PAGES), f"{len(captures)}/{len(PAGES)}")
        return captures

    def capsule_ecoute(self, pid: int, theme: str, prechauffage: bool):
        self.clic_temoin()
        focal_avant = win32gui.GetForegroundWindow()
        journal = taille(JOURNAL)
        for vk in (VK_CTRL, VK_ALT, VK_ESPACE):
            self.toucher(vk)
        cap = self.attendre(lambda: capsule(pid), 8.0)
        self.pomper(1.0)
        focal = win32gui.GetForegroundWindow()
        self.controle(f"capsule affichée par le raccourci ({theme})", bool(cap), f"hwnd={cap}")
        self.controle(f"la capsule ne prend pas le focus ({theme})",
                      bool(cap) and focal == focal_avant and focal != cap,
                      f"premier plan avant={focal_avant}, après={focal}, capsule={cap}, témoin={self.tk}")
        if cap:
            capturer(cap, SORTIE / f"capsule-{theme}-1-ecoute.png")
        self.toucher(VK_ESPACE, relacher=True)
        self.toucher(VK_ALT, relacher=True)
        self.toucher(VK_CTRL, relacher=True)
        self.pomper(1.0)
        ouvert = "micro ouvert" in lire_depuis(JOURNAL, journal)
        self.pomper(4.0)
        restee = capsule(pid)
        moment = "pendant le préchauffage du cerveau" if prechauffage else "cerveau prêt"
        self.controle(f"le micro s'ouvre à l'appui et se libère au relâchement ({theme})", ouvert,
                      f"{moment} ; journal : micro ouvert" if ouvert else f"{moment} ; aucune trace d'ouverture du micro")
        self.controle(f"capsule masquée après relâchement sans parole ({theme})", not restee, f"hwnd={restee}")

    def capsule_commande(self, proc, theme: str, texte: str, nom: str, budget: float = 75.0, confirmation: bool = False):
        pid = proc.pid
        parametres_avant = fenetres_parametres()
        focal_avant = win32gui.GetForegroundWindow()
        t0 = time.time()
        self.parler("--texte", texte, delai=25)
        self.pomper(1.6)
        focal = win32gui.GetForegroundWindow()
        if not confirmation:
            cap = capsule(pid)
            self.controle(f"la capsule ne prend pas le focus pendant la réflexion ({theme})",
                          not cap or focal != cap,
                          f"premier plan {'inchangé' if focal == focal_avant else 'changé pendant la réflexion'}, capsule={cap or 'masquée'}")
        vues, derniere, invisibles = [], None, 0
        while time.time() - t0 < budget and proc.poll() is None:
            cap = capsule(pid)
            if cap:
                invisibles = 0
                img = capturer(cap)
                if img is not None and (derniere is None or ImageChops.difference(img, derniere).getbbox()):
                    vues.append(img)
                    if len(vues) <= 7:
                        img.save(SORTIE / f"capsule-{theme}-{nom}-{len(vues):02d}.png")
                    derniere = img
            elif vues:
                invisibles += 1
                if invisibles >= 10:
                    break
            self.pomper(0.3)
        duree = time.time() - t0
        self.mesurer(f"commande_{nom}_{theme}_s", duree)
        self.controle(f"capsule : états de « {texte[:40]} » ({theme})", len(vues) >= 2, f"{len(vues)} vues en {duree:.1f} s")
        self.controle(f"capsule masquée après « {texte[:40]} » ({theme})", not capsule(pid))
        if not confirmation:
            ouvertes = [h for h in fenetres_parametres() if h not in parametres_avant]
            self.controle(f"la commande a ouvert les Paramètres ({theme})", bool(ouvertes), f"{len(ouvertes)} fenêtre(s)")
            fermer_parametres(parametres_avant)
        self.pomper(1.0)
        return vues

    def theme(self, theme: str):
        print(f"\n===== thème {theme} =====", flush=True)
        journal_llama = taille(JOURNAL_LLAMA)
        t0 = time.time()
        proc = self.lancer(theme)
        try:
            fen = self.attendre(lambda: principale(proc.pid), 40.0)
            self.mesurer(f"fenetre_{theme}_s", time.time() - t0)
            self.controle(f"fenêtre principale ouverte ({theme})", bool(fen), f"{time.time() - t0:.1f} s")
            if not fen:
                self.rapport["erreurs"].append(f"aucune fenêtre ({theme})")
                return

            self.attendre(sante, 150.0)
            lance = time.time() - t0
            self.mesurer(f"serveur_lance_{theme}_s", lance)
            self.controle(f"serveur cérébral lancé au démarrage ({theme})", sante(),
                          f"{lance:.1f} s après le lancement" + ("" if self.llama_avant else " (à froid)"))

            def prechauffe_finie():
                # llama-server rend son créneau une fois la première requête (le prompt
                # complet, environ 10 900 tokens) traitée
                return any("task 0 |" in l and "release" in l
                           for l in lire_depuis(JOURNAL_LLAMA, journal_llama).splitlines())

            self.pomper(6.0)   # reconnaissance vocale chargée, micro fermé
            if self.tk is None:
                self.controle("fenêtre témoin au premier plan", self.temoin(), "")
            self.capsule_ecoute(proc.pid, theme, not prechauffe_finie())

            if theme == "clair":
                # La commande part pendant le préchauffage : la capsule annonce la réflexion,
                # la décision attend la fin du préchauffage, puis la commande s'exécute.
                self.capsule_commande(proc, theme, COMMANDE, "commande-pendant-prechauffage", budget=150.0)

            self.attendre(prechauffe_finie, 150.0)
            chauffe = time.time() - t0
            self.mesurer(f"cerveau_pret_{theme}_s", chauffe)
            self.controle(f"cerveau préchauffé ({theme})", bool(prechauffe_finie()), f"{chauffe:.1f} s après le lancement")

            self.pages(proc.pid, theme)
            if theme == "sombre":
                self.capsule_commande(proc, theme, COMMANDE, "commande")
                self.capsule_commande(proc, theme, "arrête-toi", "confirmation", budget=40.0, confirmation=True)
                self.controle("refus par défaut : Sillage tourne toujours", proc.poll() is None)
        finally:
            t = time.time()
            code = self.parler("--quitter", delai=20).returncode
            while proc.poll() is None and time.time() - t < 15:
                self.pomper(0.25)
            delai = time.time() - t
            self.mesurer(f"fermeture_{theme}_s", delai)
            self.controle(f"fermeture propre ({theme})", proc.poll() is not None, f"{delai:.1f} s, code second lancement={code}")
            if proc.poll() is None:
                proc.kill()
            # Le serveur est tué à la fermeture ; son nettoyage côté carte graphique prend
            # une seconde au plus (mesuré : 1,0 s, y compris pendant le préchauffage).
            t = time.time()
            restants = self.attendre_disparition()
            delai = time.time() - t
            self.mesurer(f"arret_serveur_{theme}_s", delai)
            self.controle(f"le serveur cérébral s'arrête avec l'application ({theme})", not restants,
                          f"disparu {delai:.1f} s après la fermeture, restants={sorted(restants or [])}")


def planches():
    """Une planche par thème et par famille, pour la revue visuelle."""
    planches_faites = []
    for theme in ("sombre", "clair"):
        pages = [SORTIE / f"page-{theme}-{p}.png" for p in PAGES]
        pages = [p for p in pages if p.is_file()]
        if pages:
            images = [Image.open(p) for p in pages]
            w, h = images[0].size
            m, l, c = 8, 4, 2
            planche = Image.new("RGB", (c * w + (c + 1) * m, l * h + (l + 1) * m), (40, 40, 44))
            for i, img in enumerate(images):
                planche.paste(img, (m + (i % c) * (w + m), m + (i // c) * (h + m)))
            planche = planche.resize((planche.width // 2, planche.height // 2), Image.LANCZOS)
            chemin = SORTIE / f"planche-pages-{theme}.png"
            planche.save(chemin)
            planches_faites.append(chemin)
        caps = sorted(SORTIE.glob(f"capsule-{theme}-*.png"))
        if caps:
            images = [Image.open(p) for p in caps]
            largeur = max(i.width for i in images)
            hauteur = sum(i.height + 6 for i in images)
            planche = Image.new("RGB", (largeur, hauteur), (40, 40, 44))
            y = 0
            for img in images:
                planche.paste(img, (0, y))
                y += img.height + 6
            chemin = SORTIE / f"planche-capsule-{theme}.png"
            planche.save(chemin)
            planches_faites.append(chemin)
    return planches_faites


def main():
    if not EXE.is_file():
        print(f"ERREUR : {EXE} introuvable (compiler d'abord)")
        return 1
    SORTIE.mkdir(parents=True, exist_ok=True)
    for ancien in SORTIE.glob("*.png"):
        ancien.unlink()

    verif = Verif()
    verif.llama_avant = pids("llama-server.exe")
    if verif.llama_avant:
        print(f"ATTENTION : llama-server tourne déjà ({sorted(verif.llama_avant)}) ; il ne sera pas touché, "
              "mais le serveur de l'application s'y attachera au lieu de démarrer à froid.")
    if pids("sillage.exe"):
        print("ATTENTION : une instance de Sillage tourne déjà ; elle est fermée pour la vérification.")
        subprocess.run([str(EXE), "--quitter"], cwd=str(RACINE), capture_output=True, timeout=20)
        time.sleep(3)
        if pids("sillage.exe"):
            print("ERREUR : l'instance existante ne s'est pas fermée ; on ne continue pas.")
            return 1

    if not attendre_repos():
        print("ERREUR : la machine est restée utilisée pendant 30 minutes ; la vérification n'a pas démarré.")
        return 1

    journal_debut = taille(JOURNAL)
    for theme in ("sombre", "clair"):
        if theme == "clair":
            verif.fermeture_pendant_prechauffage()
        verif.theme(theme)
    if verif.root is not None:
        verif.root.destroy()

    if JOURNAL.is_file():
        lignes = lire_depuis(JOURNAL, journal_debut).splitlines()
        erreurs = [l for l in lignes if "[ERROR]" in l]
        verif.controle("aucune erreur dans le journal de l'application", not erreurs, "; ".join(erreurs[-3:]))
        (SORTIE / "journal-application.txt").write_text("\n".join(lignes), encoding="utf-8")
    restants = sorted(pids("llama-server.exe") - verif.llama_avant)
    verif.controle("aucun serveur ni aucune application laissés tournants",
                   not restants and not pids("sillage.exe"), f"serveurs restants={restants}")
    for chemin in planches():
        print(f"planche : {chemin}")

    echecs = [n for n, c in verif.rapport["controles"].items() if not c["ok"]]
    (SORTIE / "rapport.json").write_text(json.dumps(verif.rapport, ensure_ascii=False, indent=1), encoding="utf-8")
    total = len(verif.rapport["controles"])
    print(f"\n{total - len(echecs)}/{total} contrôles réussis" + (f" ; en échec : {', '.join(echecs)}" if echecs else ""))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
