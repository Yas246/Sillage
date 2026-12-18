"""Agent vocal local pour Windows : pipeline complet (prototype Python).

Modes :
  python src/main.py                # micro live : Entrée = écouter / couper, q = quitter
  python src/main.py --wav FILE     # teste STT + cerveau + action sur un fichier audio (wav/mp3/flac)
  python src/main.py --text "..."   # teste cerveau + action sans audio
  python src/main.py --screen       # liste les éléments cliquables de la fenêtre active et quitte
  python src/main.py --yes          # ne demande jamais de confirmation
  python src/main.py --stt-only     # transcrit sans appeler le cerveau

Chaîne : micro → VAD → segment → STT (deux moteurs, texte retenu seulement
s'ils sont d'accord) → cerveau (commande) → exécution (plan + navigation
observer/agir/vérifier) → tâche en attente si une information manque.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import numpy as np

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))

import actions  # noqa: E402
import agent as agent_mod  # noqa: E402
import screen as screen_mod  # noqa: E402
from agent import Agent, LlamaServer  # noqa: E402
from segmenter import Segmenter  # noqa: E402
from stt import make_stt, transcript_anglais  # noqa: E402
from vad import SileroVAD  # noqa: E402


def touche_dispo() -> str | None:
    """Clavier non bloquant sous Windows : 'entree', 'q' ou None."""
    import msvcrt

    if not msvcrt.kbhit():
        return None
    c = msvcrt.getwch()
    if c in ("\r", "\n"):
        return "entree"
    if c.lower() == "q":
        return "q"
    return "autre"


def confirmer(message: str, auto_yes: bool) -> bool:
    """Confirmation EXPLICITE d'une action destructrice, tapée au clavier dans
    la console (le « oui » vocal reste à concevoir). « oui » en entier : une
    touche isolée ne doit jamais pouvoir lancer une désinstallation."""
    if auto_yes:
        return True
    try:
        reponse = input(f"  ⚠ confirmation pour « {message} » ? [oui/N] ").strip().lower()
    except EOFError:
        return False
    return reponse in ("oui", "yes")


# Journal permanent sur disque : la fermeture de la fenêtre ne perd plus rien.
_DOSSIER_LOGS = RACINE / "logs"
_DOSSIER_LOGS.mkdir(exist_ok=True)
_LOG = open(_DOSSIER_LOGS / f"agent-{time.strftime('%Y%m%d-%H%M%S')}.log", "a", encoding="utf-8")


def journal(msg: str):
    _LOG.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    _LOG.flush()


def garder_audio(audio: np.ndarray) -> str:
    """Garde le segment entendu (logs/audio) : une commande ratée peut être
    rejouée après coup au lieu d'être devinée. 200 derniers fichiers."""
    dossier = _DOSSIER_LOGS / "audio"
    try:
        dossier.mkdir(exist_ok=True)
        nom = time.strftime("%H%M%S") + f"_{int((time.time() % 1) * 1000):03d}.wav"
        import soundfile as sf

        sf.write(dossier / nom, np.clip(audio, -1.0, 1.0), 16000, subtype="PCM_16")
        for vieux in sorted(dossier.glob("*.wav"))[:-200]:
            vieux.unlink(missing_ok=True)
        return nom
    except Exception:
        return ""


# --- état de la conversation ---
#   tache    : commande à moitié faite, il manque une information dictée ensuite
#   question : le cerveau a posé une question, la réponse arrive
def session_neuve() -> dict:
    return {"tache": None, "question": None, "derniere_dictee": None, "dernier_t": 0.0}


def _contexte(session: dict) -> str:
    import win32gui

    lignes = []
    now = time.time()
    tache = session.get("tache")
    if tache and now - tache["t"] > float(CFG.get("tache_timeout_s", 90)):
        journal("tâche en attente abandonnée (délai)")
        session["tache"] = tache = None
    question = session.get("question")
    if tache:
        fait = " ; ".join(tache["fait"][-3:]) or "rien"
        lignes.append(f"TÂCHE EN COURS : {tache['but']}. Déjà fait : {fait}. Il manque : {tache['attend']}.")
    elif question and now - question["t"] < 30:
        lignes.append(f"COMMANDE INCOMPLÈTE « {question['dicte']} » : tu as demandé « {question['question']} »")
    try:
        hwnd = screen_mod.fenetre_utilisateur()
        if hwnd and win32gui.IsWindow(hwnd):
            nom = screen_mod.get_process_name(hwnd)
            titre = (win32gui.GetWindowText(hwnd) or "")[:60]
            if not titre.startswith("Agent vocal"):
                lignes.append(f"FENÊTRE de l'utilisateur : {nom} « {titre} »")
    except Exception:
        pass
    return "\n".join(lignes)


