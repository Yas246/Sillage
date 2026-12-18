"""Comparatif STT sur les wav de tests/ : moteur configuré vs références.

Usage : conda run -n thoth python scripts/compare_stt.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import json

from stt import make_stt

RACINE = Path(__file__).resolve().parent.parent
CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))

ATTENDU = {
    "test_ouvre_spotify": "ouvre spotify",
    "test_calc": "ouvre la calculatrice",
    "test_ouvre_notepad": "ouvre le bloc notes",
    "test_type_notepad": "tape bonjour le monde",
    "test_incomplet": "ouvre",
    "test_ouvre_edge": "ouvre edge",
}

stt = make_stt(CFG)
print(f"moteur : {type(stt).__name__}")
totaux = 0.0
n = 0
for wav in sorted((RACINE / "tests").glob("test_*.wav")):
    cle = wav.stem
    t0 = time.time()
    texte = stt.transcribe_file(str(wav))
    duree = time.time() - t0
    totaux += duree
    n += 1
    marque = "OK " if cle in ATTENDU and ATTENDU[cle] in texte.lower() else "   "
    print(f"  [{duree:4.2f}s] {marque}{cle:22s} « {texte} »")
print(f"moyenne : {totaux / max(1, n):.2f}s par segment")
