"""Capture micro pour le pipeline : 16 kHz mono, chunks de 512 échantillons.

Le périphérique est résolu par NOM (jamais par index : la numérotation change
dès qu'un casque Bluetooth se connecte ou déconnecte). Si le micro ne s'ouvre
pas en 16 kHz mono, on ouvre à son taux natif (mono puis multi-canaux) et on
rééchantillonne en flux vers 16 kHz.
"""
import queue

import numpy as np
import sounddevice as sd

SR_CIBLE = 16000
CHUNK = 512  # 32 ms à 16 kHz, calé sur Silero VAD


class MicSource:
    def __init__(self, cfg: dict):
        motif = (cfg.get("micro_nom") or "").strip()
        device, sr_native = self._resoudre_device(motif)
        infos = sd.query_devices(device)
        self.description = f"[{device}] {infos['name']}"

        self.q: queue.Queue[np.ndarray] = queue.Queue(maxsize=400)
        self._buf = np.zeros(0, dtype=np.float32)
        self._resampler = None

        max_ch = max(1, int(infos["max_input_channels"]))
        # ordre d'essai : 16k mono -> taux natif mono -> taux natif multi-canaux
        essais = [(SR_CIBLE, 1), (int(infos["default_samplerate"]), 1), (int(infos["default_samplerate"]), max_ch)]
        erreur = None
        for sr, ch in essais:
            try:
                self.stream = sd.InputStream(
                    samplerate=sr,
                    blocksize=CHUNK if sr == SR_CIBLE else 0,
                    dtype="float32",
                    channels=ch,
                    device=device,
                    callback=self._callback,
                )
                self.sr_reel = sr
                erreur = None
                break
            except sd.PortAudioError as e:
                erreur = e
        if erreur is not None:
            raise erreur
        if self.sr_reel != SR_CIBLE:
            import soxr
            self._resampler = soxr.ResampleStream(self.sr_reel, SR_CIBLE, 1, dtype="float32")
            self.description += f" @{self.sr_reel} Hz -> 16 kHz"

    def _callback(self, indata, frames, time_info, status):
        x = indata[:, 0].copy()  # mono : première voie
        if self._resampler is not None:
            x = self._resampler.resample_chunk(x)
        if x.size == 0:
            return
        self._buf = np.concatenate([self._buf, x])
        while self._buf.size >= CHUNK:
            morceau = self._buf[:CHUNK]
            self._buf = self._buf[CHUNK:]
            try:
                self.q.put_nowait(morceau)
            except queue.Full:
                try:
                    self.q.get_nowait()
                except queue.Empty:
                    pass
                self.q.put_nowait(morceau)

    def start(self):
        self.stream.start()

    def stop(self):
        self.stream.stop()
        self.stream.close()

    def lire_chunk(self, timeout: float | None = None) -> np.ndarray | None:
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    @staticmethod
    def _resoudre_device(motif: str) -> tuple[int, int]:
        """Trouve l'entrée par sous-chaîne de nom ; repli Intel SST puis défaut.
        Préfère un périphérique nativement à 16 kHz."""
        entrees = [(i, d) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]
        matches = []
        if motif:
            matches = [(i, d) for i, d in entrees if motif.lower() in d["name"].lower()]
        if not matches:
            matches = [(i, d) for i, d in entrees if "intel" in d["name"].lower()]
        if not matches:
            matches = entrees
        if not matches:
            raise RuntimeError("aucun périphérique d'entrée audio")
        matches.sort(key=lambda p: 0 if abs(p[1]["default_samplerate"] - 16000) < 1 else 1)
        i, d = matches[0]
        return i, int(d["default_samplerate"])

    @staticmethod
    def lister_micros() -> list[str]:
        out = []
        for i, d in enumerate(sd.query_devices()):
            if d["max_input_channels"] > 0:
                out.append(f"[{i}] {d['name']} ({d['default_samplerate']:.0f} Hz)")
        return out