def _meme_etape(a: dict, b: dict) -> bool:
    return a.get("action") == b.get("action") and json.dumps(a.get("args"), sort_keys=True) == json.dumps(b.get("args"), sort_keys=True)


def _executer_etape(etape: dict, agent, journal_) -> dict:
    action = etape.get("action")
    args = etape.get("args") or {}
    if action == "navigate":
        but = (args.get("goal") or "").strip()
        if not but:
            return {"ok": False, "message": "objectif de navigation vide"}
        hwnd, err = actions.cible_navigation(args.get("app") or "")
        if err or not hwnd:
            return {"ok": False, "message": err or "aucune fenêtre pour naviguer"}
        print(f"  ↳ navigation : {but}")
        return agent.boucle_navigation(but, hwnd, journal=journal_, app=args.get("app") or "")
    return actions.executer(etape, "")


def traiter_texte(dicté: str, agent, session: dict, auto_yes: bool = False) -> str:
    """Un transcript fiable → décision du cerveau → exécution.
    Retourne 'stop' si l'utilisateur arrête l'assistant."""
    contexte = _contexte(session)
    journal_ = lambda m: journal(f"  {m}")  # noqa: E731
    # une dictée qui répond à une tâche en cours ou à « quel texte veux-tu taper ? »
    # EST le texte attendu : l'ancrage ne s'applique pas à elle
    attente = session.get("tache") is not None or bool((session.get("question") or {}).get("texte"))
    # la décision telle que l'application la prend : cerveau, ancrage (faits
    # vérifiés), plan complet (les tests rejouent exactement cette fonction)
    decision, motif = agent_mod.reflechir(agent, dicté, contexte, attente, journal_)
    journal(f"cerveau {agent.duree:.2f}s brut={agent.brut!r} | dicté=« {dicté} »")
    if motif == "cerveau injoignable":
        print("  cerveau injoignable")
        return ""
    if decision is None:
        if not motif:
            print("  (réponse du cerveau illisible : je ne fais rien)")
            journal("cerveau : réponse illisible ou tronquée, rien fait")
        else:
            print(f"  · ({motif} : rien fait)")
            journal(f"REFUSÉ : {motif} | dicté=« {dicté} »")
        return ""
    for écarté in decision.get("écartés") or []:
        # étape inventée par le modèle, que l'utilisateur n'a pas demandée : on ne
        # l'exécute pas et on ne lui en parle pas, mais tout est dans le journal
        journal(f"étape écartée (absente de la dictée) : {écarté}")
    a_poser = ""
    if decision.get("ready"):
        # une étape destructive à cible inventée a été retirée du plan : on posera
        # la question (« Quelle application veux-tu désinstaller ? ») APRÈS les étapes gardées
        a_poser = (decision.get("question") or "")
        if not a_poser and agent_mod._BUT_DESTRUCTEUR.search(agent_mod.sans_accent(dicté or "")) \
                and not session.get("tache"):
            # « côté applications, pour désinstaller » : aucune application nommée,
            # aucune étape de désinstallation (voulu). On ouvre la page et on demande
            # laquelle, au lieu d'en choisir une nous-mêmes.
            mots = [w for w in agent_mod._mots(dicté) if len(w) >= 3 and w not in agent_mod.GENÉRIQUES]
            nommée = any(actions.app_installee(w) for w in mots) or re.search(r"-(le|la|les|l')", (dicté or "").lower())
            if not nommée:
                a_poser = "Quelle application veux-tu désinstaller ?"
        if a_poser:
            journal(f"ancrage : étape destructive retirée, question à poser : {a_poser}")
    if not decision.get("ready"):
        if decision.get("action") == "ask":
            say = decision.get("say", "")
            # « quel texte veux-tu taper ? » : la dictée suivante sera ce texte
            session["question"] = {"dicte": dicté, "question": say, "t": time.time(),
                                   "texte": motif == agent_mod.REFUS_TEXTE}
            print(f"  ? {say}" if say else "  (commande incomplète)")
        else:
            session["question"] = None
            print("  · (pas une commande, ignoré)")
            journal("ignoré (pas une commande)")
        return ""

    action, args = decision.get("action"), decision.get("args") or {}
    # anti-ÉCHO : le même TEXTE dicté à moins de N s est un doublon de segment
    # du micro, pas une nouvelle commande (les répétitions voulues ont d'autres
    # mots : « monte le son… encore »). La DÉCISION n'est plus comparée : deux
    # dictées différentes menant à la même action restent légitimes.
    fenetre = float(CFG.get("anti_repeat_s", 3))
    clé_texte = " ".join((dicté or "").lower().split())
    if fenetre > 0 and clé_texte == session.get("derniere_dictee") and time.time() - session.get("dernier_t", 0) < fenetre:
        print(f"  anti-répétition : même dictée il y a moins de {fenetre:.0f}s, ignorée")
        journal("anti-répétition (même dictée)")
        return ""
    session["derniere_dictee"], session["dernier_t"] = clé_texte, time.time()
    session["question"] = None

    if decision.get("say"):
        print(f"  ◆ {decision['say']}")
    if action == "stop":
        if not confirmer("arrêter l'assistant", auto_yes):
            print("  (je continue)")
            return ""
        journal("session arrêtée à la demande")
        return "stop"

    etapes = [{"action": action, "args": args}] + list((decision.get("plan") or [])[:4])
    propres = []
    for etape in etapes:  # une étape identique à la précédente n'est jouée qu'une fois
        if propres and _meme_etape(propres[-1], etape):
            continue
        propres.append(etape)
    if actions.SENSIBLE.search(dicté or "") and not auto_yes:
        if not confirmer(json.dumps(decision, ensure_ascii=False)[:120], auto_yes):
            print("  annulé")
            journal("confirmé : non")
            return ""

    fait, attend = [], decision.get("wait") or None
    for i, etape in enumerate(propres):
        r = _executer_etape(etape, agent, journal_)
        fait.append(r.get("message", ""))
        print(f"  [{i + 1}/{len(propres)}] → {r.get('message', '')}")
        journal(f"étape {i + 1}/{len(propres)} {etape.get('action')} "
                f"{json.dumps(etape.get('args', {}), ensure_ascii=False)[:200]} → {r.get('message', '')}")
        attend = r.get("wait") or attend
        if not r.get("ok", True):
            if etape.get("action") == "uninstall" and r.get("secours"):
                # winget ne connaît pas (ou ne prend pas en charge) cette application :
                # secours décidé le 19/12 = le parcours « ⋯ » des Paramètres
                app = (etape.get("args") or {}).get("app") or ""
                journal(f"secours « ⋯ » pour désinstaller « {app} »")
                ok_secours = True
                for j, s in enumerate([{"action": "open_app", "args": {"name": "paramètres"}},
                                       {"action": "navigate", "args": {"goal": f"désinstaller {app}", "app": "paramètres"}}]):
                    r2 = _executer_etape(s, agent, journal_)
                    fait.append(r2.get("message", ""))
                    print(f"    [secours {j + 1}/2] → {r2.get('message', '')}")
                    if not r2.get("ok", True):
                        ok_secours = False
                        break
                if ok_secours:
                    continue
            break  # les étapes suivantes dépendaient de celle-ci
        time.sleep(0.3)
    for manque in decision.get("non_fait") or []:
        # jamais de silence sur une partie de la commande qui n'a pas été faite
        print(f"  ✗ non fait : {manque}")
        journal(f"non fait : {manque}")
    if attend:
        session["tache"] = {"but": dicté, "fait": fait, "attend": attend, "t": time.time()}
        journal(f"tâche en attente : {attend}")
    else:
        session["tache"] = None
    if a_poser and not attend:
        session["question"] = {"dicte": dicté, "question": a_poser, "t": time.time()}
        print(f"  ? {a_poser}")
    return ""


