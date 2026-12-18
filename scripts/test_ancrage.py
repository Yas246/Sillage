"""Ancrage : ce que le cerveau affirme doit être ancré dans la dictée. Tests de
LOGIQUE (pas de modèle, pas de fenêtre, aucune action exécutée) sur les cas qui
ont causé de vrais défauts les 17 et 18/12.

Usage : python scripts/test_ancrage.py
"""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import actions as act  # noqa: E402
import agent as ag  # noqa: E402


def étapes(*es):
    """(action, args)… -> décision prête à exécuter."""
    return {"ready": True, "action": es[0][0], "args": es[0][1],
            "plan": [{"action": a, "args": b} for a, b in es[1:]] or None, "wait": None, "say": ""}


def _touches_sur_onglet():
    """blocnotes_touche_refusée avec _texte_focus et est_blocnotes simulés."""
    original = (act._texte_focus, act.est_blocnotes)
    act.est_blocnotes = lambda h: True
    act.BLOCNOTES_ONGLET[1] = "bonjour écrit par l'agent"
    try:
        act._texte_focus = lambda: "notes de l'utilisateur"
        étranger = act.blocnotes_touche_refusée(1, "^w")
        act._texte_focus = lambda: "bonjour écrit par l'agent"
        nôtre = act.blocnotes_touche_refusée(1, "^w")
        act._texte_focus = lambda: ""
        vide = act.blocnotes_touche_refusée(1, "^w")
    finally:
        act._texte_focus, act.est_blocnotes = original
        act.BLOCNOTES_ONGLET.pop(1, None)
    return étranger != "" and nôtre == "" and vide == ""


def uninstall(app):
    """Une décision « uninstall » (winget) sur cette application."""
    return {"ready": True, "action": "uninstall", "args": {"app": app}, "plan": None, "wait": None, "say": "Je désinstalle."}


def réglage(setting, op, say=""):
    """Une décision « system » sur un réglage de Windows."""
    return {"ready": True, "action": "system",
            "args": {"setting": setting, "op": op, "value": None if op != "set" else 50, "steps": None if op in ("on", "off") else 1},
            "plan": None, "wait": None, "say": say}


def sans_vlc(d):
    return d is not None and "vlc" not in json.dumps(d, ensure_ascii=False).lower()


PLAN_DESINSTALLATION = étapes(("open_app", {"name": "paramètres"}),
                              ("navigate", {"goal": "aller dans Applications installées", "app": "paramètres"}),
                              ("navigate", {"goal": "désinstaller VLC", "app": "paramètres"}))
ÉCRAN_PUIS_BAISSE = étapes(("open_app", {"name": "paramètres"}),
                           ("navigate", {"goal": "aller dans la section Écran", "app": "paramètres"}),
                           ("navigate", {"goal": "baisser la luminosité de l'écran", "app": "paramètres"}))
NUMÉRO_INVENTÉ = dict(étapes(("open_app", {"name": "bloc-notes"}),
                             ("type_text", {"text": "07 66 12 48", "enter": False, "verbe": "note-moi"})),
                      say="J'ouvre le bloc-notes et je note 07 66 12 48.")
