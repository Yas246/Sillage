"""Vérification rapide de l'enregistreur de requêtes."""
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "scripts" / "parite"))
sys.path.insert(0, str(RACINE / "src"))

import agent as agent_mod  # noqa: E402
from enregistreur import Enregistreur  # noqa: E402

cfg = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))
cfg["exemples_retrieval"] = False
ag = agent_mod.Agent(cfg)
with Enregistreur() as e:
    ag.decide("Baisse la luminosité", "")

assert len(e.appels) == 1, f"attendu 1 appel, obtenu {len(e.appels)}"
appel = e.appels[0]
print(f"appels={len(e.appels)} schema={appel['schema_nom']} messages={len(appel['corps']['messages'])} "
      f"taille={len(json.dumps(appel['corps'], ensure_ascii=False))}")
