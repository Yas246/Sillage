"""Précharge le modèle d'embedding + vecteurs du catalogue, puis teste la
recherche sémantique sur une série de requêtes (propres et abîmées)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import json

import appsearch

RACINE = Path(__file__).resolve().parent.parent
print("catalogue apps :", len(json.loads((RACINE / "docs" / "apps-installees.json").read_text(encoding="utf-8"))["apps"]))

print("chargement du modèle d'embedding (1re fois : téléchargement ~470 Mo)…")
t0 = time.time()
import appsearch as A
A._charger()
A._modele()  # force le téléchargement du modèle maintenant
A._charger()  # encode + cache les vecteurs du catalogue
print(f"prêt en {time.time()-t0:.1f}s ; vecteurs : {A._etat['vecteurs'].shape}")

REQUETES = [
    ("obs", 0.72), ("OBS Studio", 0.72),
    ("gestionnaire des tâches", 0.5),
    ("paramètres windows", 0.6),
    ("terminal", 0.5),
    ("obz studio", 0.5),          # STT abîmé
    ("gestionnère de tâches", 0.5),  # STT abîmé
    ("spotify", 0.72),
    ("steam", 0.6),
    ("amour plastique", 0.0),     # pas une app : doit rester bas
]

for q, seuil in REQUETES:
    résultats = A.recherche(q, topk=2)
    if résultats:
        (a1, s1) = résultats[0]
        a2 = résultats[1] if len(résultats) > 1 else ("", 0.0)
        verdict = "LANCER" if s1 >= 0.72 else ("supposer" if s1 >= 0.5 else "refuser")
        print(f"« {q:26s} » -> {verdict:8s} {s1:.2f} « {a1['nom']} »   | 2e : {s2[1]:.2f} « {a2[0].get('nom','')} »" if False else
              f"« {q:26s} » -> {verdict:8s} {s1:.2f} « {a1['nom']} »")
    else:
        print(f"« {q} » -> aucun résultat")