def traiter_segment(audio: np.ndarray, stt, agent, session: dict, auto_yes: bool, stt_only: bool):
    """Transcrit (contrôle croisé), écarte ce qui n'est pas fiable, puis décide."""
    t0 = time.perf_counter()
    texte = stt.transcribe_array(audio)
    duree = time.perf_counter() - t0
    détail = getattr(stt, "dernier", {}) or {}
    entendu = détail.get("texte") or détail.get("temoin") or texte
    fichier = garder_audio(audio) if entendu else ""
    if not texte:
        if entendu:
            print(f"  [STT {duree:.1f}s ✗] écarté ({détail.get('motif')}, accord {détail.get('accord')}) : « {str(détail.get('texte', ''))[:70]} »")
            journal(f"STT ÉCARTÉ ({détail.get('motif')}, accord {détail.get('accord')}) parakeet=« {détail.get('texte', '')} » "
                    f"temoin=« {détail.get('temoin', '')} » {duree:.2f}s audio={fichier}")
        else:
            journal(f"STT vide ({détail.get('motif', 'vide')}) {duree:.2f}s")
        return None
    print(f"  [STT {duree:.1f}s ✓{détail.get('accord', '')}] « {texte} »")
    journal(f"STT {duree:.2f}s accord={détail.get('accord')} « {texte} » temoin=« {détail.get('temoin', '')} » audio={fichier}")
    if stt_only:
        return texte
    if sum(1 for c in texte if c.isalnum()) < 2:
        journal(f"segment négligeable ignoré : « {texte} »")
        return None
    if transcript_anglais(texte):
        print("  · (transcription anglaise : ignorée)")
        journal("transcription anglaise : ignorée")
        return None
    try:
        return traiter_texte(texte, agent, session, auto_yes)
    except Exception as e:
        print(f"  erreur pendant l'exécution (boucle intacte) : {type(e).__name__} : {e}")
        journal(f"ERREUR exécution : {type(e).__name__} : {e}")
        return None


