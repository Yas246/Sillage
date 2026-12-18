"""Rejoue au cerveau les VUES RÉELLES enregistrées dans le journal de l'agent,
sans rouvrir la moindre fenêtre (utile quand l'écran est verrouillé, ou pour
vérifier qu'un changement de prompt ne casse pas une décision déjà bonne).

Chaque vue du journal (bloc « nav vue : … nav (fin de la vue) ») est rejouée
telle quelle avec le but et le « déjà fait » de l'instant ; on imprime l'ancienne
décision (celle du journal) et la nouvelle.

Usage : python scripts/replay_vues.py <journal.log> [--bref]
"""
import ast
import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

import main as m  # noqa: E402  (charge la config)

ÉVÉNEMENT = re.compile(r"^\d\d:\d\d:\d\d ")
ÉTAPE = re.compile(r"étape \d+/\d+ navigate (\{.*?\}) → ", re.S)
ACTION = re.compile(r"^nav action brut=(.*?) \([\d.]+s, écran [\d.]+s\) fait=(\[.*\])$", re.S)


def extraire(texte: str) -> list:
    """[(but, fait, vue, ancienne_décision_brute)] dans l'ordre du journal."""
    cas, vues_en_cours, buts = [], [], []
    lignes = texte.splitlines()
    i = 0
    while i < len(lignes):
        ligne = lignes[i]
        if ligne.endswith("nav vue :"):
            corps = []
            i += 1
            while i < len(lignes) and lignes[i] != "nav (fin de la vue)":
                corps.append(lignes[i])
                i += 1
            vues_en_cours.append(["\n".join(corps), None, None])
            continue
        sans_heure = ÉVÉNEMENT.sub("", ligne)
        a = ACTION.match(sans_heure)
        if a and vues_en_cours:
            vues_en_cours[-1][1] = a.group(1)       # décision prise sur cette vue
            try:
                vues_en_cours[-1][2] = ast.literal_eval(a.group(2))  # « déjà fait » à cet instant
            except Exception:
                vues_en_cours[-1][2] = None
        e = ÉTAPE.search(sans_heure)
        if e and vues_en_cours:
            but = "?"
            for candidat in (e.group(1), e.group(1) + "}"):
                try:
                    but = json.loads(candidat).get("goal", "?")
                    break
                except Exception:
                    continue
            for vue, ancienne, fait in vues_en_cours:
                cas.append((but, fait or [], vue, (ancienne or "").strip("'")))
            vues_en_cours = []
        i += 1
    return cas


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return
    bref = "--bref" in sys.argv
    texte = Path(args[0]).read_text(encoding="utf-8")
    cas = extraire(texte)
    serveur = m.LlamaServer(m.CFG)
    serveur.demarrer()
    agent = m.Agent(m.CFG)
    mêmes = 0
    for but, fait, vue, ancienne in cas:
        d = agent.naviguer(but, fait, vue)
        nouvelle = agent.brut
        if nouvelle == ancienne:
            mêmes += 1
        entete = f"BUT : {but} | DÉJÀ FAIT : {fait}"
        if bref:
            print(f"{entete}\n   avant : {ancienne}\n   après : {nouvelle}")
        else:
            print(f"\n=== {entete}\n{vue}\n   avant : {ancienne}\n   après : {nouvelle}")
    print(f"\n{mêmes}/{len(cas)} décisions inchangées")


if __name__ == "__main__":
    main()
