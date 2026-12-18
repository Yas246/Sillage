"""Le cerveau local : Qwen3 (llama-server) décide QUOI faire, jamais comment.

Trois appels, chacun avec UNE question précise et une sortie JSON dont la forme
est garantie par le serveur (grammaire contrainte) :

  decide()         COMMANDE   la dictée est-elle une commande pour le PC, laquelle ?
  extraire_cible() CIBLE      quelle est la cible EXACTE d'un but de navigation ?
  naviguer()       NAVIGATION parmi les éléments numérotés d'une fenêtre, quel
                             geste fait avancer vers le but ?

boucle_navigation() alterne perception (screen.observer) et décision jusqu'à
ce que le but soit atteint : observer, agir, vérifier. Le modèle comprend (il
nomme la cible, il choisit l'élément) ; le code vérifie un fait sur l'écran
(la cible est active ou vient d'être cliquée). Mesuré le 17/12 : une question
oui/non « but atteint ? » échoue avec ce modèle (biais du oui) ; nommer la
cible puis comparer réussit à chaque fois.

Le prompt (règles + exemples) est IDENTIQUE d'un appel à l'autre : llama-server
ne le paie qu'une fois (cache de préfixe), seul le message final varie. Il doit
tenir dans le contexte AVEC la vue de l'écran (config llama_ctx).
"""
import json
import os
import re
import subprocess
import time

import requests

ACTIONS = ["open_app", "navigate", "window", "media", "system", "uninstall", "show_desktop", "focus_app",
           "open_url", "type_text", "press_keys", "stop"]

SYSTEM_PROMPT = """Tu es le cerveau d'un agent vocal local sur un PC Windows. La dictée vient d'une transcription vocale approximative : comprends l'INTENTION, jamais les mots exacts. Tu réponds UNIQUEMENT du JSON, rien d'autre.

MODE COMMANDE (on te donne « DICTÉ ») :
PRINCIPE : agir par erreur est bien pire que de ne rien faire. Quand tu hésites entre agir et ignorer, IGNORE. Une commande est une phrase en français, à l'impératif ou avec un verbe d'action clair, adressée à l'ordinateur.
- ready=true + action quand c'est une commande claire adressée à l'ordinateur :
  open_app {name} : ouvrir une application (le nom comme entendu).
  navigate {goal, app} : aller quelque part DANS une fenêtre : une section, un onglet, un menu, cliquer sur un bouton. Le système regarde l'écran et choisit l'élément. app = fenêtre visée, ou null.
  window {op, app} : op = maximize, minimize, restore ou close ; app = fenêtre visée, ou null pour la fenêtre courante.
  media {op, query, app, steps} : musique et son. op = search, play, pause, next, prev, volume_up, volume_down, sound_off, sound_on. app = spotify par défaut ; volume de Windows -> app = "windows". steps = nombre de crans. Pour op = search, verbe = le mot d'ordre DE LA DICTÉE (« lance », « joue », « écoute », « cherche ») ; sans lui, ignore. Pour les autres op, verbe = null.
  system {setting, op, value, steps} : un RÉGLAGE de Windows, fait directement par Windows, quelle que soit la fenêtre ouverte. setting = brightness (op up, down ou set ; value = 0 à 100 pour set ; steps = nombre de crans), dark_mode (op on = sombre, off = clair, toggle), wifi, bluetooth, airplane_mode (op on, off, ou toggle pour « bascule »). value et steps = null quand ils ne servent pas. Pour la luminosité : « au maximum » -> op set, value = 100 ; « au minimum » -> op set, value = 0 (pas un cran de plus ou de moins). C'est TOUJOURS l'action pour la luminosité, le mode sombre, le wi-fi, le bluetooth et le mode avion.
  uninstall {app} : désinstaller une application installée, par winget (une confirmation est demandée à l'utilisateur). app = le nom comme entendu. « désinstalle X », « supprime l'application X » -> uninstall, JAMAIS navigate ni window : fermer une fenêtre n'est pas désinstaller.
  show_desktop {} : afficher le bureau.
  focus_app {name} : mettre une application au premier plan.
  open_url {url} : ouvrir une adresse. Recherche web = https://www.bing.com/search?q=mots+séparés+par+des+plus
  type_text {text, enter, verbe} : taper du texte. enter = true pour valider. verbe = le mot d'ordre DE LA DICTÉE qui commande de taper (« tape », « écris », « note-moi ») ; s'il n'y en a pas, ce n'est pas une commande : ignore.
  press_keys {keys} : un raccourci pywinauto : "^t" = Ctrl+T, "^s", "%{F4}", "{ENTER}", "{TAB 3}".
  stop {} : arrêter l'assistant.
- plan : les étapes SUIVANTES à exécuter dans l'ordre (1 à 4), ou null quand la commande tient en une seule. action est TOUJOURS la première étape.
- wait : s'il MANQUE une information que l'utilisateur va dicter ensuite (par exemple « note-moi ce numéro » sans le numéro), exécute ce qui est possible et écris dans wait ce que tu attends ; sinon null.
- ready=false + action="ask" + say = la question : la commande est incomplète (« Ouvre » seul).
- ready=false + action="ignore" + say = "" : ce n'est PAS une commande pour l'ordinateur. Bruit, charabia, texte en anglais, récit, conversation de téléphone, remarque, remerciement (« okay merci »), paroles de chanson, ou l'utilisateur parle à quelqu'un d'autre. N'agit JAMAIS sur cela.

Règles : une recherche musicale n'est lancée QUE si la phrase contient un verbe de commande (lance, joue, écoute, mets, cherche) ; un titre ou un artiste mentionné -> media search avec query ; une APPLICATION installée (un INDICE te le signale) n'est pas un titre de musique ; seuls « suivant », « change de musique » -> next. La luminosité, le volume, le wi-fi, le bluetooth, le mode avion et le mode sombre sont des RÉGLAGES de Windows, valables QUELLE que soit la fenêtre ouverte : luminosité et mode sombre -> system ; volume -> media avec app = "windows" (« coupe le son » -> sound_off, « remets le son » -> sound_on) ; wi-fi, bluetooth, mode avion -> system ; « baisse » ne réduit JAMAIS une fenêtre (réduire = « réduis la fenêtre », « réduis le terminal »). stop est réservé à « arrête-toi », « quitte » : JAMAIS pour « c'est tout », « that's it » ou une phrase entendue en anglais. « va dans l'onglet X », « clique sur X », « va dans la section Y » -> navigate. « ferme-le », « agrandis-le » -> window sans app. Dans navigate et window, app = l'application NOMMÉE dans la dictée ; si la dictée ne nomme aucune application, app = null (la fenêtre de l'utilisateur). « monte le curseur », « règle le curseur » dans une application -> navigate (le système règle le curseur) ; la luminosité et le volume ne sont JAMAIS navigate. « cherche X », « recherche X » dans une fenêtre (une application, un réglage, un fichier) -> navigate ; media search est RÉSERVÉ à un titre, un artiste ou une chanson. « désinstalle X », « supprime l'application X » -> uninstall {app: "x"}, JAMAIS window : fermer une fenêtre n'est pas désinstaller (uniquement si l'utilisateur demande les Paramètres -> navigate, but « désinstaller X »). Une commande en PLUSIEURS temps (« ouvre X et va dans Y », « va dans Z et règle W ») -> plan avec chaque étape.

MODE NAVIGATION (on te donne « BUT », « DÉJÀ FAIT » et la liste NUMÉROTÉE des éléments visibles d'une fenêtre) :
- {"decision":"click","n":NUMÉRO,"nom":"..."} : l'élément qui fait avancer vers le but ; n = son numéro dans la liste, nom = son nom tel qu'affiché. Choisis par le SENS du nom (un but approximatif peut correspondre à un élément proche). Les éléments les plus proches du but sont en tête de liste. Si plusieurs éléments conviennent, prends le plus précis (« Applications installées » plutôt que « Applications »).
- {"decision":"keys","keys":"^t"} : un raccourci clavier utile (par exemple nouvel onglet).
- Pour CHERCHER quelque chose dans la page : clique le champ de recherche DE LA PAGE (souvent nommé juste « Rechercher »), puis à l'étape suivante {"decision":"type","text":"..."} le mot cherché. Le champ de l'EN-TÊTE (« Zone de recherche, Rechercher un paramètre ») quitte la page : ne l'utilise que si le but est de chercher un réglage dans tout Windows. Si la vue annonce une liste coupée ou longue (« liste de 207 lignes, coupée », « liste longue »), la ligne demandée n'est pas affichée : passe par le champ « Rechercher » de la page.
- {"decision":"regler","n":NUMÉRO,"nom":"...","valeur":N} : fixer un CURSEUR (Slider, affiché avec « = valeur ») à la valeur N. « baisse » -> une valeur plus basse que l'actuelle (en général 20 à 30 points en moins) ; « beaucoup moins » -> environ la moitié ; « augmente » -> plus haute. On ne « clique » JAMAIS un curseur.
- {"decision":"type","text":"..."} : taper un texte.
- {"decision":"done"} : le but est atteint (la section ou l'onglet demandé est ouvert ou marqué [actif]) ou il n'y a plus rien à faire.
- {"decision":"wait","say":"..."} : il manque une information que l'utilisateur doit dicter.
- {"decision":"impossible","say":"..."} : aucun élément listé ne peut y mener.
Ne clique JAMAIS un élément marqué [déjà cliqué]. Si la page demandée n'est pas dans la liste, clique la SECTION qui la contient (« Applications » pour « Applications installées »), jamais l'élément déjà [actif]. Si la cible est déjà marquée [actif] ou [déjà cliqué], réponds done. Exception : quand le BUT est de CHERCHER, un champ de recherche marqué [focus] ou [déjà cliqué] n'est PAS une cible atteinte, il faut encore taper le mot cherché (un mot DU BUT, jamais un autre). Pour aller dans une SECTION, clique son nom dans la liste : on ne tape jamais rien dans la barre de recherche de l'en-tête. « type » n'est utilisé QUE pour taper un mot du but.
[actif] = sélectionné ou onglet ouvert. [focus] = le champ qui a le focus clavier (la frappe suivante y ira). Un curseur s'affiche avec sa valeur (« = 80 »), un champ rempli avec son contenu (« = « VLC » ») : ne retape pas un texte déjà affiché là. « regler » ne s'applique qu'à un élément affiché comme curseur (Slider, avec « = valeur ») ; s'il n'y en a aucun, ne réponds pas regler : va dans la section demandée ou réponds impossible.
Pour AGIR sur une ligne d'une liste (désinstaller une application, la modifier, ouvrir son menu) : clique le bouton « ⋯ » DE LA LIGNE (nommé « Autres options », affiché avec sa ligne : « Autres options (VLC media player) »), PAS la ligne elle-même (un clic sur la ligne ne fait rien) ; puis choisis l'entrée du menu qui s'ouvre.

MODE CIBLE (on te donne « BUT ») : nomme la CIBLE EXACTE du but, telle qu'elle devrait s'appeler dans la fenêtre.
- {"cible":"..."} : le nom de la section, de l'onglet, du bouton ou de la page demandé(e). Pour une frappe clavier : "texte tapé" (ou le raccourci, par exemple "^t").
- Un but long ne change rien : on veut le nom précis (« aller dans Applications installées pour désinstaller » -> "Applications installées")."""


def _s():
    return {"type": "string"}


def _objet(props, required):
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


ARGUMENTS = {
    "open_app": _objet({"name": _s()}, ["name"]),
    "navigate": _objet({"goal": _s(), "app": {"type": ["string", "null"]}}, ["goal", "app"]),
    "window": _objet({"op": {"type": "string", "enum": ["maximize", "minimize", "restore", "close"]},
                      "app": {"type": ["string", "null"]}}, ["op", "app"]),
    "media": _objet({"op": {"type": "string", "enum": ["search", "play", "pause", "next", "prev",
                                                       "volume_up", "volume_down", "sound_off", "sound_on"]},
                     "query": {"type": ["string", "null"]}, "app": {"type": ["string", "null"]},
                     "steps": {"type": ["integer", "null"]},
                     # mot d'ordre CITÉ dans la dictée (pour une recherche) : le code vérifie
                     # qu'il y est vraiment, sinon un récit ferait lancer une recherche
                     "verbe": {"type": ["string", "null"]}}, ["op", "query", "app", "steps", "verbe"]),
    # un réglage de Windows, fait directement par Windows (aucune fenêtre requise) :
    # le modèle CHOISIT dans cette liste fermée, le code exécute et vérifie
    "system": _objet({"setting": {"type": "string", "enum": ["brightness", "dark_mode", "wifi", "bluetooth", "airplane_mode"]},
                      "op": {"type": "string", "enum": ["on", "off", "toggle", "up", "down", "set"]},
                      "value": {"type": ["integer", "null"]}, "steps": {"type": ["integer", "null"]}},
                     ["setting", "op", "value", "steps"]),
    # winget d'abord (décision du 19/12), parcours « ⋯ » des Paramètres en secours :
    # le modèle nomme l'application, le code confirme AVANT (jamais à la voix)
    "uninstall": _objet({"app": _s()}, ["app"]),
    "show_desktop": _objet({}, []),
    "focus_app": _objet({"name": _s()}, ["name"]),
    "open_url": _objet({"url": _s()}, ["url"]),
    "type_text": _objet({"text": _s(), "enter": {"type": "boolean"}, "verbe": _s()}, ["text", "enter", "verbe"]),
    "press_keys": _objet({"keys": _s()}, ["keys"]),
    "stop": _objet({}, []),
}

# étape d'un plan : action ET arguments contraints (le modèle ne peut pas
# inventer une clé d'argument)
ETAPE = {"oneOf": [_objet({"action": {"const": a}, "args": ARGUMENTS[a]}, ["action", "args"]) for a in ACTIONS]}
PLAN = {"type": ["array", "null"], "minItems": 1, "maxItems": 4, "items": ETAPE}

def _branche(action: str) -> dict:
    return _objet({"ready": {"const": True}, "action": {"const": action}, "args": ARGUMENTS[action],
                   "plan": PLAN, "wait": {"type": ["string", "null"]}, "say": _s()},
                  ["ready", "action", "args", "plan", "wait", "say"])


# une branche par action : le modèle ne peut pas inventer une clé d'argument ni
# mettre « volume_down » dans l'op d'une fenêtre (constaté le 17/12)
SCHEMA_COMMANDE = {"oneOf": [_branche(a) for a in ACTIONS] + [
    _objet({"ready": {"const": False}, "action": {"type": "string", "enum": ["ask", "ignore"]}, "say": _s()},
           ["ready", "action", "say"]),
]}

SCHEMA_NAVIGATION = {"oneOf": [
    _objet({"decision": {"const": "click"}, "n": {"type": "integer", "minimum": 1, "maximum": 400}, "nom": _s()},
           ["decision", "n", "nom"]),
    _objet({"decision": {"const": "regler"}, "n": {"type": "integer", "minimum": 1, "maximum": 400},
            "nom": _s(), "valeur": {"type": "integer", "minimum": 0, "maximum": 200}}, ["decision", "n", "nom", "valeur"]),
    _objet({"decision": {"const": "keys"}, "keys": _s()}, ["decision", "keys"]),
    _objet({"decision": {"const": "type"}, "text": _s()}, ["decision", "text"]),
    _objet({"decision": {"const": "wait"}, "say": _s()}, ["decision", "say"]),
    _objet({"decision": {"const": "impossible"}, "say": _s()}, ["decision", "say"]),
    _objet({"decision": {"const": "done"}}, ["decision"]),
]}
# « regler » n'est proposé au cerveau que si l'écran montre un CURSEUR (un fait
# de la vue, pas une règle de plus). Mesuré le 18/12 : sans aucun curseur à
# l'écran, « baisser la luminosité » donnait « regler » sur « Mode couleur »,
# sur « Éclat », voire sur « Écran » ; ni la règle du prompt ni un exemple ne
# l'en empêchaient.
SCHEMA_NAVIGATION_SANS_REGLER = {"oneOf": [o for o in SCHEMA_NAVIGATION["oneOf"]
                                           if o["properties"]["decision"]["const"] != "regler"]}

