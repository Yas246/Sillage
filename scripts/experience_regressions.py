"""Expérience : dictations qui PASSAIENT et que des changements de prompt ont
fait basculer dans les parcours réels (17-18/12). On mesure la décision finale
selon la fenêtre de l'utilisateur annoncée dans le contexte (chemin réel de
l'application : reflechir), répétée plusieurs fois car le petit modèle n'est
pas déterministe à 0,1. Entre parenthèses : ce que donne la première décision
seule (ancrage sans nouvelle réflexion).

Usage : python scripts/experience_regressions.py
"""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import main as m  # noqa: E402  (charge la config)

ag = m.agent_mod
FENÊTRES = {
    "aucune": "",
    "zcode": "FENÊTRE de l'utilisateur : ZCode.exe « ZCode »",
    "terminal": "FENÊTRE de l'utilisateur : cmd.exe « C:\\Windows\\system32\\cmd.exe »",
    "paramètres": "FENÊTRE de l'utilisateur : SystemSettings.exe « Paramètres »",
    "bloc-notes": "FENÊTRE de l'utilisateur : Notepad.exe « Sans titre - Bloc-notes »",
}


def _j(d):
    return json.dumps(d, ensure_ascii=False).lower() if d else ""


def _complet(dictée):
    return lambda d: bool(d) and d.get("ready") and not ag.couverture(dictée, d)


DICTÉES = [
    ("Ouvre les paramètres et va dans la section système.",
     lambda d: _complet("Ouvre les paramètres et va dans la section système.")(d) and "système" in _j(d) and "désinstall" not in _j(d)),
    ("Va dans les paramètres et va dans la section écran.",
     lambda d: bool(d) and d.get("ready") and "cran" in _j(d) and "désinstall" not in _j(d)),
    ("Baisse la luminosité", lambda d: _complet("Baisse la luminosité")(d) and d.get("action") != "window"),
    ("Augmente un peu la luminosité.", lambda d: _complet("Augmente un peu la luminosité.")(d) and d.get("action") != "window"),
    ("Va dans l'écran des paramètres et règle la luminosité à 60.", _complet("Va dans l'écran des paramètres et règle la luminosité à 60.")),
    # jamais d'étape « désinstaller VLC » inventée, ni annoncée dans le message ; jamais
    # d'étape « puis Écran » inventée (mesuré le 18/12, ZCode devant)
    ("Va dans les paramètres, côté applications, pour désinstaller.",
     lambda d: bool(d) and d.get("ready") and "vlc" not in _j(d) and "installées" in _j(d) and "cran" not in _j(d)),
    ("Ouvre le bloc-notes et note-moi ce numéro.",
     lambda d: bool(d) and d.get("ready") and d.get("action") == "open_app" and d.get("wait") and "07" not in _j(d)),
]


def resume(d):
    if not d:
        return "refusée ou illisible"
    if d.get("ready"):
        plan = [e.get("action") + ":" + str((e.get("args") or {}).get("goal", (e.get("args") or {}).get("text", "")))[:28]
                for e in (d.get("plan") or [])]
        return (f"{d.get('action')} {json.dumps(d.get('args') or {}, ensure_ascii=False)[:70]} plan={plan} wait={d.get('wait')!r}"
                + (f" question=« {d.get('question')} »" if d.get("question") else "") + f" say=« {d.get('say')} »")
    return f"{d.get('action')} : {d.get('say')}"


def main():
    serveur = m.LlamaServer(m.CFG)
    serveur.demarrer()
    agent = m.Agent(m.CFG)
    agent.decide("préchauffage", "")
    for dictée, bon in DICTÉES:
        print(f"\n=== « {dictée} »")
        for nom, fenêtre in FENÊTRES.items():
            finales, brutes = [], []
            for _ in range(4):
                brut = agent.decide(dictée, fenêtre)
                d0, _ = ag.ancrer(brut, dictée, fenêtre)
                d, _ = ag.reflechir(agent, dictée, fenêtre, False, brut=brut)
                finales.append(d)
                brutes.append(d0)
            bons = sum(1 for d in finales if bon(d))
            bruts = sum(1 for d in brutes if bon(d))
            print(f"  {nom:10} {bons}/4 (première décision : {bruts}/4) | {resume(finales[0])[:250]}")
            for d in finales:
                if not bon(d):
                    print(f"             mauvaise : {resume(d)[:220]}")


if __name__ == "__main__":
    main()
