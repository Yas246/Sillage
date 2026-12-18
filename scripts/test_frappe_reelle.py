"""Test RÉEL de la frappe, bout en bout (STT ou texte → cerveau → ancrage →
frappe), dans une fenêtre DE TEST créée ici : jamais dans le Bloc-notes de
l'utilisateur, qui rouvre à chaque lancement des onglets non enregistrés (ce
sont ses notes). Le contenu tapé est lu dans la fenêtre de test et comparé
caractère par caractère.

Usage : python scripts/test_frappe_reelle.py
"""
import os
import subprocess
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import win32gui  # noqa: E402

PY = sys.executable
SILLAGE_CLI = RACINE / "sillage" / "target" / "release" / "sillage-cli.exe"
TITRE = "Carnet de test Sillage"
BANC = RACINE / "tests" / "banc_fr"

# (arguments de main.py hors --fenetre, textes attendus dans la fenêtre, un par frappe)
CAS = [
    (["--text", "Tape : Rendez-vous chez le dentiste jeudi à 18 heures"],
     ["Rendez-vous chez le dentiste jeudi à 18 heures"]),
    # « note-moi ce numéro » sans le numéro : question, puis la dictée suivante EST le texte
    # le modèle peut écrire le numéro en chiffres (mieux) ou tel que dicté
    (["--text", "Note-moi ce numéro", "Zero sept soixante-six douze quarante-huit zéro trois"],
     ["07 66 12 48 03"], ["Zero sept soixante-six douze quarante-huit zéro trois"]),
    # les signes que pywinauto aurait pris pour des touches de modification
    (["--text", "Écris : 100 % de 2 + 3 = 5, coût ~4 € et {crochets} ^"],
     ["100 % de 2 + 3 = 5, coût ~4 € et {crochets} ^"]),
    (["--wav", str(RACINE / "tests" / "test_type_notepad.wav")], ["bonjour le monde"]),
    # une dictée SANS ordre n'est jamais tapée
    (["--wav", str(BANC / "dictee_rdv.wav")], []),
]


class Carnet:
    """Fenêtre de test : une zone de texte Tk, lue directement (pas par UIA)."""

    def __init__(self):
        import tkinter

        self.racine = tkinter.Tk()
        self.racine.title(TITRE)
        self.racine.geometry("640x220")
        self.zone = tkinter.Text(self.racine, font=("Segoe UI", 12))
        self.zone.pack(fill="both", expand=True)
        self.donner_focus()

    @property
    def hwnd(self) -> int:
        return win32gui.GetAncestor(self.zone.winfo_id(), 2)  # la fenêtre de premier plan, pas le cadre interne

    def contenu(self) -> str:
        return self.zone.get("1.0", "end-1c")

    def donner_focus(self):
        """La zone de texte doit avoir le focus CLAVIER dans sa fenêtre, sinon la
        frappe arrive dans la fenêtre et n'est reçue par aucun contrôle."""
        self.racine.focus_force()   # la fenêtre d'abord…
        self.zone.focus_set()       # …puis la zone de texte DANS la fenêtre (l'inverse donne le focus à la fenêtre seule)
        self.racine.update()

    def vider(self):
        self.zone.delete("1.0", "end")
        self.donner_focus()

    def pomper(self, secondes: float):
        fin = time.time() + secondes
        while time.time() < fin:
            self.racine.update()
            time.sleep(0.05)


def _construire_cmd(args):
    if os.environ.get("AGENT_CLI", "").lower() == "sillage" and SILLAGE_CLI.is_file():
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
            elif a == "--yes":
                out.append("--yes")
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


def lancer(args):
    return subprocess.Popen(_construire_cmd(args),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            text=True, encoding="utf-8", errors="replace")


def main():
    carnet = Carnet()
    hwnd = carnet.hwnd
    carnet.donner_focus()
    carnet.pomper(0.5)
    print(f"fenêtre de test : {hwnd} « {TITRE} »")
    bons = 0
    try:
        for cas in CAS:
            args, attendus = cas[0], cas[1]
            carnet.vider()
            t0 = time.time()
            fil = lancer(args + ["--fenetre", str(hwnd)])
            while fil.poll() is None:
                carnet.pomper(0.2)   # la fenêtre de test doit rester vivante pendant que l'agent frappe
            sortie = "\n".join(l for l in (fil.stdout.read() or "").splitlines()
                               if l.strip() and not any(k in l for k in ("FutureWarning", "import pynvml", "llama-server]")))
            carnet.pomper(0.4)
            lus = [t for t in carnet.contenu().split("\n") if t]
            ok = lus in [list(a) for a in cas[1:]]
            propre = "non fait" not in sortie and "refusé" not in sortie and "douteuse" not in sortie
            bons += ok and propre
            nom = " ".join(a for a in args if not a.startswith("--") and "/" not in a and "\\" not in a) or Path(args[1]).name
            print(f"\n=== « {nom[:70]} » ({time.time() - t0:.0f}s) → {'RÉUSSI' if ok and propre else 'ÉCHEC'}")
            print(sortie)
            print(f"attendu : {attendus}\nlu      : {lus}")
    finally:
        carnet.racine.destroy()
    print(f"\n{bons}/{len(CAS)} frappes exactes")


if __name__ == "__main__":
    main()
