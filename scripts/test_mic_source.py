"""Test sec du MicSource : résout le micro par nom, ouvre le flux, capture 4 s,
vérifie que des chunks de 512 arrivent et mesure l'activité."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import json

import numpy as np

RACINE = Path(__file__).resolve().parent.parent
CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))

from audio_source import MicSource

micro = MicSource(CFG)
print("micro retenu :", micro.description)
micro.start()
total = 0.0
pic = 0.0
n_chunks = 0
t0 = time.time()
while time.time() - t0 < 4.0:
    c = micro.lire_chunk(timeout=0.2)
    if c is not None and c.size == 512:
        n_chunks += 1
        total += float(np.sqrt(np.mean(c ** 2)))
        pic = max(pic, float(np.max(np.abs(c))))
micro.stop()
print(f"chunks 512 reçus : {n_chunks} (~{n_chunks * 32 / 1000:.1f}s) | rms moyen {total / max(1, n_chunks):.4f} | pic {pic:.3f}")
