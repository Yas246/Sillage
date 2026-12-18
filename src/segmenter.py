"""Découpe le flux audio en segments de parole (VAD) et fournit la fenêtre partielle.

Inspiré du moteur de Flash STT v3 : buffer glissant, émission de segments quand
le silence revient, et fenêtre partielle toutes les ~2 s pendant la parole.
"""
import time
from collections import deque

import numpy as np

from vad import SAMPLES_PER_CHUNK


class Segmenter:
    def __init__(self, cfg: dict):
        self.th_on = float(cfg.get("vad_threshold", 0.5))
        self.th_off = float(cfg.get("vad_release", 0.35))
        self.silence_s = float(cfg.get("vad_silence_s", 0.7))
        self.min_speech_s = float(cfg.get("min_speech_s", 0.4))
        self.max_s = float(cfg.get("max_segment_s", 15.0))
        self.speech: deque[np.ndarray] = deque()  # chunks de la parole en cours
        self.speech_s = 0.0
        self.silence_chunks = 0
        self.in_speech = False
        self.last_partial_t = 0.0
        # pré-roulage : ~0,3 s d'audio avant le début de parole, réinjectés au
        # démarrage du segment (sinon la première syllabe était coupée -> STT
        # hallucine sur des mots tronqués type « Over » au lieu de « Ouvre »)
        self.preroll: deque[np.ndarray] = deque(maxlen=10)

    def feed(self, chunk: np.ndarray, p: float):
        """Ajoute un chunk VADé. Retourne (segment|None, partial|None)."""
        segment = None
        partial = None
        now = time.time()

        if p >= self.th_on:
            if not self.in_speech:
                # début de parole : on réinjecte le pré-roulage
                for c in self.preroll:
                    self.speech.append(c.copy())
                    self.speech_s += c.size / 16000.0
                self.in_speech = True
            self.silence_chunks = 0
            self.speech.append(chunk.copy())
            self.speech_s += chunk.size / 16000.0
            # fenêtre partielle toutes les ~2 s pour un futur mode "agit pendant la parole"
            if self.speech_s >= 2.0 and now - self.last_partial_t > 2.0:
                self.last_partial_t = now
                partial = self.tail_window(4.0)
        elif self.in_speech and p >= self.th_off:
            self.silence_chunks = 0
            self.speech.append(chunk.copy())
            self.speech_s += chunk.size / 16000.0
        elif self.in_speech:
            self.silence_chunks += 1
            self.speech.append(chunk.copy())
            self.speech_s += chunk.size / 16000.0
            if self.silence_chunks * SAMPLES_PER_CHUNK / 16000.0 >= self.silence_s:
                segment = self.close()
        elif p < self.th_off:
            self.silence_chunks = 0

        self.preroll.append(chunk.copy())

        if self.in_speech and self.speech_s >= self.max_s:
            segment = self.close()

        return segment, partial

    def tail_window(self, seconds: float) -> np.ndarray:
        """Les N dernières secondes de la parole en cours (pour transcription partielle)."""
        n_chunks = int(seconds * 16000 / SAMPLES_PER_CHUNK)
        chunks = list(self.speech)[-n_chunks:]
        return np.concatenate(chunks) if chunks else np.zeros(0, np.float32)

    def close(self):
        """Ferme le segment en cours ; le retourne s'il est assez long."""
        buf = np.concatenate(self.speech) if self.speech else np.zeros(0, np.float32)
        dur = self.speech_s
        self.speech.clear()
        self.speech_s = 0.0
        self.silence_chunks = 0
        self.in_speech = False
        self.last_partial_t = 0.0
        if dur >= self.min_speech_s:
            return buf
        return None

    @property
    def is_speaking(self) -> bool:
        return self.in_speech
