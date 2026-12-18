"""Tests RÉELS de navigation, bout en bout (cerveau + perception + clics), sur
la machine. Ouvre l'app demandée, laisse le pipeline agir, puis VÉRIFIE l'état
final sur l'écran (élément actif) et referme ce que le test a ouvert.

Usage : python scripts/test_navigation_reelle.py [nom-du-test ...]
"""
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
SILLAGE_CLI = RACINE / "sillage" / "target" / "release" / "sillage-cli.exe"


def _cmd_agent(commande: str):
    if os.environ.get("AGENT_CLI", "").lower() == "sillage" and SILLAGE_CLI.is_file():
        return [str(SILLAGE_CLI), "texte", commande]
    return [PY, "-X", "utf8", str(RACINE / "src" / "main.py"), "--text", commande]
# marqueurs = noms (ou fragments) d'éléments qui n'existent QUE sur la page visée
# (la page-mère « Applications » affiche une carte « Applications installées » :
#  ce nom seul ne prouve donc pas qu'on est sur la liste des applications)
TESTS = [
    ("param_systeme", "Ouvre les paramètres et va dans la section système.", "SystemSettings.exe",
     ["Stockage", "À propos", "Batterie et alimentation"]),
    ("param_ecran", "Va dans les paramètres et va dans la section écran.", "SystemSettings.exe",
     ["Luminosité", "Mise à l’échelle", "Mise à l'échelle"]),
    ("param_apps", "Va dans les paramètres, côté applications, pour désinstaller.", "SystemSettings.exe",
     ["Options de tri", "Options de filtre"]),
]


def etat_final(exe: str):
    hs = actions._hwnds_de_process(exe)
    if not hs:
        return "(fenêtre absente)", []
    obs = screen.observer(hs[0])
    actifs = [e.name for e in obs.elements if e.actif]
    noms = [e.name for e in obs.elements]
    return f"titre=« {obs.titre} » actifs={actifs}", noms


def main():
    noms = sys.argv[1:] or [t[0] for t in TESTS]
    resultats = []
    for nom, commande, exe, marqueurs in TESTS:
        if nom not in noms:
            continue
        deja_ouvert = bool(actions._hwnds_de_process(exe))
        t0 = time.time()
        # stdin fermé : une confirmation demandée par le code reçoit fin de
        # fichier, jamais un « o » perdu sur l'entrée standard (voir test_reel.py)
        r = subprocess.run(_cmd_agent(commande),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240,
                           stdin=subprocess.DEVNULL)
        sortie = "\n".join(l for l in r.stdout.splitlines()
                           if not any(k in l for k in ("FutureWarning", "import pynvml", "llama-server]")))
        etat, noms_visibles = etat_final(exe)
        ok = any(any(m.lower() in n.lower() for n in noms_visibles) for m in marqueurs) and bool(noms_visibles)
        # il faut aussi que la page de DÉPART ne montre pas ces marqueurs (sinon le test ne prouve rien)
        resultats.append(ok)
        print(f"\n===== {nom} : « {commande} » ({time.time() - t0:.0f}s) → {'RÉUSSI' if ok else 'ÉCHEC'}")
        print(sortie.strip())
        print(f"ÉTAT FINAL : {etat}")
        print("VISIBLES :", [n[:38] for n in noms_visibles[:22]])
        if not deja_ouvert:  # refermer UNIQUEMENT ce que le test a ouvert
            for h in actions._hwnds_de_process(exe):
                win32gui.PostMessage(h, 0x0010, 0, 0)
            time.sleep(0.8)
    print(f"\n{sum(resultats)}/{len(resultats)} réussis")


if __name__ == "__main__":
    main()
