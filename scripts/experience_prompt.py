"""Expérience : variantes du prompt de COMMANDE, mesurées sur des dictations
ciblées avec le chemin réel de l'application (reflechir : décision, ancrage,
nouvelle réflexion). Sert à rééquilibrer les exemples d'un petit modèle très
sensible à ce qu'il vient de lire (mesuré le 18/12).

Usage : python scripts/experience_prompt.py            (toutes les variantes)
        python scripts/experience_prompt.py 2 4        (variantes 2 et 4)
"""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))
sys.path.insert(0, str(RACINE / "scripts"))

CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))

import agent as ag  # noqa: E402
from agent import Agent, LlamaServer, ancrer, reflechir  # noqa: E402

FEN = "FENÊTRE de l'utilisateur : Notepad.exe « Sans titre - Bloc-notes »"
DICTÉES = [
    "Va dans l'écran des paramètres et règle la luminosité à 60.",
    "Ouvre les paramètres, va dans système, écran, et baisse la luminosité.",
    "Baisse la luminosité.",
    "Augmente un peu la luminosité.",
    "Ouvre les paramètres et va dans la section système.",
    "Va dans les paramètres et va dans la section écran.",
    "Va dans les paramètres, côté applications, pour désinstaller.",
    "Va dans les applications installées, cherche VLC et désinstalle-le.",
    "Désinstalle VLC.",
    "Cherche VLC.",
    "Ouvre le bloc-notes et note-moi ce numéro.",
    "Ouvre Spotify et joue Drake.",
    "C'est trop fort",
    "Réduis le terminal",
    "Ouvre le bloc-notes, tape bonjour, puis ferme-le.",
    "Je veux écouter Drake Godsman",
]
RÉPÉTITIONS = 3
INDICE_PLAN_INITIAL = ag.INDICE_PLAN


def _charger(exemples):
    ag.MESSAGES_BASE[:] = [{"role": "system", "content": ag.SYSTEM_PROMPT}]
    for u, a in exemples + ag.EXEMPLES_NAVIGATION + ag.EXEMPLES_CIBLE:
        ag.MESSAGES_BASE.append({"role": "user", "content": u})
        ag.MESSAGES_BASE.append({"role": "assistant", "content": a})


def _avec(ex, fragment):
    return [x for x in ex if fragment in x[0]]


def _sans(ex, fragment):
    return [x for x in ex if fragment not in x[0]]


def _deux_étapes(ex):
    """La luminosité quand les Paramètres ne sont PAS devant : ouvrir les
    Paramètres (open_app), PUIS aller dans Écran, PUIS régler. Une forme
    unique pour toutes les commandes en plusieurs temps."""
    out = []
    for u, a in ex:
        d = json.loads(a)
        if d.get("action") == "navigate" and d.get("plan") and "luminos" in u.lower():
            d = {"ready": True, "action": "open_app", "args": {"name": "paramètres"}, "say": d["say"], "wait": None,
                 "plan": [{"action": "navigate", "args": {"goal": d["args"]["goal"], "app": "paramètres"}}] + d["plan"]}
            a = ag._J(d)
        out.append((u, a))
    return out


def _ex(d, contexte):
    return (contexte + "\n" if contexte else "") + f"DICTÉ : « {d} »"


def v0(ex):
    return ex


def v1(ex):  # ouverture des Paramètres comme première étape, partout
    return _deux_étapes(ex)


def v2(ex):  # v1 sans l'exemple « Va dans les paramètres et va dans la section écran » (VLC devant)
    return _sans(_deux_étapes(ex), "Va dans les paramètres et va dans la section écran")


def v3(ex):  # v1 + un exemple de luminosité avec le Bloc-notes devant
    ex = _deux_étapes(ex)
    i = next(k for k, x in enumerate(ex) if "« Augmente un peu la luminosité »" in x[0])
    d = json.loads(ex[i][1])
    return ex[:i + 1] + [(_ex("Augmente un peu la luminosité", FEN), ag._J(d))] + ex[i + 1:]


def v4(ex):  # v1 + un exemple exact de la dictée qui perd son plan
    ex = _deux_étapes(ex)
    i = next(k for k, x in enumerate(ex) if "règle la luminosité à 60" in x[0])
    d = json.loads(ex[i][1])
    return ex[:i + 1] + [(_ex("Va dans l'écran des paramètres et règle la luminosité à 60.", FEN), ag._J(d))] + ex[i + 1:]


