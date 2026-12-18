"""Scan tous les périphériques d'entrée : enregistre 2,5 s sur chacun et
imprime le RMS pour repérer le micro réellement actif.

Usage : conda run -n thoth python scripts/scan_micros.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np
import sounddevice as sd

SR = 16000
DUREE = 2.5

entrees = [(i, d) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]
print(f"{len(entrees)} périphériques d'entrée\n")

for i, d in entrees:
    nom = (d["name"][:60] + "…") if len(d["name"]) > 60 else d["name"]
    try:
        audio = sd.rec(int(DUREE * SR), samplerate=SR, channels=1, dtype="float32", device=i)
        sd.wait()
        rms = float(np.sqrt(np.mean(audio[:, 0] ** 2)))
        pic = float(np.max(np.abs(audio[:, 0])))
        verdict = "ACTIF" if pic > 0.01 else "silencieux"
        print(f"[{i:3d}] rms={rms:.4f} pic={pic:.3f} {verdict:10s} | {nom} ({d['hostapi']})")
    except Exception as e:
        print(f"[{i:3d}] erreur : {str(e)[:60]} | {nom} ({d['hostapi']})")
