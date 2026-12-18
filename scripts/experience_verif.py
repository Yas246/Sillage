"""Expérience 2 (contexte propre 8192) : quelle formule de vérification le 1,7B
réussit-il ? La question nue {"atteint"} répond « true » presque toujours.

Formules testées, chacune avec ses propres exemples :
  A  nue            {atteint}                     (référence)
  B  en deux temps  cible extraite, puis comparaison courte {atteint}
  C  inversée       {reste} : reste-t-il une étape ?  (un biais « oui » est prudent ici)
  D  déterministe   comparaison cible / actif / dernier clic, sans LLM
"""
import json
import sys
import unicodedata
from pathlib import Path

import requests

RACINE = Path(__file__).resolve().parent.parent
CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))
BASE = f"http://127.0.0.1:{CFG['llama_port']}"
SYS = "Tu es le cerveau d'un agent vocal local sur un PC Windows. Tu réponds UNIQUEMENT du JSON, rien d'autre."
J = lambda d: json.dumps(d, ensure_ascii=False, separators=(",", ":"))  # noqa: E402
OBJ = lambda props: {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}  # noqa: E402
BOOL = {"type": "boolean"}

ETAT_APP = ("fenêtre « Paramètres » | actifs : « Applications » | visibles : Retour; Zone de recherche; Accueil; Applications [actif]; "
            "Applications installées; Système; Bluetooth et appareils; Paramètres avancés des applications; Comptes")
ETAT_SYS = ("fenêtre « Paramètres » | actifs : « Système » | visibles : Retour; Zone de recherche; Accueil; Système [actif]; "
            "Écran; Son; Notifications; Batterie et alimentation; Stockage; À propos")
ETAT_TUILES = "fenêtre « Personnalisation » | actifs : « Personnalisation » | visibles : Accueil; Personnalisation [actif]; Thèmes; Couleurs; Arrière-plan"
CAS = [  # (but, fait, état, cible attendue, atteint attendu)
    ("aller dans Applications installées pour désinstaller un logiciel", "clic sur « Applications »", ETAT_APP, "Applications installées", False),
    ("aller dans Applications installées", "clic sur « Applications »", ETAT_APP, "Applications installées", False),
    ("aller dans Applications installées", "clic sur « Applications installées »", ETAT_APP, "Applications installées", True),
    ("aller dans la section Système", "clic sur « Système »", ETAT_SYS, "Système", True),
    ("aller dans la section Écran", "clic sur « Système »", ETAT_SYS, "Écran", False),
    ("aller dans la section Écran", "clic sur « Écran »", ETAT_SYS, "Écran", True),
    ("aller dans la section Couleurs", "clic sur « Personnalisation »", ETAT_TUILES, "Couleurs", False),
    ("aller dans la section Son", "clic sur « Son »", ETAT_SYS, "Son", True),
]


def appeler(messages, schema, max_tokens=40):
    r = requests.post(f"{BASE}/v1/chat/completions", json={
        "messages": messages, "temperature": 0.0, "max_tokens": max_tokens,
        "response_format": {"type": "json_schema", "json_schema": {"name": "v", "strict": True, "schema": schema}},
    }, timeout=120)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def fewshot(paires):
    m = [{"role": "system", "content": SYS}]
    for u, a in paires:
        m += [{"role": "user", "content": u}, {"role": "assistant", "content": a}]
    return m


def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")
    return "".join(c if c.isalnum() else " " for c in s).strip()


