"""Juge par rejeu : réutilise les prédicats Python sans les réécrire.

Modes :
  python -X utf8 scripts/parite/rejeu.py collecte <test_cerveau|banc|vues>
      -> collecte les cas à jouer dans sillage/fixtures/cas_<test>.json
  python -X utf8 scripts/parite/rejeu.py reference <test_cerveau|banc|vues>
      -> exécute la VRAIE référence Python (llama-server) et écrit
         sillage/sorties/<test>_python.json (contrôle de fidélité du juge)
  python -X utf8 scripts/parite/rejeu.py juge <test_cerveau|banc|vues> <sortie.json>
      -> rejoue le script de test Python avec les décisions (et transcriptions
         éventuelles pour banc) produites par Rust ou Python, sans lancer
         llama-server.
"""
import importlib.util
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
SRC = RACINE / "src"
SCRIPTS = RACINE / "scripts"
FIXTURES = RACINE / "sillage" / "fixtures"
SORTIES = RACINE / "sillage" / "sorties"

for p in (str(SRC), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)


def cle_cas(dicte: str, contexte: str, tache: bool) -> str:
    return json.dumps([dicte, contexte, bool(tache)], ensure_ascii=False)


def cle_nav(but: str, fait: list, vue: str, curseur: bool) -> str:
    return json.dumps(["nav", but, list(fait), vue, bool(curseur)], ensure_ascii=False)


class _ServeurInerte:
    def __init__(self, *_a, **_kw):
        pass

    def demarrer(self):
        pass

    def arreter(self):
        pass

    def est_pret(self) -> bool:
        return True


class _FauxSTT:
    def __init__(self, table_stt: dict):
        self.table = table_stt
        self.dernier = {}

    def prechauffer(self):
        pass

    def transcrire(self, audio, sr: int = 16000):
        # On identifie le wav par le nom courant mémorisé juste avant l'appel
        nom = getattr(self, "_wav_courant", "")
        entree = self.table.get(nom, {})
        detail = {
            "texte": entree.get("texte", ""),
            "temoin": entree.get("temoin", ""),
            "accord": entree.get("accord", 1.0),
            "motif": entree.get("motif", ""),
        }
        self.dernier = detail
        return detail["texte"], detail


def _charger_module(nom_test: str):
    chemins = {
        "test_cerveau": SCRIPTS / "test_cerveau.py",
        "banc": SCRIPTS / "banc.py",
        "vues": SCRIPTS / "test_vues_reelles.py",
    }
    if nom_test not in chemins:
        raise SystemExit(f"test inconnu : {nom_test} (attendus : {', '.join(chemins)})")
    spec = importlib.util.spec_from_file_location(f"rejeu_{nom_test}", chemins[nom_test])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _cles_banc():
    import banc_manifest
    import banc_manifest_aveugle

    items = []
    for etiquette, entries in (("banc", banc_manifest.BANC), ("aveugle", banc_manifest_aveugle.AVEUGLE)):
        for e in entries:
            nom, texte, contexte, attente = e[0], e[1], e[2], e[3]
            voix = e[5] if len(e) > 5 else ("fr-FR-DeniseNeural", "fr-FR-HenriNeural")[sum(map(ord, nom)) % 2]
            wav = f"{__import__('hashlib').sha1(f'{voix}|-10%|{texte}'.encode('utf-8')).hexdigest()[:16]}.wav"
            items.append((etiquette, nom, wav, texte, contexte, attente))
    return items


