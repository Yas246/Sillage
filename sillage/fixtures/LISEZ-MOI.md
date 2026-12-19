# Fixtures de parité (générées par `scripts/parite/exporter.py` et `rejeu.py collecte`)

Ne pas modifier à la main : régénérer depuis la référence Python (tag `reference-python-2026-12-19`).

| Fichier | Entrées | Rôle |
|---|---|---|
| `requetes.json` | 448 (224 dictées × 2 contextes) | Corps JSON exacts envoyés à `llama-server` |
| `ancrage.json` | 64 cas + 8 ordre | Sorties réelles de `ancrer` et `ordre_dictée` |
| `fonctions.json` | 4 688 cas sur 18 fonctions | Golden des fonctions pures (`stt`, `agent`, `actions`) |
| `vues.json` | 2 snapshots × 6 buts | Observations sérialisées, texte rendu et `trier_pertinents` |
| `stt_banc.json` | 274 wav (moy. 0,707 s, p95 0,978 s) | Transcriptions `ParakeetSTT.transcrire` |
| `semantique.json` | 51 requêtes apps + 30 pages | Top-3 `appsearch.recherche` et `_page_paramètres` |
| `cas_test_cerveau.json` | 142 clés uniques (288 évaluations) | Cas collectés pour `rejeu.py juge test_cerveau` |
| `cas_vues.json` | 11 clés (× 3 répétitions) | Cas collectés pour `rejeu.py juge vues` |
| `cas_banc.json` | 147 cas (101 banc + 46 aveugle) | Cas collectés pour `rejeu.py juge banc` |

**Non publiés** (propres à la machine de développement ou trop volumineux) : `requetes.json` (81 Mo), `vues.json` et `semantique.json` (tirés de captures et de l'inventaire des applications de cette machine). `requetes.json` se régénère avec `scripts/parite/exporter.py` ; les parités `vues` et `semantique` ne se rejouent que sur la machine qui possède les captures.
