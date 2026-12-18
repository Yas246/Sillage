"""Test isolé de l'agent : decide() sans exécuter d'action.

Usage : conda run -n thoth python scripts/test_agent.py "ouvre spotify"
Nécessite llama-server déjà démarré sur le port 8317.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import json
from agent import Agent
import screen as screen_mod

CFG = json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text(encoding="utf-8"))
commande = sys.argv[1] if len(sys.argv) > 1 else "ouvre spotify"
ecran = screen_mod.screen_text(CFG.get("max_uia_nodes", 120))
agent = Agent(CFG)
t0 = time.time()
decision = agent.decide(commande, ecran)
print(f"latence: {time.time()-t0:.2f}s")
print("decision:", json.dumps(decision, ensure_ascii=False, indent=2))