def v5(ex):  # v1 + l'exemple « va dans … la section écran » (VLC devant) devient lui aussi open_app + plan
    ex = _deux_étapes(ex)
    out = []
    for u, a in ex:
        d = json.loads(a)
        if d.get("action") == "navigate" and not d.get("plan") and d["args"].get("app") == "paramètres" and "section écran" in u:
            d = {"ready": True, "action": "open_app", "args": {"name": "paramètres"}, "say": d["say"], "wait": None,
                 "plan": [{"action": "navigate", "args": {"goal": d["args"]["goal"], "app": "paramètres"}}]}
            a = ag._J(d)
        out.append((u, a))
    return out


INDICE_ANCIEN = ("INDICE : la dictée demande « {manques} » mais AUCUNE étape du plan ne s'en occupe. "
                 "Revois le plan (action + étapes).")
VARIANTES = [
    ("v0 actuel", v0, INDICE_ANCIEN),
    ("v0 + indice plan explicite", v0, None),
    ("v1 open_app puis plan", v1, None),
    ("v2 v1 sans « va dans … section écran »", v2, None),
    ("v3 v1 + exemple Bloc-notes", v3, None),
    ("v4 v1 + exemple exact", v4, None),
    ("v5 v1 + « va dans … section écran » en open_app + plan", v5, None),
]


def main():
    numéros = [int(a) for a in sys.argv[1:]] or list(range(1, len(VARIANTES) + 1))
    LlamaServer(CFG).demarrer()
    agent = Agent(CFG)
    from test_cerveau import CAS  # noqa: E402  (les vérifications de la batterie)

    cas = [(d, c, t, test) for d, c, t, test in CAS if d in DICTÉES]
    print(f"{len(cas)} dictations x {RÉPÉTITIONS} x 2 contextes par variante\n")
    for n in numéros:
        nom, f, indice = VARIANTES[n - 1]
        ex = f(ag.EXEMPLES_COMMANDES)
        _charger(ex)
        ag.INDICE_PLAN = indice or INDICE_PLAN_INITIAL
        agent.decide("préchauffage", "")
        ok = brut_ok = total = 0
        échecs = {}
        hésitations = {}  # dictations ratées à la première décision, même si la nouvelle réflexion les répare
        for dicté, contexte, tache, test in cas:
            for ctx in [contexte] * RÉPÉTITIONS + [contexte + "\n" + FEN] * RÉPÉTITIONS:
                total += 1
                try:
                    brut = agent.decide(dicté, ctx)
                    d, _ = reflechir(agent, dicté, ctx, tache, brut=brut)
                    bon = bool(test(d))
                    d0, _ = ag.ancrer(brut, dicté, ctx, tache) if brut and brut.get("ready") else (brut, "")
                    if not test(d0):
                        hésitations.setdefault(dicté, []).append(("+fenêtre" if FEN in ctx else "") + " " + resume(d0))
                except Exception as e:
                    bon = False
                    d = f"ERREUR {e}"
                ok += bon
                if not bon:
                    échecs.setdefault((dicté, "+fenêtre" if FEN in ctx else ""), []).append(resume(d))
        brut_ok = total - sum(len(v) for v in hésitations.values())
        print(f"== {nom} : {ok}/{total} (première décision seule : {brut_ok}/{total}) | prompt {agent.tokens.get('prompt_tokens')} tokens")
        for dicté, vus in hésitations.items():
            print(f"   ~ « {dicté[:62]} » ratée {len(vus)}/{RÉPÉTITIONS * 2} à la première décision : {vus[0][:150]}")
        for (dicté, ctx), vus in échecs.items():
            print(f"   X « {dicté[:62]} » {ctx}\n       {vus[0][:230]}")


def resume(d):
    if not isinstance(d, dict):
        return str(d)
    if not d.get("ready"):
        return f"{d.get('action')} : {d.get('say')}"
    return d.get("action") + " " + json.dumps(d.get("args") or {}, ensure_ascii=False)[:70] + " plan=" + json.dumps(
        [(e.get("action"), (e.get("args") or {}).get("goal", (e.get("args") or {}).get("text", ""))) for e in (d.get("plan") or [])],
        ensure_ascii=False)[:150] + (f" wait={d.get('wait')!r}" if d.get("wait") else "") + f" say=« {d.get('say')} »"


if __name__ == "__main__":
    main()
