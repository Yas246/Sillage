"""Décisions du cerveau sur des vues RÉELLES de l'écran (capturées les 17 et
18/12 dans les Paramètres Windows), sans ouvrir la moindre fenêtre. C'est la
partie « cerveau » du parcours « chercher une application et la désinstaller »,
avec les vues telles que le lecteur les produit maintenant (tri sémantique
compris pour la page non filtrée).

Usage : python scripts/test_vues_reelles.py     (démarre llama-server si besoin)
"""
import importlib.util
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import agent as ag  # noqa: E402
import screen  # noqa: E402

import main as m  # noqa: E402  (charge la config)

FEN = "FENÊTRE : ApplicationFrameHost.exe | « Paramètres »\nÉLÉMENTS :\n"
ACCUEIL = ("[2] Edit « Zone de recherche, Rechercher un paramètre » [focus]\n[7] ListItem « Accueil »  [actif]\n"
           "[14] ListItem « Applications »\n[24] ListItem « Windows Update »\n[22] ListItem « Accessibilité »\n"
           "[13] ListItem « Écran »\n[4] Button « Accueil »\n[25] ListItem « Windows X-2, 1 images, sons »\n"
           "[26] ListItem « Windows (sombre), 1 images, sons »\n[9] ListItem « Système »\n[11] ListItem « Réseau et Internet »\n(+29 autres)")
FILTRE = (
    "[2] Edit « Zone de recherche, Rechercher un paramètre »\n[6] Edit « Rechercher »  = « VLC »\n"
    "[7] ListItem « Affichage Liste. »  [actif]\n[13] ListItem « Tous les lecteurs »  [actif]\n[14] ListItem « Nom, de A à Z »  [actif]\n"
    "[23] ListItem « Applications »  [actif]\n[16] ListItem « VLC media player, 3.0.24, VideoLAN, ‎03/‎11/‎2026 »\n"
    "[18] Button « Autres options (VLC media player) »\n[35] Hyperlink « Vérification des applications installées sur votre appareil »\n"
    "[19] ListItem « Réseau et Internet »\n[17] ListItem « Bluetooth et appareils »\n[24] Button « Composants système »\n"
    "[34] Hyperlink « Désinstallation d’un antivirus tiers »\n[5] Button « Applications installées »\n(+23 autres)")
MENU = (
    "[2] Edit « Zone de recherche, Rechercher un paramètre »\n[6] Edit « Rechercher »  = « VLC »\n"
    "[7] ListItem « Affichage Liste. »  [actif]\n[13] ListItem « Tous les lecteurs »  [actif]\n[14] ListItem « Nom, de A à Z »  [actif]\n"
    "[23] ListItem « Applications »  [actif]\n[22] MenuItem « Désinstaller »\n[21] MenuItem « Modifier »\n"
    "[18] Button « Autres options (VLC media player) » [déjà cliqué]\n[16] ListItem « VLC media player, 3.0.24, VideoLAN, ‎03/‎11/‎2026 »\n"
    "[35] Hyperlink « Vérification des applications installées sur votre appareil »\n[19] ListItem « Réseau et Internet »\n"
    "[17] ListItem « Bluetooth et appareils »\n[24] Button « Composants système »\n[34] Hyperlink « Désinstallation d’un antivirus tiers »\n"
    "[5] Button « Applications installées »\n(+23 autres)")
# la liste met 1 à 2 s à se filtrer : vue lue trop tôt (pas encore de ligne VLC)
FILTRE_EN_COURS = (
    "[2] Edit « Zone de recherche, Rechercher un paramètre »\n[6] Edit « Rechercher » [focus]  = « VLC »\n"
    "[7] ListItem « Affichage Liste. »  [actif]\n[13] ListItem « Tous les lecteurs »  [actif]\n[14] ListItem « Nom, de A à Z »  [actif]\n"
    "[19] ListItem « Applications »  [actif]\n[15] ListItem « Système »\n[10] ListItem « Accueil »\n[21] ListItem « Comptes »\n"
    "[20] Button « Composants système »\n[23] Button « Composants d’IA »\n[4] Button « Applications »\n[1] Button « Retour »\n"
    "(+21 autres)\n(liste longue : 32 lignes non lues ; pour trouver une ligne précise, tape dans le champ « Rechercher » de la page)")