CAS = [  # (nom, décision, dictée, contexte, tâche en cours, prédicat)
    ("« Ouvre » seul ne lance rien", {"ready": True, "action": "open_app", "args": {"name": "bloc-notes"}}, "Ouvre", "", False,
     lambda d, m: d is not None and not d["ready"] and d["action"] == "ask"),
    ("« Ouvre le bloc-notes » passe", {"ready": True, "action": "open_app", "args": {"name": "bloc-notes"}}, "Ouvre le bloc-notes", "", False,
     lambda d, m: d is not None and d["ready"] and d["action"] == "open_app"),
    ("un texte n'est tapé que sur un mot d'ordre VRAIMENT entendu", {"ready": True, "action": "type_text", "args": {"text": "ce film était bien", "verbe": "écris"}},
     "Je pense que ce film était vraiment bien", "FENÊTRE de l'utilisateur : Notepad.exe « Bloc-notes »", False,
     lambda d, m: d is None),
    ("« note-moi ce numéro » : un numéro INVENTÉ n'est jamais tapé (on demande le texte)",
     {"ready": True, "action": "type_text", "args": {"text": "07 66 12 48", "enter": False, "verbe": "note-moi"}},
     "Ouvre le bloc-notes et note-moi ce numéro", "", False,
     lambda d, m: d is not None and not d["ready"] and d["action"] == "ask" and m == ag.REFUS_TEXTE),
    ("le texte dicté est tapé", {"ready": True, "action": "type_text", "args": {"text": "bonjour le monde", "enter": False, "verbe": "tape"}},
     "Tape bonjour le monde", "", False, lambda d, m: d is not None and d["ready"]),
    ("tolérance de transcription : mêmes quatre lettres", {"ready": True, "action": "type_text", "args": {"text": "recettes de poulet", "enter": True, "verbe": "écris"}},
     "Écris dans la barre de recherche : recette de poulets", "", False, lambda d, m: d is not None and d["ready"]),
    ("en tâche en cours, la dictée EST le texte", {"ready": True, "action": "type_text", "args": {"text": "07 66 12 48", "enter": False, "verbe": "note-moi"}},
     "Zéro sept soixante-six douze quarante-huit", "", True, lambda d, m: d is not None and d["ready"]),
    ("une étape du plan qui tape un texte non dicté est retirée, on attend le texte, le message ne l'annonce plus",
     dict(NUMÉRO_INVENTÉ), "Ouvre le bloc-notes et note-moi ce numéro", "", False,
     lambda d, m: d is not None and d["ready"] and not d["plan"] and d["wait"] and "07" not in d["say"] and d["non_fait"]),
    ("« augmente la luminosité » n'agrandit JAMAIS une fenêtre", {"ready": True, "action": "window", "args": {"op": "maximize", "app": "terminal"}},
     "Augmente un peu la luminosité", "FENÊTRE de l'utilisateur : Notepad.exe « Bloc-notes »", False,
     lambda d, m: d is None and m == ag.REFUS_FENÊTRE),
    ("« baisse la luminosité » ne réduit JAMAIS une fenêtre", {"ready": True, "action": "window", "args": {"op": "minimize", "app": None}},
     "Baisse la luminosité", "FENÊTRE de l'utilisateur : ZCode.exe « ZCode »", False,
     lambda d, m: d is None and m == ag.REFUS_FENÊTRE),
    # mesuré le 19/12 : « réduis la luminosité » ajoutait « réduire une fenêtre » au
    # plan (cette étape était jugée manquante), et la fenêtre était réduite
    ("« réduis la luminosité » en action principale : refusé, avec l'indice du réglage",
     {"ready": True, "action": "window", "args": {"op": "minimize", "app": None}},
     "Réduis la luminosité", "", False, lambda d, m: d is None and m == ag.REFUS_FENÊTRE_RÉGLAGE),
    ("« réduis la luminosité » : l'étape « réduire une fenêtre » ajoutée au plan est écartée, le message n'en parle plus",
     dict(étapes(("navigate", {"goal": "baisser la luminosité de l'écran", "app": "paramètres"}),
                 ("navigate", {"goal": "aller dans la section Écran", "app": "paramètres"}),
                 ("window", {"op": "minimize", "app": None})),
          say="Je baisse la luminosité, et je réduis la fenêtre."),
     "Réduis la luminosité", "", False,
     lambda d, m: d is not None and len(d["plan"]) == 1 and d["plan"][0]["action"] == "navigate" and len(d["écartés"]) == 1
     and not d["non_fait"] and "fenêtre" not in d["say"]),
    ("« réduis la luminosité » ne réclame AUCUNE étape de fenêtre (sinon l'indice de plan en fait inventer une)",
     étapes(("navigate", {"goal": "baisser la luminosité de l'écran", "app": "paramètres"})),
     "Réduis la luminosité", "", False, lambda d, m: ag.couverture("Réduis la luminosité", d) == []),
    ("témoin : « réduis la fenêtre » réclame toujours son étape",
     étapes(("navigate", {"goal": "baisser la luminosité de l'écran", "app": "paramètres"})),
     "Réduis la fenêtre", "", False,
     lambda d, m: any("fenêtre" in nom for nom in ag.couverture("Réduis la fenêtre", d))),
    ("« réduis la fenêtre et baisse la luminosité » : la fenêtre est nommée, l'étape reste",
     étapes(("navigate", {"goal": "baisser la luminosité de l'écran", "app": "paramètres"}),
            ("window", {"op": "minimize", "app": None})),
     "Réduis la fenêtre et baisse la luminosité", "", False,
     lambda d, m: d is not None and len(d["plan"]) == 1 and d["plan"][0]["action"] == "window"),
    ("« réduis Spotify et baisse la luminosité » : l'application est nommée, l'étape reste",
     étapes(("window", {"op": "minimize", "app": "spotify"}),
            ("navigate", {"goal": "baisser la luminosité de l'écran", "app": "paramètres"})),
     "Réduis Spotify et baisse la luminosité", "", False,
     lambda d, m: d is not None and d["ready"] and d["action"] == "window" and len(d["plan"]) == 1),
    ("« réduis le terminal » passe", {"ready": True, "action": "window", "args": {"op": "minimize", "app": "terminal"}},
     "Réduis le terminal", "", False, lambda d, m: d is not None and d["ready"]),
    ("« agrandis le terminal » passe", {"ready": True, "action": "window", "args": {"op": "maximize", "app": "terminal"}},
     "Agrandis le terminal", "", False, lambda d, m: d is not None and d["ready"]),
    ("« ferme-le » passe", {"ready": True, "action": "window", "args": {"op": "close", "app": None}},
     "Ferme-le", "FENÊTRE de l'utilisateur : spotify.exe « Spotify »", False, lambda d, m: d is not None and d["ready"]),
    ("« augmente la luminosité » ne monte JAMAIS le volume (mesuré le 18/12)",
     {"ready": True, "action": "media", "args": {"op": "volume_up", "query": None, "app": "windows", "steps": 2, "verbe": None}},
     "Augmente un peu la luminosité", "", False,
     lambda d, m: d is None and m == ag.REFUS_RÉGLAGE),
    ("« baisse le volume de Windows » passe", {"ready": True, "action": "media", "args": {"op": "volume_down", "query": None, "app": "windows", "steps": 5, "verbe": None}},
     "Baisse le volume de Windows", "", False, lambda d, m: d is not None and d["ready"]),
    ("« c'est trop fort » passe", {"ready": True, "action": "media", "args": {"op": "volume_down", "query": None, "app": None, "steps": 4, "verbe": None}},
     "C'est trop fort", "", False, lambda d, m: d is not None and d["ready"]),
    ("« baisse la luminosité et baisse le volume » : l'étape volume reste", étapes(("navigate", {"goal": "baisser la luminosité", "app": "paramètres"}),
                                                                                    ("media", {"op": "volume_down", "app": "windows", "query": None, "steps": 3, "verbe": None})),
     "Baisse la luminosité et baisse le volume", "", False,
     lambda d, m: d is not None and d["ready"] and len(d["plan"]) == 1 and d["plan"][0]["action"] == "media"),
    ("une fermeture inventée dans un plan est écartée (journalisée, pas annoncée comme « non fait »)", étapes(("open_app", {"name": "bloc-notes"}),
                                                                        ("type_text", {"text": "bonjour", "enter": False, "verbe": "tape"}),
                                                                        ("window", {"op": "close", "app": None})),
     "Ouvre le bloc-notes et tape bonjour", "", False,
     lambda d, m: d is not None and len(d["plan"]) == 1 and d["plan"][0]["action"] == "type_text" and len(d["écartés"]) == 1 and not d["non_fait"]),
    ("« Agrandis le bloc-notes » : « notes » n'est pas le verbe noter ; le plan inventé (« tape bonjour », fermer) est écarté et AUCUNE tâche en attente n'est créée (mesuré le 18/12)",
     dict(étapes(("window", {"op": "maximize", "app": "bloc-notes"}),
                 ("type_text", {"text": "bonjour tout le monde", "enter": False, "verbe": "tape"}),
                 ("window", {"op": "close", "app": "bloc-notes"})),
          say="J'agrandis le bloc-notes et je tape bonjour tout le monde."),
     "Agrandis le bloc-notes", "FENÊTRE de l'utilisateur : ZCode.exe « ZCode »", False,
     lambda d, m: d is not None and d["ready"] and d["action"] == "window" and not d["plan"] and d["wait"] is None
     and len(d["écartés"]) == 2 and not d["non_fait"] and "bonjour" not in d["say"]),
    ("la complétude ne prend pas « notes » (bloc-notes) ni « la note » pour le verbe noter", étapes(("window", {"op": "close", "app": None})),
     "couverture", "", False,
     lambda d, m: ag.couverture("Ferme le bloc-notes", d) == [] and ag.couverture("Agrandis le bloc-notes", d) == []
     and ag.couverture("Réduis le bloc notes", d) == [] and ag.couverture("Ouvre la note de frais", d) == []
     and ag.couverture("Ouvre le bloc notes et note-moi ce numéro", étapes(("open_app", {"name": "bloc-notes"}))) == ["taper ou noter un texte"]),
    ("une app non nommée pour naviguer devient null", {"ready": True, "action": "navigate", "args": {"goal": "aller dans Musique", "app": "spotify"}},
     "va dans l'onglet Musique", "", False,
     lambda d, m: d is not None and d["args"]["app"] is None),
    ("l'app nommée dans la dictée reste", {"ready": True, "action": "navigate", "args": {"goal": "aller dans Musique", "app": "spotify"}},
     "va dans l'onglet Musique de Spotify", "", False,
     lambda d, m: d is not None and d["args"]["app"] == "spotify"),
    ("la luminosité ouvre les Paramètres sans qu'on les ait nommés", {"ready": True, "action": "navigate",
     "args": {"goal": "baisser la luminosité de l'écran", "app": "paramètres"}}, "Baisse la luminosité",
     "FENÊTRE de l'utilisateur : ZCode.exe « ZCode »", False,
     lambda d, m: d is not None and d["args"]["app"] == "paramètres"),
    ("« baisse la luminosité » : l'étape « aller dans Écran » vise aussi les Paramètres", ÉCRAN_PUIS_BAISSE, "Baisse la luminosité",
     "FENÊTRE de l'utilisateur : Notepad.exe « Bloc-notes »", False,
     lambda d, m: d is not None and all(e["args"].get("app") == "paramètres" for e in d["plan"])),
    ("une page des Paramètres nommée sans « paramètres » : les Paramètres se justifient",
     étapes(("open_app", {"name": "paramètres"}),
            ("navigate", {"goal": "aller dans Applications installées", "app": "paramètres"}),
            ("navigate", {"goal": "chercher VLC", "app": "paramètres"}),
            ("navigate", {"goal": "désinstaller VLC", "app": "paramètres"})),
     "Va dans les applications installées, cherche VLC et désinstalle-le", "", False,
     lambda d, m: d is not None and d["ready"] and len(d["plan"]) == 3
     and all(e["args"].get("app") == "paramètres" for e in d["plan"])),
    ("« Va dans les paramètres et va dans la section écran » (VLC devant) : les Paramètres restent visés", {"ready": True, "action": "navigate",
     "args": {"goal": "aller dans la section Écran", "app": "paramètres"}}, "Va dans les paramètres et va dans la section écran",
     "FENÊTRE de l'utilisateur : vlc.exe « Film »", False,
     lambda d, m: d is not None and d["args"]["app"] == "paramètres"),
    ("une étape destructive à cible INVENTÉE est retirée, on demande laquelle, le message ne l'annonce plus",
     dict(PLAN_DESINSTALLATION, say="J'ouvre les Paramètres, Applications installées, et je désinstalle VLC."),
     "Va dans les paramètres, côté applications, pour désinstaller.", "", False,
     lambda d, m: d is not None and d["ready"] and len(d["plan"]) == 1 and "Quelle application" in d["question"] and sans_vlc(d)
     and d["say"] == "J'ouvre les Paramètres, Applications installées."),
    ("la même étape avec la cible NOMMÉE est gardée", PLAN_DESINSTALLATION,
     "Va dans les paramètres, applications installées, cherche VLC et désinstalle-le", "", False,
     lambda d, m: d is not None and d["ready"] and len(d["plan"]) == 2 and not d["question"]),
    ("une étape de navigation à objet INVENTÉ est retirée (« …puis Écran »), et le message ne l'annonce plus",
     dict(étapes(("open_app", {"name": "paramètres"}),
                 ("navigate", {"goal": "aller dans Applications installées", "app": "paramètres"}),
                 ("navigate", {"goal": "aller dans la section Écran", "app": "paramètres"})),
          say="J'ouvre les Paramètres, Applications installées, puis Écran."),
     "Va dans les paramètres, côté applications, pour désinstaller.", "FENÊTRE de l'utilisateur : ZCode.exe « ZCode »", False,
     lambda d, m: d is not None and len(d["plan"]) == 1 and d["écartés"] and "cran" not in d["say"].lower()),
    ("l'étape intermédiaire « Écran » vers la luminosité reste (son objet est dans l'étape suivante)",
     étapes(("open_app", {"name": "paramètres"}),
            ("navigate", {"goal": "aller dans la section Écran", "app": "paramètres"}),
            ("navigate", {"goal": "baisser la luminosité de l'écran", "app": "paramètres"})),
     "Baisse la luminosité", "FENÊTRE de l'utilisateur : Notepad.exe « Bloc-notes »", False,
     lambda d, m: d is not None and len(d["plan"]) == 2 and not d["non_fait"]),
    ("une étape intermédiaire reste quand la dictée nomme un réglage de Windows, même en nommant les Paramètres",
     étapes(("open_app", {"name": "paramètres"}),
            ("navigate", {"goal": "aller dans Personnalisation", "app": "paramètres"}),
            ("navigate", {"goal": "activer le mode sombre", "app": "paramètres"})),
     "Va dans les paramètres et active le mode sombre", "", False,
     lambda d, m: d is not None and len(d["plan"]) == 2 and not d["non_fait"]),
    ("un objet dicté reste même sans étape suivante", étapes(("open_app", {"name": "paramètres"}),
                                                            ("navigate", {"goal": "aller dans la section Écran", "app": "paramètres"})),
     "Va dans les paramètres et va dans la section écran", "", False,
     lambda d, m: d is not None and len(d["plan"]) == 1 and not d["non_fait"]),
    ("l'action principale destructive sans cible devient une question", {"ready": True, "action": "navigate",
     "args": {"goal": "désinstaller VLC", "app": "paramètres"}}, "désinstalle-le", "", False,
     lambda d, m: d is not None and not d["ready"] and d["action"] == "ask"),
    ("« cherche VLC » : une app installée n'est pas une recherche musicale", {"ready": True, "action": "media",
     "args": {"op": "search", "query": "VLC", "verbe": "cherche"}}, "Cherche VLC", "", False,
     lambda d, m: d is not None and d["ready"]),  # l'indice est donné par reflechir(), pas ici : on vérifie juste que l'ancrage ne casse rien
    # --- réglages directs de Windows (action system, demandés le 19/12) : le
    # réglage choisi est nommé dans la dictée, et le verbe ne dit pas le contraire
    ("« coupe le wi-fi » -> system wifi off", réglage("wifi", "off"), "Coupe le wi-fi", "", False,
     lambda d, m: d is not None and d["action"] == "system" and d["args"]["setting"] == "wifi" and d["args"]["op"] == "off"),
    ("« active le bluetooth » -> system bluetooth on", réglage("bluetooth", "on"), "Active le bluetooth", "", False,
     lambda d, m: d is not None and d["args"]["op"] == "on"),
    ("« mets le mode avion » -> system airplane_mode on (aucun verbe d'activation : le modèle décide)", réglage("airplane_mode", "on"),
     "Mets le mode avion", "", False, lambda d, m: d is not None and d["args"]["op"] == "on"),
    ("« baisse la luminosité » -> system brightness down", réglage("brightness", "down"), "Baisse la luminosité", "", False,
     lambda d, m: d is not None and d["args"]["setting"] == "brightness" and d["args"]["op"] == "down"),
    ("transcription approximative : « reduis la luminosite », « coupe le bloutouth » nomment bien le réglage",
     réglage("bluetooth", "off"), "Coupe le bloutouth", "", False, lambda d, m: d is not None and d["ready"]),
    ("un réglage que la dictée ne nomme pas : on demande lequel", réglage("wifi", "off"), "Baisse un peu", "", False,
     lambda d, m: d is not None and not d["ready"] and d["action"] == "ask"),
    ("« coupe le wi-fi » alors que le modèle propose « on » : refusé (sens contraire), le modèle réfléchit à nouveau",
     réglage("wifi", "on"), "Coupe le wi-fi", "", False, lambda d, m: d is None and m == ag.REFUS_SENS),
    ("« augmente la luminosité » alors que le modèle propose « down » : refusé (sens contraire)",
     réglage("brightness", "down"), "Augmente la luminosité", "", False, lambda d, m: d is None and m == ag.REFUS_SENS),
    ("« baisse la luminosité et monte le volume » : les deux sens sont dictés, rien n'est contredit",
     dict(réglage("brightness", "down"), plan=[{"action": "media", "args": {"op": "volume_up", "query": None, "app": "windows", "steps": 2, "verbe": None}}]),
     "Baisse la luminosité et monte le volume", "", False,
     lambda d, m: d is not None and d["ready"] and len(d["plan"]) == 1 and d["plan"][0]["args"]["op"] == "volume_up"),
    ("une étape « system » que la dictée ne nomme pas est écartée, le message n'en parle plus",
     dict(réglage("brightness", "down", "Je baisse la luminosité, et je coupe le bluetooth."),
          plan=[{"action": "system", "args": {"setting": "bluetooth", "op": "off", "value": None, "steps": None}}]),
     "Baisse la luminosité", "", False,
     lambda d, m: d is not None and not d["plan"] and "bluetooth" not in d["say"] and len(d["écartés"]) == 1),
    ("« baisse la luminosité » ne baisse JAMAIS le volume (le son n'est pas dicté)",
     {"ready": True, "action": "media", "args": {"op": "volume_down", "query": None, "app": "windows", "steps": 3, "verbe": None}},
     "Baisse la luminosité", "", False, lambda d, m: d is None and m == ag.REFUS_RÉGLAGE),
    ("« coupe le son » avec la sourdine : rien ne contredit (le son est dicté)",
     {"ready": True, "action": "media", "args": {"op": "sound_off", "query": None, "app": "windows", "steps": None, "verbe": None}},
     "Coupe le son", "", False, lambda d, m: d is not None and d["ready"]),
    # --- Bloc-notes : décision d'onglet (pure) et garde des touches
    ("plan d'onglet : vide -> direct, le nôtre -> réutiliser, autre -> neuf, illisible -> refuser",
     étapes(("open_app", {"name": "bloc-notes"}), ("type_text", {"text": "x", "enter": False, "verbe": "tape"})),
     "Ouvre le bloc-notes et tape x", "", False,
     lambda d, m: act.plan_onglet("", "") == "direct" and act.plan_onglet("bonjour", "bonjour") == "réutiliser"
     and act.plan_onglet("notes de l'utilisateur", "bonjour") == "neuf" and act.plan_onglet(None, "") == "refuser"),
    ("press_keys : Ctrl+W refusé sur un onglet étranger, permis sur le nôtre ou vide",
     étapes(("open_app", {"name": "bloc-notes"}), ("press_keys", {"keys": "^t"})),
     "Ouvre le bloc-notes et ouvre un nouvel onglet", "", False,
     lambda d, m: _touches_sur_onglet()),
    # --- mode sombre direct (19/12) et pages des Paramètres (API d'abord)
    ("« active le mode sombre » -> system dark_mode, pas une fenêtre ni un volume",
     réglage("dark_mode", "on"), "Active le mode sombre", "", False,
     lambda d, m: d is not None and d["action"] == "system" and d["args"]["setting"] == "dark_mode"),
    ("« mets le thème clair » nomme le réglage dark_mode", réglage("dark_mode", "off"), "Mets le thème clair", "", False,
     lambda d, m: d is not None and d["ready"]),
    ("« active le sombre » sans les mots du réglage : question, pas de thème au hasard",
     réglage("wifi", "on"), "Active le sombre", "", False,
     lambda d, m: d is not None and not d["ready"] and d["action"] == "ask"),
    ("pages des Paramètres : exact d'abord, nettoyage ensuite, refus des non-mots",
     étapes(("open_app", {"name": "paramètres son"})),
     "Ouvre les paramètres son", "", False,
     lambda d, m: act._page_paramètres("paramètres son") == ("son", "ms-settings:sound")
     and act._page_paramètres("réglage de l'écran") == ("écran", "ms-settings:display")
     and act._page_paramètres("toto") is None and act._page_paramètres("pense-bête") is None
     and act._page_paramètres("mode sombre") == ("couleurs", "ms-settings:colors")),
    # --- désinstallation par winget (décision du 19/12) : la cible vient de la dictée
    ("« Désinstalle VLC » -> uninstall, la cible nommée", uninstall("vlc"), "Désinstalle VLC", "", False,
     lambda d, m: d is not None and d["action"] == "uninstall" and d["args"]["app"] == "vlc"),
    ("« Désinstalle » seul : question, jamais une application venue d'un exemple", uninstall("vlc"), "Désinstalle", "", False,
     lambda d, m: d is not None and not d["ready"] and d["action"] == "ask" and "désinstaller" in d["say"]),
    ("« Désinstalle-le » : le pronom renvoie au contexte, ça passe", uninstall("vlc"), "Désinstalle-le", "", False,
     lambda d, m: d is not None and d["ready"]),
    ("étape uninstall d'une application non nommée : retirée + question",
     étapes(("open_app", {"name": "paramètres"}), ("uninstall", {"app": "7zip"})),
     "Va dans les paramètres et désinstalle", "", False,
     lambda d, m: d is not None and not d["plan"] and bool(d.get("question"))),
    ("complétude : « baisse la luminosité et coupe le son » réclame bien l'étape du son (mesuré le 19/12)",
     réglage("brightness", "down"), "Baisse la luminosité et coupe le son", "", False,
     lambda d, m: any("couper" in nom for nom in ag.couverture("Baisse la luminosité et coupe le son", d))
     and ag.couverture("Coupe le wi-fi", réglage("wifi", "off")) == []),
    ("complétude : « coupe le wi-fi » est couvert par system, sans réclamer d'étape de fenêtre",
     réglage("wifi", "off"), "Coupe le wi-fi", "", False,
     lambda d, m: ag.couverture("Coupe le wi-fi", d) == [] and ag.couverture("Active le bluetooth", réglage("bluetooth", "on")) == []),
]