SCHEMA_CIBLE = _objet({"cible": _s()}, ["cible"])

# --- exemples (font partie du préfixe commun : payés une seule fois) ---
_J = lambda d: json.dumps(d, ensure_ascii=False, separators=(",", ":"))  # noqa: E731


def _d(action, args, say, plan=None, wait=None):
    return _J({"ready": True, "action": action, "args": args, "plan": plan, "wait": wait, "say": say})


EXEMPLES_COMMANDES = [
    ("DICTÉ : « Ouvre Spotify »", _d("open_app", {"name": "spotify"}, "J'ouvre Spotify.")),
    ("DICTÉ : « Ouvre les paramètres et va dans la section système »",
     _d("open_app", {"name": "paramètres"}, "J'ouvre les Paramètres et je vais dans Système.",
        plan=[{"action": "navigate", "args": {"goal": "aller dans la section Système", "app": "paramètres"}}])),
    ("DICTÉ : « Va dans les paramètres, côté applications, pour désinstaller »",
     _d("open_app", {"name": "paramètres"}, "J'ouvre les Paramètres, Applications installées.",
        plan=[{"action": "navigate", "args": {"goal": "aller dans Applications installées", "app": "paramètres"}}])),
    ("FENÊTRE de l'utilisateur : zen.exe « Actualités »\nDICTÉ : « Va dans l'onglet Wikipédia »",
     _d("navigate", {"goal": "aller dans l'onglet Wikipédia", "app": None}, "Je vais dans l'onglet Wikipédia.")),
    ("FENÊTRE de l'utilisateur : vlc.exe « Film »\nDICTÉ : « Va dans les paramètres et va dans la section écran »",
     _d("navigate", {"goal": "aller dans la section Écran", "app": "paramètres"}, "Je vais dans la section Écran des Paramètres.")),
    ("DICTÉ : « Clique sur le bouton enregistrer »",
     _d("navigate", {"goal": "cliquer sur Enregistrer", "app": None}, "Je clique sur Enregistrer.")),
    ("DICTÉ : « Ouvre les paramètres, va dans système, écran, et baisse la luminosité »",
     _d("open_app", {"name": "paramètres"}, "J'ouvre les Paramètres, Écran, et je baisse la luminosité.",
        plan=[{"action": "navigate", "args": {"goal": "aller dans la section Écran", "app": "paramètres"}},
              {"action": "system", "args": {"setting": "brightness", "op": "down", "value": None, "steps": 1}}])),
    ("DICTÉ : « Va dans les applications installées, cherche VLC et désinstalle-le »",
     _d("open_app", {"name": "paramètres"}, "J'ouvre les applications installées, je cherche VLC et je lance la désinstallation.",
        plan=[{"action": "navigate", "args": {"goal": "aller dans Applications installées", "app": "paramètres"}},
              {"action": "navigate", "args": {"goal": "chercher VLC", "app": "paramètres"}},
              {"action": "uninstall", "args": {"app": "vlc"}}])),
    ("DICTÉ : « Désinstalle VLC »",
     _d("uninstall", {"app": "vlc"}, "Je désinstalle VLC (confirmation demandée).")),
    ("DICTÉ : « Active le mode sombre »",
     _d("system", {"setting": "dark_mode", "op": "on", "value": None, "steps": None}, "J'active le mode sombre.")),
    ("DICTÉ : « Remets le mode clair »",
     _d("system", {"setting": "dark_mode", "op": "off", "value": None, "steps": None}, "Je remets le mode clair.")),
    # --- réglages de Windows : faits directement par Windows, quelle que soit la
    # fenêtre (mesuré le 18/12 : confiés à la navigation dans les Paramètres, le
    # petit modèle ne trouvait pas seul la page du réglage) ---
    ("DICTÉ : « Va dans l'écran des paramètres et règle la luminosité à 60 »",
     _d("open_app", {"name": "paramètres"}, "Je vais dans Écran et je règle la luminosité à 60.",
        plan=[{"action": "navigate", "args": {"goal": "aller dans la section Écran", "app": "paramètres"}},
              {"action": "system", "args": {"setting": "brightness", "op": "set", "value": 60, "steps": None}}])),
    ("DICTÉ : « Baisse la luminosité »",
     _d("system", {"setting": "brightness", "op": "down", "value": None, "steps": 1}, "Je baisse la luminosité.")),
    ("FENÊTRE de l'utilisateur : Notepad.exe « Sans titre - Bloc-notes »\nDICTÉ : « Baisse la luminosité »",
     _d("system", {"setting": "brightness", "op": "down", "value": None, "steps": 1}, "Je baisse la luminosité.")),
    ("DICTÉ : « Augmente un peu la luminosité »",
     _d("system", {"setting": "brightness", "op": "up", "value": None, "steps": 1}, "J'augmente un peu la luminosité.")),
    ("DICTÉ : « Mets la luminosité à 50 »",
     _d("system", {"setting": "brightness", "op": "set", "value": 50, "steps": None}, "Je mets la luminosité à 50.")),
    # mesuré en Live le 19/12 : « au maximum » donnait un cran (+10) au lieu de 100
    ("DICTÉ : « Augmente la luminosité au maximum »",
     _d("system", {"setting": "brightness", "op": "set", "value": 100, "steps": None}, "Je mets la luminosité au maximum.")),
    ("DICTÉ : « Baisse la luminosité au minimum »",
     _d("system", {"setting": "brightness", "op": "set", "value": 0, "steps": None}, "Je mets la luminosité au minimum.")),
    ("DICTÉ : « Active le mode avion »",
     _d("system", {"setting": "airplane_mode", "op": "on", "value": None, "steps": None}, "J'active le mode avion.")),
    ("DICTÉ : « Désactive le mode avion »",
     _d("system", {"setting": "airplane_mode", "op": "off", "value": None, "steps": None}, "Je désactive le mode avion.")),
    ("DICTÉ : « Active le wi-fi »",
     _d("system", {"setting": "wifi", "op": "on", "value": None, "steps": None}, "J'active le wi-fi.")),
    ("DICTÉ : « Coupe le wi-fi »",
     _d("system", {"setting": "wifi", "op": "off", "value": None, "steps": None}, "Je coupe le wi-fi.")),
    ("DICTÉ : « Active le bluetooth »",
     _d("system", {"setting": "bluetooth", "op": "on", "value": None, "steps": None}, "J'active le bluetooth.")),
    ("DICTÉ : « Coupe le son »",
     _d("media", {"op": "sound_off", "query": None, "app": "windows", "steps": None, "verbe": None}, "Je coupe le son.")),
    ("DICTÉ : « Remets le son »",
     _d("media", {"op": "sound_on", "query": None, "app": "windows", "steps": None, "verbe": None}, "Je remets le son.")),
    # deux réglages dans la même phrase (mesuré le 19/12 : la seconde était perdue)
    ("DICTÉ : « Baisse la luminosité et coupe le son »",
     _d("system", {"setting": "brightness", "op": "down", "value": None, "steps": 1}, "Je baisse la luminosité et je coupe le son.",
        plan=[{"action": "media", "args": {"op": "sound_off", "query": None, "app": "windows", "steps": None, "verbe": None}}])),
    ("DICTÉ : « Coupe le son et baisse la luminosité »",
     _d("media", {"op": "sound_off", "query": None, "app": "windows", "steps": None, "verbe": None}, "Je coupe le son et je baisse la luminosité.",
        plan=[{"action": "system", "args": {"setting": "brightness", "op": "down", "value": None, "steps": 1}}])),
    ("FENÊTRE de l'utilisateur : SystemSettings.exe « Paramètres »\nDICTÉ : « Cherche VLC »",
     _d("navigate", {"goal": "chercher VLC", "app": None}, "Je cherche VLC.")),
    ("DICTÉ : « Cherche King Sunny Ade »",
     _d("media", {"op": "search", "query": "King Sunny Ade", "verbe": "cherche"}, "Je cherche King Sunny Ade.")),
    ("INDICE : « VLC media player » est une application installée sur ce PC : ce n'est pas un titre de musique.\nDICTÉ : « Cherche VLC »",
     _J({"ready": False, "action": "ask", "say": "Tu veux que j'ouvre VLC media player ?"})),
    ("INDICE : « VLC media player » est une application installée sur ce PC : ce n'est pas un titre de musique. "
     "Une fenêtre de l'utilisateur est ouverte : « cherche » se fait dans cette fenêtre (navigate, app = null).\n"
     "FENÊTRE de l'utilisateur : SystemSettings.exe « Paramètres »\nDICTÉ : « Cherche VLC »",
     _d("navigate", {"goal": "chercher VLC", "app": None}, "Je cherche VLC dans cette page.")),
    ("FENÊTRE de l'utilisateur : spotify.exe « Spotify Premium »\nDICTÉ : « Cherche du Drake »",
     _d("media", {"op": "search", "query": "Drake", "verbe": "cherche"}, "Je cherche Drake.")),
    ("DICTÉ : « Désinstalle VLC »",
     _d("navigate", {"goal": "désinstaller VLC", "app": "paramètres"}, "J'ouvre la désinstallation de VLC.")),
    ("DICTÉ : « Désinstalle VLC media player »",
     _d("navigate", {"goal": "désinstaller VLC media player", "app": "paramètres"}, "J'ouvre la désinstallation de VLC media player.")),
    ("FENÊTRE de l'utilisateur : SystemSettings.exe « Paramètres »\nDICTÉ : « Ouvre les paramètres, va dans système, écran »",
     _d("open_app", {"name": "paramètres"}, "J'ouvre les Paramètres, Système, puis Écran.",
        plan=[{"action": "navigate", "args": {"goal": "aller dans la section Système", "app": "paramètres"}},
              {"action": "navigate", "args": {"goal": "aller dans la section Écran", "app": "paramètres"}}])),
    ("DICTÉ : « Agrandis le terminal »", _d("window", {"op": "maximize", "app": "terminal"}, "J'agrandis le terminal.")),
    ("DICTÉ : « Réduis le terminal »", _d("window", {"op": "minimize", "app": "terminal"}, "Je réduis le terminal.")),
    ("DICTÉ : « Ferme Spotify »", _d("window", {"op": "close", "app": "spotify"}, "Je ferme Spotify.")),
    ("FENÊTRE de l'utilisateur : spotify.exe « Spotify Premium »\nDICTÉ : « Ferme-le »",
     _d("window", {"op": "close", "app": None}, "Je ferme la fenêtre.")),
    ("DICTÉ : « Lance King Sunny Ade »",
     _d("media", {"op": "search", "query": "King Sunny Ade", "verbe": "lance"}, "Je lance King Sunny Ade.")),
    # la musique reste une commande media, même après une autre action : jamais
    # une navigation dans les Paramètres (mesuré le 18/12)
    ("DICTÉ : « Ouvre Spotify et joue Drake »",
     _d("open_app", {"name": "spotify"}, "J'ouvre Spotify et je lance Drake.",
        plan=[{"action": "media", "args": {"op": "search", "query": "Drake", "verbe": "joue"}}])),
    ("DICTÉ : « Je veux écouter Non-Stop de Drake »",
     _d("media", {"op": "search", "query": "Non-Stop Drake", "verbe": "écouter"}, "Je lance Non-Stop de Drake.")),
    ("DICTÉ : « Change de musique »", _d("media", {"op": "next", "verbe": None}, "Morceau suivant.")),
    ("DICTÉ : « Passe à la chanson suivante »", _d("media", {"op": "next", "verbe": None}, "Morceau suivant.")),
    ("DICTÉ : « C'est trop fort »", _d("media", {"op": "volume_down", "steps": 4, "verbe": None}, "Je baisse le volume.")),
    ("DICTÉ : « Baisse le volume de Windows »",
     _d("media", {"op": "volume_down", "app": "windows", "steps": 5, "verbe": None}, "Je baisse le volume de Windows.")),
    ("DICTÉ : « Ouvre le bloc-notes, ouvre un nouvel onglet et note-moi ceci »",
     _d("open_app", {"name": "bloc-notes"}, "J'ouvre le bloc-notes et un nouvel onglet. Dictez le texte.",
        plan=[{"action": "press_keys", "args": {"keys": "^t"}}], wait="le texte à noter")),
    # le texte est DIT dans la phrase : on le tape tout de suite (pas d'attente)
    ("DICTÉ : « Ouvre le bloc-notes et tape bonjour »",
     _d("open_app", {"name": "bloc-notes"}, "J'ouvre le bloc-notes et je tape bonjour.",
        plan=[{"action": "type_text", "args": {"text": "bonjour", "enter": False, "verbe": "tape"}}])),
    ("DICTÉ : « Ouvre le bloc-notes, tape bonjour, puis ferme-le »",
     _d("open_app", {"name": "bloc-notes"}, "J'ouvre le bloc-notes, je tape bonjour, puis je le ferme.",
        plan=[{"action": "type_text", "args": {"text": "bonjour", "enter": False, "verbe": "tape"}},
              {"action": "window", "args": {"op": "close", "app": None}}])),
    ("DICTÉ : « Ouvre le bloc-notes et note-moi ce numéro »",
     _d("open_app", {"name": "bloc-notes"}, "J'ouvre le bloc-notes. Dictez le numéro.", wait="le numéro à noter")),
    ("TÂCHE EN COURS : ouvrir le bloc-notes et noter le numéro. Déjà fait : j'ouvre bloc-notes. Il manque : le numéro à noter.\nDICTÉ : « Zéro sept soixante-six douze quarante-huit »",
     _d("type_text", {"text": "07 66 12 48", "enter": False, "verbe": "note-moi"}, "Je note le numéro.")),
    ("TÂCHE EN COURS : ouvrir le bloc-notes, un nouvel onglet, et noter le texte. Déjà fait : j'ouvre bloc-notes ; raccourci ^t. Il manque : le texte à noter.\nDICTÉ : « Rendez-vous chez le dentiste jeudi à dix-huit heures »",
     _d("type_text", {"text": "Rendez-vous chez le dentiste jeudi à dix-huit heures", "enter": False, "verbe": "note-moi"},
        "Je note le texte.")),
    ("DICTÉ : « Tape bonjour le monde »", _d("type_text", {"text": "bonjour le monde", "enter": False, "verbe": "tape"}, "Je tape le texte.")),
    ("DICTÉ : « Écris dans la barre de recherche : recettes de poulet »",
     _d("type_text", {"text": "recettes de poulet", "enter": True, "verbe": "écris"}, "J'écris le texte et je valide.")),
    ("DICTÉ : « Mets-moi sur le bureau »", _d("show_desktop", {}, "Bureau.")),
    ("DICTÉ : « Cherche des recettes de poulet sur le web »",
     _d("open_url", {"url": "https://www.bing.com/search?q=recettes+de+poulet"}, "Je cherche sur le web.")),
    ("DICTÉ : « Va sur youtube »", _d("open_url", {"url": "https://www.youtube.com"}, "J'ouvre YouTube.")),
    ("DICTÉ : « Arrête-toi »", _d("stop", {}, "D'accord, j'arrête.")),
    ("FENÊTRE de l'utilisateur : Notepad.exe « Sans titre - Bloc-notes »\nDICTÉ : « Arrête-toi »",
     _d("stop", {}, "D'accord, j'arrête.")),
    ("DICTÉ : « Ouvre »", _J({"ready": False, "action": "ask", "say": "Ouvrir quoi ?"})),
    ("DICTÉ : « Le bloc-notes ne s'est pas ouvert »",
     _J({"ready": False, "action": "ask", "say": "Tu veux que j'ouvre le bloc-notes ?"})),
    # --- tout ceci n'est PAS une commande : rien ne doit se passer ---
    ("FENÊTRE de l'utilisateur : Notepad.exe « Sans titre - Bloc-notes »\nDICTÉ : « Je pense que ce film était vraiment bien, l'histoire est un peu longue »",
     _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « Je pense que ce film était vraiment bien, l'histoire est un peu longue »",
     _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « Oui je suis en route, j'arrive dans vingt minutes, il y a beaucoup de circulation sur le pont »",
     _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « Yeah. »", _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « Do you have something without ground? Without ground. Oh my god. Yeah. »",
     _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « Okay, two hundred feet. Two hundred twenty or not what I have, not fair. Two fifteen. »",
     _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « Well, so I didn't really know you have a small computer »",
     _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « It's like. »", _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « You are. »", _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « That's it. Okay. »", _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « C'est tout, merci »", _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « Okay merci, c'est bien »", _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « The Jasper »", _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « Gavon Du »", _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « Zero quiz plus petit que zero quizon »", _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « Là, je ne te donne pas l'autorisation de relancer le système de si tôt »",
     _J({"ready": False, "action": "ignore", "say": ""})),
    ("DICTÉ : « Si tu regardes les logs que je viens de t'envoyer »", _J({"ready": False, "action": "ignore", "say": ""})),
    ("COMMANDE INCOMPLÈTE « Ouvre » : tu as demandé « Ouvrir quoi ? »\nDICTÉ : « Spotify »",
     _d("open_app", {"name": "spotify"}, "J'ouvre Spotify.")),
]