def rafraichir_catalogue_si_vieux(max_heures: float = 24.0):
    """Régénère docs/apps-installees.json en arrière-plan s'il est périmé :
    une app installée hier sera lancable ce matin."""
    import subprocess
    import threading

    chemin = RACINE / "docs" / "apps-installees.json"

    def travail():
        try:
            subprocess.run([sys.executable, "-I", str(RACINE / "scripts" / "generateur_catalogue_apps.py")],
                           capture_output=True, timeout=180)
            journal("catalogue des apps régénéré")
        except Exception as e:
            journal(f"régénération catalogue ratée : {e}")

    try:
        age_h = (time.time() - chemin.stat().st_mtime) / 3600.0
    except OSError:
        age_h = 999.0
    if age_h > max_heures:
        threading.Thread(target=travail, daemon=True).start()


def prechauffer(stt=None, agent=None, attendre: bool = False):
    """Tout ce qui coûte au premier usage : STT (deux moteurs), MiniLM du tri
    sémantique, préfixe du cerveau. Sinon la première commande paie tout."""
    if stt is not None:
        try:
            if hasattr(stt, "prechauffer"):
                stt.prechauffer()
            else:
                stt.transcribe_array(np.zeros(16000, np.float32))
        except Exception as e:
            journal(f"préchauffage STT raté : {e}")
    import threading

    fil = threading.Thread(target=_charge_embedder, daemon=True)
    fil.start()
    if agent is not None:
        try:
            agent.decide("préchauffage du système", "")
            journal(f"cerveau préchauffé ({agent.tokens.get('prompt_tokens')} tokens de prompt)")
            if agent.tokens.get("prompt_tokens", 0) + 900 > int(CFG.get("llama_ctx", 8192)):
                journal("ATTENTION : le prompt commun est trop grand pour llama_ctx : "
                        "augmenter llama_ctx (le serveur tronque et répond n'importe quoi)")
                print("  ⚠ prompt trop grand pour le contexte (voir llama_ctx)")
        except Exception as e:
            journal(f"préchauffage raté : {e}")
    if attendre:  # tests : on ne veut pas mesurer les préchauffages
        fil.join(timeout=90)


def _charge_embedder():
    try:
        screen_mod._embedder()(["ListItem Système"])
        journal("MiniLM du tri sémantique chargé")
    except Exception as e:
        journal(f"MiniLM indisponible (tri sémantique en repli) : {e}")


