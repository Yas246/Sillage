"""Debug VAD : compare mon appel ONNX brut et le OnnxWrapper du package silero-vad."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np
import soundfile as sf

RACINE = Path(__file__).resolve().parent.parent
fichier = sys.argv[1] if len(sys.argv) > 1 else str(RACINE / "tests" / "test_ouvre_notepad.mp3")

audio, sr = sf.read(fichier, dtype="float32")
if audio.ndim > 1:
    audio = audio[:, 0]
if sr != 16000:
    import soxr
    audio = soxr.resample(audio, sr, 16000)
print("stats audio : min %.3f max %.3f rms %.4f" % (audio.min(), audio.max(), np.sqrt(np.mean(audio**2))))

# 1) appel brut v5
import onnxruntime as ort
sess = ort.InferenceSession(str(RACINE / "models" / "silero_vad.onnx"), providers=["CPUExecutionProvider"])
state = np.zeros((2, 1, 128), dtype=np.float32)
probs = []
for i in range(0, len(audio) - 512 + 1, 512):
    out, state = sess.run(None, {"input": audio[i:i+512].reshape(1, 512), "state": state, "sr": np.array(16000, dtype=np.int64)})
    probs.append(float(out[0][0]))
print("brut v5 : p max %.3f, 10 dernieres probs : %s" % (max(probs), [round(p, 2) for p in probs[-10:]]))

# 2) OnnxWrapper officiel
from silero_vad import OnnxWrapper
m = OnnxWrapper(str(RACINE / "models" / "silero_vad.onnx"), force_onnx_cpu=True)
probs2 = []
for i in range(0, len(audio) - 512 + 1, 512):
    t = audio[i:i+512]
    import torch
    p = m(torch.from_numpy(t), 16000).item()
    probs2.append(p)
print("wrapper : p max %.3f, 10 dernieres probs : %s" % (max(probs2), [round(p, 2) for p in probs2[-10:]]))
