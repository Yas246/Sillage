"""Vérification rapide du module actions : import, normalisation, foreground check."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import actions

print("import actions : ok")
print("normaliser_touches('ENTER') =", actions.normaliser_touches("ENTER"))
print("normaliser_touches('^s')    =", actions.normaliser_touches("^s"))
print("_app_deja_au_premier_plan('spotify') =", actions._app_deja_au_premier_plan("spotify"))