def boucle_micro(auto_yes: bool, stt_only: bool):
    import win32gui

    from audio_source import MicSource

    vad = SileroVAD(str(RACINE / CFG["vad_model"]))
    seg = Segmenter(CFG)
    stt = make_stt(CFG)

    agent = None
    serveur = None
    if not stt_only:
        serveur = LlamaServer(CFG)
        serveur.demarrer()
        agent = Agent(CFG)
        # les grappes d'exemples en fond : chaque grappe jamais vue paierait son
        # préfill complet (4-12 s) à sa première dictée
        import threading
        threading.Thread(target=agent.préchauffer_grappes, daemon=True).start()
    session = session_neuve()
    prechauffer(stt, agent)

    print("Micros détectés :")
    for ligne in MicSource.lister_micros()[:8]:
        print("  " + ligne)
    micro = MicSource(CFG)
    print(f"micro retenu : {micro.description}")
    journal(f"micro : {micro.description}")
    micro.start()
    print("\n[Entrée] écouter / couper · [q] quitter")
    en_ecoute = False
    arret = False

    try:
        rafraichir_catalogue_si_vieux()  # une fois au démarrage, en arrière-plan
        while not arret:
            screen_mod.suivre_premier_plan()  # mémorise la fenêtre de travail de l'utilisateur
            t = touche_dispo()
            if t == "q":
                break
            if t == "entree":
                # l'utilisateur vient d'appuyer sur Entrée ICI : cette fenêtre est la console
                screen_mod.CONSOLE_HWND = win32gui.GetForegroundWindow()
                if not en_ecoute:
                    vad.reset()
                    en_ecoute = True
                    print("● j'écoute…")
                else:
                    reste = seg.close()
                    en_ecoute = False
                    print("○ arrêt d'écoute")
                    if reste is not None:
                        arret = traiter_segment(reste, stt, agent, session, auto_yes, stt_only) == "stop"

            chunk = micro.lire_chunk(timeout=0.05)
            if chunk is None or not en_ecoute:
                continue
            p = vad.prob(chunk)
            segment, _partial = seg.feed(chunk, p)
            if segment is not None:
                arret = traiter_segment(segment, stt, agent, session, auto_yes, stt_only) == "stop"
    except KeyboardInterrupt:
        print("\ninterruption")
    finally:
        micro.stop()
        if serveur:
            serveur.arreter()
        print("au revoir")


def _ouvrir_session_test(fenetre: int):
    """Session de test (--text / --wav) : le cerveau est lancé, les frappes et
    navigations ne tombent jamais dans une fenêtre au hasard ; --fenetre désigne
    la fenêtre « de l'utilisateur »."""
    actions.MODE_TEST = True
    actions.CIBLE_CLAVIER = fenetre
    serveur = LlamaServer(CFG)
    serveur.demarrer()
    agent = Agent(CFG)
    prechauffer(None, agent, attendre=True)
    return serveur, agent


def mode_wav(chemins: list, auto_yes: bool, stt_only: bool, fenetre: int = 0):
    import soundfile as sf

    stt = make_stt(CFG)
    prechauffer(stt, None)
    if stt_only:
        for chemin in chemins:
            audio, sr = sf.read(chemin, dtype="float32", always_2d=False)
            if audio.ndim > 1:
                audio = audio[:, 0]
            t0 = time.time()
            texte, détail = stt.transcrire(audio.astype(np.float32), sr)
            print(f"STT [{time.time() - t0:.1f}s] « {Path(chemin).stem} » : « {texte} » | {détail}")
        return
    serveur, agent = _ouvrir_session_test(fenetre)
    session = session_neuve()
    try:
        for chemin in chemins:
            print(f"\n--- {Path(chemin).name} ---")
            audio, sr = sf.read(chemin, dtype="float32", always_2d=False)
            if audio.ndim > 1:
                audio = audio[:, 0]
            traiter_segment(audio.astype(np.float32), stt, agent, session, auto_yes, False)
    finally:
        serveur.arreter()


def mode_texte(commandes: list, auto_yes: bool, fenetre: int = 0):
    serveur, agent = _ouvrir_session_test(fenetre)
    session = session_neuve()
    try:
        for commande in commandes:
            print(f"\n--- « {commande} » ---")
            if traiter_texte(commande, agent, session, auto_yes) == "stop":
                break
    finally:
        serveur.arreter()


def main():
    parseur = argparse.ArgumentParser()
    parseur.add_argument("--wav", nargs="+", help="un ou plusieurs fichiers audio, traités dans la même session")
    parseur.add_argument("--text", nargs="+", help="une ou plusieurs commandes, traitées dans la même session")
    parseur.add_argument("--fenetre", type=int, default=0, help="(tests) hwnd de la fenêtre « de l'utilisateur »")
    parseur.add_argument("--screen", action="store_true")
    parseur.add_argument("--yes", action="store_true")
    parseur.add_argument("--stt-only", action="store_true")
    args = parseur.parse_args()
    actions.DEMANDER_CONFIRMATION = lambda m: confirmer(m, args.yes)

    if args.screen:
        print(screen_mod.observer(None).texte(max_lignes=60))
        return
    if args.wav:
        mode_wav(args.wav, args.yes, args.stt_only, args.fenetre)
        return
    if args.text:
        mode_texte(args.text, args.yes, args.fenetre)
        return
    boucle_micro(args.yes, args.stt_only)


if __name__ == "__main__":
    main()