# ordre des étapes de navigation : fait comparé à l'ordre de la dictée
# (nom, décision, dictée, inversions attendues)
ORDRE = [
    ("« système, écran » : un plan qui va dans Écran puis revient dans Système est signalé",
     étapes(("open_app", {"name": "paramètres"}),
            ("navigate", {"goal": "aller dans la section Écran", "app": "paramètres"}),
            ("navigate", {"goal": "aller dans la section Système", "app": "paramètres"})),
     "Ouvre les paramètres, va dans système, écran", [("systeme", "ecran")]),
    ("« système, écran » : Système puis Écran est le bon ordre",
     étapes(("open_app", {"name": "paramètres"}),
            ("navigate", {"goal": "aller dans la section Système", "app": "paramètres"}),
            ("navigate", {"goal": "aller dans la section Écran", "app": "paramètres"})),
     "Ouvre les paramètres, va dans système, écran", []),
    ("« système, écran » : Écran seul (accessible depuis l'accueil) n'est pas une inversion",
     étapes(("open_app", {"name": "paramètres"}),
            ("navigate", {"goal": "aller dans la section Écran", "app": "paramètres"})),
     "Ouvre les paramètres, va dans système, écran", []),
    ("une étape intermédiaire non dictée (Écran avant « baisser la luminosité ») n'est pas comparée",
     ÉCRAN_PUIS_BAISSE, "Ouvre les paramètres, va dans système, écran, et baisse la luminosité", []),
    ("Écran dicté, Système non dicté (étape intermédiaire), puis la luminosité : rien à signaler",
     étapes(("open_app", {"name": "paramètres"}),
            ("navigate", {"goal": "aller dans la section Écran", "app": "paramètres"}),
            ("navigate", {"goal": "aller dans la section Système", "app": "paramètres"}),
            ("navigate", {"goal": "baisser la luminosité de l'écran", "app": "paramètres"})),
     "Ouvre les paramètres, va dans l'écran et baisse la luminosité", []),
    ("le plan de désinstallation suit la dictée",
     PLAN_DESINSTALLATION, "Va dans les paramètres, applications installées, cherche VLC et désinstalle-le", []),
    ("désinstaller avant de chercher : inversion (la place d'une étape est celle de son premier mot objet)",
     étapes(("open_app", {"name": "paramètres"}),
            ("navigate", {"goal": "désinstaller VLC", "app": "paramètres"}),
            ("navigate", {"goal": "chercher VLC", "app": "paramètres"})),
     "Va dans les applications installées, cherche VLC et désinstalle-le", [("chercher", "desinstaller")]),
    ("un plan sans navigation n'a pas d'ordre à comparer",
     étapes(("open_app", {"name": "bloc-notes"}), ("type_text", {"text": "bonjour", "enter": False, "verbe": "tape"})),
     "Ouvre le bloc-notes et tape bonjour", []),
]


def main():
    bons = 0
    for nom, décision, dicté, contexte, tâche, ok in CAS:
        d, motif = ag.ancrer(dict(décision), dicté, contexte, tâche)
        réussi = bool(ok(d, motif))
        bons += réussi
        print(f"{'OK    ' if réussi else 'ÉCHEC '} | {nom}" + ("" if réussi else f"\n         obtenu : {d} ({motif})"))
    print(f"\n{bons}/{len(CAS)} cas d'ancrage bons")
    bons_ordre = 0
    for nom, décision, dicté, attendu in ORDRE:
        obtenu = ag.ordre_dictée(dicté, décision)
        réussi = obtenu == attendu
        bons_ordre += réussi
        print(f"{'OK    ' if réussi else 'ÉCHEC '} | ordre | {nom}"
              + ("" if réussi else f"\n         attendu : {attendu}, obtenu : {obtenu}"))
    print(f"{bons_ordre}/{len(ORDRE)} cas d'ordre bons")


if __name__ == "__main__":
    main()