def _construire_collecte(nom_test: str) -> dict:
    if nom_test == "test_cerveau":
        mod = _charger_module("test_cerveau")
        cas = []
        for dicte, contexte, tache, _ in mod.CAS:
            for ctx in [contexte] * mod.REPETITIONS + [contexte + "\n" + mod.FEN] * mod.REPETITIONS:
                cas.append({
                    "cle": cle_cas(dicte, ctx, tache),
                    "dicte": dicte,
                    "contexte": ctx,
                    "tache": bool(tache),
                })
        # Dédupliquer les clés tout en gardant la liste des répétitions
        uniques = {}
        for c in cas:
            uniques.setdefault(c["cle"], c)
        return {
            "test": "test_cerveau",
            "total_evaluations": len(cas),
            "cas": list(uniques.values()),
        }

    if nom_test == "vues":
        mod = _charger_module("vues")
        # 3 répétitions par cas comme test_vues_reelles.main()
        cas = {}
        for _nom, but, fait, vue, _ok in mod.CAS:
            k = cle_nav(but, fait, vue, "Slider" in vue)
            cas.setdefault(k, {
                "cle": k,
                "but": but,
                "fait": list(fait),
                "vue": vue,
                "curseur": "Slider" in vue,
            })
        return {
            "test": "vues",
            "repetitions": 3,
            "cas": list(cas.values()),
        }

    if nom_test == "banc":
        items = _cles_banc()
        stt_golden_path = FIXTURES / "stt_banc.json"
        stt_map = {}
        if stt_golden_path.exists():
            for e in json.loads(stt_golden_path.read_text(encoding="utf-8")):
                stt_map[e["wav"]] = e
        cas = {}
        for etiquette, nom, wav, _texte, contexte, attente in items:
            # Clé logique : etiquettes/nom + wav (le texte STT peut venir de Rust)
            cle_id = f"{etiquette}:{nom}"
            cas[cle_id] = {
                "id": cle_id,
                "etiquette": etiquette,
                "nom": nom,
                "wav": wav,
                "contexte": contexte,
                "attente": bool(attente),
                "stt_python": stt_map.get(wav, {}).get("texte", ""),
            }
        return {
            "test": "banc",
            "total": len(items),
            "cas": list(cas.values()),
        }

    raise SystemExit(f"test inconnu : {nom_test}")


