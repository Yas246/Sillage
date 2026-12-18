"""Test de la chaîne de résolution d'apps en DRY_RUN : aucun lancement réel."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import actions

actions.DRY_RUN = True

REQUETES = ["obs", "OBS Studio", "gestionnaire des tâches", "gestionnère de tâches",
            "paramètres windows", "terminal", "obz studio", "spotify", "steam",
            "amour plastique", "prétridge"]

for q in REQUETES:
    actions.LANCEMENTS.clear()
    message = actions.ouvrir_app(q)
    lancé = actions.LANCEMENTS[0] if actions.LANCEMENTS else "(rien)"
    print(f"« {q:26s} » -> {message[:72]}   [{lancé[:58]}]")
