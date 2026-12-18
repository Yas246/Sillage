"""Le STT à contrôle croisé sur le banc + parole bruitée + anglais : que retient-il ?"""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))
sys.path.insert(0, str(RACINE / "scripts"))

from stt import ParakeetSTT, transcript_anglais  # noqa: E402

CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))
BANC = RACINE / "tests" / "banc_fr"
ATTENDU = dict(l.split("\t", 1) for l in (BANC / "attendu.txt").read_text(encoding="utf-8").splitlines())

stt = ParakeetSTT(CFG)
print("témoin chargé :", stt.temoin is not None)
rng = np.random.default_rng(5)


def bruit(x, snr_db):
    b = rng.standard_normal(x.size).astype(np.float32)
    b *= np.sqrt((np.mean(x ** 2) + 1e-9) / (np.mean(b ** 2) + 1e-12) / 10 ** (snr_db / 10))
    return np.clip(x + b, -1, 1).astype(np.float32)


print("\n=== banc propre ===")
for f in sorted(BANC.glob("*.wav")):
    x, _ = sf.read(f, dtype="float32")
    if x.ndim > 1:
        x = x[:, 0]
    y, d = stt.transcrire(x)
    ok = "ok " if (y.strip() == ATTENDU[f.stem].strip() or not ATTENDU[f.stem] and not y) else "   "
    print(f"{ok}{f.stem:20s} {d['s']:.2f}s accord={d['accord']} | « {y[:75]} » | témoin « {d.get('temoin', '')[:50]} »"
          + (f" | ANGLAIS -> ignoré" if y and transcript_anglais(y) else ""))

print("\n=== parole bruitée (que doit-on retenir ?) ===")
for nom, snrs in (("nav_param_systeme", (20, 5, 0, -5)), ("multi_blocnotes", (20, 5, 0, -5)),
                  ("cmd_musique", (10, 5, 0, -5)), ("num_montants_f", (10, 0, -5)), ("anglais_bruit", (30,))):
    x, _ = sf.read(BANC / f"{nom}.wav", dtype="float32")
    if x.ndim > 1:
        x = x[:, 0]
    for snr in snrs:
        y, d = stt.transcrire(bruit(x, snr))
        print(f"  {nom:18s} {snr:>3d}dB accord={d['accord']:<4} {d['motif']:26s} retenu=« {y[:62]} » | parakeet « {d['texte'][:48]} » | témoin « {d.get('temoin', '')[:40]} »")

print("\n=== filtre de langue ===")
for t in ("The Jasper", "That's it. Okay.", "Yeah.", "Lance The Weeknd", "Do you have something without ground? Without ground. Oh my god. Yeah.",
          "You are.", "It's like.", "I don't guess three twenty. Two seventeen two seventy.", "Ouvre Spotify", "Mets la chanson suivante",
          "Okay, two hundred feet. Two hundred twenty or not what I have, not fair. Two fifteen.", "Play Drake"):
    print(f"  anglais={str(transcript_anglais(t)):5s} « {t[:70]} »")
