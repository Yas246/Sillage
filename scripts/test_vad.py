"""Validation VAD + segmenteur : lit un mp3 de test, le découpe en chunks 512,
calcule la proba Silero, assemble les segments et les transcrit.

Usage : conda run -n thoth python scripts/test_vad.py [fichier.mp3]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import json

import numpy as np
import soundfile as sf

RACINE = Path(__file__).resolve().parent.parent
CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))

from vad import SileroVAD, SAMPLES_PER_CHUNK
from segmenter import Segmenter
from stt import make_stt

fichier = Path(sys.argv[1]) if len(sys.argv) > 1 else RACINE / "tests" / "test_ouvre_notepad.mp3"
audio, sr = sf.read(str(fichier), dtype="float32")
if audio.ndim > 1:
    audio = audio[:, 0]
if sr != 16000:
    import soxr
    audio = soxr.resample(audio, sr, 16000)
    sr = 16000

vad = SileroVAD(str(RACINE / CFG["vad_model"]))
seg = Segmenter(CFG)
probs = []
segments = []
partiels = 0
for i in range(0, len(audio) - SAMPLES_PER_CHUNK + 1, SAMPLES_PER_CHUNK):
    chunk = audio[i:i + SAMPLES_PER_CHUNK]
    p = vad.prob(chunk)
    probs.append(p)
    segment, partial = seg.feed(chunk, p)
    if partial is not None:
        partiels += 1
    if segment is not None:
        segments.append(segment)
reste = seg.close()
if reste is not None:
    segments.append(reste)

print(f"{len(probs)} chunks VAD | p max={max(probs):.2f} p moy={np.mean(probs):.2f}")
print(f"segments émis : {len(segments)} | fenêtres partielles : {partiels}")

stt = make_stt(CFG)
for i, seg_audio in enumerate(segments):
    t0 = time.time()
    texte = stt.transcribe_array(seg_audio)
    print(f"  segment {i+1} ({len(seg_audio)/16000:.1f}s, STT {time.time()-t0:.2f}s) : « {texte} »")