EX_A = [
    ("VÉRIFICATION\nBUT : aller dans la section Son\nDÉJÀ FAIT : clic sur « Son »\nÉTAT : " + ETAT_SYS, J({"atteint": True})),
    ("VÉRIFICATION\nBUT : aller dans la section Stockage\nDÉJÀ FAIT : clic sur « Système »\nÉTAT : " + ETAT_SYS, J({"atteint": False})),
    ("VÉRIFICATION\nBUT : aller dans Thèmes\nDÉJÀ FAIT : clic sur « Personnalisation »\nÉTAT : " + ETAT_TUILES, J({"atteint": False})),
    ("VÉRIFICATION\nBUT : aller dans Thèmes\nDÉJÀ FAIT : clic sur « Thèmes »\nÉTAT : " + ETAT_TUILES, J({"atteint": True})),
]
EX_CIBLE = [
    ("BUT : aller dans la section Stockage", J({"cible": "Stockage"})),
    ("BUT : aller dans Applications par défaut pour changer le navigateur", J({"cible": "Applications par défaut"})),
    ("BUT : aller dans l'onglet Actualités", J({"cible": "Actualités"})),
    ("BUT : cliquer sur le bouton Enregistrer", J({"cible": "Enregistrer"})),
    ("BUT : taper « bonjour tout le monde »", J({"cible": "texte tapé"})),
]
EX_B = [
    ("COMPARAISON\nCIBLE : « Stockage »\nÉLÉMENT ACTIF : « Système »\nDERNIER ÉLÉMENT CLIQUÉ : « Système »", J({"atteint": False})),
    ("COMPARAISON\nCIBLE : « Thèmes »\nÉLÉMENT ACTIF : « Personnalisation »\nDERNIER ÉLÉMENT CLIQUÉ : « Thèmes »", J({"atteint": True})),
    ("COMPARAISON\nCIBLE : « Personnalisation »\nÉLÉMENT ACTIF : « Personnalisation »\nDERNIER ÉLÉMENT CLIQUÉ : « Personnalisation »", J({"atteint": True})),
    ("COMPARAISON\nCIBLE : « Son »\nÉLÉMENT ACTIF : « Système »\nDERNIER ÉLÉMENT CLIQUÉ : « Système »", J({"atteint": False})),
    ("COMPARAISON\nCIBLE : « Enregistrer »\nÉLÉMENT ACTIF : aucun\nDERNIER ÉLÉMENT CLIQUÉ : « Enregistrer »", J({"atteint": True})),
]
EX_C = [
    ("VÉRIFICATION\nBUT : aller dans la section Son\nDÉJÀ FAIT : clic sur « Son »\nÉTAT : " + ETAT_SYS, J({"reste": False})),
    ("VÉRIFICATION\nBUT : aller dans la section Stockage\nDÉJÀ FAIT : clic sur « Système »\nÉTAT : " + ETAT_SYS, J({"reste": True})),
    ("VÉRIFICATION\nBUT : aller dans Thèmes\nDÉJÀ FAIT : clic sur « Personnalisation »\nÉTAT : " + ETAT_TUILES, J({"reste": True})),
    ("VÉRIFICATION\nBUT : aller dans Thèmes\nDÉJÀ FAIT : clic sur « Thèmes »\nÉTAT : " + ETAT_TUILES, J({"reste": False})),
]


def main():
    A = fewshot(EX_A)
    B = fewshot(EX_CIBLE + EX_B)
    C = fewshot(EX_C)
    scores = {"A": 0, "B": 0, "C": 0, "D": 0}
    for but, fait, etat, cible, attendu in CAS:
        actif = etat.split("actifs : « ")[1].split(" »")[0]
        clic = fait.split("« ")[1].split(" »")[0]
        ligne = f"« {but[:44]} » / {fait[:30]} → {attendu} |"
        brut = appeler(A + [{"role": "user", "content": f"VÉRIFICATION\nBUT : {but}\nDÉJÀ FAIT : {fait}\nÉTAT : {etat}"}], OBJ({"atteint": BOOL}))
        a = json.loads(brut)["atteint"]
        c = json.loads(appeler(B + [{"role": "user", "content": f"BUT : {but}"}], OBJ({"cible": {"type": "string"}}), 30))["cible"]
        b = json.loads(appeler(B + [{"role": "user", "content": f"BUT : {but}"}, {"role": "assistant", "content": J({"cible": c})},
            {"role": "user", "content": f"COMPARAISON\nCIBLE : « {c} »\nÉLÉMENT ACTIF : « {actif} »\nDERNIER ÉLÉMENT CLIQUÉ : « {clic} »"}],
            OBJ({"atteint": BOOL})))["atteint"]
        rr = json.loads(appeler(C + [{"role": "user", "content": f"VÉRIFICATION\nBUT : {but}\nDÉJÀ FAIT : {fait}\nÉTAT : {etat}"}], OBJ({"reste": BOOL})))["reste"]
        c_not = appeler(B + [{"role": "user", "content": f"BUT : {but}"}], OBJ({"cible": {"type": "string"}}), 30)
        cible2 = json.loads(c_not)["cible"]
        d = norm(cible2) == norm(actif) or norm(cible2) == norm(clic)
        scores["A"] += a == attendu
        scores["B"] += b == attendu
        scores["C"] += (not rr) == attendu
        scores["D"] += d == attendu
        print(ligne + f" A={a} | B={b} (cible « {c} ») | C reste={rr} | D={d} (cible « {cible2} »)")
    print("scores :", scores, "sur", len(CAS))


if __name__ == "__main__":
    main()