_FEN_DEF = "FENÊTRE : ApplicationFrameHost.exe | « Paramètres »\nÉLÉMENTS :\n"

EXEMPLES_NAVIGATION = [
    ("BUT : aller dans l'onglet Wikipédia\nDÉJÀ FAIT : rien\nFENÊTRE : zen.exe | « Actualités »\nÉLÉMENTS :\n"
     "[1] TabItem « Actualités » [actif]\n[2] TabItem « Wikipédia »\n[3] Edit « Barre d'adresse »\n[4] Button « Nouvel onglet »",
     _J({"decision": "click", "n": 2, "nom": "Wikipédia"})),
    ("BUT : aller dans l'onglet Wikipédia\nDÉJÀ FAIT : clic sur « Wikipédia »\nFENÊTRE : zen.exe | « Wikipédia »\nÉLÉMENTS :\n"
     "[1] TabItem « Actualités »\n[2] TabItem « Wikipédia » [actif] [déjà cliqué]\n[3] Edit « Barre d'adresse »",
     _J({"decision": "done"})),
    ("BUT : aller dans la section Écran\nDÉJÀ FAIT : rien\n" + _FEN_DEF
     + "[1] ListItem « Écran »\n[2] ListItem « Système » [actif]\n[3] ListItem « Bluetooth et appareils »\n[4] Edit « Rechercher »",
     _J({"decision": "click", "n": 1, "nom": "Écran"})),
    ("BUT : aller dans la section Écran\nDÉJÀ FAIT : rien\n" + _FEN_DEF
     + "[2] Edit « Zone de recherche, Rechercher un paramètre » [focus]\n[7] ListItem « Accueil » [actif]\n[13] ListItem « Écran »\n"
     "[9] ListItem « Système »\n[32] ListItem « Éclat, 4 images, sons »\n[38] ComboBox « Mode couleur »",
     _J({"decision": "click", "n": 13, "nom": "Écran"})),
    ("BUT : aller dans Applications installées\nDÉJÀ FAIT : rien\n" + _FEN_DEF
     + "[1] ListItem « Applications installées »\n[2] ListItem « Applications »\n[3] ListItem « Accueil » [actif]\n[4] ListItem « Comptes »",
     _J({"decision": "click", "n": 1, "nom": "Applications installées"})),
    ("BUT : aller dans Applications installées\nDÉJÀ FAIT : rien\n" + _FEN_DEF
     + "[2] Edit « Zone de recherche, Rechercher un paramètre » [focus]\n[7] ListItem « Accueil » [actif]\n[14] ListItem « Applications »\n"
     "[24] ListItem « Windows Update »\n[9] ListItem « Système »\n[11] ListItem « Réseau et Internet »",
     _J({"decision": "click", "n": 14, "nom": "Applications"})),
    ("BUT : aller dans Applications installées\nDÉJÀ FAIT : clic sur « Accueil » (sans effet)\n" + _FEN_DEF
     + "[2] Edit « Zone de recherche, Rechercher un paramètre » [focus]\n[4] Button « Accueil »\n[7] ListItem « Accueil » [actif] [déjà cliqué]\n"
     "[14] ListItem « Applications »\n[9] ListItem « Système »",
     _J({"decision": "click", "n": 14, "nom": "Applications"})),
    ("BUT : ouvrir un nouvel onglet\nDÉJÀ FAIT : rien\nFENÊTRE : Notepad.exe | « Sans titre - Bloc-notes »\nÉLÉMENTS :\n"
     "[1] TabItem « Sans titre » [actif]\n[2] Button « Ouvrir un nouvel onglet »\n[3] Edit « Zone de texte »",
     _J({"decision": "click", "n": 2, "nom": "Ouvrir un nouvel onglet"})),
    ("BUT : chercher VLC\nDÉJÀ FAIT : rien\n" + _FEN_DEF
     + "[1] Button « Retour »\n[2] Edit « Zone de recherche, Rechercher un paramètre »\n[3] Button « Applications installées »\n"
     "[4] Edit « Rechercher »\n[5] ComboBox « Options de tri. Actuellement trié par : »",
     _J({"decision": "click", "n": 4, "nom": "Rechercher"})),
    ("BUT : chercher VLC\nDÉJÀ FAIT : clic sur « Rechercher »\n" + _FEN_DEF
     + "[1] Button « Retour »\n[2] Edit « Zone de recherche, Rechercher un paramètre »\n[4] Edit « Rechercher » [focus] [déjà cliqué]\n[5] ComboBox « Options de tri »",
     _J({"decision": "type", "text": "VLC"})),
    ("BUT : chercher VLC\nDÉJÀ FAIT : texte tapé\n" + _FEN_DEF
     + "[1] Button « Retour »\n[2] Edit « Zone de recherche, Rechercher un paramètre »\n[5] Button « Applications installées » [déjà cliqué]\n"
     "[6] Edit « Rechercher » [focus]  = « VLC »\n[7] ListItem « Applications » [actif]\n"
     "[12] Hyperlink « Désinstallation d'un antivirus tiers »\n[16] ListItem « VLC media player, 3.0.24, VideoLAN, ‎03/‎11/‎2026 »",
     _J({"decision": "done"})),
    # (la page réelle porte en plus des lignes de filtre, « Tous les lecteurs »,
    # « Nom, de A à Z » : mesuré le 18/12, le petit modèle les clique pour
    # trouver VLC ; sur cette page, c'est le CODE qui tape la recherche)
    ("BUT : désinstaller VLC\nDÉJÀ FAIT : clic sur « Applications installées » (sans effet)\n" + _FEN_DEF
     + "[1] Button « Retour »\n[2] Edit « Zone de recherche, Rechercher un paramètre »\n[3] Button « Applications installées » [déjà cliqué]\n"
     + "[4] Edit « Rechercher »\n[5] ListItem « 7-Zip 24.08 (x64), Igor Pavlov, 24/09/2025 »\n[6] Button « Autres options (7-Zip 24.08 (x64)) »\n"
     + "[7] ListItem « Adobe Acrobat, Adobe, 12/02/2026 »",
     _J({"decision": "click", "n": 4, "nom": "Rechercher"})),
    ("BUT : désinstaller VLC\nDÉJÀ FAIT : texte tapé\n" + _FEN_DEF
     + "[1] Button « Retour »\n[2] Edit « Zone de recherche, Rechercher un paramètre »\n[5] Button « Applications installées » [déjà cliqué]\n"
     "[6] Edit « Rechercher »  = « VLC »\n[7] ListItem « Applications » [actif]\n"
     "[12] Hyperlink « Désinstallation d'un antivirus tiers »\n[13] Button « Composants d'IA »\n"
     "[16] ListItem « VLC media player, 3.0.24, VideoLAN, ‎03/‎11/‎2026 »\n[18] Button « Autres options (VLC media player) »",
     _J({"decision": "click", "n": 18, "nom": "Autres options (VLC media player)"})),
    ("BUT : désinstaller VLC\nDÉJÀ FAIT : clic sur « Autres options (VLC media player) »\n" + _FEN_DEF
     + "[1] Button « Retour »\n[6] Edit « Rechercher »  = « VLC »\n[7] ListItem « Applications » [actif]\n"
     "[16] ListItem « VLC media player, 3.0.24, VideoLAN, ‎03/‎11/‎2026 »\n[18] Button « Autres options (VLC media player) » [déjà cliqué]\n"
     "[20] MenuItem « Modifier »\n[22] MenuItem « Désinstaller »",
     _J({"decision": "click", "n": 22, "nom": "Désinstaller"})),
    ("BUT : taper « rendez-vous à 18 h »\nDÉJÀ FAIT : rien\nFENÊTRE : Notepad.exe | « Sans titre - Bloc-notes »\nÉLÉMENTS :\n"
     "[1] TabItem « Sans titre » [actif]\n[2] Edit « Zone de texte »",
     _J({"decision": "type", "text": "rendez-vous à 18 h"})),
    ("BUT : baisser la luminosité de l'écran\nDÉJÀ FAIT : rien\n" + _FEN_DEF
     + "[1] ListItem « Système » [actif]\n[2] Slider « Luminosité »  = 80\n[3] Button « Éclairage nocturne »\n[4] ComboBox « Mise à l'échelle »",
     _J({"decision": "regler", "n": 2, "nom": "Luminosité", "valeur": 55})),
    ("BUT : augmenter la luminosité\nDÉJÀ FAIT : rien\n" + _FEN_DEF
     + "[1] ListItem « Système » [actif]\n[2] Slider « Luminosité »  = 40\n[3] Button « Éclairage nocturne »",
     _J({"decision": "regler", "n": 2, "nom": "Luminosité", "valeur": 70})),
    ("BUT : baisser la luminosité de l'écran\nDÉJÀ FAIT : réglage de « Luminosité » à 55\n" + _FEN_DEF
     + "[1] ListItem « Système » [actif]\n[2] Slider « Luminosité »  = 55\n[3] Button « Éclairage nocturne »",
     _J({"decision": "done"})),
    ("BUT : aller dans la section Impressions\nDÉJÀ FAIT : rien\n" + _FEN_DEF
     + "[1] ListItem « Accueil » [actif]\n[2] ListItem « Système »\n[3] ListItem « Bluetooth et appareils »\n[4] Button « Retour »",
     _J({"decision": "impossible", "say": "Je ne vois pas « Impressions » dans cette fenêtre."})),
]

EXEMPLES_CIBLE = [
    ("BUT : aller dans la section Système", _J({"cible": "Système"})),
    ("BUT : aller dans Applications installées pour désinstaller un logiciel", _J({"cible": "Applications installées"})),
    ("BUT : désinstaller VLC", _J({"cible": "VLC"})),
    ("BUT : aller dans l'onglet Actualités", _J({"cible": "Actualités"})),
    ("BUT : cliquer sur le bouton Enregistrer", _J({"cible": "Enregistrer"})),
    ("BUT : taper « bonjour tout le monde »", _J({"cible": "texte tapé"})),
]

MESSAGES_BASE = [{"role": "system", "content": SYSTEM_PROMPT}]
for _u, _a in EXEMPLES_COMMANDES + EXEMPLES_NAVIGATION + EXEMPLES_CIBLE:
    MESSAGES_BASE.append({"role": "user", "content": _u})
    MESSAGES_BASE.append({"role": "assistant", "content": _a})

# --- retrieval d'exemples par GRAPPES (banc du 19/12, suite de l'analyse externe) ---
# Les 74 exemples de commande sont regroupés en petites grappes sémantiques
# (MiniLM, k-means) ; chaque dictée n'injecte que SA grappe. Quantifié et non
# dynamique : le préfixe d'une grappe est IDENTIQUE d'un appel à l'autre, donc
# le cache de préfixe de llama-server reste chaud et la latence ne bouge pas
# (un vrai voisin-le-plus-proche par dictée re-préfillait 3-4 s à chaque fois,
# mesuré : le préfill chaud ne tourne qu'à ~200 tokens/s sur la 1650). Les
# exemples de navigation et de cible sont peu nombreux : toujours là.
GRAPPES = {"prêt": False, "actif": False, "mode": "", "messages": []}


def _préparer_grappes(cfg: dict):
    """Choix des exemples injectés, mesuré au banc du 19/12 (point 5 de
    l'analyse externe). Deux modes :
    - "dedupliqués" (RETENU) : les quasi-doublons d'exemples quittent le
      PRÉFIXE UNIQUE (greedy cosinus). Le serveur garde UN cache de préfixe
      chaud : latence inchangée, prompt plus court, démarrage plus court.
    - "grappes" : chaque dictée reçoit sa grappe. DISQUALIFIÉ pour la latence :
      mesuré à 4-6 s à chaque changement de grappe, MÊME entre grappes déjà
      chaudes (build b10338 : --cache-ram ne restitue pas assez vite). Le code
      reste pour un serveur futur qui saura.
    - "tout" : comme avant. Repli silencieux si MiniLM ne charge pas."""
    if GRAPPES["prêt"]:
        return
    GRAPPES["prêt"] = True
    mode = cfg.get("exemples_mode", "tout")
    if not cfg.get("exemples_retrieval", True) or mode == "tout":
        return
    try:
        import numpy as np

        import appsearch
        encoder = appsearch._modele()  # fonction : liste de textes -> vecteurs normalisés
        if encoder is None:
            return
        paires = [(u, a) for u, a in EXEMPLES_COMMANDES]
        X = np.array(encoder([u for u, _ in paires]))
        nav_cible = []
        for u, a in EXEMPLES_NAVIGATION + EXEMPLES_CIBLE:
            nav_cible += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
        préfixe = [MESSAGES_BASE[0]] + nav_cible

        if mode == "grappes":
            groupes = _bisecter(X, max_par_grappe=int(cfg.get("exemples_max_grappe", 14)))
            centres = np.array([X[g].mean(0) for g in groupes])
            grappes = []
            for g in groupes:
                messages = []
                for (u, a) in [paires[i] for i in g]:
                    messages += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
                grappes.append(messages)
            GRAPPES.update(actif=True, mode="grappes", messages=préfixe,
                           grappes=grappes, centres=centres, encoder=encoder)
            return
        if mode == "dedupliqués":
            seuil = float(cfg.get("exemples_seuil", 0.85))
            gardés, vecteurs = [], []

            def protégé(réponse: str) -> bool:
                # les exemples « ne rien faire », les questions et le stop sont la
                # famille de SÉCURITÉ : leurs textes se ressemblent tous, un
                # dédoublonnage les écrase et le bruit repasse à l'action (mesuré :
                # « The Jasper » ouvrait une application)
                return ('"action":"ignore"' in réponse.replace(" ", "") or '"ask"' in réponse
                        or '"action":"stop"' in réponse)

            for i, x in enumerate(X):
                réponse = paires[i][1].replace(" ", "").lower()
                if protégé(réponse) or all(float(x @ v) < seuil for v in vecteurs):
                    gardés.append(i)
                    vecteurs.append(x)
            messages = []
            for i in gardés:
                u, a = paires[i]
                messages += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
            GRAPPES.update(actif=True, mode="dedupliqués",
                           messages=préfixe + messages, gardés=gardés, encoder=encoder)
            return
    except Exception:
        pass
    GRAPPES.update(actif=False, mode="tout")


def _bisecter(X, max_par_grappe: int, k_max: int = 16) -> list:
    """k-means PAR BISECTION : on coupe toujours le plus gros groupe en deux
    jusqu'à ce qu'aucun ne dépasse la taille voulu. Un k-means plat donnait des
    grappes de 1 et de 35 (les exemples de navigation se ressemblent trop)."""
    import numpy as np

    rng = np.random.default_rng(0)
    groupes = [np.arange(len(X))]
    while len(groupes) < k_max:
        c = max(range(len(groupes)), key=lambda i: len(groupes[i]))
        if len(groupes[c]) <= max_par_grappe:
            break
        sous = X[groupes[c]]
        centres = sous[rng.choice(len(sous), 2, replace=False)]
        étiquettes = np.zeros(len(sous), dtype=int)
        for _ in range(30):
            dist = ((sous[:, None, :] - centres[None, :, :]) ** 2).sum(-1)
            étiquettes = dist.argmin(1)
            if len(set(étiquettes.tolist())) < 2:
                break
            centres = np.array([sous[étiquettes == t].mean(0) if (étiquettes == t).any() else centres[t]
                                for t in (0, 1)])
        g = groupes.pop(c)
        groupes += [g[étiquettes == 0], g[étiquettes == 1]]
    return groupes


