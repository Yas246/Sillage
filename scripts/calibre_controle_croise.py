"""Calibration du contrôle croisé Parakeet v3 x zipformer fr sur parole bruitée.

On mélange les phrases du banc avec du bruit (rapport signal/bruit décroissant)
et on regarde : ce que dit chaque moteur, leur accord, et si l'accord permet de
détecter les transcripts peu fiables. Rien n'est enregistré.

Usage : python scripts/calibre_controle_croise.py
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from rapidfuzz import fuzz

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))
sys.path.insert(0, str(RACINE / "scripts"))

from compare_stt_fr import ParakeetV3, sans_accents, ZipformerFR  # noqa: E402

BANC = RACINE / "tests" / "banc_fr"
ATTENDU = {}
for ligne in (BANC / "attendu.txt").read_text(encoding="utf-8").splitlines():
    nom, texte = ligne.split("\t", 1)
    ATTENDU[nom] = texte


def norm(s: str) -> str:
    return " ".join(sans_accents(s).split())


def accord(a: str, b: str) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return fuzz.ratio(norm(a), norm(b)) / 100.0


def avec_bruit(x: np.ndarray, snr_db: float, rng) -> np.ndarray:
    bruit = rng.standard_normal(x.size).astype(np.float32)
    px = float(np.mean(x ** 2)) + 1e-9
    pn = float(np.mean(bruit ** 2))
    b = bruit * np.sqrt(px / pn / (10 ** (snr_db / 10.0)))
    return np.clip(x + b, -1, 1).astype(np.float32)


def main():
    par, zipf = ParakeetV3(), ZipformerFR()
    par.go(np.zeros(16000, np.float32))
    zipf.go(np.zeros(16000, np.float32))
    rng = np.random.default_rng(3)
    noms = ["nav_param_systeme", "num_montants", "cmd_musique", "recit_telephone", "multi_blocnotes"]
    print(f"{'fichier':18s} {'snr':>5s} {'gain':>5s} | {'sim':>4s} | parakeet | zipformer")
    for nom in noms:
        x, _ = sf.read(BANC / f"{nom}.wav", dtype="float32")
        for snr in (20, 10, 5, 0, -5):
            for gain in (1.0, 0.15):
                y = avec_bruit(x * gain, snr, rng)
                t0 = time.perf_counter()
                a = par.go(y)
                t1 = time.perf_counter()
                b = zipf.go(y)
                t2 = time.perf_counter()
                s = accord(a, b)
                va = fuzz.ratio(norm(a), norm(ATTENDU[nom])) / 100.0
                vb = fuzz.ratio(norm(b), norm(ATTENDU[nom])) / 100.0
                print(f"{nom:18s} {snr:>4d}dB {gain:>5.2f} | {s:4.2f} | ({t1-t0:.2f}s, v={va:.2f}) « {a[:60]} » "
                      f"| ({t2-t1:.2f}s, v={vb:.2f}) « {b[:60]} »")
    # séquence de mesure du temps enchaîné
    x, _ = sf.read(BANC / "nav_param_systeme.wav", dtype="float32")
    t0 = time.perf_counter()
    for _ in range(5):
        b = zipf.go(x)
        a = par.go(y)
    print(f"\nenchaîné zipformer puis parakeet : {(time.perf_counter()-t0)/5:.2f}s par segment")


if __name__ == "__main__":
    main()
