"""Recherche sémantique d'apps dans le catalogue : mini-modèle d'embedding
(MiniLM multilingue, CPU) + fuzzy en hybride, avec score de confiance.

Le LLM transmet le nom COMME ENTENDU (approximations du STT incluses) :
cette recherche retrouve l'app par le SENS, avec un score pour décider.

Modèle : sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 (~470 Mo,
~10 ms par requête CPU, embeddings normalisés -> cosinus = produit scalaire).
Repli : fuzzy pur (rapidfuzz) si le modèle ne charge pas.
"""
import json
import threading
import unicodedata
from pathlib import Path

import numpy as np

RACINE = Path(__file__).resolve().parent.parent
CATALOGUE = RACINE / "docs" / "apps-installees.json"
CACHE = RACINE / "docs" / "apps-embeddings.npz"
MODELE = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

_verrou = threading.Lock()
_etat = {"mtime": None, "apps": [], "noms": [], "vecteurs": None, "modele": None}


def sans_accents(s: str) -> str:
    n = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in n if unicodedata.category(c) != "Mn").lower().strip()


def _charger():
    mtime = CATALOGUE.stat().st_mtime
    if _etat["mtime"] == mtime and _etat["vecteurs"] is not None:
        return
    données = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    apps, noms = [], []
    vus = set()
    for a in données.get("apps", []):
        if not (a.get("exe") or a.get("appid")):
            continue
        nom = a["nom"].strip()
        clé = sans_accents(nom)
        if not clé or clé in vus or len(nom) > 60:
            continue
        vus.add(clé)
        apps.append(a)
        noms.append(sans_accents(nom))
    vecteurs = _vecteurs_en_cache(mtime, noms)
    if vecteurs is None:
        vecteurs = _encoder(noms)
        np.savez_compressed(CACHE, mtime=np.array(str(mtime)), noms=np.array(noms, dtype=object), vecteurs=vecteurs)
    _etat.update(mtime=mtime, apps=apps, noms=noms, vecteurs=vecteurs)


def _vecteurs_en_cache(mtime, noms):
    try:
        z = np.load(CACHE, allow_pickle=True)
        if str(z["mtime"]) == str(mtime) and list(z["noms"]) == noms:
            return z["vecteurs"]
    except Exception:
        pass
    return None


_verrou_modele = threading.Lock()


def _modele():
    if _etat["modele"] is None:
        with _verrou_modele:  # chargé au démarrage dans un thread, utilisé dans la boucle
            if _etat["modele"] is None:
                import torch
                from transformers import AutoModel, AutoTokenizer

                tok = AutoTokenizer.from_pretrained(MODELE)
                model = AutoModel.from_pretrained(MODELE)
                model.eval()

                def encoder(textes: list[str]) -> np.ndarray:
                    sorties = []
                    for i in range(0, len(textes), 64):
                        lot = textes[i : i + 64]
                        enc = tok(lot, padding=True, truncation=True, return_tensors="pt")
                        with torch.no_grad():
                            out = model(**enc).last_hidden_state
                        masque = enc["attention_mask"].unsqueeze(-1).float()
                        emb = (out * masque).sum(1) / masque.sum(1).clamp(min=1e-9)
                        emb = torch.nn.functional.normalize(emb, dim=1)
                        sorties.append(emb.numpy())
                    return np.concatenate(sorties, axis=0)

                _etat["encoder"] = encoder
                _etat["modele"] = True
    return _etat["encoder"]


def _encoder(textes: list[str]) -> np.ndarray:
    try:
        return _modele()(textes)
    except Exception:
        import traceback
        traceback.print_exc()  # visible dans les logs : on ne perd plus la cause
        # repli : pas d'embeddings (vecteur vide -> la recherche fera du fuzzy pur)
        return np.zeros((len(textes), 0), dtype=np.float32)


def recherche(query: str, topk: int = 3) -> list[tuple[dict, float]]:
    """Retourne [(app, score 0..1)] trié par score décroissant."""
    from rapidfuzz import fuzz

    with _verrou:
        _charger()
    clé = sans_accents(query)
    if not clé or not _etat["apps"]:
        return []
    résultats = []
    vecteurs = _etat["vecteurs"]
    qv = None
    if vecteurs is not None and vecteurs.size:
        try:
            qv = _encoder([clé])[0]
        except Exception:
            qv = None
    for i, a in enumerate(_etat["apps"]):
        nom = _etat["noms"][i]
        score_fuzzy = fuzz.ratio(clé, nom) / 100.0
        score = score_fuzzy
        if qv is not None and i < len(vecteurs):
            cos = float(np.dot(qv, vecteurs[i]))
            score = max(score, cos)
        # bonus si le query est CONTENU dans le nom (ou l'inverse) : fort signal
        if clé in nom or nom in clé:
            score = max(score, 0.85)
        résultats.append((a, min(1.0, score)))
    résultats.sort(key=lambda t: -t[1])
    return résultats[:topk]