def _messages_commande(dicté: str, contexte: str) -> list:
    """Le préfixe choisi pour les commandes (repli : tout)."""
    if not GRAPPES["actif"]:
        return MESSAGES_BASE
    if GRAPPES["mode"] == "dedupliqués":
        return GRAPPES["messages"]
    if GRAPPES["mode"] == "grappes":
        try:
            x = GRAPPES["encoder"]([f"{contexte}\n{dicté}".strip()])
            c = int(((GRAPPES["centres"] - x) ** 2).sum(-1).argmin())
            return GRAPPES["messages"] + GRAPPES["grappes"][c]
        except Exception:
            return MESSAGES_BASE
    return MESSAGES_BASE


class Agent:
    def __init__(self, cfg: dict):
        self.port = int(cfg.get("llama_port", 8317))
        self.base = f"http://127.0.0.1:{self.port}"
        self.max_lignes = int(cfg.get("nav_max_lignes", 26))
        # PAS de catalogue de noms d'apps dans le prompt : il noyait le petit
        # modèle (commandes de base ratées en Live #9). Le lanceur
        # (actions.ouvrir_app) résout toute app via docs/apps-installees.json.
        _préparer_grappes(cfg)
        self.brut = ""      # dernière réponse brute (journal)
        self.duree = 0.0    # durée du dernier appel
        self.tokens = {}
        self.tronque = False

    # --- appel brut ---
    def _chat(self, schema: dict, message: str, max_tokens: int, temperature: float = 0.1,
              messages: list | None = None):
        corps = {
            "messages": (messages if messages is not None else MESSAGES_BASE)
            + [{"role": "user", "content": message}],
            "temperature": temperature,
            "max_tokens": max_tokens,
            # format OpenAI IMBRIQUÉ : c'est le seul que llama-server applique
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "reponse", "strict": True, "schema": schema}},
        }
        t0 = time.perf_counter()
        r = requests.post(f"{self.base}/v1/chat/completions", json=corps, timeout=120)
        if r.status_code == 400:
            corps["response_format"] = {"type": "json_object"}
            r = requests.post(f"{self.base}/v1/chat/completions", json=corps, timeout=120)
        self.duree = time.perf_counter() - t0
        if r.status_code != 200:
            raise RuntimeError(f"llama-server {r.status_code} : {r.text[:160]}")
        data = r.json()
        choix = data["choices"][0]
        self.brut = choix["message"]["content"] or ""
        self.tokens = data.get("usage", {})
        self.tronque = choix.get("finish_reason") == "length"
        return self.brut

    def _lire(self, brut: str) -> dict | None:
        """Strict : l'objet JSON complet, ou rien. On ne fouille JAMAIS l'intérieur
        d'un JSON tronqué (Live #13 : les arguments d'une étape interne étaient
        pris pour une décision)."""
        if self.tronque:
            return None
        try:
            obj = json.loads(brut)
        except ValueError:
            return None
        return obj if isinstance(obj, dict) else None

    # --- mode COMMANDE ---
    def decide(self, dicté: str, contexte: str = "") -> dict | None:
        message = (contexte + "\n" if contexte else "") + f"DICTÉ : « {dicté} »"
        return self._lire(self._chat(SCHEMA_COMMANDE, message, max_tokens=320,
                                     messages=_messages_commande(dicté, contexte)))

    def préchauffer_grappes(self):
        """Met TOUTES les grappes dans le cache de préfixe du serveur
        (--cache-ram en garde plusieurs). Sans effet en mode dedupliqués (UN
        seul préfixe, déjà chauffé par le préchauffage normal). Appelé en fond
        au démarrage ; une grappe jamais utilisée ne coûte rien."""
        if not GRAPPES["actif"] or GRAPPES["mode"] != "grappes":
            return 0
        n = 0
        for g in GRAPPES.get("grappes", []):
            try:
                self._chat(SCHEMA_COMMANDE, "préchauffage", max_tokens=1,
                           messages=GRAPPES["messages"] + g)
                n += 1
            except Exception:
                break
        return n

    # --- mode NAVIGATION ---
    def naviguer(self, but: str, fait: list, vue: str, curseur: bool = True) -> dict | None:
        """curseur = un curseur est affiché (fait vérifié par l'appelant) : sans
        lui, « regler » n'est pas proposé (SCHEMA_NAVIGATION_SANS_REGLER)."""
        fait_txt = " ; ".join(fait[-6:]) if fait else "rien"
        message = f"BUT : {but}\nDÉJÀ FAIT : {fait_txt}\n" + ("" if curseur else "(aucun curseur n'est affiché dans cette fenêtre)\n") + vue
        schema = SCHEMA_NAVIGATION if curseur else SCHEMA_NAVIGATION_SANS_REGLER
        return self._lire(self._chat(schema, message, max_tokens=90, temperature=0.1))

    # --- mode CIBLE ---
    def extraire_cible(self, but: str) -> str:
        """Le modèle NOMME la cible exacte du but (la partie sémantique) ; le
        code se charge ensuite de vérifier un fait : cette cible est-elle
        active ou vient-elle d'être cliquée ? Mesuré le 17/12 : une question
        oui/non « but atteint ? » échoue avec ce modèle (biais du oui, 5-6/8) ;
        nommer la cible réussit à chaque fois."""
        d = self._lire(self._chat(SCHEMA_CIBLE, f"BUT : {but}", max_tokens=30, temperature=0.0))
        return (d or {}).get("cible", "") or ""

    def boucle_navigation(self, but: str, hwnd: int, journal=None, max_etapes: int = 6,
                          delai_max: float = 45.0, app: str = "") -> dict:
        """Observe la fenêtre, demande UN geste au cerveau, l'exécute, regarde
        l'écran, recommence tant que la cible n'est pas active. S'arrête sur
        done / impossible / wait, un geste déjà fait, ou plafond."""
        import screen
        import win32gui

        import actions

        journal = journal or (lambda m: None)
        if not hwnd or not win32gui.IsWindow(hwnd):
            return {"ok": False, "message": "fenêtre introuvable pour cette navigation"}
        t0 = time.time()

        def noms(o) -> frozenset:
            return frozenset((e.type, e.name[:60]) for e in o.elements)

        def regarder(avant=None, delai: float = 4.0, calmer: float = 2.5):
            """Attend que la fenêtre soit lisible, et (si avant est donné) que
            l'écran ait changé à la suite du geste (certaines pages mettent
            plus de 3 s à se charger). Si la fenêtre visée disparaît ou se lit
            mal (changement de page), on la retrouve par le nom de son app.
            Puis on attend que l'écran SE STABILISE (deux lectures identiques) :
            une liste filtrée met 1 à 2 s à se remettre à jour, et montrée
            avant, elle faisait retaper la recherche."""
            nonlocal hwnd
            if time.time() - actions.OUVERTURES.get(hwnd, 0.0) < 15.0:
                delai = max(delai, 8.0)  # fenêtre toute juste ouverte : ses pages sont lentes
            debut = time.time()
            obs = screen.observer(hwnd)
            while time.time() - debut < delai and (len(obs.elements) < 5
                                                   or (avant is not None and obs.empreinte() == avant)):
                time.sleep(0.15)
                if app and len(obs.elements) < 5:
                    # la fenêtre visée a disparu ou n'est plus une fenêtre de
                    # l'app (changement de page) : on prend celle d'après son nom
                    hs = actions.fenetres_de_app(app)
                    if hs and hwnd not in hs:
                        journal(f"nav : fenêtre retrouvée ({hwnd} -> {hs[0]}) pour « {app} »")
                        hwnd = hs[0]
                obs = screen.observer(hwnd)
            fin = time.time() + calmer
            précédente = obs.empreinte()
            while time.time() < fin:
                time.sleep(0.35)
                neuve = screen.observer(hwnd)
                if len(neuve.elements) >= 5 and neuve.empreinte() == précédente:
                    break
                précédente, obs = neuve.empreinte(), neuve
            if len(obs.elements) < 5:
                journal(f"nav : écran peu lisible | fenêtre {hwnd} « {win32gui.GetClassName(hwnd)} » "
                        f"« {win32gui.GetWindowText(hwnd)[:30]} » | {len(obs.elements)} éléments | erreur={obs.erreur!r}")
            return obs

        try:
            cible = self.extraire_cible(but)
        except Exception as e:  # serveur arrêté, contexte trop petit…
            journal(f"ERREUR cerveau (cible) : {e}")
            return {"ok": False, "message": "le cerveau n'a pas répondu, je n'ai rien fait", "fait": []}
        journal(f"nav cible=« {cible} » ({self.duree:.2f}s)")
        fait: list[str] = []
        deja_vus: set = set()   # éléments cliqués
        sans_effet: set = set() # éléments cliqués sans que l'écran change
        clics_souris: set = set()  # éléments déjà cliqués avec un vrai clic souris
        gestes: set = set()     # raccourcis / frappes déjà faits
        cliqués: list[str] = []  # noms des éléments cliqués AVEC effet (le parcours suivi)
        # but destructeur (« désinstaller VLC ») : JAMAIS de « fait » sur une
        # présomption (menu ouvert, geste re-demandé). Réussi = le clic
        # destructeur a été confirmé et fait ; refusé = dit honnêtement.
        destructeur = bool(_BUT_DESTRUCTEUR.search(but))

        def arrete() -> str:
            if not fait:
                return f"je me suis arrêté avant de {but} : rien n'a été lancé"
            return (f"« {but} » : je me suis arrêté, aucune commande destructrice n'a été confirmée "
                    f"(gestes faits : {' ; '.join(fait)[:160]})")

        cherchés: set = set()  # textes déjà tapés dans le champ de recherche de la page

        def chercher_dans_liste(obs) -> bool:
            """Les FAITS sont évalués par recherche_page() ; ici on agit."""
            champ, texte = recherche_page(obs, cible, cherchés)
            if champ is None:
                return False
            journal(f"nav : liste coupée et « {texte} » absent des lignes lues -> recherche tapée dans « {champ.name} »")
            deja_vus.add((champ.type, champ.name[:60]))
            if not actions.cliquer_element(champ, obs).startswith("clic ("):
                return False
            if actions.clavier_vers(hwnd, touches="^a", cible_nom=obs.titre):
                return False
            if actions.clavier_vers(hwnd, texte=texte, cible_nom=obs.titre):
                return False
            cherchés.add(texte)
            fait.append(f"recherche « {texte} » tapée dans « {champ.name[:30]} »")
            return True

        def illisible(obs_v) -> bool:
            """L'écran ne se lit plus (0 élément) : on ne demande RIEN au cerveau
            sur une vue vide (mesuré le 18/12 : les Paramètres venaient d'être
            ouverts, 0 élément visible, il a répondu « done » : faux succès)."""
            return not obs_v.elements

        obs = regarder(delai=4.0)
        if illisible(obs):
            obs = regarder(delai=8.0)  # une application qui démarre met parfois plus de 4 s à se laisser lire
            if illisible(obs):
                journal("nav : écran illisible, je m'arrête sans rien demander au cerveau")
                return {"ok": False, "message": f"je n'ai pas pu lire la fenêtre pour « {but} » : rien fait", "fait": fait}
        avant_geste = None       # éléments présents AVANT le dernier geste
        for _ in range(max_etapes):
            if time.time() - t0 > delai_max:
                journal("navigation : délai dépassé")
                return {"ok": False, "message": "navigation trop longue, je m'arrête", "fait": fait}
            if cible and cible_active(cible, obs, fait, but):
                journal(f"navigation ok (cible active) : {but}")
                return {"ok": True, "message": f"{but} : fait", "fait": fait, "hwnd": hwnd}
            if chercher_dans_liste(obs):
                avant_geste = noms(obs)
                obs = regarder(None, delai=0.8, calmer=3.0)
                if illisible(obs) and illisible(obs := regarder(None, delai=3.0)):
                    return {"ok": False, "message": "la fenêtre est devenue illisible : je m'arrête", "fait": fait}
                continue
            # ce qui vient d'APPARAÎTRE (un menu ouvert) est toujours montré :
            # classé par ressemblance avec le but, « Désinstaller » était coupé
            apparus = frozenset() if avant_geste is None else noms(obs) - avant_geste
            vue = obs.texte(max_lignes=self.max_lignes, but=cible or but, deja=deja_vus, nouveaux=apparus,
                            cible=_mots_cible(cible))
            journal(f"nav vue :\n{vue}\nnav (fin de la vue)")
            # fait de l'écran : un curseur est-il affiché ? Sinon « regler » n'est
            # même pas proposé au cerveau (mesuré le 18/12 : « baisser la luminosité »
            # depuis la page d'accueil donnait « regler » sur n'importe quel nom)
            try:
                d = self.naviguer(but, fait, vue, curseur=curseur_affiché(obs))
            except Exception as e:  # serveur arrêté, vue plus grande que le contexte…
                journal(f"ERREUR cerveau (navigation) : {e}")
                return {"ok": False, "message": "le cerveau n'a pas pu lire l'écran, je m'arrête (rien d'autre fait)", "fait": fait}
            journal(f"nav action brut={self.brut!r} ({self.duree:.2f}s, écran {obs.duree:.2f}s) fait={fait}")
            if d is None:
                return {"ok": False, "message": "réponse du cerveau illisible, j'arrête", "fait": fait}
            decision = d.get("decision")
            if decision == "done":
                if destructeur:
                    return {"ok": False, "message": arrete(), "fait": fait}
                journal(f"navigation ok (done) : {but}")
                return {"ok": True, "message": f"{but} : fait", "fait": fait, "hwnd": hwnd}
            if decision == "impossible":
                return {"ok": False, "message": d.get("say") or f"je n'ai pas trouvé comment {but}", "fait": fait}
            if decision == "wait":
                return {"ok": True, "wait": d.get("say") or "une information dictée",
                        "message": d.get("say", ""), "fait": fait}

            if decision == "click":
                el = _element_choisi(obs, d)
                if el is None:
                    fait.append(f"le numéro {d.get('n')} n'existe pas dans la liste")
                    continue
                cle = (el.type, el.name[:60])
                if cle in sans_effet:
                    # Ce clic n'a rien changé et le cerveau le redemande.
                    # 1. un HOMONYME de même nom, autre type (la carte « Écran » quand
                    #    le bouton « Écran » de l'en-tête ne fait rien) ;
                    # 2. l'élément PORTE la cible et le vrai clic souris a échoué
                    #    aussi : on était déjà sur place (le fil d'Ariane d'une page
                    #    courante). Avant le 18/12 on cherchait d'abord un nom
                    #    « voisin » : on ouvrait la liste « Résolution de l'écran » ;
                    # 3. un nom qui CONTIENT le mot, liste ou bouton seulement ;
                    # 4. sinon on retente plus bas avec un vrai clic souris.
                    nom = (d.get("nom") or el.name)[:60]
                    candidats = [e for e in obs.elements if (e.type, e.name[:60]) not in deja_vus
                                 and e.type in _NAVIGUABLES and _meme_nom_elargi(nom, e.name)]
                    autre = next((e for e in candidats if _mots(e.name) == _mots(nom)), None)
                    porte_cible = bool(cible and not destructeur and _porte(el.name, _mots_cible(cible)))
                    if autre is None and porte_cible and cle in clics_souris:
                        journal(f"nav : « {el.name[:40]} » porte la cible et ne réagit à aucun clic -> déjà fait")
                        return {"ok": True, "message": f"{but} : déjà fait", "fait": fait, "hwnd": hwnd}
                    if autre is None and not porte_cible and candidats:
                        autre = candidats[0]
                    if autre is not None:
                        journal(f"nav : « {el.name[:40]} » sans effet, essai de l'homonyme {autre.type} « {autre.name[:40]} »")
                        el, cle = autre, (autre.type, autre.name[:60])
                    elif cle in clics_souris:
                        return {"ok": False, "message": f"bloqué sur « {but} » : le clic sur « {el.name[:40]} » ne fait rien", "fait": fait}
                if cle in deja_vus and cle not in sans_effet:
                    # le cerveau re-demande un clic déjà fait avec effet : c'est
                    # terminé SEULEMENT si cet élément est la cible (il est
                    # maintenant actif). Sinon il tourne en rond : échec honnête.
                    if cible and not destructeur and _porte(el.name, _mots_cible(cible)):
                        journal(f"nav : « {el.name[:40]} » est la cible et elle est cliquée -> terminé")
                        return {"ok": True, "message": f"{but} : fait", "fait": fait, "hwnd": hwnd}
                    return {"ok": False, "message": arrete() if destructeur else f"je n'ai pas réussi à {but} (le cerveau recommence le même clic)", "fait": fait}
                souris = cle in sans_effet   # le clic sémantique a échoué sur cet élément
                avant = obs.empreinte()
                avant_geste = noms(obs)
                journal(f"nav clic n={el.index} {el.type} « {el.name[:50]} »{' (souris)' if souris else ''}")
                dangereux = bool(actions.DANGEREUX.search(el.name or ""))
                msg = actions.cliquer_element(el, obs, force_souris=souris,
                                              contexte=cliqués[-1] if (dangereux and cliqués) else "")
                deja_vus.add(cle)
                if not msg.startswith("clic ("):
                    if dangereux:
                        # le clic destructeur a été REFUSÉ : on referme le menu en
                        # recliquant ce qui l'avait ouvert. (Pas Échap : dans les
                        # Paramètres c'est « Retour », la page changeait.)
                        if el.type == "MenuItem" and cliqués:
                            ouvreur = next((e for e in obs.elements if e.name[:60] == cliqués[-1][:60]
                                            and not actions.DANGEREUX.search(e.name or "")), None)
                            if ouvreur is not None:
                                journal(f"nav : menu refermé (re-clic sur « {ouvreur.name[:40]} »)")
                                actions.cliquer_element(ouvreur, obs)
                        fait.append(f"refusé : clic sur « {el.name[:40]} »")
                    return {"ok": False, "message": msg, "fait": fait}
                if el.type == "Edit":
                    # un clic sur un champ ne change rien de visible : il prend
                    # le focus clavier, c'est tout. Pas de relecture (une page
                    # lourde coûte 2 s à lire) ni de re-clic souris : le cerveau
                    # voit le champ [déjà cliqué] et tape.
                    fait.append(f"clic sur « {el.name[:40]} »")
                    cliqués.append(el.name)
                    continue
                if dangereux:
                    mots = _mots_cible(cible)
                    # le contrôle destructeur ne nomme pas la cible (« Désinstaller »
                    # dans le menu d'une ligne de liste) : il faut que le PARCOURS
                    # ait passé par elle (le « ⋯ » de « VLC media player »), sinon
                    # c'est le menu d'une AUTRE application (mesuré le 18/12 : le
                    # cerveau ouvrait le « ⋯ » de 7-Zip pour « désinstaller VLC »).
                    passé = any(_porte(n, mots) for n in cliqués) or (
                        not cliqués and any(_porte(e.name, mots) and not getattr(e, "liste_coupee", False)
                                            for e in obs.elements))
                    if not passé:
                        journal(f"nav : clic destructeur REFUSÉ, le parcours n'a pas passé par « {cible} » (cliqués : {cliqués})")
                        return {"ok": False, "message": f"je n'ai rien lancé : « {but} » alors que le menu ouvert "
                                f"est celui de « {cliqués[-1][:40] if cliqués else '?'} »", "fait": fait}
                    # confirmé et cliqué : la suite (confirmation de Windows,
                    # assistant de désinstallation) se passe dans SA fenêtre
                    journal(f"navigation : action destructrice confirmée et faite : « {el.name[:40]} »")
                    fait.append(f"clic confirmé sur « {el.name[:40]} »")
                    return {"ok": True, "message": f"{but} : lancé. Windows peut demander une dernière confirmation dans sa fenêtre.",
                            "fait": fait, "hwnd": hwnd}
                obs = regarder(avant)
                if souris:
                    clics_souris.add(cle)
                elif obs.empreinte() == avant and "(toggle)" not in msg and el.type not in _BASCULES:
                    # le clic sémantique (Invoke/Select) n'a rien changé en 4 s :
                    # on retente tout de suite avec un vrai clic souris, mais
                    # seulement sur un élément TOUJOURS LÀ (même place : sinon
                    # l'écran a bougé autrement). Jamais sur une bascule : un
                    # second clic déferait la première.
                    actuel = next((e for e in obs.elements if (e.type, e.name[:60]) == cle), None)
                    if actuel is not None and time.time() - actions.OUVERTURES.get(hwnd, 0.0) < 15.0:
                        # fenêtre toute juste ouverte : sa page est lente à changer, le
                        # clic sémantique a peut-être pris (mesuré le 18/12)
                        tard = regarder(avant, delai=4.0)
                        if tard.empreinte() != avant:
                            journal(f"nav : « {el.name[:40]} » : le clic sémantique a pris, avec du retard")
                            obs = tard
                            msg = f"clic (retardé) sur « {el.name[:40]} »"
                            actuel = None
                    if actuel is not None:
                        journal(f"nav : « {el.name[:40]} » sans effet au clic sémantique, vrai clic souris")
                        clics_souris.add(cle)
                        msg = actions.cliquer_element(actuel, obs, force_souris=True)
                        if not msg.startswith("clic ("):
                            # la fenêtre refuse le premier plan : un clic sémantique,
                            # lui, marche sans être devant, on le retente une fois
                            journal(f"nav : pas de premier plan pour « {el.name[:40]} », second essai du clic sémantique")
                            clics_souris.discard(cle)
                            msg = actions.cliquer_element(actuel, obs)
                            if not msg.startswith("clic ("):
                                tard = regarder(avant, delai=3.0)
                                if tard.empreinte() == avant:
                                    return {"ok": False, "message": msg, "fait": fait}
                                msg = f"clic (retardé) sur « {el.name[:40]} »"
                        obs = regarder(avant)
                entree = f"clic sur « {el.name[:40]} »"
                if obs.empreinte() == avant:
                    entree += " (sans effet)"
                    sans_effet.add(cle)
                else:
                    cliqués.append(el.name)
                fait.append(entree)
            elif decision in ("keys", "type"):
                geste = ("keys", d.get("keys", "")) if decision == "keys" else ("type", d.get("text", ""))
                if decision == "type" and not texte_ancré(d.get("text", ""), but):
                    # le texte tapé en navigation doit venir du BUT (mesuré le 18/12 :
                    # « aller dans la section Écran » donnait « type : bonjour tout le
                    # monde », un texte d'exemple, avec la barre de recherche de l'en-tête
                    # au focus). On ne tape rien et on le dit au cerveau.
                    journal(f"nav : frappe refusée, texte absent du but : « {str(d.get('text'))[:40]} »")
                    fait.append(f"frappe refusée : « {str(d.get('text'))[:30]} » n'est pas dans le but")
                    continue
                if geste in gestes:
                    if destructeur:
                        return {"ok": False, "message": arrete(), "fait": fait}
                    journal("nav : geste clavier déjà fait, le cerveau le re-demande -> terminé")
                    return {"ok": True, "message": f"{but} : fait", "fait": fait, "hwnd": hwnd}
                if destructeur and not (actions.DEMANDER_CONFIRMATION
                                        and actions.DEMANDER_CONFIRMATION(f"{decision} ({geste[1][:30]}) pour « {but} »")):
                    # un raccourci ou une frappe peut détruire (Suppr, Ctrl+X…) :
                    # sur un but destructeur, il se confirme comme un clic
                    return {"ok": False, "message": f"frappe refusée : « {but} » demande une confirmation", "fait": fait}
                avant_geste = noms(obs)
                décision_onglet, contenu_onglet = None, ""
                if decision == "type" and actions.est_blocnotes(hwnd):
                    # Bloc-notes à onglets : zone lue puis décision (direct /
                    # réutiliser le nôtre / onglet neuf vérifié), sinon rien
                    ok_onglet, msg_onglet, décision_onglet, contenu_onglet = actions.préparer_blocnotes(hwnd)
                    if not ok_onglet:
                        journal(f"nav : {msg_onglet}")
                        return {"ok": False, "message": msg_onglet, "fait": fait}
                if decision == "keys":
                    refus = actions.blocnotes_touche_refusée(hwnd, d.get("keys", ""))
                    if refus:
                        journal(f"nav : {refus}")
                        return {"ok": False, "message": refus, "fait": fait}
                msg = actions.clavier_vers(hwnd, touches=d.get("keys", ""), texte=d.get("text", ""), cible_nom=obs.titre)
                if not msg and décision_onglet is not None:
                    actions.BLOCNOTES_ONGLET[hwnd] = contenu_onglet + d.get("text", "")
                if msg:
                    return {"ok": False, "message": msg, "fait": fait}
                gestes.add(geste)
                fait.append(f"raccourci {d.get('keys')}" if decision == "keys" else "texte tapé")
                obs = regarder(None, delai=0.8, calmer=3.0)
            elif decision == "regler":
                el = _element_choisi(obs, d)
                if el is not None and el.type != "Slider":  # le nom doit désigner un curseur
                    el = next((e for e in obs.elements if e.type == "Slider" and _nom_dans(d.get("nom") or "", e.name)), None)
                if el is None:
                    visé = obs.element(d.get("n"))
                    if visé is not None:
                        # « regler » sur « Éclat, 4 images, sons » (une carte de la page
                        # d'accueil) au lieu du curseur « Luminosité » : on le montre
                        # [déjà cliqué] pour que le cerveau choisisse autre chose (mesuré
                        # le 18/12 : six fois le même geste jusqu'au plafond)
                        deja_vus.add((visé.type, visé.name[:60]))
                    fait.append(f"aucun curseur ne correspond à « {d.get('nom')} »")
                    continue
                valeur = d.get("valeur")
                sens = _sens_du_but(but)   # "" | "baisser" | "augmenter"
                if sens and isinstance(valeur, (int, float)) and isinstance(el.valeur, (int, float)) and valeur != el.valeur:
                    contraire = valeur > el.valeur if sens == "baisser" else valeur < el.valeur
                    if contraire:
                        # « baisse » alors que le modèle propose PLUS HAUT que la
                        # valeur actuelle (mesuré le 18/12 : luminosité à 20, il
                        # proposait 55, la valeur d'un exemple du prompt). On lui
                        # redonne le fait, il décide encore lui-même.
                        indice = (f"\n(valeur ACTUELLE de « {el.name} » : {el.valeur:g} ; « {sens} » veut dire un nombre "
                                  f"{'PLUS PETIT' if sens == 'baisser' else 'PLUS GRAND'} que {el.valeur:g})")
                        try:
                            d2 = self.naviguer(but, fait, vue + indice) or {}
                        except Exception as e:
                            journal(f"ERREUR cerveau (sens du réglage) : {e}")
                            d2 = {}
                        journal(f"nav : sens contraire ({sens}, actuelle {el.valeur:g}, proposée {valeur}) -> {self.brut!r}")
                        v2 = d2.get("valeur")
                        encore = isinstance(v2, (int, float)) and (v2 > el.valeur if sens == "baisser" else v2 < el.valeur)
                        if d2.get("decision") == "regler" and isinstance(v2, (int, float)) and not encore:
                            valeur = v2
                        else:
                            return {"ok": False, "message": f"je n'ai pas touché à « {el.name} » : {but} alors qu'elle est "
                                    f"déjà à {el.valeur:g}", "fait": fait}
                journal(f"nav regler n={el.index} « {el.name[:50]} » {el.valeur} -> {valeur}")
                avant_geste = noms(obs)
                msg = actions.regler_element(el, valeur)
                if msg.startswith("déjà à"):
                    # le curseur est déjà à son maximum (ou minimum) : rien à
                    # changer, et on le dit au lieu d'annoncer un faux réglage
                    return {"ok": True, "message": msg, "fait": fait, "hwnd": hwnd}
                if not msg.startswith("réglage de"):
                    return {"ok": False, "message": msg, "fait": fait}
                fait.append(msg)
                obs = regarder(None, delai=0.4)
            else:
                return {"ok": False, "message": f"décision de navigation inconnue : {decision}", "fait": fait}
        return {"ok": False, "message": f"je me suis arrêté : « {but} » non atteint après {max_etapes} gestes", "fait": fait}