def _executer_juge(nom_test: str, donnees_rejeu: dict) -> int:
    import agent as ag_mod

    decisions = donnees_rejeu.get("decisions", {})
    navigations = donnees_rejeu.get("navigations", {})
    stt_rust = donnees_rejeu.get("stt", {})

    # Index secondaire (dicte, tache) -> liste d'entrées pour les appels de
    # re-réflexion dont le contexte est enrichi d'un INDICE_*.
    par_dicte = {}
    for _k, entree in decisions.items():
        try:
            d, ctx, t = json.loads(_k)
            par_dicte.setdefault((d, bool(t)), []).append((ctx, entree))
        except Exception:
            pass

    def _chercher_decision(dicte: str, contexte: str, tache: bool):
        k = cle_cas(dicte, contexte, tache)
        if k in decisions:
            return decisions[k]
        # Pour un appel de re-réflexion (contexte enrichi d'un INDICE), retrouver
        # la clé de base de cette dictée (avec ou sans contexte initial).
        for t in (bool(tache), not bool(tache)):
            for ctx_base, entree in par_dicte.get((dicte, t), []):
                if contexte.startswith(ctx_base):
                    return entree
        raise KeyError(k)

    # Empêcher tout lancement de LlamaServer
    ag_mod.LlamaServer = _ServeurInerte

    if nom_test == "test_cerveau":
        mod = _charger_module("test_cerveau")
        mod.LlamaServer = _ServeurInerte

        class AgentRejeu:
            def __init__(self, *_a, **_kw):
                self.brut = "{}"
                self.duree = 0.0
                self.tokens = {"prompt_tokens": 0}

            def decide(self, dicte, contexte=""):
                if dicte == "préchauffage":
                    return None
                entree = _chercher_decision(dicte, contexte, False)
                self.brut = entree.get("brut") or json.dumps(entree.get("decision"), ensure_ascii=False)
                return entree.get("decision")

        def faux_reflechir(agent, dicte, contexte, tache, journal=None, brut=None):
            k = cle_cas(dicte, contexte, tache)
            entree = decisions[k]
            agent.brut = entree.get("brut") or ""
            return entree.get("decision"), entree.get("motif", "")

        mod.Agent = AgentRejeu
        mod.reflechir = faux_reflechir
        mod.main()
        return 0

    if nom_test == "vues":
        mod = _charger_module("vues")
        mod.m.LlamaServer = _ServeurInerte

        class AgentVuesRejeu:
            def __init__(self, *_a, **_kw):
                self.brut = "{}"
                self.duree = 0.0

            def naviguer(self, but, fait, vue, curseur=True):
                k = cle_nav(but, fait, vue, curseur)
                entree = navigations[k]
                self.brut = entree.get("brut") or json.dumps(entree.get("decision"), ensure_ascii=False)
                return entree.get("decision")

        mod.m.Agent = AgentVuesRejeu
        # En mode juge, on ne touche pas aux CAS_CODE si demandé sans-code, sinon tout tourne
        mod.main()
        return 0

    if nom_test == "banc":
        mod = _charger_module("banc")
        mod.m.LlamaServer = _ServeurInerte
        mod.m.Agent = lambda *_a, **_kw: object()

        faux_stt = _FauxSTT(stt_rust)
        mod.m.make_stt = lambda _cfg: faux_stt
        mod.m.prechauffer = lambda *_a, **_kw: None
        mod.synthétiser_manquants = lambda _entries: None

        # Associer chaque Path wav à son nom de fichier dans _FauxSTT
        orig_wav_de = mod.wav_de
        wav_par_chemin = {}

        def wav_de_suivi(texte, voix):
            p = orig_wav_de(texte, voix)
            wav_par_chemin[str(p)] = p.name
            return p

        mod.wav_de = wav_de_suivi

        import soundfile as sf
        orig_read = sf.read

        def read_suivi(path, *a, **kw):
            faux_stt._wav_courant = wav_par_chemin.get(str(path), Path(path).name)
            return orig_read(path, *a, **kw)

        sf.read = read_suivi

        class AgentBancRejeu:
            def __init__(self, *_a, **_kw):
                self.brut = ""
                self.duree = 0.0
                self.tokens = {}

            def préchauffer_grappes(self):
                pass

            def decide(self, dicte, contexte=""):
                if dicte == "préchauffage":
                    return None
                entree = _chercher_decision(dicte, contexte, False)
                self.brut = entree.get("brut") or ""
                return entree.get("decision")

        faux_agent = AgentBancRejeu()
        mod.m.Agent = lambda *_a, **_kw: faux_agent

        def faux_reflechir(agent, dicte, contexte, tache, journal=None, brut=None):
            k = cle_cas(dicte, contexte, tache)
            entree = decisions[k]
            return entree.get("decision"), entree.get("motif", "")

        mod.agent_mod.reflechir = faux_reflechir
        # Ne pas écrire de fichier log dans logs/ en mode juge si on veut juste stdout
        import sys as _sys
        old_argv = _sys.argv
        _sys.argv = ["banc.py", "tout"]
        try:
            code = mod.main()
        finally:
            _sys.argv = old_argv
        return code

    raise SystemExit(f"test inconnu : {nom_test}")


