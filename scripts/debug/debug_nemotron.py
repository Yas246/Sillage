"""Debug : appelle transcribe-cli exactement comme NemotronSTT et montre tout."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import numpy as np
import soundfile as sf

RACINE = Path(__file__).resolve().parent.parent
CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))

exe = str(Path(CFG["nemotron_exe"]).resolve())
modele = CFG["nemotron_model"]
print("exe existe :", Path(exe).is_file(), "|", exe[:60], "…")
print("modele existe :", Path(modele).is_file())

src = RACINE / "tests" / "test_ouvre_spotify.wav"
audio, sr = sf.read(str(src), dtype="float32")
pcm = np.clip(audio, -1.0, 1.0)
with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
    tmp = f.name
sf.write(tmp, pcm, sr, subtype="PCM_16")
print("wav temp :", tmp, Path(tmp).is_file())

r = subprocess.run([exe, "-m", modele, "-f", tmp], capture_output=True, text=True,
                   encoding="utf-8", errors="replace")
print("returncode :", r.returncode)
print("--- STDOUT (20 dernières) ---")
for ligne in r.stdout.splitlines()[-20:]:
    print(ligne)
print("--- STDERR ---")
print(r.stderr[:500])
