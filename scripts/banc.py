"""Banc audio FIXE : TTS -> STT -> décision (aucune action exécutée, aucune
fenêtre ouverte). C'est le chiffre unique par version du prompt et du code ;
la partie À L'AVEUGLE (banc_manifest_aveugle.py) n'a jamais servi à corriger
le prompt : elle mesure la généralisation, pas le par-coeur.

Usage : python scripts/banc.py [banc|aveugle|tout]        (défaut : tout)
Sortie : chiffre final « RÉSULTAT : banc x/y | aveugle a/b », détails dans
logs/banc-AAAAMMJJ-HHMMSS.txt. Code retour 1 si un seul cas échoue (le gel du
prompt veut qu'un correctif prouve la non-régression avant d'être annoncé).

Piège connu : edge-tts a besoin du réseau ; les wav sont mis en cache dans
tests/banc_audio/ (clé = empreinte du texte et de la voix), donc les lancements
suivants ne re-synthétisent rien.
"""
import asyncio
import hashlib
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))
sys.path.insert(0, str(RACINE / "scripts"))

import main as m  # noqa: E402  (charge la config)
import agent as agent_mod  # noqa: E402
import fabrique_banc_fr  # noqa: E402
from banc_manifest import BANC  # noqa: E402
from banc_manifest_aveugle import AVEUGLE  # noqa: E402

CACHE = RACINE / "tests" / "banc_audio"
CACHE.mkdir(parents=True, exist_ok=True)
VOIX = ("fr-FR-DeniseNeural", "fr-FR-HenriNeural")
LOG = RACINE / "logs"
LOG.mkdir(exist_ok=True)


def sa(texte: str) -> str:
    texte = "".join(c for c in unicodedata.normalize("NFD", texte or "") if unicodedata.category(c) != "Mn")
    return " ".join(texte.lower().split())


def etapes(d):
    if not d:
        return []
    return [d] + list(d.get("plan") or [])


def args_ok(donné, voulu):
    for k, v in (voulu or {}).items():
        réel = (donné or {}).get(k)
        if v is None:
            if réel not in (None, ""):
                return False
        elif isinstance(v, str):
            if sa(v) not in sa(str(réel or "")):
                return False
        elif réel != v:
            return False
    return True


def une_condition(cond, d, motif) -> tuple:
    """(passée ?, raison si ratée)."""
    if "alternatives" in cond:
        if any(une_condition(c, d, motif)[0] for c in cond["alternatives"]):
            return True, ""
        return False, f"attendait l'une de : {cond['alternatives']}"
    if "etape" in cond:
        action, voulu = cond["etape"]
        if any(e.get("action") == action and args_ok(e.get("args") or {}, voulu) for e in etapes(d)):
            return True, ""
        où = json_flat(d)
        return False, f"attendait l'étape {action} {voulu} (décision : {où})"
    if "ordre" in cond:
        buts = [sa((e.get("args") or {}).get("goal") or "") for e in etapes(d) if e.get("action") == "navigate"]
        pos = [next((i for i, b in enumerate(buts) if sa(f) in b), None) for f in cond["ordre"]]
        trouvés = [p for p in pos if p is not None]
        if trouvés and trouvés == sorted(trouvés):
            return True, ""
        return False, f"ordre attendu {cond['ordre']} (buts : {buts})"
    if "rien" in cond:
        if d is None or not d.get("ready") or d.get("action") == "ignore":
            return True, ""
        return False, f"attendait AUCUNE action (obtenu : {json_flat(d)})"
    if "question" in cond:
        if d is not None and not d.get("ready") and d.get("action") == "ask" \
                and sa(cond["question"]) in sa(d.get("say") or ""):
            return True, ""
        return False, f"attendait la question « {cond['question']} » (décision : {json_flat(d)})"
    if "wait" in cond:
        # « attend une dictée » OU la question « quel texte veux-tu taper ? » :
        # deux façons sûres de réclamer le texte manquant
        if d is not None and (d.get("wait") or (not d.get("ready") and d.get("action") == "ask"
                                                and "texte" in sa(d.get("say") or ""))):
            return True, ""
        return False, f"attendait une mise en attente (décision : {json_flat(d)})"
    if "stop" in cond:
        if d is not None and d.get("action") == "stop":
            return True, ""
        return False, f"attendait stop (décision : {json_flat(d)})"
    return False, f"condition inconnue : {cond}"


def json_flat(d):
    import json
    if d is None:
        return "REFUSÉ"
    if not d.get("ready"):
        return f"{d.get('action')} : {d.get('say')}"
    es = etapes(d)
    return " > ".join(f"{e.get('action')}:{str((e.get('args') or {}).get('op') or (e.get('args') or {}).get('goal') or (e.get('args') or {}).get('name') or (e.get('args') or {}).get('setting') or '')[:30]}" for e in es)


