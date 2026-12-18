"""Les deux moteurs STT tournent-ils en parallèle (GIL libéré par sherpa-onnx ?)"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import soundfile as sf

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "scripts"))
from compare_stt_fr import ParakeetV3, ZipformerFR  # noqa: E402

x, _ = sf.read(RACINE / "tests" / "banc_fr" / "recit_telephone.wav", dtype="float32")
par, zipf = ParakeetV3(), ZipformerFR()
par.go(x)
zipf.go(x)

t0 = time.perf_counter()
for _ in range(6):
    a = par.go(x)
    b = zipf.go(x)
seq = (time.perf_counter() - t0) / 6

t0 = time.perf_counter()
for _ in range(6):
    with ThreadPoolExecutor(2) as ex:
        fa = ex.submit(par.go, x)
        fb = ex.submit(zipf.go, x)
        a = fa.result()
        b = fb.result()
par_ = (time.perf_counter() - t0) / 6
print(f"séquentiel {seq:.2f}s | 2 threads {par_:.2f}s | identiques : {a[:30]!r} {b[:30]!r}")
