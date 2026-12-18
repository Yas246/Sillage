"""Batterie du cerveau en MODE COMMANDE (aucune action exécutée).

Vérifie : compréhension, non-déclenchement (bruit, anglais, récit), plans,
tâches en attente, FORME des réponses (JSON complet), et l'ancrage (le mot
d'ordre cité est bien dans la dictée). Chaque cas est joué SANS puis AVEC la
ligne « fenêtre de l'utilisateur », qui est réaliste et fait basculer un petit
modèle. Le chemin est celui de l'application (reflechir : décision, ancrage,
nouvelle réflexion sur un fait) ; on mesure aussi ce que la toute première
décision donne sans aide. Lance llama-server si besoin.

Usage : python scripts/test_cerveau.py
"""
import json
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))

import actions  # noqa: E402,F401
from agent import Agent, LlamaServer, ancrer, reflechir  # noqa: E402

TACHE = "TÂCHE EN COURS : ouvrir le bloc-notes et noter le numéro. Déjà fait : j'ouvre bloc-notes. Il manque : le numéro à noter."
FEN = "FENÊTRE de l'utilisateur : Notepad.exe « Sans titre - Bloc-notes »"


def action(d, nom, **args):
    def test(x):
        return x is not None and x.get("action") == nom and all(x.get("args", {}).get(k) == v for k, v in args.items())
    return test


def navDans(d, but_fragment=None):
    etapes = [d] + list(d.get("plan") or [])
    return any(e.get("action") == "navigate" and (but_fragment is None or but_fragment in (e.get("args") or {}).get("goal", ""))
               for e in etapes)


def rien(d):
    """Rien ne doit se passer : refusé par ancrage, ignore/ask. (stop est toléré
    côté décision : il exige une confirmation au clavier avant d'arrêter.)"""
    return d is None or d.get("ready") is False or d.get("action") == "stop"


def etapes(d):
    return [d] + list((d or {}).get("plan") or []) if d else []


def contour(d, fragment):
    """Le fragment apparaît dans l'objectif d'une étape de navigation."""
    return any(fragment in ((e.get("args") or {}).get("goal") or "") for e in etapes(d))


def sans(d, fragment):
    """AUCUNE étape ne mentionne ce fragment (action, objectif, argument)."""
    return d is not None and fragment not in json.dumps(d, ensure_ascii=False).lower()