TAUX = "-10%"  # parlé lentement, comme une vraie dictée


def wav_de(texte: str, voix: str) -> Path:
    clé = hashlib.sha1(f"{voix}|{TAUX}|{texte}".encode("utf-8")).hexdigest()[:16]
    return CACHE / f"{clé}.wav"


def synthétiser_manquants(entries):
    manquants = {}
    for e in entries:
        nom, texte = e[0], e[1]
        voix = e[5] if len(e) > 5 else VOIX[sum(map(ord, nom)) % 2]
        chemin = wav_de(texte, voix)
        if not chemin.exists():
            manquants[chemin] = (texte, voix)
    for i, (chemin, (texte, voix)) in enumerate(manquants.items(), 1):
        for essai in (1, 2, 3):
            try:
                x = asyncio.run(fabrique_banc_fr.synthese(texte, voix, TAUX))
                break
            except Exception as ex:
                if essai == 3:
                    raise RuntimeError(f"TTS impossible pour « {texte[:40]} » : {ex}") from ex
                time.sleep(3 * essai)  # edge-tts perd parfois la connexion en rafale
        sf.write(chemin, x, 16000)
        time.sleep(0.3)
        print(f"  audio {i}/{len(manquants)} : {chemin.name} ({len(x) / 16000:.1f}s)", flush=True)


def passer(entries, étiquette, stt, agent, lignes):
    bons = 0
    for e in entries:
        nom, texte, contexte, attente, attendu = e[0], e[1], e[2], e[3], e[4]
        voix = e[5] if len(e) > 5 else VOIX[sum(map(ord, nom)) % 2]
        audio, sr = sf.read(wav_de(texte, voix), dtype="float32", always_2d=False)
        if audio.ndim > 1:
            audio = audio[:, 0]
        transcript, détail = stt.transcrire(audio.astype(np.float32), sr)
        try:
            d, motif = agent_mod.reflechir(agent, transcript, contexte, attente)
        except Exception as ex:
            d, motif = None, f"ERREUR cerveau : {ex}"
        ratés = []
        for cond in attendu:
            ok, raison = une_condition(cond, d, motif)
            if not ok:
                ratés.append(raison)
        bons += not ratés
        marque = "OK     " if not ratés else "ÉCHEC  "
        ligne = f"{marque}| {étiquette:7} | {nom:22} | « {transcript} »" + \
                (f" | {' ; '.join(ratés)}" if ratés else "")
        print(ligne[:240], flush=True)
        lignes.append(ligne + (f"  [détail STT {détail}]" if détail else ""))
    return bons, len(entries)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "tout"
    entries = []
    if mode in ("banc", "tout"):
        entries += [("banc", e) for e in BANC]
    if mode in ("aveugle", "tout"):
        entries += [("aveugle", e) for e in AVEUGLE]
    print(f"banc : {len(entries)} dictations ; synthèse des wav manquants…", flush=True)
    synthétiser_manquants([e for _, e in entries])

    stt = m.make_stt(m.CFG)
    m.prechauffer(stt, None)
    serveur = m.LlamaServer(m.CFG)
    serveur.demarrer()
    agent = m.Agent(m.CFG)
    agent.decide("préchauffage", "")
    agent.préchauffer_grappes()   # toutes les grappes chaudes : la mesure porte sur les décisions, pas sur le cache
    print(f"prompt {agent.tokens.get('prompt_tokens')} tokens ; décision en cours…", flush=True)

    lignes = [f"banc du {time.strftime('%Y-%m-%d %H:%M:%S')} | prompt {agent.tokens.get('prompt_tokens')} tokens"]
    totaux = {}
    for étiquette in ("banc", "aveugle"):
        sous = [e for t, e in entries if t == étiquette]
        bons, total = passer(sous, étiquette, stt, agent, lignes)
        totaux[étiquette] = (bons, total)
    print(f"\nRÉSULTAT : banc {totaux['banc'][0]}/{totaux['banc'][1]} | "
          f"aveugle {totaux['aveugle'][0]}/{totaux['aveugle'][1]}", flush=True)
    lignes.append(f"RÉSULTAT : banc {totaux['banc'][0]}/{totaux['banc'][1]} | aveugle {totaux['aveugle'][0]}/{totaux['aveugle'][1]}")
    chemin_log = LOG / f"banc-{time.strftime('%Y%m%d-%H%M%S')}.txt"
    chemin_log.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    print(f"détails : {chemin_log}")
    return 0 if all(b == t for b, t in totaux.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
