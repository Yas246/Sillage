"""Vérifie la syntaxe de tous les .py du projet."""
import ast
from pathlib import Path

ok = True
for f in Path(__file__).resolve().parent.parent.glob("src/*.py"):
    try:
        ast.parse(f.read_text(encoding="utf-8"))
    except SyntaxError as e:
        ok = False
        print(f"ERREUR {f.name} : {e}")
print("tous les modules : syntaxe OK" if ok else "ERREURS détectées")
