"""Test micro : enregistre 6 s du micro par défaut, imprime le RMS par seconde,
sauvegarde tests/micro_test.wav puis le transcrit avec le moteur STT configuré.

Usage : conda run -n thoth python scripts/test_micro.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import json

import numpy as np
import sounddevice as sd

RACINE = Path(__file__).resolve().parent.parent
CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))

DUREE = 6.0
SR = 16000

print("Entrées disponibles :")
for i, d in enumerate(sd.query_devices()):
    if d["max_input_channels"] > 0:
        marque = " (défaut)" if i == sd.default.device[0] else ""
        print(f"  [{i}] {d['name']}{marque}")

print(f"\nenregistrement de {DUREE}s, parlez maintenant…")
audio = sd.rec(int(DUREE * SR), samplerate=SR, channels=1, dtype="float32", device=CFG.get("micro_device"))
sd.wait()
mono = audio[:, 0]

for s in range(int(DUREE)):
    morceau = mono[s * SR:(s + 1) * SR]
    rms = float(np.sqrt(np.mean(morceau ** 2)))
    barre = "#" * int(min(rms * 200, 60))
    print(f"  {s+1}s rms={rms:.4f} {barre}")

sortie = RACINE / "tests" / "micro_test.wav"
import soundfile as sf
sf.write(str(sortie), mono, SR, subtype="PCM_16")
print(f"sauvé : {sortie}")

from stt import make_stt
stt = make_stt(CFG)
t0 = time.time()
texte = stt.transcribe_array(mono)
print(f"STT [{time.time()-t0:.2f}s] : « {texte} »")
