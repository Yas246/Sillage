"""Silero VAD en streaming (chunks de 512 échantillons @ 16 kHz).

Voie principale : package officiel silero-vad (installé dans le site-packages
utilisateur, partagé avec le Python global 3.12). Repli : appel ONNX brut v5
du fichier models/silero_vad.onnx.
"""
import numpy as np

SAMPLES_PER_CHUNK = 512  # 32 ms à 16 kHz, exigé par Silero


class SileroVAD:
    def __init__(self, model_path: str | None = None):
        self._via_package = False
        try:
            import torch
            from silero_vad import load_silero_vad

            self._torch = torch
            self._model = load_silero_vad()
            self._model.reset_states()
            self._via_package = True
        except Exception:
            import onnxruntime as ort

            if not model_path:
                raise
            self._sess = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
            self._state = np.zeros((2, 1, 128), dtype=np.float32)

    def reset(self):
        if self._via_package:
            self._model.reset_states()
        else:
            self._state[:] = 0.0

    def prob(self, chunk_f32: np.ndarray) -> float:
        """chunk : float32 mono 16 kHz, taille exactement 512. Retourne p(parole) 0..1."""
        assert chunk_f32.dtype == np.float32 and chunk_f32.size == SAMPLES_PER_CHUNK
        if self._via_package:
            t = self._torch.from_numpy(chunk_f32)
            return float(self._model(t, 16000).item())
        out, self._state = self._sess.run(
            None,
            {
                "input": chunk_f32.reshape(1, SAMPLES_PER_CHUNK),
                "state": self._state,
                "sr": np.array(16000, dtype=np.int64),
            },
        )
        return float(out[0][0])
