"""Départage des moteurs STT sur le banc français (tests/banc_fr).

Usage : python scripts/compare_stt_fr.py [moteur ...]
Moteurs : parakeet (v3 multilingue, actuel), canary (fr forcé), zipformer (fr streaming)

Un bon moteur : texte exact sur les commandes, chiffres français, et VIDE sur le
bruit et le silence (tout texte sur du bruit = hallucination).
"""
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

RACINE = Path(__file__).resolve().parent.parent
BANC = RACINE / "tests" / "banc_fr"
ATTENDU = {}
for ligne in (BANC / "attendu.txt").read_text(encoding="utf-8").splitlines():
    nom, texte = ligne.split("\t", 1)
    ATTENDU[nom] = texte

sys.path.insert(0, str(RACINE / "src"))


def sans_accents(s):
    import unicodedata

    s = "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")
    return "".join(c if c.isalnum() else " " for c in s).strip()


class CanaryFR:
    def __init__(self):
        import sherpa_onnx

        d = str(RACINE / "models" / "canary-fr")
        self.rec = sherpa_onnx.OfflineRecognizer.from_nemo_canary(
            encoder=f"{d}/encoder.int8.onnx", decoder=f"{d}/decoder.int8.onnx", tokens=f"{d}/tokens.txt",
            src_lang="fr", tgt_lang="fr", num_threads=4,
        )

    def go(self, x):
        s = self.rec.create_stream()
        s.accept_waveform(16000, x)
        self.rec.decode_stream(s)
        return s.result.text.strip()


class ZipformerFR:
    def __init__(self):
        import sherpa_onnx

        d = str(RACINE / "models" / "zipformer-fr")
        self.rec = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=f"{d}/tokens.txt", encoder=f"{d}/encoder.onnx", decoder=f"{d}/decoder.onnx",
            joiner=f"{d}/joiner.onnx", num_threads=2,
        )

    def go(self, x):
        s = self.rec.create_stream()
        s.accept_waveform(16000, x)
        tail = np.zeros(16000, np.float32)  # laisse le modèle finir son décodage
        s.accept_waveform(16000, tail)
        while self.rec.is_ready(s):
            self.rec.decode_stream(s)
        return self.rec.get_result(s).strip()


class ParakeetV3:
    def __init__(self):
        import json

        import sherpa_onnx

        cfg = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))
        self.rec = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(RACINE / cfg["parakeet_encoder"]), decoder=str(RACINE / cfg["parakeet_decoder"]),
            joiner=str(RACINE / cfg["parakeet_joiner"]), tokens=str(RACINE / cfg["parakeet_tokens"]),
            num_threads=4, model_type="nemo_transducer",
        )

    def go(self, x):
        s = self.rec.create_stream()
        s.accept_waveform(16000, x)
        self.rec.decode_stream(s)
        return s.result.text.strip()


MOTEURS = {"parakeet": ParakeetV3, "canary": CanaryFR, "zipformer": ZipformerFR}


def score(obtenu: str, attendu: str) -> float:
    from rapidfuzz import fuzz

    return fuzz.ratio(sans_accents(obtenu), sans_accents(attendu)) / 100.0


def main():
    noms = sys.argv[1:] or ["parakeet"]
    fichiers = sorted(p for p in BANC.glob("*.wav"))
    for nom_moteur in noms:
        try:
            moteur = MOTEURS[nom_moteur]()
        except Exception as e:
            print(f"[{nom_moteur}] indisponible : {e}")
            continue
        t0 = time.time()  # préchauffage
        moteur.go(np.zeros(16000, np.float32))
        print(f"\n===== {nom_moteur} (chargé + préchauffé en {time.time()-t0:.1f}s) =====")
        total, n, halluc, vides_ok = 0.0, 0, 0, 0
        for f in fichiers:
            x, sr = sf.read(f, dtype="float32")
            if x.ndim > 1:
                x = x[:, 0]
            t = time.perf_counter()
            y = moteur.go(x.astype(np.float32))
            dt = time.perf_counter() - t
            attendu = ATTENDU.get(f.stem, "")
            if attendu:
                s = score(y, attendu)
                total += s
                n += 1
                drapeau = "  " if s >= 0.9 else ("~ " if s >= 0.7 else "X ")
            else:
                drapeau = "ok" if not y else "HALLUCINATION"
                if not y:
                    vides_ok += 1
                else:
                    halluc += 1
            print(f" {drapeau} {f.stem:20s} {dt:4.2f}s | « {y} »")
        print(f"--> moyenne similarité {total/max(1,n):.3f} sur {n} phrases | "
              f"bruit/silence : {vides_ok} vides corrects, {halluc} hallucinations")


if __name__ == "__main__":
    main()