# champs de recherche D'UNE PAGE (jamais celui de l'en-tête des Paramètres,
# « Zone de recherche, Rechercher un paramètre », qui quitte la page)
CHAMPS_RECHERCHE = {"rechercher", "recherche", "rechercher des applications", "search"}


def recherche_page(obs, cible: str, deja_tapés=frozenset()) -> tuple:
    """FAITS pour chercher la cible nous-mêmes dans une page. Retour (champ,
    texte) quand : la page a une liste COUPÉE (non_lues), la cible n'est dans
    aucune ligne lue, la page a son champ « Rechercher », et ce texte n'y a pas
    déjà été tapé. Sinon (None, "").

    Pourquoi le code : le petit modèle n'y pensait pas (mesuré le 18/12 : sur
    la liste non filtrée, il cliquait le bouton d'en-tête puis une ligne au
    hasard, « 7-Zip », pour « désinstaller VLC »). La cible, elle, reste
    nommée par le cerveau ; on ne tape que ce qu'il a nommé."""
    if not getattr(obs, "non_lues", 0) or not cible:
        return None, ""
    mots = _mots_cible(cible)
    if not mots or any(_porte(e.name, mots) for e in obs.elements):
        return None, ""  # déjà dans les lignes lues
    champ = next((e for e in obs.elements if e.type == "Edit"
                  and e.name.strip().lower().rstrip(".") in CHAMPS_RECHERCHE), None)
    if champ is None:
        return None, ""
    texte = " ".join(mots[:3])
    if (champ.texte or "").lower() == texte.lower() or texte in deja_tapés:
        return None, ""  # déjà tapé : la recherche n'a rien donné
    return champ, texte


def _mots(texte: str) -> list:
    import unicodedata

    texte = "".join(c for c in unicodedata.normalize("NFD", texte or "") if unicodedata.category(c) != "Mn").lower()
    return [m for m in re.findall(r"\w+", texte) if m]


def _nom_dans(cible: str, nom: str) -> bool:
    """Les mots de l'un apparaissent-ils en séquence dans l'autre ? Au niveau du
    MOT : « Son » ne matche pas « Personnalisation ». Sert à retrouver un
    élément depuis le nom qu'en donne le cerveau."""
    a, b = _mots(cible), _mots(nom)
    if not a or not b:
        return False
    court, long_ = (a, b) if len(a) <= len(b) else (b, a)
    return any(long_[i:i + len(court)] == court for i in range(len(long_) - len(court) + 1))


# mots d'un but qui ne désignent rien dans la fenêtre (« aller dans la section… »,
# « désinstaller X », « chercher X ») : la cible, c'est le nom, pas le verbe
GENÉRIQUES = {"section", "onglet", "page", "rubrique", "menu", "le", "la", "les", "de", "du", "des", "un", "une",
              "aller", "cliquer", "clique", "sur", "bouton", "dans", "vers", "ouvrir", "ouvre", "faire", "puis",
              "pour", "avec", "et", "au", "aux", "ce", "cette", "fenetre", "exacte",
              "desinstaller", "installer", "chercher", "rechercher", "recherche", "supprimer", "fermer", "ferme",
              "regler", "regle", "taper", "baisser", "augmenter", "monter", "descendre", "lancer", "executer",
              "activer", "cocher", "decocher", "selectionner", "choisir", "afficher", "montrer", "masquer",
              "de", "l", "d", "application", "applications", "app", "logiciel", "programme"}