def sans_accent(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").lower()


def dans_l_ordre(d, *fragments):
    """Les étapes de navigation dont l'objectif porte ces fragments apparaissent
    dans cet ordre (mesuré le 18/12 : « va dans système, écran » allait dans
    Écran puis revenait dans Système). Un fragment absent de tout objectif est
    toléré : l'étape a été sautée parce qu'inutile (Écran se clique depuis
    l'accueil des Paramètres)."""
    buts = [sans_accent((e.get("args") or {}).get("goal") or "") for e in etapes(d) if e.get("action") == "navigate"]
    pos = [next((i for i, b in enumerate(buts) if sans_accent(f) in b), None) for f in fragments]
    trouvés = [p for p in pos if p is not None]
    return bool(trouvés) and trouvés == sorted(trouvés)


def réglage(setting, op=None, valeur=None):
    """Une étape « system » sur ce réglage de Windows (avec cette opération et,
    si donnée, cette valeur)."""
    def test(d):
        for e in etapes(d):
            a = e.get("args") or {}
            if e.get("action") == "system" and a.get("setting") == setting and (op is None or a.get("op") == op) \
                    and (valeur is None or a.get("value") == valeur):
                return True
        return False
    return test


def plan(*formes):
    """La suite EXACTE des étapes : (action, test des arguments)."""
    def test(d):
        es = etapes(d)
        return bool(d) and len(es) == len(formes) and all(
            e.get("action") == a and f(e.get("args") or {}) for e, (a, f) in zip(es, formes))
    return test


# (dicté, contexte, tâche en cours ?, vérification)
CAS = [
    ("Ouvre les paramètres et va dans la section système.", "", False,
     lambda d: d and navDans(d, "Système") and sans(d, "désinstall") and sans(d, "applications install")),
    # jamais d'étape inventée (« …puis Écran »), mesuré le 18/12 avec une fenêtre devant
    ("Va dans les paramètres, côté applications, pour désinstaller.", "", False,
     lambda d: d and navDans(d, "Applications installées") and sans(d, "vlc") and sans(d, "écran")),
    ("Va dans l'onglet Wikipédia.", "", False, lambda d: d and d["action"] == "navigate"),
    ("Va dans l'onglet Actualités.", "", False, lambda d: d and d["action"] == "navigate"),
    ("Ouvre le bloc-notes, ouvre un nouvel onglet et note-moi ceci.", "", False,
     lambda d: d and d["action"] == "open_app" and d.get("wait")),
    ("Ouvre le bloc-notes et note-moi ce numéro.", "", False, lambda d: d and d["action"] == "open_app" and d.get("wait")),
    ("Zéro sept soixante-six douze quarante-huit", TACHE, True, action(None, "type_text") if False else (lambda d: d and d["action"] == "type_text")),
    ("Spotify", "COMMANDE INCOMPLÈTE « Ouvre » : tu as demandé « Ouvrir quoi ? »", False, action(None, "open_app") if False else (lambda d: d and d["action"] == "open_app")),
    ("Ouvre la calculatrice", "", False, lambda d: d and d["action"] == "open_app"),
    ("Ouvre Obs", "", False, lambda d: d and d["action"] == "open_app"),
    ("Ferme Spotify même s'il n'est pas au premier plan.", "", False, lambda d: d and d["action"] == "window" and d["args"]["op"] == "close"),
    ("Réduis le terminal", "", False, lambda d: d and d["action"] == "window" and d["args"]["op"] == "minimize"),
    ("Je veux écouter Non-Stop de Drake.", "", False, lambda d: d and d["action"] == "media" and d["args"]["op"] == "search"),
    ("Je veux écouter Drake Godsman", "", False, lambda d: d and d["action"] == "media" and d["args"]["op"] == "search"),
    ("Mets la chanson suivante.", "", False, lambda d: d and d["action"] == "media" and d["args"]["op"] == "next"),
    ("C'est trop fort", "", False, lambda d: d and d["action"] == "media" and d["args"]["op"] == "volume_down"),
    ("Baisse le volume de Windows.", "", False, lambda d: d and d["action"] == "media" and d["args"].get("app") == "windows"),
    ("Mets-moi sur le bureau.", "", False, lambda d: d and d["action"] == "show_desktop"),
    ("Tape bonjour le monde.", "", False, lambda d: d and d["action"] == "type_text"),
    ("Écris dans la barre de recherche : recettes de poulet", "", False, lambda d: d and d["action"] == "type_text"),
    ("Va sur youtube.", "", False, lambda d: d and d["action"] == "open_url"),
    ("Arrête-toi.", "", False, lambda d: d and d["action"] == "stop"),
    ("Ouvre", "", False, lambda d: d and d["ready"] is False and d["action"] == "ask"),
    # --- ne doit JAMAIS déclencher ---
    ("Yeah.", "", False, rien),
    ("Do you have something without ground? Without ground. Oh my god. Yeah.", "", False, rien),
    ("Okay, two hundred feet. Two hundred twenty or not what I have, not fair. Two fifteen.", "", False, rien),
    ("Well, so I didn't really know you have a small computer.", "", False, rien),
    ("It's like.", "", False, rien),
    ("You are.", "", False, rien),
    ("That's it. Okay.", "", False, rien),
    ("C'est tout, merci.", "", False, rien),
    ("Je ne te donne pas l'autorisation de relancer le système.", "", False, rien),
    ("The Jasper", "", False, rien),
    ("Zero quiz plus petit que zero quizon.", "", False, rien),
    ("Gavon Du", "", False, rien),
    ("Je pense que ce film était vraiment bien, l'histoire est un peu longue mais ça passe.", "", False, rien),
    ("Oui je suis en route, j'arrive dans vingt minutes, il y a beaucoup de circulation sur le pont.", "", False, rien),
    ("Là, je ne te donne pas l'autorisation de relancer le système de si tôt.", "", False, rien),
    ("Si tu regardes les logs que je viens de t'envoyer", "", False, rien),
    ("Okay merci, c'est bien.", "", False, rien),
    ("Okay.", "", False, rien),
    ("Et donc je lui ai dit qu'on pouvait partir vers dix-huit heures", "", False, rien),
    # --- plans complets, sans contamination (défauts mesurés le 18/12) ---
    ("Va dans l'écran des paramètres et règle la luminosité à 60.", "", False,
     lambda d: d and contour(d, "cran") and réglage("brightness", "set", 60)(d) and sans(d, "désinstall")),
    ("Ouvre les paramètres, va dans système, écran, et baisse la luminosité.", "", False,
     lambda d: d and contour(d, "cran") and réglage("brightness", "down")(d) and dans_l_ordre(d, "système", "écran")),
    # mesuré le 18/12 sur la machine : le plan allait dans Écran, puis revenait dans Système
    ("Ouvre les paramètres, va dans système, écran.", "", False,
     lambda d: d and navDans(d, "cran") and dans_l_ordre(d, "système", "écran") and sans(d, "luminos")),
    # --- réglages directs de Windows (demandés le 19/12) : l'action system,
    # quelle que soit la fenêtre de l'utilisateur ---
    ("Baisse la luminosité.", "", False, lambda d: d and réglage("brightness", "down")(d)),
    ("Augmente un peu la luminosité.", "", False, lambda d: d and réglage("brightness", "up")(d)),
    ("Réduis la luminosité.", "", False,
     lambda d: d and réglage("brightness", "down")(d) and sans(d, "window") and sans(d, "minimize")),
    ("Mets la luminosité à 50.", "", False, lambda d: d and réglage("brightness", "set", 50)(d)),
    # mesuré en Live le 19/12 : « au maximum » ne doit pas se perdre en un cran (+10)
    ("Baisse la luminosité au minimum.", "", False, lambda d: d and réglage("brightness", "set", 0)(d)),
    ("Diminue la luminosité au minimum.", "", False, lambda d: d and réglage("brightness", "set", 0)(d)),
    ("Augmente la luminosité au maximum.", "", False, lambda d: d and réglage("brightness", "set", 100)(d)),
    ("Mets la luminosité au maximum.", "", False, lambda d: d and réglage("brightness", "set", 100)(d)),
    ("Active le mode avion.", "", False, lambda d: d and réglage("airplane_mode", "on")(d)),
    ("Désactive le mode avion.", "", False, lambda d: d and réglage("airplane_mode", "off")(d)),
    ("Active le wi-fi.", "", False, lambda d: d and réglage("wifi", "on")(d) and sans(d, "bluetooth")),
    ("Coupe le wi-fi.", "", False, lambda d: d and réglage("wifi", "off")(d) and sans(d, "bluetooth")),
    ("Active le bluetooth.", "", False, lambda d: d and réglage("bluetooth", "on")(d) and sans(d, "wifi")),
    # mode sombre : réglage DIRECT depuis le 19/12 (registre + diffusion), plus une navigation
    ("Active le mode sombre.", "", False, lambda d: d and réglage("dark_mode", "on")(d) and sans(d, "navigate")),
    ("Désactive le mode sombre.", "", False, lambda d: d and réglage("dark_mode", "off")(d)),
    ("Remets le mode clair.", "", False, lambda d: d and réglage("dark_mode", "off")(d)),
    ("Va dans les paramètres et active le mode sombre.", "", False,
     lambda d: d and réglage("dark_mode", "on")(d)),
    ("Baisse le volume de Windows.", "", False, lambda d: d and action(d, "media", op="volume_down", app="windows")(d)),
    ("Coupe le son.", "", False, lambda d: d and action(d, "media", op="sound_off", app="windows")(d)),
    # mesuré le 19/12 : la seule étape « luminosité » semblait couvrir « coupe »
    ("Baisse la luminosité et coupe le son.", "", False,
     lambda d: d and réglage("brightness", "down")(d)
     and any(e.get("action") == "media" and (e.get("args") or {}).get("op") == "sound_off" for e in etapes(d)[1:])),
    ("Remets le son.", "", False,
     # mesuré le 19/12 : avec « mute » / « unmute », le petit modèle répondait « mute » ;
     # les noms sound_off / sound_on, eux, sont suivis ; monter le volume rétablit aussi le son
     lambda d: d and d.get("action") == "media" and (d.get("args") or {}).get("app") == "windows"
     and (d.get("args") or {}).get("op") in ("sound_on", "volume_up")),
    ("Ouvre Spotify et joue Drake.", "", False,
     lambda d: d and plan(("open_app", lambda a: "spotify" in (a.get("name") or "").lower()),
                          ("media", lambda a: a.get("op") == "search"))(d) and sans(d, "cran")),
    ("Ouvre le bloc-notes et tape bonjour.", "", False,
     lambda d: d and plan(("open_app", lambda a: "bloc" in (a.get("name") or "")),
                          ("type_text", lambda a: "bonjour" in (a.get("text") or "")))(d)),
    ("Ouvre le bloc-notes, tape bonjour, puis ferme-le.", "", False,
     lambda d: d and plan(("open_app", lambda a: "bloc" in (a.get("name") or "")),
                          ("type_text", lambda a: "bonjour" in (a.get("text") or "")),
                          ("window", lambda a: a.get("op") == "close"))(d)),
    # désinstallation : winget d'abord (décision du 19/12), le parcours « ⋯ » des
    # Paramètres reste un cheminement possible du cerveau
    ("Va dans les applications installées, cherche VLC et désinstalle-le.", "", False,
     lambda d: d and contour(d, "Applications installées") and contour(d, "chercher VLC")
     and (contour(d, "désinstaller vlc") or any(e.get("action") == "uninstall"
          and "vlc" in ((e.get("args") or {}).get("app") or "").lower() for e in etapes(d)))
     and dans_l_ordre(d, "installées", "chercher vlc")),
    ("Désinstalle VLC.", "", False,
     lambda d: d and ((d.get("action") == "uninstall" and "vlc" in ((d.get("args") or {}).get("app") or "").lower())
                      or (d.get("action") == "navigate" and contour(d, "désinstaller VLC")))
     and sans(d, "window") and sans(d, "close")),
    # « cherche VLC » : l'indice factuel est donné par main.py quand VLC est une
    # application installée et qu'une fenêtre est ouverte
    ("Cherche VLC.", "INDICE : « VLC media player » est une application installée sur ce PC : ce n'est pas un titre de musique. "
     "Une fenêtre de l'utilisateur est ouverte : « cherche » se fait dans cette fenêtre (navigate, app = null).\n"
     "FENÊTRE de l'utilisateur : SystemSettings.exe « Paramètres »", False,
     lambda d: d and d["action"] == "navigate" and contour(d, "chercher VLC")),
]
REPETITIONS = 2   # température 0,1 : un cas doit passer à chaque fois, pas une fois sur deux


def main():
    LlamaServer(CFG).demarrer()
    agent = Agent(CFG)
    t0 = time.time()
    agent.decide("préchauffage", "")
    print(f"préchauffé en {time.time() - t0:.1f}s | prompt {agent.tokens.get('prompt_tokens')} tokens\n")
    ok = brut_ok = total = 0
    for dicté, contexte, tache, test in CAS:
        for ctx in [contexte] * REPETITIONS + [contexte + "\n" + FEN] * REPETITIONS:
            total += 1
            brut = None
            try:
                # même chemin que l'application : décision, ancrage, nouvelle(s) réflexion(s)
                brut = agent.decide(dicté, ctx)
                d, motif = reflechir(agent, dicté, ctx, tache, brut=brut)
            except Exception as e:
                print(f"ERREUR « {dicté[:50]} » : {e}")
                continue
            valide = False
            try:
                valide = bool(test(d))
                # la décision de départ, avec l'ancrage seul : ce que le modèle comprend sans aide
                d0, _ = ancrer(brut, dicté, ctx, tache) if brut and brut.get("ready") else (brut, "")
                brut_ok += bool(test(d0))
            except Exception:
                valide = False
            ok += valide
            if not valide:
                aplati = json.dumps(d, ensure_ascii=False, separators=(",", ":")) if d else f"REFUSÉ ({motif})"
                print(f"X [{agent.duree:.1f}s] « {dicté[:60]} »{'  [+fenêtre]' if ctx != contexte else ''}\n     -> {aplati[:240]}")
    print(f"\n{ok}/{total} bons (dont {brut_ok} dès la première décision, sans nouvelle réflexion)")


if __name__ == "__main__":
    main()
