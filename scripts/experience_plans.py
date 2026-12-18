"""Expérience : plans en plusieurs étapes. Le petit modèle oublie parfois une
étape d'une phrase (« … et règle la luminosité à 60 » : le réglage disparaît).
On mesure, sur des dictations répétées, combien de plans sont incomplets
(d'après couverture()) dès la première décision, et combien il en reste après
le chemin réel de l'application (reflechir : ancrage + nouvelle réflexion).

Usage : python scripts/experience_plans.py
"""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import main as m  # noqa: E402  (charge la config)

ag = m.agent_mod
DICTÉES = [
    "Va dans l'écran des paramètres et règle la luminosité à 60.",
    "Ouvre les paramètres, va dans système, écran, et baisse la luminosité.",
    "Va dans les paramètres, applications installées, cherche VLC et désinstalle-le.",
    "Ouvre le bloc-notes et note-moi ce numéro.",
    "Ouvre les paramètres et va dans la section système.",
    "Va dans les paramètres, côté applications, pour désinstaller.",
    "Ouvre le bloc-notes, ouvre un nouvel onglet et note-moi ceci.",
    "Baisse la luminosité.",
    "Augmente un peu la luminosité.",
    "Ouvre Spotify et joue Drake.",
    "Ouvre le bloc-notes, tape bonjour, puis ferme-le.",
    "Va dans l'onglet Musique.",
]
FEN = "FENÊTRE de l'utilisateur : ZCode.exe « ZCode »"


def resume(d):
    if not d:
        return "refusé"
    if not d.get("ready"):
        return f"{d.get('action')} : {d.get('say')}"
    étapes = [d.get("action")] + [e.get("action") for e in (d.get("plan") or [])]
    return " > ".join(étapes) + " | " + " ; ".join(str((e.get("args") or {}).get("goal", (e.get("args") or {}).get("name", "")))[:34]
                                                 for e in [d] + list(d.get("plan") or []))


def manques(dicté, d):
    return ag.couverture(dicté, d) if d and d.get("ready") else []


def main():
    serveur = m.LlamaServer(m.CFG)
    serveur.demarrer()
    agent = m.Agent(m.CFG)
    agent.decide("préchauffage", "")
    total, avant, après = 0, 0, 0
    for dictée in DICTÉES:
        lignes = []
        for _ in range(8):
            brut = agent.decide(dictée, FEN)
            d0, _ = ag.ancrer(brut, dictée, FEN)
            m0 = manques(dictée, d0)
            d, _ = ag.reflechir(agent, dictée, FEN, False, brut=brut)
            m1 = manques(dictée, d)
            total += 1
            avant += bool(m0)
            après += bool(m1)
            if m0 or m1:
                lignes.append((resume(d0), m0, resume(d), m1))
        n_avant = sum(1 for l in lignes if l[1])
        n_après = sum(1 for l in lignes if l[3])
        print(f"{'!' if n_avant or n_après else ' '} | « {dictée[:60]} » | incomplets {n_avant}/8 -> {n_après}/8")
        for r0, m0, r1, m1 in lignes[:3]:
            print(f"     avant : {r0}  manques={m0}\n     après : {r1}  manques={m1}")
    print(f"\nplans incomplets : {avant}/{total} dès la première décision ; {après}/{total} après le chemin de l'application")


if __name__ == "__main__":
    main()