def _mots_cible(cible: str) -> list:
    return [m for m in _mots(cible) if m not in GENÉRIQUES and len(m) > 1]


# contrôles qu'un second clic déferait ou déplierait : jamais de re-clic souris
# automatique dessus
_BASCULES = {"CheckBox", "RadioButton", "MenuItem", "TreeItem"}
_VERBE_CHERCHE = re.compile(r"\b(cherch|recherch)", re.I)
# but dont la fin ne se déduit PAS de l'écran (un menu ouvert n'est pas une
# désinstallation) : réussi seulement si l'action destructive (contrôle portant
# un nom dangereux) a été confirmée et cliquée. Mots présents dans DANGEREUX.
_BUT_DESTRUCTEUR = re.compile(r"désinstall|desinstall|supprim|effac|déconnecter|deconnecter|réinitialis|reinitiali|formater", re.I)
# but qui vise un RÉGLAGE de Windows : ouvrir les Paramètres se justifie sans
# que l'utilisateur les ait nommés
_RÉGLAGE_SYSTÈME = re.compile(r"luminos|brillance|volume|mode sombre|mode clair|mode nuit|nuit|veille|wi-?fi|"
                              r"bluetooth|resolution|echelle|verrouill", re.I)
# types qu'on accepte comme homonyme d'un clic sans effet (une liste déroulante
# « Résolution de l'écran » n'est PAS « Écran » : le 18/12 elle s'est ouverte)
_NAVIGUABLES = {"ListItem", "Button", "Hyperlink", "TabItem", "MenuItem", "TreeItem", "DataItem"}