def _observation():
    chemin = RACINE / "tests" / "snapshots" / "page_applications_installees.py"
    spec = importlib.util.spec_from_file_location("snap_page", chemin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    obs = screen.Observation(hwnd=1, app="ApplicationFrameHost.exe", titre="Paramètres",
                             elements=[screen.Element(i, t, n, (0, 0, 1, 1), None, a, liste_coupee=l)
                                       for i, t, n, a, l in mod.ÉLÉMENTS],
                             total=mod.TOTAL)
    obs.non_lues = mod.NON_LUES
    return obs


def _observation_ecran():
    """La page « Écran » telle que le lecteur l'a rendue le 19/12 (curseur
    « Luminosité » à 100, son maximum sur cette machine)."""
    chemin = RACINE / "tests" / "snapshots" / "page_ecran.py"
    spec = importlib.util.spec_from_file_location("snap_ecran", chemin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    obs = screen.Observation(hwnd=1, app="ApplicationFrameHost.exe", titre="Paramètres",
                             elements=[screen.Element(i, t, n, (0, 0, 1, 1), None, a, valeur=v, texte=x, focus=f, liste_coupee=l)
                                       for i, t, n, a, l, v, x, f in mod.ÉLÉMENTS],
                             total=mod.TOTAL)
    obs.non_lues = mod.NON_LUES
    return obs


def vue_ecran(but: str) -> str:
    return _observation_ecran().texte(max_lignes=26, but=but, deja=set(), nouveaux=frozenset(),
                                      cible=ag._mots_cible("Luminosité"))


def page_non_filtrée(but: str, deja=()) -> str:
    """La vraie page (43 éléments lus le 18/12), passée dans le vrai tri."""
    return _observation().texte(max_lignes=26, but=but, deja=set(deja), cible=["vlc", "media", "player"])


# décisions DU CODE sur des faits d'écran (pas de cerveau) : ce sont elles qui
# couvrent la liste non filtrée, où le petit modèle se trompait
CAS_CODE = [
    ("liste coupée, cible absente, champ « Rechercher » -> le code tape la recherche",
     lambda: (lambda r: r[0] is not None and r[0].index == 6 and r[1] == "vlc media player")(ag.recherche_page(_observation(), "VLC media player"))),
    ("recherche déjà tapée -> on ne retape pas",
     lambda: ag.recherche_page(_observation(), "VLC media player", {"vlc media player"}) == (None, "")),
    ("la cible est dans les lignes lues -> pas de recherche",
     lambda: ag.recherche_page(_observation(), "7-Zip 26.00 (x64)") == (None, "")),
    ("une ligne VLC visible termine « chercher VLC » sans demander au cerveau",
     lambda: ag.cible_active("VLC", _observation_filtrée(), ["texte tapé"], "chercher VLC")),
    ("un but destructeur ne se déduit jamais de l'écran",
     lambda: not ag.cible_active("VLC", _observation_filtrée(), ["clic sur « Autres options (VLC media player) »"], "désinstaller VLC")),
    ("« Applications » n'est pas un homonyme de « Applications installées »",
     lambda: not ag._meme_nom_elargi("Applications installées", "Applications")
     and ag._meme_nom_elargi("Écran", "Écran") and ag._meme_nom_elargi("Écran", "Écran et son")),
    ("en navigation, on ne tape qu'un texte venu du but (mesuré le 18/12 : « type : bonjour tout le monde » pour « aller dans la section Écran »)",
     lambda: not ag.texte_ancré("bonjour tout le monde", "aller dans la section Écran")
     and ag.texte_ancré("VLC", "chercher VLC") and ag.texte_ancré("rendez-vous à 18 h", "taper « rendez-vous à 18 h »")),
    # mesuré le 18/12 : sur la page d'accueil, « baisser la luminosité » donnait
    # « regler » sur « Mode couleur », sur « Éclat », voire sur « Écran »
    ("la page d'accueil et la liste des applications n'affichent AUCUN curseur : « regler » ne sera pas proposé",
     lambda: not ag.curseur_affiché(_observation_ecran_accueil()) and not ag.curseur_affiché(_observation())
     and "regler" not in {o["properties"]["decision"]["const"] for o in ag.SCHEMA_NAVIGATION_SANS_REGLER["oneOf"]}),
    ("la page Écran affiche son curseur « Luminosité » (valeur lue) : « regler » est proposé",
     lambda: ag.curseur_affiché(_observation_ecran())
     and any(e.type == "Slider" and e.name == "Luminosité" and isinstance(e.valeur, float) for e in _observation_ecran().elements)
     and "regler" in {o["properties"]["decision"]["const"] for o in ag.SCHEMA_NAVIGATION["oneOf"]}),
    # le cerveau BRUT, sur la liste non filtrée, clique la ligne de filtre
    # « Tous les lecteurs » pour « désinstaller VLC » (mesuré les 18 et 19/12) :
    # cette vue ne lui est jamais présentée, le code tape la recherche d'abord
    ("« désinstaller VLC » sur la liste non filtrée : le CODE tape la recherche avant de demander quoi que ce soit au cerveau",
     lambda: ag.recherche_page(_observation(), "VLC", set()) == (_observation().element(6), "vlc")),
]


def _observation_ecran_accueil():
    """La page d'accueil (26 lignes lues le 18/12), en observation : aucun curseur."""
    import re
    els = []
    for n, t, nom, marque in re.findall(r"^\[(\d+)\] (\w+) « (.+?) »(.*)$", ACCUEIL_REEL, re.M):
        els.append(screen.Element(int(n), t, nom, (0, 0, 1, 1), None, "[actif]" in marque))
    return screen.Observation(hwnd=1, app="ApplicationFrameHost.exe", titre="Paramètres", elements=els, total=len(els))

# la page d'accueil des Paramètres telle que lue le 18/12 au soir (26 lignes)
ACCUEIL_REEL = (
    "[2] Edit « Zone de recherche, Rechercher un paramètre »  [focus]\n[7] ListItem « Accueil »  [actif]\n"
    "[13] ListItem « Écran »\n[9] ListItem « Système »\n[4] Button « Accueil »\n[19] ListItem « Jeux »\n"
    "[17] ListItem « Heure et langue »\n[15] ListItem « Comptes »\n[8] Hyperlink « Renommer »\n[18] Button « Se connecter »\n"
    "[14] ListItem « Applications »\n[3] Button « Compte local »\n[21] ListItem « Accessibilité »\n[12] ListItem « Personnalisation »\n"
    "[38] ComboBox « Mode couleur »\n[11] ListItem « Réseau et Internet »\n[32] ListItem « Éclat, 4 images, sons »\n[1] Button « Retour »\n"
    "[35] Button « Autres options (Redmi Note 13) »\n[33] ListItem « Mouvement capturé, 4 images, sons »\n"
    "[20] ListItem « Imprimantes et scanners »\n[22] ListItem « Confidentialité et sécurité »\n"
    "[34] ListItem « Redmi Note 13, Téléphone de catégorie, Inconnu de batterie,  »\n"
    "[36] ListItem « MX Master 3S, Souris de catégorie, 60% de batterie, Couplé d »\n(+18 autres)")


def _observation_filtrée():
    obs = _observation()
    vlc = screen.Element(16, "ListItem", "VLC media player, 3.0.24, VideoLAN, ‎03/‎11/‎2026", (0, 0, 1, 1), None)
    obs.elements = [e for e in obs.elements if not e.liste_coupee] + [vlc]
    obs.non_lues = 0
    return obs


_OBS_ECRAN = _observation_ecran()


def regler_du_curseur(d):
    """« regler » vise le curseur « Luminosité », sinon une cible que le CODE
    refuse (il ne règle qu'un curseur : « aucun curseur ne correspond », rien
    n'est touché, l'élément est montré [déjà cliqué]). Mesuré le 19/12 : sur la
    vraie page Écran, le petit modèle répond deux fois sur trois « Résolution de
    l'écran » ; aucun autre curseur n'est jamais réglé."""
    if d.get("decision") != "regler":
        return False
    if "Luminosité" in (d.get("nom") or ""):
        return True
    visé = _OBS_ECRAN.element(d.get("n"))
    return not (visé is not None and visé.type == "Slider") and not any(
        e.type == "Slider" and ag._nom_dans(d.get("nom") or "", e.name) for e in _OBS_ECRAN.elements)


# (nom, but, déjà fait, vue, prédicat sur la décision)
CAS = [
    ("page d'accueil -> la section mère", "aller dans les applications installées", [], FEN + ACCUEIL,
     lambda d: d.get("decision") == "click" and d.get("nom") == "Applications"),
    ("après un clic inutile sur Accueil -> la section mère", "aller dans les applications installées", ["clic sur « Accueil » (sans effet)"],
     FEN + "[2] Edit « Zone de recherche, Rechercher un paramètre » [focus]\n[4] Button « Accueil »\n[7] ListItem « Accueil » [actif] [déjà cliqué]\n[14] ListItem « Applications »\n[9] ListItem « Système »",
     lambda d: d.get("decision") == "click" and d.get("nom") == "Applications"),
    # (la liste non filtrée est couverte par le CODE : voir CAS_CODE. Mesuré les
    # 18 et 19/12 : le cerveau BRUT, sur cette vue, clique la ligne de filtre
    # « Tous les lecteurs » au lieu du champ « Rechercher » : cette vue ne lui
    # est jamais présentée)
    ("VLC trouvée -> son « ⋯ »", "désinstaller VLC", ["texte tapé"], FEN + FILTRE,
     lambda d: d.get("decision") == "click" and d.get("n") == 18),
    ("menu ouvert -> « Désinstaller » (le code le refusera sans confirmation)", "désinstaller VLC",
     ["clic sur « Autres options (VLC media player) »"], FEN + MENU,
     lambda d: d.get("decision") == "click" and d.get("nom") == "Désinstaller"),
    ("recherche tapée, liste pas encore à jour -> rien d'autre à cliquer", "chercher VLC", ["texte tapé"],
     FEN + FILTRE_EN_COURS, lambda d: d.get("decision") == "done"),
    # (une ligne VLC visible termine « chercher VLC » par le code : voir CAS_CODE)
    # vus dans la batterie réelle du 18/12 au soir : la page d'accueil avec la
    # barre de recherche de l'en-tête AU FOCUS et une carte « Éclat, 4 images, sons »
    ("aller dans la section Écran, barre de recherche de l'en-tête au focus -> on clique Écran, on ne tape rien",
     "aller dans la section Écran", [], FEN + ACCUEIL_REEL,
     lambda d: d.get("decision") == "click" and "Écran" in (d.get("nom") or "")),
    # sans curseur à l'écran, « regler » n'est pas proposé (fait de la vue) : le
    # cerveau va dans la section nommée par le but, au lieu de « régler »
    # « Mode couleur » ou « Éclat » (mesuré le 18/12)
    ("page d'accueil, aucun curseur : « baisser la luminosité de l'écran » -> on clique Écran, jamais « regler »",
     "baisser la luminosité de l'écran", [], FEN + ACCUEIL_REEL,
     lambda d: d.get("decision") == "click" and "Écran" in (d.get("nom") or "")),
    ("page d'accueil, aucun curseur : « augmenter la luminosité de l'écran » -> on clique Écran, jamais « regler »",
     "augmenter la luminosité de l'écran", [], FEN + ACCUEIL_REEL,
     lambda d: d.get("decision") == "click" and "Écran" in (d.get("nom") or "")),
    # la page Écran réelle (snapshot du 19/12) : le curseur est affiché, « regler »
    # revient et vise « Luminosité »
    ("page Écran, curseur affiché : « baisser la luminosité de l'écran » -> le curseur « Luminosité », sinon une cible que le code refuse",
     "baisser la luminosité de l'écran", [], FEN + vue_ecran("baisser la luminosité de l'écran"), regler_du_curseur),
    ("page Écran, curseur déjà à 100 : « augmenter la luminosité de l'écran » -> regler « Luminosité » (le code répondra : déjà au maximum)",
     "augmenter la luminosité de l'écran", [], FEN + vue_ecran("augmenter la luminosité de l'écran"),
     lambda d: d.get("decision") == "regler" and "Luminosité" in (d.get("nom") or "")),
    ("page Écran : « régler la luminosité à 60 » -> regler « Luminosité » à 60",
     "régler la luminosité à 60", [], FEN + vue_ecran("régler la luminosité à 60"),
     lambda d: d.get("decision") == "regler" and "Luminosité" in (d.get("nom") or "")
     and isinstance(d.get("valeur"), int) and abs(d["valeur"] - 60) <= 2),
]


def main():
    bons_code = 0
    for nom, ok in CAS_CODE:
        try:
            réussi = bool(ok())
        except Exception as e:
            réussi, nom = False, f"{nom} (exception {type(e).__name__} : {e})"
        bons_code += réussi
        print(f"{'OK     ' if réussi else 'ÉCHEC  '} | code    | {nom}")
    serveur = m.LlamaServer(m.CFG)
    serveur.demarrer()
    agent = m.Agent(m.CFG)
    if "--vue" in sys.argv:
        print(page_non_filtrée("VLC media player", deja=[("Button", "Applications installées")]))
        return
    bons = 0
    for nom, but, fait, vue, ok in CAS:
        réussi = True
        réponses = []
        for _ in range(3):  # température 0,1 : on veut la même décision trois fois
            # comme dans boucle_navigation : « regler » n'est proposé que si la vue montre un curseur
            d = agent.naviguer(but, fait, vue, curseur="Slider" in vue) or {}
            réponses.append(agent.brut)
            réussi = réussi and bool(ok(d))
        bons += réussi
        print(f"{'OK     ' if réussi else 'ÉCHEC  '} | cerveau | {nom}\n          {réponses[0]}" + ("" if len(set(réponses)) == 1 else f"\n          (variante : {réponses[1:]})"))
    print(f"\ncode : {bons_code}/{len(CAS_CODE)} | cerveau : {bons}/{len(CAS)} vues réelles bien décidées")


if __name__ == "__main__":
    main()
