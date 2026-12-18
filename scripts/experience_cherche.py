"""Expérience : « Cherche VLC » quand VLC est une application installée.

Le cerveau prend parfois « cherche VLC » pour une recherche musicale. Le code
redonne alors un FAIT au modèle (INDICE) et une deuxième réflexion. On mesure
ici quel énoncé d'indice le fait décider juste, avec et sans fenêtre ouverte.

Usage : python scripts/experience_cherche.py     (laisse le serveur lancé)
"""
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import json  # noqa: E402

import main as m  # noqa: E402  (charge la config)

CFG = m.CFG
FEN = "FENÊTRE de l'utilisateur : SystemSettings.exe « Paramètres »"
INDICES = {
    "aucun": "",
    "v1": "\nINDICE : « VLC media player » est une application installée sur ce PC.",
    "v2": "\nINDICE : « VLC media player » est une application installée sur ce PC : ce n'est PAS un titre de musique.",
    "v3": ("\nINDICE : « VLC media player » est une application installée sur ce PC : ce n'est pas un titre de musique. "
           "Une fenêtre de l'utilisateur est ouverte : « cherche » se fait dans cette fenêtre (navigate, app = null)."),
    "v3a": ("\nINDICE : « VLC media player » est une application installée sur ce PC : ce n'est pas un titre de musique. "
            "Une fenêtre de l'utilisateur est ouverte."),
    "v4": ("\nINDICE : « VLC media player » est une application installée sur ce PC : ce n'est pas un titre de musique. "
           "Aucune fenêtre de l'utilisateur n'est ouverte : demande-lui ce qu'il veut faire de cette application."),
}


def resume(d):
    if not d:
        return "illisible"
    if d.get("ready"):
        a = d.get("args") or {}
        return f"{d.get('action')} {json.dumps(a, ensure_ascii=False)[:90]}"
    return f"{d.get('action')} : {d.get('say')}"


def main():
    serveur = m.LlamaServer(CFG)
    serveur.demarrer()
    agent = m.Agent(CFG)
    essais = ((True, ("v3", "v3a")), (False, ("v2", "v3", "v4")))
    for avec_fenetre, indices in essais:
        for nom_indice in indices:
            indice = INDICES[nom_indice]
            contexte = (FEN if avec_fenetre else "") + indice
            réponses = []
            for _ in range(3):
                réponses.append(resume(agent.decide("Cherche VLC", contexte)))
            attendu = "navigate" if avec_fenetre else "ask"
            bons = sum(r.startswith(attendu) for r in réponses)
            print(f"{'fenêtre' if avec_fenetre else 'sans fenêtre':13} | indice {nom_indice:6} | {bons}/3 | {réponses}")


if __name__ == "__main__":
    main()