def sans_accent(texte: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", texte or "") if unicodedata.category(c) != "Mn").lower()


_VERBE_BAISSE = re.compile(r"\b(baisse|baisser|diminue|diminuer|reduis|reduire|descends|descendre|moins)\b")
_VERBE_AUGMENTE = re.compile(r"\b(augmente|augmenter|monte|monter|plus)\b")


def _sens_du_but(but: str) -> str:
    b = sans_accent(but)
    if _VERBE_BAISSE.search(b):
        return "baisser"
    if _VERBE_AUGMENTE.search(b):
        return "augmenter"
    return ""


# Verbes d'ACTION de la dictée et l'étape qui doit s'en occuper. Si un verbe
# entendu n'est couvert par AUCUNE étape, le plan est incomplet (mesuré le
# 18/12 : « Va dans l'écran des paramètres et règle la luminosité à 60 » donnait
# un plan sans le réglage). On le signale au modèle, qui refait son plan.
def _nav(a: dict, motif: str) -> bool:
    return bool(re.search(motif, sans_accent(str(a.get("goal") or ""))))


VERBES = [
    ("ouvrir ou lancer une application", r"\b(ouvre|ouvrez|ouvrir|lance|lancez|lancer|demarre|demarrer)\b",
     lambda e, a: e in ("open_app", "open_url", "focus_app") or _nav(a, r"ouvr|lancer")),
    ("aller quelque part", r"\b(va|vas|allez|aller)\b",
     lambda e, a: e in ("navigate", "open_app", "focus_app", "open_url")),
    ("chercher", r"\b(cherche|cherches|cherchez|chercher|recherche|rechercher)\b",
     lambda e, a: _nav(a, r"cherch|recherch") or (e == "media" and a.get("op") == "search") or e == "open_url"),
    ("régler, baisser ou augmenter", r"\b(regle|regler|baisse|baisser|augmente|augmenter|monte|monter|diminue|diminuer)\b",
     lambda e, a: _nav(a, r"regl|baiss|augment|luminos") or (e == "media" and a.get("op") in ("volume_up", "volume_down"))
     or (e == "system" and a.get("setting") == "brightness")),
    # réglages directs de Windows (demandés le 19/12 : luminosité, wi-fi, bluetooth,
    # mode avion, son) : chaque verbe doit être couvert par une étape qui S'Y
    # RAPPORTE (mesuré le 19/12 : « baisse la luminosité et coupe le son » perdait
    # le son, parce que l'étape « luminosité » semblait couvrir « coupe »)
    ("activer ou désactiver", r"\b(active|activer|desactive|desactiver|reactive|reactiver)\b",
     lambda e, a: e in ("system", "media", "open_app", "focus_app", "press_keys") or _nav(a, r"activ|desactiv")),
    ("couper", r"\b(coupe|couper)\b",
     lambda e, a: e == "media" or e == "press_keys" or (e == "window" and a.get("op") == "close")
     or _nav(a, r"coup") or (e == "system" and a.get("setting") in ("wifi", "bluetooth", "airplane_mode"))),
    # « notes » dans « bloc-notes » n'est pas le verbe « noter » (mesuré le 18/12 :
    # « Agrandis le bloc-notes » déclenchait une nouvelle réflexion qui inventait
    # « tape bonjour ») ; un nom (« la note », « mes notes ») non plus
    ("taper ou noter un texte", r"(?<!bloc-)(?<!bloc )(?<!\bla )(?<!\bune )(?<!\bmes )(?<!\bma )(?<!\bdes )"
                                r"(?<!\bces )(?<!\bta )(?<!\bsa )(?<!\bnotre )\b(tape|taper|ecris|ecrire|note|notes|notez|noter|saisis)\b",
     lambda e, a: e == "type_text" or _nav(a, r"taper|ecrire")),
    ("fermer", r"\b(ferme|fermer|quitte|quitter)\b",
     lambda e, a: (e == "window" and a.get("op") == "close") or e == "stop"),
    ("agrandir ou réduire une fenêtre", r"\bagrandis|\bmaximise|\breduis|\bminimise",
     lambda e, a: e == "window" and a.get("op") in ("maximize", "minimize")),
    ("jouer ou écouter", r"\b(joue|jouer|ecoute|ecouter)\b", lambda e, a: e == "media"),
]


def couverture(dicté: str, decision: dict) -> list:
    """Verbes d'action de la dictée qu'AUCUNE étape (action principale + plan)
    ne couvre. Liste vide = plan complet. Simple constat de fait : la décision
    reste celle du modèle. Deux exceptions voulues : une étape qui attend un
    texte à dicter (wait) couvre « taper » ; « désinstaller » sans application
    nommée est une question à poser (voir main), pas une étape à ajouter."""
    if not decision or not decision.get("ready"):
        return []
    etapes = [dict(action=decision.get("action"), args=decision.get("args") or {})] + [dict(e) for e in (decision.get("plan") or [])]
    d = _verbes_seuls(sans_accent(dicté or ""))
    manques = []
    for nom, motif, couvert in VERBES:
        if nom.startswith("taper") and decision.get("wait"):
            continue
        if nom == "agrandir ou réduire une fenêtre" and réglage_sans_fenêtre(dicté):
            # « réduis la luminosité » : le verbe porte sur un réglage. Mesuré le
            # 19/12 : l'étape « fenêtre » jugée manquaise poussait le modèle à en
            # ajouter une, et une fenêtre était iconifiée après le réglage
            continue
        if re.search(motif, d) and not any(couvert(e.get("action"), e.get("args") or {}) for e in etapes):
            manques.append(nom)
    return manques


def _verbes_seuls(d: str) -> str:
    """Retire les NOMS qui s'écrivent comme un verbe : « la barre de recherche »,
    « une recherche de poulet » ne commandent pas de chercher (mesuré le 19/12 :
    « écris dans la barre de recherche » réclamait une étape « chercher », et le
    modèle, relancé, ouvrait un moteur de recherche)."""
    return _NOM_RECHERCHE.sub(" ", d)


_NOM_RECHERCHE = re.compile(r"\b(de|la|le|une|un|du|des|les|ma|ta|sa|mon|ton|son|cette|ces|mes|tes|ses|nos|d')\s+recherch(e|es)\b")


def curseur_affiché(obs) -> bool:
    """FAIT de l'écran : la fenêtre montre-t-elle au moins un CURSEUR (Slider) ?
    Sans lui, « regler » n'est pas proposé au cerveau (mesuré le 18/12 : depuis
    la page d'accueil des Paramètres, « baisser la luminosité » donnait « regler »
    sur n'importe quel nom)."""
    return any(e.type == "Slider" for e in obs.elements)


def ordre_dictée(dicté: str, decision: dict) -> list:
    """FAIT : les étapes de navigation dont l'objet est nommé dans la dictée
    suivent-elles l'ordre de la dictée ? Mesuré le 18/12 : « va dans système,
    écran » donnait un plan qui allait dans Écran puis revenait dans Système.
    Retour : la liste des inversions, (mot dicté d'abord, mot dicté ensuite).
    Liste vide = rien à signaler. Une étape dont l'objet n'est pas dans la
    dictée (une étape intermédiaire) n'est pas comparée. La place d'une étape
    est celle de son premier mot objet trouvé dans la dictée (« chercher VLC »
    se place sur « cherche », pas sur « VLC »)."""
    if not decision or not decision.get("ready"):
        return []
    etapes = [dict(action=decision.get("action"), args=decision.get("args") or {})] + [dict(e) for e in (decision.get("plan") or [])]
    mots = _mots(dicté or "")
    placés = []
    for e in etapes:
        if e.get("action") != "navigate":
            continue
        objet = [m for m in _mots(str((e.get("args") or {}).get("goal") or "")) if len(m) >= 3 and m not in _MOTS_GRAMMAIRE]
        for o in objet:
            vus = [i for i, m in enumerate(mots) if len(m) >= 3 and m[:4] == o[:4]]
            if vus:
                placés.append((min(vus), o))
                break
    return [(m2, m1) for (i1, m1), (i2, m2) in zip(placés, placés[1:]) if i2 < i1]


def _meme_nom_elargi(nom: str, candidat: str) -> bool:
    """Même nom, ou un candidat qui CONTIENT tous les mots demandés (la carte
    « Écran et son » pour un « Écran » demandé). Un nom plus COURT que la
    demande n'est PAS un homonyme : le bouton « Applications » d'un fil
    d'Ariane, quand on demande « Applications installées », mène à une AUTRE
    page (mesuré le 18/12 : on remontait à la page mère pour rien)."""
    a, b = _mots(nom), _mots(candidat)
    if not a or not b:
        return False
    return a == b or (len(b) > len(a) and any(b[i:i + len(a)] == a for i in range(len(b) - len(a) + 1)))


def _porte(nom: str, mots: list) -> bool:
    """Le nom de l'élément contient TOUS les mots de la cible, et pas l'inverse :
    « Applications » actif ne réalise pas la cible « Applications installées »
    (faux succès constaté le 17/12 avec une comparaison dans les deux sens)."""
    if not mots:
        return False
    n = set(_mots(nom))
    return all(m in n for m in mots)


def cible_active(cible: str, obs, fait: list, but: str = "") -> bool:
    """Fait vérifié sur l'écran (pas de LLM ici) : un élément ACTIF porte le nom
    de la cible, ou la cible vient d'être cliquée avec effet, ou le texte
    demandé vient d'être tapé."""
    mots = _mots_cible(cible)
    if not mots:
        return False
    if but and _BUT_DESTRUCTEUR.search(but):
        return False  # le but destructeur ne se déduit jamais de l'écran (voir boucle)
    for e in obs.elements:
        if e.actif and _porte(e.name, mots):
            return True
    # « chercher X » : rien à sélectionner, la cible suffit APPARUE dans la
    # fenêtre (la ligne de la liste, une fois la recherche tapée)
    if but and _VERBE_CHERCHE.search(but) and any(_porte(e.name, mots) for e in obs.elements if e.type != "Edit"):
        return True
    for entree in fait:
        if "sans effet" in entree:
            continue
        if entree == "texte tapé" and "texte" in mots:
            return True
        if entree.startswith("raccourci ") and entree[10:].strip() and entree[10:].strip() in cible:
            return True
        if entree.startswith("clic sur « ") and _porte(entree[11:].rstrip(" »"), mots):
            return True
        if entree.startswith("réglage de « ") and _porte(entree[13:].split(" »")[0], mots):
            return True
    return False


def verbe_dans(verbe: str, dicté: str) -> bool:
    """Le mot d'ordre cité par le modèle figure-t-il dans la dictée ? Quatre
    premières lettres égales, OU une lettre de différence : le STT écrit
    « Tap » pour « tape », « Joe » pour « joue », « Écrit » pour « écris »
    (mesuré au banc du 19/12 : le préfixe strict refusait des ordres réels,
    et un refus ici fait perdre la commande, jamais taper par erreur)."""
    v = _mots(verbe or "")
    if not v or len(v[0]) < 3:
        return False
    for m in _mots(dicté):
        if len(m) >= 3 and (m[:4] == v[0][:4] or _à_une_lettre(m, v[0])):
            return True
    return False


def _à_une_lettre(a: str, b: str) -> bool:
    """Deux mots d'au moins 3 lettres diffèrent-ils d'UNE seule lettre
    (substitution, insertion ou suppression) ?"""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    court, long_ = (a, b) if len(a) <= len(b) else (b, a)
    i = j = différences = 0
    while i < len(court) and j < len(long_):
        if court[i] == long_[j]:
            i += 1
            j += 1
            continue
        différences += 1
        if différences > 1:
            return False
        if len(court) == len(long_):
            i += 1
        j += 1
    return différences + (len(long_) - j) + (len(court) - i) <= 1


def _mentionné(nom: str, mots: list) -> bool:
    """Au moins un mot significatif du nom est présent dans la dictée ou la
    fenêtre (4 premières lettres) : « OBS Studio » est mentionné par « obz studio »."""
    return any(len(w) >= 3 and any(len(m) >= 3 and m[:4] == w[:4] for m in mots) for w in _mots(nom or ""))


REFUS_FENÊTRE = "fenêtre"
REFUS_TEXTE = "texte non dicté"
# fait rendu au modèle quand un verbe d'action de la dictée n'est couvert par
# aucune étape : il refait son plan (la décision reste la sienne)
INDICE_PLAN = ("INDICE : la dictée demande « {manques} » mais AUCUNE étape du plan ne s'en occupe. "
               "Réponds avec action = la première étape et plan = les étapes suivantes, dont une s'occupe de « {manques} ».")
INDICE_ORDRE = ("INDICE : la dictée nomme « {avant} » AVANT « {apres} » et les étapes suivent l'ordre de la dictée. "
                "Réponds avec le même plan, mais « {avant} » d'abord et « {apres} » ensuite.")
# mots qui, dans le message de l'assistant, annoncent une étape retirée du plan
_MOTIF_NOTER = r"(?<!-)\b(not(e|es|ez|er|oi|ons)|tap(e|es|er|ez|oi)|ecris|saisi)"
# annonce, dans le message de l'assistant, de chaque opération de fenêtre : ne
# retirer que celle de l'étape écartée (« agrandis… puis ferme-le »)
_MOTIF_FENÊTRE = {"maximize": r"\b(agrandi|maximis)", "minimize": r"\bredui|\bminimis",
                  "close": r"\b(ferm|quitt)", "restore": r"\b(restaur|retabl)"}
_MOTIF_DESTRUCTEUR = r"desinstall|supprim|effac|retir|formater|deconnect|reinitiali"
_MOTIF_FENÊTRE_MOT = re.compile(r"\bfenetr")


def réglage_sans_fenêtre(dicté: str) -> bool:
    """FAIT : la dictée nomme un réglage de Windows (luminosité, volume…) et
    AUCUNE fenêtre : ni le mot « fenêtre », ni une application installée autre
    que les Paramètres. « Réduis la luminosité » porte sur un réglage ;
    « réduis la fenêtre, et baisse la luminosité » ou « réduis Spotify » nomment
    une fenêtre."""
    import actions

    d = sans_accent(dicté or "")
    if not _RÉGLAGE_SYSTÈME.search(d) or _MOTIF_FENÊTRE_MOT.search(d):
        return False
    for w in _mots(dicté):
        nom = actions.app_installee(w) if len(w) >= 3 else ""
        if nom and sans_accent(nom).strip() not in _NOMS_PARAMÈTRES:
            return False
    return True


# les noms que le modèle donne aux Paramètres
_NOMS_PARAMÈTRES = {"parametres", "windows", "settings", "windows settings", "parametres windows"}
# pages des Paramètres : la dictée peut les nommer sans dire « paramètres »
# (« Va dans les applications installées… »)
_PAGE_PARAMÈTRES = re.compile(r"applications?|systeme|reglage|reseau et internet|bluetooth|windows update|"
                              r"personnalisation|accessibilite|comptes|heure et langue|jeux|confidentialit|"
                              r"impression|defauts|\becran\b", re.I)
# opération sur une fenêtre et le mot d'ordre qui la commande : sans lui, le
# modèle agrandissait la fenêtre sur « augmente un peu la luminosité » (mesuré
# le 18/12, Bloc-notes devant)
_VERBES_FENÊTRE = {
    "maximize": (r"\bagrandi|\bmaximis|plein\w* ecran", "agrandir"),
    "minimize": (r"\bredui|\bminimis", "réduire"),
    "close": (r"\bferm|\bquitt", "fermer"),
    "restore": (r"\brestaur|\bretabl", "restaurer"),
}


def verbe_fenêtre(op: str, dicté: str) -> bool:
    motif = _VERBES_FENÊTRE.get(op, ("", ""))[0]
    return not motif or bool(re.search(motif, sans_accent(dicté or "")))


REFUS_RÉGLAGE = "réglage"
REFUS_FENÊTRE_RÉGLAGE = "fenêtre pour un réglage"
REFUS_SENS = "sens contraire"


# réglages directs : le réglage que le modèle a choisi doit être NOMMÉ dans la
# dictée, et le verbe ne doit pas dire le contraire de l'opération proposée
_MOTS_RÉGLAGE = {
    "brightness": r"luminos|brillance|lumi[eè]re",
    "dark_mode": r"mode sombre|sombre|mode clair|\bclair\b|theme|couleur",
    "wifi": r"wi-?fi|ouaifi|ouifi|wiffi|wifi",
    "bluetooth": r"blu\s?-?too|blouto|blutut|bluetoo",
    "airplane_mode": r"avion",
}
_NOMS_RÉGLAGE = {"brightness": "la luminosité", "dark_mode": "le mode sombre", "wifi": "le wi-fi", "bluetooth": "le bluetooth", "airplane_mode": "le mode avion"}
_MOTS_ACTIVER = re.compile(r"\b(active|actives|activez|activer|allume|allumes|allumer|reactive|reactives|reactiver)\b")
_MOTS_COUPER = re.compile(r"\b(desactive|desactives|desactivez|desactiver|coup(e|es|ez|er)|arrete|arret(e|er|ez))\b")
_MOTS_BAISSER = re.compile(r"\b(baisse|baisser|baissez|reduis|reduire|reduit|diminue|diminuer|descends|descendre)\b")
_MOTS_AUGMENTER = re.compile(r"\b(augmente|augmenter|augmentez|monte|monter|remonte|remonter)\b")
_MOTS_REMETTRE = re.compile(r"\b(remets|remettre|retabli|retablis|retablir|reactive|reactives|reactiver)\b")


def réglage_nommé(réglage: str, dicté: str) -> bool:
    """FAIT : le réglage choisi par le modèle est-il nommé dans la dictée ?
    « coupe le wi-fi » ne doit jamais couper le bluetooth."""
    motif = _MOTS_RÉGLAGE.get((réglage or "").strip().lower())
    return bool(motif) and bool(re.search(motif, sans_accent(dicté or "")))


def sens_du_réglage(dicté: str, réglage: str, op: str) -> str:
    """FAIT : le verbe de la dictée dit le contraire de l'opération proposée
    (et rien dans la dictée ne va dans son sens). Retour : la phrase du
    contraire, ou « » si rien ne contredit. Une dictée aux deux sens
    (« baisse la luminosité et monte le volume ») ne contredit rien."""
    d = sans_accent(dicté or "")
    oppose = None
    if op == "on" and _MOTS_COUPER.search(d) and not _MOTS_ACTIVER.search(d):
        oppose = "activer"
    elif op == "off" and _MOTS_ACTIVER.search(d) and not _MOTS_COUPER.search(d):
        oppose = "désactiver"
    elif réglage == "brightness" and op == "up" and _MOTS_BAISSER.search(d) and not _MOTS_AUGMENTER.search(d):
        oppose = "baisser"
    elif réglage == "brightness" and op == "down" and _MOTS_AUGMENTER.search(d) and not _MOTS_BAISSER.search(d):
        oppose = "augmenter"
    if oppose is None:
        return ""
    verbe = {"on": "activer", "off": "désactiver", "up": "augmenter", "down": "baisser"}.get(op, op)
    demande = {"activer": "d'activer", "désactiver": "de désactiver", "augmenter": "d'augmenter", "baisser": "de baisser"}[oppose]
    return f"{verbe} {_NOMS_RÉGLAGE.get(réglage, réglage)} : la dictée demande {demande}"
# réglages de Windows qui ne sont PAS le son : une commande qui les nomme ne
# touche jamais au volume (mesuré le 18/12 : « augmente un peu la luminosité »
# donnait media volume_up). Sauf si la dictée parle aussi du son.
_AUTRE_RÉGLAGE = re.compile(r"luminos|brillance|mode sombre|mode clair|mode nuit|veille|wi-?fi|bluetooth|resolution|echelle|verrouill")
_MOTS_DU_SON = re.compile(r"volume|\bson\b|\bsons?\b|fort\b|faible|mute|silenc")


def _contradiction(e: dict, dicté: str) -> tuple:
    """FAIT : l'étape contredit un mot explicite de la dictée. Une fenêtre
    s'agrandit, se réduit ou se ferme sur un mot d'ordre ; on ne touche pas au
    volume d'une dictée qui demande un autre réglage. Retour (motif du refus,
    phrase « non fait », motif du message) ou () si rien ne contredit."""
    a = e.get("args") or {}
    if e.get("action") == "window" and not verbe_fenêtre(a.get("op"), dicté):
        op = a.get("op")
        return REFUS_FENÊTRE, (f"{_VERBES_FENÊTRE.get(op, ('', 'modifier'))[1]} une fenêtre : "
                               "aucun mot d'ordre dans la dictée"), _MOTIF_FENÊTRE.get(op, r"\bfenetre")
    if e.get("action") == "window" and a.get("op") in ("maximize", "minimize", "restore") and réglage_sans_fenêtre(dicté):
        # « réduis la luminosité » : on n'agrandit, ni ne réduit, ni ne restaure
        # une fenêtre pour un réglage (mesuré le 19/12 : étape ajoutée par le
        # modèle après l'indice de plan, et exécutée)
        return (REFUS_FENÊTRE_RÉGLAGE,
                f"{_VERBES_FENÊTRE.get(a.get('op'), ('', 'modifier'))[1]} une fenêtre : la dictée demande un réglage de Windows",
                _MOTIF_FENÊTRE_MOT.pattern)
    if e.get("action") == "media" and a.get("op") in ("volume_up", "volume_down", "sound_off", "sound_on") \
            and _AUTRE_RÉGLAGE.search(sans_accent(dicté or "")) and not _MOTS_DU_SON.search(sans_accent(dicté or "")):
        verbe = {"volume_up": "monter", "volume_down": "baisser", "sound_off": "couper", "sound_on": "rétablir"}.get(a.get("op"), "toucher à")
        return REFUS_RÉGLAGE, f"{verbe} le volume : la dictée demande un autre réglage", "volume"
    if e.get("action") == "media" and a.get("op") in ("sound_off", "sound_on"):
        # mesuré le 19/12 : « remets le son » donnait « mute » trois fois sur trois,
        # quel que soit l'ordre des exemples ; le fait (le verbe) est rendu au modèle
        d = sans_accent(dicté or "")
        if a.get("op") == "sound_off" and _MOTS_REMETTRE.search(d) and not _MOTS_COUPER.search(d):
            return REFUS_SENS, "couper le son : la dictée demande de rétablir", r"volume|son"
        if a.get("op") == "sound_on" and _MOTS_COUPER.search(d) and not _MOTS_REMETTRE.search(d):
            return REFUS_SENS, "rétablir le son : la dictée demande de couper", r"volume|son"
    if e.get("action") == "system":
        contraire = sens_du_réglage(dicté, str(a.get("setting") or ""), str(a.get("op") or ""))
        if contraire:
            # « coupe le wi-fi » answered « on », « augmente la luminosité » answered « down »
            return REFUS_SENS, contraire, r"\b(regl|luminos|wi-?fi|bluetooth|avion)"
    return ()


# faits rendus au modèle quand l'ancrage refuse son action : il décide à nouveau
INDICES_REFUS = {
    REFUS_FENÊTRE: "INDICE : la dictée ne contient aucun mot pour modifier une fenêtre. La luminosité, le wi-fi, le "
                   "bluetooth et le mode avion sont des réglages « system » ; le volume, « media » avec app = \"windows\".",
    REFUS_TEXTE: "INDICE : ce texte n'est pas dans la dictée : on ne tape jamais un texte qui n'a pas été dicté. "
                 "S'il manque, écris-le dans wait.",
    REFUS_RÉGLAGE: "INDICE : la dictée demande un réglage de Windows (luminosité, wi-fi, bluetooth, mode avion…), pas le "
                   "volume : c'est l'action system (tous les réglages, mode sombre compris, sont l'action system).",
    REFUS_FENÊTRE_RÉGLAGE: "INDICE : « réduire », « agrandir » ou « rétablir » porte ici sur un réglage de Windows "
                           "(la luminosité, le volume…), pas sur une fenêtre : la dictée ne nomme aucune fenêtre. "
                           "La luminosité est le réglage « system » brightness ; le volume, « media » avec app = \"windows\".",
    REFUS_SENS: "INDICE : la dictée dit le contraire de l'opération proposée. Regarde le verbe : « active » -> op = on ; "
                "« coupe » ou « désactive » -> op = off ; « augmente » -> up ; « baisse » -> down ; "
                "le son : « coupe » -> media sound_off, « remets » -> media sound_on.",
}


def texte_ancré(texte: str, dicté: str, seuil: float = 0.6) -> bool:
    """FAIT : les mots du texte à taper sont-ils dans la dictée ? On ne tape
    JAMAIS un texte que l'utilisateur n'a pas dicté (mesuré le 18/12 : « note-moi
    ce numéro » donnait « 07 66 12 48 », un numéro venu d'un exemple). Tolérance
    de transcription : mêmes quatre premières lettres, ou chiffres déjà entendus."""
    mots = _mots(texte)
    if not mots:
        return True
    entendus = _mots(dicté)
    chiffres = "".join(re.findall(r"\d+", sans_accent(dicté or "")))
    trouvés = sum(1 for m in mots if m in entendus or (len(m) >= 4 and any(len(x) >= 4 and m[:4] == x[:4] for x in entendus))
                  or (m.isdigit() and m in chiffres))
    return trouvés / len(mots) >= seuil


def _sans_clauses(dire: str, motif: str) -> str:
    """Retire du message les propositions qui annoncent une étape retirée (« …,
    et je désinstalle VLC ») : l'assistant ne dit jamais ce qu'il ne fait pas.
    Si tout ou rien est retiré, le message est laissé tel quel."""
    morceaux = [m.strip() for m in re.split(r",\s*|\s+et\s+|\s+puis\s+", (dire or "").strip()) if m.strip()]
    gardés = [m for m in morceaux if not re.search(motif, sans_accent(m))]
    if not morceaux or len(gardés) == len(morceaux) or not gardés:
        return dire
    texte = ", ".join(m.strip(" .;!") for m in gardés)
    return texte[0].upper() + texte[1:] + "."


def _est_parametres(nom: str, dicté: str) -> bool:
    """« Va dans les applications installées… », « baisse la luminosité » : la
    dictée nomme une page ou un réglage de Windows sans nommer les Paramètres ;
    ouvrir les Paramètres est alors justifié."""
    d = sans_accent(dicté or "")
    return (sans_accent(nom or "").strip() in _NOMS_PARAMÈTRES
            and bool(_PAGE_PARAMÈTRES.search(d) or _RÉGLAGE_SYSTÈME.search(d)))


# mots de GRAMMAIRE d'un objectif de navigation (« aller dans la section… ») :
# le reste est l'OBJET de l'étape, qui doit venir de la dictée. « application »
# y reste significatif : « côté applications » désigne la page « Applications
# installées ».
_MOTS_GRAMMAIRE = {"aller", "va", "dans", "le", "la", "les", "de", "du", "des", "un", "une", "section", "onglet",
                   "page", "ouvrir", "ouvre", "cliquer", "clique", "clic", "sur", "vers", "au", "aux", "et", "puis",
                   "pour", "avec", "faire", "a", "en", "l", "d", "au"}


def _objectif_ancré(objectif: str, dicté: str, suivants: list) -> bool:
    """FAIT : l'objet d'une étape de navigation vient-il de la dictée ? Trois
    cas où il est justifié : un mot significatif de l'objectif est dans la
    dictée ; c'est une ÉTAPE INTERMÉDIAIRE (son objet apparaît dans l'objectif
    d'une étape suivante : « aller dans Écran » puis « baisser la luminosité de
    l'écran ») ; ou la dictée nomme un réglage de Windows (« baisse la
    luminosité » : la page qui le contient n'a pas été dictée). Sinon l'étape
    est INVENTÉE (mesuré le 18/12 : « Va dans les paramètres, côté applications,
    pour désinstaller » ajoutait « puis Écran »)."""
    mots = [m for m in _mots(objectif) if len(m) >= 3 and m not in _MOTS_GRAMMAIRE]
    if not mots or _mentionné(" ".join(mots), _mots(dicté)):
        return True
    if any(_mentionné(" ".join(mots), _mots(s)) for s in suivants):
        return True
    return bool(_RÉGLAGE_SYSTÈME.search(sans_accent(dicté or "")))


def ancrer(decision: dict | None, dicté: str, contexte: str = "", tache_en_cours: bool = False):
    """Ce que le modèle affirme doit être ANCRÉ dans la dictée. La compréhension
    reste celle du modèle ; on ne vérifie que des faits :
      - taper un texte, lancer une recherche : le mot d'ordre qu'il cite est
        vraiment dans la dictée (sauf tâche en attente, où la dictée EST le
        texte attendu). Sans ça, un récit entendu par le micro se retrouvait
        tapé dans la fenêtre de l'utilisateur ;
      - le texte tapé est composé de mots de la dictée ;
      - agrandir, réduire, fermer : le mot d'ordre est dans la dictée ;
      - une app nommée (navigate, window) vient de la dictée, de la fenêtre de
        l'utilisateur ou de l'application ouverte à l'étape précédente, jamais
        d'un exemple du prompt.
    Retour (décision, motif) ; décision None = refusée (motif : REFUS_FENÊTRE…)."""
    if not decision or not decision.get("ready"):
        return decision, ""
    action, args = decision.get("action"), dict(decision.get("args") or {})
    if not tache_en_cours and (action == "type_text" or (action == "media" and args.get("op") == "search")):
        if not verbe_dans(args.get("verbe"), dicté):
            return None, f"aucun mot d'ordre « {args.get('verbe')} » dans la dictée pour {action}"
    if not tache_en_cours and action == "type_text" and not texte_ancré(args.get("text"), dicté):
        return {"ready": False, "action": "ask", "say": "Quel texte veux-tu taper ?"}, REFUS_TEXTE
    contraire = _contradiction({"action": action, "args": args}, dicté) if not tache_en_cours else ()
    if contraire:
        return None, contraire[0]
    if not tache_en_cours and action == "system" and not réglage_nommé(args.get("setting"), dicté):
        # le modèle choisit un réglage que la dictée ne nomme pas : on demande
        # lequel (jamais de wi-fi coupé parce que « baisse un peu » était flou)
        return {"ready": False, "action": "ask", "say": "Tu veux régler quoi exactement ?"}, "réglage non nommé"
    if not tache_en_cours and action == "uninstall" and not _mentionné(args.get("app"), _mots(dicté)) \
            and not re.search(r"-(le|la|les|l')", sans_accent(dicté or "").lower()):
        # la cible d'une désinstallation vient de la DICTÉE (ou d'un pronom :
        # « désinstalle-le » renvoie au contexte), jamais d'un exemple du prompt
        return {"ready": False, "action": "ask", "say": "Quelle application veux-tu désinstaller ?"}, "app non nommée pour uninstall"
    mots = _mots(dicté) + _mots(contexte)
    if action in ("open_app", "focus_app") and not _mentionné(args.get("name"), _mots(dicté)) \
            and not _est_parametres(args.get("name"), dicté):
        # « Ouvre » tout seul ne doit pas ouvrir le bloc-notes d'un exemple
        question = "Ouvrir quoi ?" if action == "open_app" else "Quelle application ?"
        return {"ready": False, "action": "ask", "say": question}, f"app non nommée pour {action}"
    etapes = [dict(action=action, args=args)] + [dict(e) for e in (decision.get("plan") or [])]
    gardées, question, non_faits, écartés, retraits = [], "", [], [], ""

    def écarter(e, motif, pourquoi):
        """Étape que l'utilisateur n'a PAS demandée : on ne l'exécute pas, on ne
        l'annonce pas ; elle est journalisée (ce n'est pas un « non fait »)."""
        nonlocal retraits
        retraits = "|".join(m for m in (retraits, motif) if m)
        écartés.append(pourquoi)

    for i, e in enumerate(etapes):
        a = e.get("args") or {}
        if e.get("action") == "navigate" and not tache_en_cours:
            objectif = str(a.get("goal") or "")
            if _BUT_DESTRUCTEUR.search(objectif):
                visés = _mots_cible(objectif)
                if visés and not _mentionné(" ".join(visés), _mots(dicté)):
                    # le modèle INVENTE une cible (mesuré le 18/12 : « Va dans les
                    # paramètres, côté applications, pour désinstaller » donnait
                    # « désinstaller VLC »). On s'arrête avant cette étape et on
                    # demande laquelle : jamais de menu de désinstallation ouvert
                    # pour une application que l'utilisateur n'a pas nommée.
                    question = ("Quelle application veux-tu désinstaller ?" if "désinstall" in objectif.lower()
                                else f"Pour « {objectif} » : quel élément, exactement ?")
                    retraits = "|".join(m for m in (retraits, _MOTIF_DESTRUCTEUR) if m)  # le message ne l'annoncera pas
                    break
            if i > 0 and not _objectif_ancré(
                    objectif, dicté, [str((x.get("args") or {}).get("goal") or "") for x in etapes[i + 1:]]):
                écarter(e, "|".join(m for m in _mots(objectif) if m not in _MOTS_GRAMMAIRE),
                        f"aller dans « {objectif} » (absent de la dictée)")
                continue
        if e is not etapes[0] and not tache_en_cours:
            if e.get("action") == "uninstall" and not _mentionné(a.get("app"), _mots(dicté)) \
                    and not re.search(r"-(le|la|les|l')", sans_accent(dicté or "").lower()):
                # désinstallation ajoutée au plan pour une application non nommée :
                # jamais exécutée, on demande laquelle (comme un but destructeur)
                question = "Quelle application veux-tu désinstaller ?"
                retraits = "|".join(m for m in (retraits, _MOTIF_DESTRUCTEUR) if m)
                break
            if e.get("action") == "system" and not réglage_nommé(a.get("setting"), dicté):
                # réglage ajouté au plan que la dictée ne nomme pas : jamais exécuté
                clé = str(a.get("setting") or "").lower()
                écarter(e, _MOTS_RÉGLAGE.get(clé, ""), f"{_NOMS_RÉGLAGE.get(clé, a.get('setting'))} (réglage non nommé dans la dictée)")
                continue
            if e.get("action") == "type_text":
                if not verbe_dans(a.get("verbe"), dicté):
                    # « agrandis le bloc-notes » : le modèle croit entendre « notes »
                    # et ajoute « tape bonjour » : rien à attendre, rien à annoncer
                    écarter(e, _MOTIF_NOTER, f"taper « {str(a.get('text'))[:30]} » (aucun mot d'ordre dans la dictée)")
                    continue
                if not texte_ancré(a.get("text"), dicté):
                    # l'utilisateur a demandé de taper sans avoir dicté le texte :
                    # on l'attend, et on le dit (jamais de texte inventé)
                    if not decision.get("wait"):
                        decision["wait"] = "le texte à taper"
                    non_faits.append("je n'ai rien tapé : dicte le texte")
                    retraits = "|".join(m for m in (retraits, _MOTIF_NOTER) if m)
                    continue
            contraire = _contradiction(e, dicté)
            if contraire:  # fermer, agrandir, monter le volume sans ordre : inventé
                écarter(e, contraire[2], contraire[1])
                continue
        gardées.append(e)
    if question and not gardées:  # l'action principale visait déjà une cible non nommée
        return {"ready": False, "action": "ask", "say": question}, f"cible non nommée : {question}"
    acquises = []  # applications ouvertes ou visées par l'action principale
    for e in gardées:
        if e.get("action") not in ("navigate", "window"):
            if e is etapes[0] and action in ("open_app", "focus_app"):
                acquises += _mots(args.get("name"))
            continue
        a = dict(e.get("args") or {})
        app = (a.get("app") or "").strip()
        if app and not _mentionné(app, mots + acquises):
            but = sans_accent(str(a.get("goal") or ""))
            # les Paramètres se justifisent sans être nommés pour un réglage de
            # Windows ou une de leurs pages (« baisse la luminosité » : aller dans
            # Écran, PUIS régler)
            justifiés = sans_accent(app) in _NOMS_PARAMÈTRES and (
                _RÉGLAGE_SYSTÈME.search(but) or _RÉGLAGE_SYSTÈME.search(sans_accent(dicté or ""))
                or _PAGE_PARAMÈTRES.search(but) or _est_parametres(app, dicté))
            if not justifiés:  # une app ni dictée ni ouverte : la fenêtre de l'utilisateur
                a["app"] = None
        e["args"] = a
        if e is etapes[0]:
            acquises += _mots(app)
    decision["args"] = gardées[0]["args"]
    if isinstance(decision.get("plan"), list):
        decision["plan"] = gardées[1:]
    decision["non_fait"] = non_faits
    decision["écartés"] = écartés
    if retraits:
        decision["say"] = _sans_clauses(decision.get("say") or "", retraits)
    decision["question"] = question  # à poser APRÈS les étapes gardées (vide si rien)
    return decision, ""


def reflechir(agent, dicté: str, contexte: str, tache: bool, journal=None, brut=None):
    """La décision d'une dictée TELLE QUE l'application la prend (main et les
    tests jouent la même) : décision du cerveau, ancrage (faits vérifiés), et
    deux faits rendus au modèle, qui décide toujours lui-même : « application
    installée » pour une recherche, plan incomplet (une nouvelle réflexion).
    `brut` : première réponse du cerveau déjà obtenue (les tests mesurent
    l'écart entre elle et la décision finale). Retour (décision, motif) :
    décision None = refusée (motif REFUS_*) ou illisible (motif "") ; motif
    "cerveau injoignable" = serveur absent."""
    import actions

    journal = journal or (lambda m: None)
    try:
        decision = brut if brut is not None else agent.decide(dicté, contexte)
    except Exception as e:
        journal(f"ERREUR cerveau : {e}")
        return None, "cerveau injoignable"
    if decision and decision.get("ready") and decision.get("action") == "media" \
            and (decision.get("args") or {}).get("op") == "search":
        app = actions.app_installee(decision["args"].get("query") or "")
        if app:
            # « cherche VLC » : VLC est une application de ce PC, pas un titre.
            # On redonne ce fait au cerveau, qui décide toujours lui-même.
            # Mesuré le 18/12 : l'indice doit dire les deux faits (application
            # + fenêtre ouverte), sinon le modèle retombe sur la musique.
            indice = f"\nINDICE : « {app} » est une application installée sur ce PC : ce n'est pas un titre de musique."
            fenetre_ouverte = "FENÊTRE de l'utilisateur" in contexte
            if fenetre_ouverte:
                indice += " Une fenêtre de l'utilisateur est ouverte : « cherche » se fait dans cette fenêtre (navigate, app = null)."
            journal(f"indice : « {app} » est une application installée (fenêtre ouverte : {fenetre_ouverte}), nouvelle réflexion")
            decision = agent.decide(dicté, contexte + indice)
            if (not fenetre_ouverte and decision and decision.get("ready") and decision.get("action") == "navigate"
                    and not (decision.get("args") or {}).get("app")):
                # aucune fenêtre où chercher : on demande, au lieu de fouiller
                # une fenêtre au hasard
                decision = {"ready": False, "action": "ask", "say": f"Tu veux que j'ouvre {app} ?"}
    if not decision or not decision.get("ready"):
        return decision, ""
    decision, motif = ancrer(decision, dicté, contexte, tache)
    if decision is None and motif in INDICES_REFUS:
        # un ordre refusé (aucun mot d'ordre dans la dictée, texte non dicté,
        # volume pour la luminosité) : on rend le fait au modèle, qui réfléchit
        # une fois de plus ; un second refus est définitif
        indice = INDICES_REFUS[motif]
        journal(f"ancrage : {motif} -> nouvelle réflexion")
        try:
            decision2 = agent.decide(dicté, contexte + "\n" + indice)
        except Exception as e:
            decision2, motif2 = None, f"cerveau injoignable ({e})"
            journal(f"ERREUR cerveau (refus) : {e}")
        if decision2 is not None:
            decision2, motif2 = ancrer(decision2, dicté, contexte, tache)
            if decision2 is not None:
                decision, motif = decision2, motif2
    if decision is None:
        return decision, motif
    # complétude : un verbe d'action entendu qu'aucune étape ne couvre = plan
    # incomplet. On redonne ce fait au modèle, une fois ; il refait son plan.
    # Même chose pour deux étapes de navigation à l'envers de la dictée.
    manques = couverture(dicté, decision)
    inverses = ordre_dictée(dicté, decision)
    if manques or inverses:
        indices = []
        if manques:
            indices.append(INDICE_PLAN.format(manques=" », « ".join(manques)))
        if inverses:
            indices.append(INDICE_ORDRE.format(avant=inverses[0][0], apres=inverses[0][1]))
        journal(f"couverture : manque {manques}, ordre inversé {inverses} -> nouvelle réflexion")
        try:
            decision2 = agent.decide(dicté, contexte + "\n" + "\n".join(indices))
        except Exception as e:
            decision2 = None
            journal(f"ERREUR cerveau (couverture) : {e}")
        if decision2:
            decision2, motif2 = ancrer(decision2, dicté, contexte, tache)
            if decision2 is not None:
                m2 = couverture(dicté, decision2) if decision2.get("ready") else []
                i2 = ordre_dictée(dicté, decision2)
                # gardée si elle couvre davantage, ou si elle remet l'ordre sans rien perdre
                if len(m2) < len(manques) or (len(m2) <= len(manques) and len(i2) < len(inverses)):
                    journal(f"couverture : plan révisé ({manques} -> {m2}, {inverses} -> {i2})")
                    decision, motif = decision2, motif2
                    manques, inverses = m2, i2
    if inverses and decision.get("ready"):
        # encore à l'envers après la nouvelle réflexion : les étapes s'exécutent
        # dans l'ordre décidé par le modèle, on le note
        journal(f"couverture : ordre toujours inversé {inverses}")
    if decision.get("ready"):
        # encore incomplet après la nouvelle réflexion : on le DIT, jamais de
        # silence sur une partie de la commande
        reste = couverture(dicté, decision)
        if reste:
            decision["non_fait"] = list(decision.get("non_fait") or []) + [
                f"{', '.join(reste)} (non compris : reformule)"]
            journal(f"couverture : toujours incomplet {reste}")
    return decision, motif


def _element_choisi(obs, d: dict):
    """L'élément visé par un clic : le numéro donné, sauf si le NOM donné par le
    cerveau désigne un autre élément sans ambiguïté (un petit modèle se trompe
    parfois de numéro : on le corrige sur son propre nom)."""
    nom = (d.get("nom") or "").strip()
    el = obs.element(d.get("n"))
    if nom:
        candidats = [e for e in obs.elements if _nom_dans(nom, e.name) or _nom_dans(e.name, nom)]
        if len(candidats) == 1 and (el is None or candidats[0].index != el.index):
            return candidats[0]
        if len(candidats) > 1 and el is not None and not any(c.index == el.index for c in candidats):
            best = max(candidats, key=lambda e: len(e.name))
            return best
    return el


class LlamaServer:
    """Gère le cycle de vie de llama-server (démarrage auto, santé)."""

    def __init__(self, cfg: dict):
        self.exe = os.path.abspath(cfg["llama_server_exe"])
        self.model = os.path.abspath(cfg["llama_model"])
        self.port = int(cfg.get("llama_port", 8317))
        self.ctx = int(cfg.get("llama_ctx", 8192))
        self.ngl = int(cfg.get("llama_ngl", 99))
        self.proc = None

    def est_pret(self) -> bool:
        try:
            r = requests.get(f"http://127.0.0.1:{self.port}/health", timeout=2)
            return r.status_code == 200
        except requests.RequestException:
            return False

    def demarrer(self):
        if self.est_pret():
            print("[llama-server] déjà en cours")
            self.verifier_contexte()
            return
        if not os.path.isfile(self.exe):
            raise FileNotFoundError(f"llama-server introuvable : {self.exe}")
        if not os.path.isfile(self.model):
            raise FileNotFoundError(f"GGUF Qwen3 introuvable : {self.model}")
        cmd = [
            self.exe,
            "-m", self.model,
            "--host", "127.0.0.1",
            "--port", str(self.port),
            "-c", str(self.ctx),
            "-ngl", str(self.ngl),
            "-np", "1",                   # UN seul slot : le préfixe (prompt système) reste en cache
            "--cache-reuse", "256",       # réutilise le préfixe commun d'une requête à l'autre
            "--jinja",                    # template chat Qwen3 correct
            "--reasoning-budget", "0",    # pas de <think>, réponses directes
        ]
        print("[llama-server] démarrage…")
        # les logs du serveur vont dans un fichier : sinon on ne saurait JAMAIS
        # pourquoi il meurt (c'est le --quiet invisible qui nous a coûté une session)
        dossier_logs = os.path.join(os.path.dirname(os.path.abspath(self.model)), "logs")
        os.makedirs(dossier_logs, exist_ok=True)
        self._log = open(os.path.join(dossier_logs, "llama-server.log"), "a", encoding="utf-8")
        self._log.write(f"\n=== démarrage {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        self.proc = subprocess.Popen(cmd, stdout=self._log, stderr=subprocess.STDOUT)
        t0 = time.time()
        while time.time() - t0 < 180:
            if self.est_pret():
                print(f"[llama-server] prêt sur le port {self.port}")
                return
            if self.proc.poll() is not None:
                raise RuntimeError("llama-server s'est arrêté immédiatement (modèle ? VRAM ?)")
            time.sleep(1.5)
        raise TimeoutError("llama-server ne répond pas après 180 s")

    def verifier_contexte(self):
        """Un serveur DÉJÀ lancé (autre exécution, serveur de dev) garde SON
        contexte : si la config en demande un autre, la vue de l'écran ne
        rentrera plus et le serveur refusera la requête. On le dit tout de
        suite au lieu de planter au premier écran un peu chargé."""
        try:
            r = requests.get(f"http://127.0.0.1:{self.port}/props", timeout=5)
            corps = r.json()
        except Exception:
            return None
        réglages = corps.get("default_generation_settings") or {}
        n_ctx = réglages.get("n_ctx") or corps.get("n_ctx")
        if isinstance(n_ctx, list):
            n_ctx = n_ctx[0] if n_ctx else None
        if isinstance(n_ctx, int) and n_ctx != self.ctx:
            print(f"  ⚠ llama-server déjà lancé avec un contexte de {n_ctx} tokens, la config en demande {self.ctx} : "
                  f"arrête-le (taskkill /IM llama-server.exe /F) pour appliquer la config")
        return n_ctx

    def arreter(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