def _collecter_reference(nom_test: str, chemin_sortie: Path) -> int:
    """Exécute la VRAIE référence Python (avec llama-server) et enregistre
    toutes ses réponses dans chemin_sortie pour vérifier la fidélité du juge."""
    import agent as ag_mod

    donnees = {"test": nom_test, "decisions": {}, "navigations": {}, "stt": {}}

    if nom_test == "test_cerveau":
        mod = _charger_module("test_cerveau")
        mod.LlamaServer(ag_mod.json.loads((RACINE / "config.json").read_text(encoding="utf-8"))).demarrer()
        ag = mod.Agent(mod.CFG)
        ag.decide("préchauffage", "")
        for dicte, contexte, tache, _ in mod.CAS:
            for ctx in [contexte] * mod.REPETITIONS + [contexte + "\n" + mod.FEN] * mod.REPETITIONS:
                k = cle_cas(dicte, ctx, tache)
                if k in donnees["decisions"]:
                    continue
                brut = ag.decide(dicte, ctx)
                d, motif = ag_mod.reflechir(ag, dicte, ctx, tache, brut=brut)
                donnees["decisions"][k] = {
                    "brut": ag.brut,
                    "decision": d,
                    "motif": motif,
                }
        chemin_sortie.parent.mkdir(parents=True, exist_ok=True)
        chemin_sortie.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"référence collectée : {len(donnees['decisions'])} clés -> {chemin_sortie}")
        return 0

    if nom_test == "vues":
        mod = _charger_module("vues")
        mod.m.LlamaServer(mod.m.CFG).demarrer()
        ag = mod.m.Agent(mod.m.CFG)
        for _nom, but, fait, vue, _ok in mod.CAS:
            k = cle_nav(but, fait, vue, "Slider" in vue)
            if k in donnees["navigations"]:
                continue
            d = ag.naviguer(but, fait, vue, curseur="Slider" in vue) or {}
            donnees["navigations"][k] = {"brut": ag.brut, "decision": d}
        chemin_sortie.parent.mkdir(parents=True, exist_ok=True)
        chemin_sortie.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"référence collectée : {len(donnees['navigations'])} clés -> {chemin_sortie}")
        return 0

    if nom_test == "banc":
        mod = _charger_module("banc")
        stt = mod.m.make_stt(mod.m.CFG)
        mod.m.LlamaServer(mod.m.CFG).demarrer()
        ag = mod.m.Agent(mod.m.CFG)
        ag.decide("préchauffage", "")
        for etiquette, nom, wav, _texte, contexte, attente in _cles_banc():
            chemin_wav = RACINE / "tests" / "banc_audio" / wav
            import soundfile as sf
            audio, sr = sf.read(chemin_wav, dtype="float32", always_2d=False)
            if audio.ndim > 1:
                audio = audio[:, 0]
            transcript, detail = stt.transcrire(audio.astype("float32"), sr)
            donnees["stt"][wav] = detail
            k = cle_cas(transcript, contexte, attente)
            if k not in donnees["decisions"]:
                d, motif = mod.agent_mod.reflechir(ag, transcript, contexte, attente)
                donnees["decisions"][k] = {"brut": ag.brut, "decision": d, "motif": motif}
        chemin_sortie.parent.mkdir(parents=True, exist_ok=True)
        chemin_sortie.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"référence collectée : {len(donnees['stt'])} wav, {len(donnees['decisions'])} clés -> {chemin_sortie}")
        return 0

    raise SystemExit(f"test inconnu : {nom_test}")


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(2)
    mode = sys.argv[1]
    nom_test = sys.argv[2]

    if mode == "collecte":
        data = _construire_collecte(nom_test)
        dst = Path(sys.argv[3]) if len(sys.argv) > 3 else FIXTURES / f"cas_{nom_test}.json"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"collecte {nom_test} : {len(data['cas'])} cas -> {dst}")
        return

    if mode == "reference":
        dst = Path(sys.argv[3]) if len(sys.argv) > 3 else SORTIES / f"{nom_test}_python.json"
        sys.exit(_collecter_reference(nom_test, dst))

    if mode == "juge":
        if len(sys.argv) < 4:
            raise SystemExit("usage : rejeu.py juge <test> <sortie.json> [--sans-code]")
        src_json = Path(sys.argv[3])
        donnees = json.loads(src_json.read_text(encoding="utf-8"))
        if "--sans-code" in sys.argv and nom_test == "vues":
            mod = _charger_module("vues")
            mod.CAS_CODE = []
        sys.exit(_executer_juge(nom_test, donnees))

    raise SystemExit(f"mode inconnu : {mode} (collecte | reference | juge)")


if __name__ == "__main__":
    main()
