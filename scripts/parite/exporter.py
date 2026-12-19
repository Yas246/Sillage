"""Exporte les ressources du cerveau (gelées) et les fichiers golden depuis la
référence Python (lecture seule sur src/) vers sillage/ressources/ et
sillage/fixtures/.

Usage :
  python -X utf8 scripts/parite/exporter.py [--sans-stt] [--stt-seul]
"""
import copy
import importlib.util
import json
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
SRC = RACINE / "src"
SCRIPTS = RACINE / "scripts"
PARITE = SCRIPTS / "parite"
SILLAGE = RACINE / "sillage"
RES_CERVEAU = SILLAGE / "ressources" / "cerveau"
RES_DONNEES = SILLAGE / "ressources" / "donnees"
FIXTURES = SILLAGE / "fixtures"

for p in (str(SRC), str(SCRIPTS), str(PARITE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import actions as act  # noqa: E402
import agent as ag  # noqa: E402
import appsearch  # noqa: E402
import screen  # noqa: E402
import stt  # noqa: E402
from enregistreur import Enregistreur  # noqa: E402


def ecrire_json(chemin: Path, donnees):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(donnees, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _exec_safe(fn, *args):
    try:
        return {"sortie": fn(*args)}
    except Exception as e:
        return {"exception": type(e).__name__}


def exporter_ressources(cfg: dict) -> dict:
    """Exporte prompt_commande, prompt_navigation, prompt_cible, schemas, indices et donnees."""
    RES_CERVEAU.mkdir(parents=True, exist_ok=True)
    RES_DONNEES.mkdir(parents=True, exist_ok=True)

    ag_local = ag.Agent(cfg)

    # 1. prompt_commande : vérifier la constance sur 3 dictées différentes
    prompts_cmd = []
    for dicte in ("Baisse la luminosité", "Ouvre Spotify", "Désinstalle VLC"):
        with Enregistreur() as e:
            ag_local.decide(dicte, "")
        assert len(e.appels) == 1
        prompts_cmd.append(e.appels[0]["corps"]["messages"][:-1])
    assert prompts_cmd[0] == prompts_cmd[1] == prompts_cmd[2], "prompt_commande non constant !"
    ecrire_json(RES_CERVEAU / "prompt_commande.json", {"messages": prompts_cmd[0]})

    # 2. prompt_navigation : avec la vue page_ecran
    obs_ecran = _charger_snapshot("page_ecran.py")
    vue = obs_ecran.texte(max_lignes=26, but="baisser la luminosité de l'écran",
                          deja=set(), nouveaux=frozenset(), cible=ag._mots_cible("Luminosité"))
    with Enregistreur() as e:
        ag_local.naviguer("baisser la luminosité de l'écran", [], vue, curseur=True)
    assert len(e.appels) == 1
    assert e.appels[0]["corps"]["messages"][:-1] == prompts_cmd[0], "prompt_navigation diffère de prompt_commande"
    ecrire_json(RES_CERVEAU / "prompt_navigation.json", {"messages": e.appels[0]["corps"]["messages"][:-1]})

    # 3. prompt_cible
    with Enregistreur() as e:
        ag_local.extraire_cible("aller dans les applications installées")
    assert len(e.appels) == 1
    assert e.appels[0]["corps"]["messages"][:-1] == prompts_cmd[0], "prompt_cible diffère de prompt_commande"
    ecrire_json(RES_CERVEAU / "prompt_cible.json", {"messages": e.appels[0]["corps"]["messages"][:-1]})

    # 4. schemas.json
    schemas = {
        "commande": ag.SCHEMA_COMMANDE,
        "navigation": ag.SCHEMA_NAVIGATION,
        "navigation_sans_regler": ag.SCHEMA_NAVIGATION_SANS_REGLER,
        "cible": ag.SCHEMA_CIBLE,
    }
    ecrire_json(RES_CERVEAU / "schemas.json", schemas)

    # 5. indices.json (toutes les constantes texte injectées par reflechir/ancrer/boucle_navigation)
    indices = {
        "REFUS_FENÊTRE": ag.REFUS_FENÊTRE,
        "REFUS_TEXTE": ag.REFUS_TEXTE,
        "REFUS_RÉGLAGE": ag.REFUS_RÉGLAGE,
        "REFUS_FENÊTRE_RÉGLAGE": ag.REFUS_FENÊTRE_RÉGLAGE,
        "REFUS_SENS": ag.REFUS_SENS,
        "INDICE_PLAN": ag.INDICE_PLAN,
        "INDICE_ORDRE": ag.INDICE_ORDRE,
        "INDICES_REFUS": ag.INDICES_REFUS,
    }
    ecrire_json(RES_CERVEAU / "indices.json", indices)

    # 6. copie des données statiques
    for nom in ("pages-parametres.json", "apps-installees.json"):
        src_f = RACINE / "docs" / nom
        dst_f = RES_DONNEES / nom
        dst_f.write_bytes(src_f.read_bytes())

    return {
        "prompt_commande_messages": len(prompts_cmd[0]),
        "schemas": list(schemas.keys()),
        "indices": list(indices.keys()),
    }


def _charger_manifestes():
    import banc_manifest
    import banc_manifest_aveugle
    import test_ancrage
    import test_cerveau

    dictees = []
    vus = set()

    def ajouter(t: str):
        t = (t or "").strip()
        if t and t not in vus:
            vus.add(t)
            dictees.append(t)

    for e in banc_manifest.BANC:
        ajouter(e[1])
    for e in banc_manifest_aveugle.AVEUGLE:
        ajouter(e[1])
    for c in test_cerveau.CAS:
        ajouter(c[0])
    for c in test_ancrage.CAS:
        ajouter(c[2])
    for c in test_ancrage.ORDRE:
        ajouter(c[2])
    return dictees, banc_manifest, banc_manifest_aveugle, test_cerveau, test_ancrage


def exporter_requetes(cfg: dict, dictees: list[str]) -> int:
    ag_local = ag.Agent(cfg)
    fen = "FENÊTRE de l'utilisateur : Notepad.exe « Sans titre - Bloc-notes »"
    sorties = []
    for dicte in dictees:
        for ctx in ("", fen):
            with Enregistreur() as e:
                ag_local.decide(dicte, ctx)
            sorties.append({
                "dicte": dicte,
                "contexte": ctx,
                "corps": e.appels[0]["corps"],
            })
    ecrire_json(FIXTURES / "requetes.json", sorties)
    return len(sorties)


def exporter_ancrage(test_ancrage) -> dict:
    cas_out = []
    for nom, decision, dicte, contexte, tache, _pred in test_ancrage.CAS:
        d, motif = ag.ancrer(copy.deepcopy(decision), dicte, contexte, tache)
        cas_out.append({
            "nom": nom,
            "decision": decision,
            "dicte": dicte,
            "contexte": contexte,
            "tache": tache,
            "sortie": d,
            "motif": motif,
        })
    ordre_out = []
    for nom, decision, dicte, attendu in test_ancrage.ORDRE:
        obtenu = ag.ordre_dictée(dicte, copy.deepcopy(decision))
        ordre_out.append({
            "nom": nom,
            "decision": decision,
            "dicte": dicte,
            "sortie": [list(p) for p in obtenu],
        })
    data = {"cas": cas_out, "ordre": ordre_out}
    ecrire_json(FIXTURES / "ancrage.json", data)
    return {"ancrage_cas": len(cas_out), "ancrage_ordre": len(ordre_out)}


def exporter_fonctions(dictees: list[str], banc_manifest, banc_manifest_aveugle, test_cerveau) -> dict:
    # Union des dictées + say/goal des décisions de test_ancrage
    textes = list(dictees)
    vus = set(textes)
    for c in test_cerveau.CAS:
        t = c[0]
        if t not in vus:
            vus.add(t)
            textes.append(t)

    touches_entrees = [
        "", "ENTER", "enter", "{ENTER}", "^t", "TAB", "ESC", "ESCAPE",
        "SPACE", "SUPPR", "DELETE", "BACKSPACE", "RETURN", "ctrl+w",
        "^a{DEL}", "^k", "{HOME}", "{RIGHT}", "Enter", "tab",
    ]
    paires_accord = [(e[1], e[1]) for e in banc_manifest.BANC[:20]] + [
        ("Ouvre Spotify", "Ouvra Spotify"),
        ("Baisse le volume", "Bess le volume"),
        ("Désinstalle VLC", "Desinstall Vlc"),
        ("Active le mode avion", "Active le mode d'avion"),
        ("0 7 66 12 48", "zéro sept soixante-six douze quarante-huit"),
        ("07 66 12 48", "zéro sept soixante-six douze quarante-huit"),
        ("07 66 12 48", "zéro huit soixante-six douze quarante-huit"),
        ("", "bonjour"),
        ("220", "deux cent vingt"),
        ("", ""),
    ]
    paires_anglais = list({e[1] for e in banc_manifest.BANC} | {e[1] for e in banc_manifest_aveugle.AVEUGLE} | {
        "Yeah.", "Do you have something without ground?", "It's like.", "You are.",
        "That's it. Okay.", "The Jasper", "Well, so I didn't really know you have a small computer.",
        "We voil the blood notes", "Okay merci, c'est bien.",
    })
    verbes = [nom_verbe for _, _ in []]  # on prend les vrais verbes utilisés dans VERBES + tests
    verbes_liste = [
        "", "ouvre", "ouvrir", "lance", "va", "aller", "cherche", "chercher",
        "règle", "baisse", "augmente", "active", "désactive", "coupe", "tape",
        "écris", "note", "note-moi", "ferme", "quitte", "agrandis", "réduis",
        "joue", "écoute", "Tap", "Joe", "Écrit", "désinstalle", "supprime", "mets",
    ]
    fen_ops = ["maximize", "minimize", "close", "restore", "inconnu"]
    reglages_noms = ["brightness", "dark_mode", "wifi", "bluetooth", "airplane_mode", "inconnu"]
    reglages_ops = [("brightness", "up"), ("brightness", "down"), ("wifi", "on"), ("wifi", "off"),
                    ("bluetooth", "on"), ("bluetooth", "off"), ("dark_mode", "on"), ("airplane_mode", "off")]
    buts_sens = list(paires_anglais[:60]) + [
        "baisser la luminosité de l'écran", "augmenter la luminosité de l'écran",
        "aller dans la section Écran", "régler la luminosité à 60",
    ]

    data = {
        "stt.sans_accents": [{"entree": [t], **_exec_safe(stt.sans_accents, t)} for t in textes],
        "stt.sans_nombres": [{"entree": [t], **_exec_safe(stt.sans_nombres, t)} for t in textes],
        "stt._nombres": [{"entree": [t], **_exec_safe(stt._nombres, t)} for t in textes],
        "stt.accord": [{"entree": [a, b], **_exec_safe(stt.accord, a, b)} for a, b in paires_accord],
        "stt.transcript_anglais": [{"entree": [t], **_exec_safe(stt.transcript_anglais, t)} for t in paires_anglais],
        "agent.sans_accent": [{"entree": [t], **_exec_safe(ag.sans_accent, t)} for t in textes],
        "agent._mots": [{"entree": [t], **_exec_safe(ag._mots, t)} for t in textes],
        "agent._verbes_seuls": [{"entree": [t], **_exec_safe(ag._verbes_seuls, t)} for t in textes],
        "agent.verbe_dans": [
            {"entree": [v, t], **_exec_safe(ag.verbe_dans, v, t)}
            for v in verbes_liste
            for t in textes[:60]
        ],
        "agent.réglage_sans_fenêtre": [{"entree": [t], **_exec_safe(ag.réglage_sans_fenêtre, t)} for t in textes],
        "agent.verbe_fenêtre": [
            {"entree": [op, t], **_exec_safe(ag.verbe_fenêtre, op, t)}
            for op in fen_ops
            for t in textes[:60]
        ],
        "agent.réglage_nommé": [
            {"entree": [r, t], **_exec_safe(ag.réglage_nommé, r, t)}
            for r in reglages_noms
            for t in textes[:60]
        ],
        "agent.sens_du_réglage": [
            {"entree": [t, r, op], **_exec_safe(ag.sens_du_réglage, t, r, op)}
            for r, op in reglages_ops
            for t in textes[:40]
        ],
        "agent.texte_ancré": [
            {"entree": [t, d], **_exec_safe(ag.texte_ancré, t, d)}
            for t, d in [
                ("bonjour le monde", "Tape bonjour le monde"),
                ("07 66 12 48", "note-moi ce numéro"),
                ("07 66 12 48", "Zéro sept soixante-six douze quarante-huit"),
                ("recettes de poulet", "Écris dans la barre de recherche : recette de poulets"),
                ("bonjour tout le monde", "aller dans la section Écran"),
                ("VLC", "chercher VLC"),
                ("rendez-vous à 18 h", "taper « rendez-vous à 18 h »"),
                ("", "Tape bonjour"),
            ]
        ],
        "agent._sens_du_but": [{"entree": [b], **_exec_safe(ag._sens_du_but, b)} for b in buts_sens],
        "actions.sans_accents": [{"entree": [t], **_exec_safe(act.sans_accents, t)} for t in textes],
        "actions.normaliser_touches": [
            {"entree": [k], **_exec_safe(act.normaliser_touches, k)} for k in touches_entrees
        ],
        "actions.plan_onglet": [
            {"entree": [c, s], **_exec_safe(act.plan_onglet, c, s)}
            for c, s in [
                ("", ""),
                ("bonjour", "bonjour"),
                ("bonjour le monde", "bonjour"),
                ("notes de l'utilisateur", "bonjour"),
                (None, ""),
                ("abc", None),
            ]
        ],
    }
    ecrire_json(FIXTURES / "fonctions.json", data)
    return {k: len(v) for k, v in data.items()}


def _charger_snapshot(nom_fichier: str) -> screen.Observation:
    chemin = RACINE / "tests" / "snapshots" / nom_fichier
    spec = importlib.util.spec_from_file_location(f"snap_{chemin.stem}", chemin)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    els = []
    for tup in mod.ÉLÉMENTS:
        if len(tup) == 5:
            idx, typ, nom, actif, coupe = tup
            els.append(screen.Element(idx, typ, nom, (0, 0, 1, 1), None, actif, liste_coupee=coupe))
        else:
            idx, typ, nom, actif, coupe, val, txt, foc = tup
            els.append(screen.Element(idx, typ, nom, (0, 0, 1, 1), None, actif,
                                      valeur=val, texte=txt, focus=foc, liste_coupee=coupe))
    obs = screen.Observation(hwnd=1, app="ApplicationFrameHost.exe", titre="Paramètres",
                             elements=els, total=getattr(mod, "TOTAL", len(els)))
    obs.non_lues = getattr(mod, "NON_LUES", 0)
    return obs


def _serialiser_obs(obs: screen.Observation) -> dict:
    return {
        "hwnd": obs.hwnd,
        "app": obs.app,
        "titre": obs.titre,
        "total": obs.total,
        "non_lues": obs.non_lues,
        "elements": [
            {
                "index": e.index,
                "type": e.type,
                "name": e.name,
                "rect": list(e.rect),
                "actif": bool(e.actif),
                "valeur": e.valeur,
                "texte": e.texte,
                "focus": bool(e.focus),
                "liste_coupee": bool(e.liste_coupee),
            }
            for e in obs.elements
        ],
    }


def exporter_vues() -> int:
    snaps = sorted((RACINE / "tests" / "snapshots").glob("*.py"))
    buts = [
        "baisser la luminosité de l'écran",
        "augmenter la luminosité de l'écran",
        "régler la luminosité à 60",
        "VLC media player",
        "désinstaller VLC",
        "aller dans les applications installées",
    ]
    sorties = []
    for sp in snaps:
        obs = _charger_snapshot(sp.name)
        vues = []
        tris = []
        for but in buts:
            deja = set()
            nouveaux = frozenset()
            cible = ag._mots_cible(but)
            texte = obs.texte(max_lignes=26, but=but, deja=deja, nouveaux=nouveaux, cible=cible)
            vues.append({"but": but, "max_lignes": 26, "texte": texte})
            choisis = screen.trier_pertinents(obs, but, garde=26, nouveaux=nouveaux)
            tris.append({"but": but, "indices": [e.index for e in choisis]})
        sorties.append({
            "snapshot": sp.name,
            "observation": _serialiser_obs(obs),
            "vues": vues,
            "trier_pertinents": tris,
        })
    ecrire_json(FIXTURES / "vues.json", sorties)
    return len(sorties)


def exporter_stt_banc(cfg: dict) -> dict:
    import numpy as np
    import soundfile as sf

    wavs = sorted((RACINE / "tests" / "banc_audio").glob("*.wav"))
    moteur = stt.ParakeetSTT(cfg)
    moteur.prechauffer()
    sorties = []
    durees = []
    for i, w in enumerate(wavs, 1):
        audio, sr = sf.read(w, dtype="float32", always_2d=False)
        if audio.ndim > 1:
            audio = audio[:, 0]
        t0 = time.perf_counter()
        texte, detail = moteur.transcrire(audio.astype(np.float32), sr)
        durees.append(time.perf_counter() - t0)
        sorties.append({
            "wav": w.name,
            "texte": texte,
            "temoin": detail.get("temoin", ""),
            "accord": detail.get("accord", 1.0),
            "motif": detail.get("motif", ""),
        })
        if i % 50 == 0 or i == len(wavs):
            print(f"  stt_banc : {i}/{len(wavs)}", flush=True)
    ecrire_json(FIXTURES / "stt_banc.json", sorties)
    return {
        "total": len(sorties),
        "moyenne_s": round(sum(durees) / max(1, len(durees)), 4),
        "p95_s": round(sorted(durees)[int(0.95 * (len(durees) - 1))], 4) if durees else 0.0,
    }


def exporter_semantique() -> dict:
    requetes_apps = [
        "spotify", "vlc", "obs", "chrome", "brave", "zen", "discord", "whatsapp",
        "libreoffice", "audacity", "gestionnaire des taches", "parametres", "bloc-notes",
        "peinture", "calculatrice", "explorateur", "terminal", "edge", "word", "excel",
        "spautifi", "vlse", "obze", "calculatris", "bloc note", "discorde", "watsapp",
        "naviguer", "navigateur", "mozilla", "firefox", "steam", "notion", "vs code",
        "code", "visual studio", "powershell", "paint", "snipping", "capture",
        "horloge", "photos", "camera", "mail", "outlook", "teams", "zoom",
        "toto", "bidule", "zzzzz", "xyz123",
    ]
    requetes_pages = [
        "paramètres son", "réglage de l'écran", "toto", "pense-bête", "mode sombre",
        "paramètres bluetooth", "paramètres wifi", "wi-fi", "réseau", "applications installées",
        "applications", "système", "écran", "affichage", "luminosité", "veille",
        "alimentation", "batterie", "clavier", "souris", "imprimantes", "heure et langue",
        "langue", "date et heure", "accessibilité", "confidentialité", "sécurité",
        "windows update", "personnalisation", "couleurs",
    ]
    # Forcer le calcul/chargement du cache d'embeddings
    appsearch._charger()
    apps_out = []
    for q in requetes_apps:
        res = appsearch.recherche(q, topk=3)
        apps_out.append({
            "query": q,
            "top": [{"nom": a["nom"], "score": round(float(s), 4)} for a, s in res],
        })
    pages_out = []
    for q in requetes_pages:
        r = act._page_paramètres(q)
        pages_out.append({
            "query": q,
            "sortie": list(r) if r is not None else None,
        })
    data = {"apps": apps_out, "pages": pages_out}
    ecrire_json(FIXTURES / "semantique.json", data)
    return {"apps": len(apps_out), "pages": len(pages_out)}


def main():
    args = set(sys.argv[1:])
    cfg = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))
    cfg["exemples_retrieval"] = False

    FIXTURES.mkdir(parents=True, exist_ok=True)
    resume = {}

    if "--stt-seul" in args:
        resume["stt_banc"] = exporter_stt_banc(cfg)
        print(json.dumps(resume, ensure_ascii=False, indent=2))
        return

    print("1/7 ressources du cerveau…", flush=True)
    resume["ressources"] = exporter_ressources(cfg)

    dictees, banc_m, banc_a, tc, ta = _charger_manifestes()
    print(f"2/7 requetes ({len(dictees)} dictées x 2 contextes)…", flush=True)
    resume["requetes"] = exporter_requetes(cfg, dictees)

    print("3/7 ancrage…", flush=True)
    resume["ancrage"] = exporter_ancrage(ta)

    print("4/7 fonctions pures…", flush=True)
    resume["fonctions"] = exporter_fonctions(dictees, banc_m, banc_a, tc)

    print("5/7 vues (snapshots)…", flush=True)
    resume["vues"] = exporter_vues()

    print("6/7 semantique (apps + pages)…", flush=True)
    resume["semantique"] = exporter_semantique()

    if "--sans-stt" not in args:
        print("7/7 stt_banc (274 wav)…", flush=True)
        resume["stt_banc"] = exporter_stt_banc(cfg)

    print(json.dumps(resume, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
