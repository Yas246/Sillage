"""Benchmark STT : transcrit tous les mp3 de tests/ avec le moteur configuré.

Usage : conda run -n thoth python scripts/test_stt.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import json

from stt import make_stt

RACINE = Path(__file__).resolve().parent.parent
CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))

stt = make_stt(CFG)
print(f"moteur : {type(stt).__name__}")

t_load = time.time()
for mp3 in sorted((RACINE / "tests").glob("*.mp3")):
    t0 = time.time()
    texte = stt.transcribe_file(str(mp3))
    print(f"  [{time.time()-t0:5.2f}s] {mp3.name:32s} « {texte} »")
print(f"(chargement moteur inclus : {time.time()-t_load:.1f}s au total)")
