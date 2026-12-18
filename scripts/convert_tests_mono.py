"""Reconvertit tous les mp3 de tests/ en wav mono 16 kHz proprement (soxr)."""
import glob

import soxr
import soundfile as sf

for f in glob.glob("tests/*.mp3"):
    x, sr = sf.read(f, dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    x = soxr.resample(x, sr, 16000)
    sf.write(f[:-4] + ".wav", x, 16000, subtype="PCM_16")
    print("ok", f)
