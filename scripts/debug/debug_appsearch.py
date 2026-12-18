"""Debug : appelle appsearch.recherche directement et montre les erreurs."""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import appsearch

try:
    résultats = appsearch.recherche("obs studio", topk=3)
    for a, s in résultats:
        print(f"{s:.2f} « {a['nom']} »")
except Exception:
    traceback.print_exc()

print("--- état interne ---")
print("mtime :", appsearch._etat["mtime"])
print("apps :", len(appsearch._etat["apps"]))
print("vecteurs :", None if appsearch._etat["vecteurs"] is None else appsearch._etat["vecteurs"].shape)
