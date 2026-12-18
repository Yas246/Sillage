"""Le serveur llama accepte-t-il les formes de schéma dont le nouveau cerveau a besoin ?

1. oneOf au sommet : une branche « ready=true + vraie action », une branche
   « ready=false + ask|ignore » (le modèle ne peut plus inventer un plan en refusant).
2. plan nullable : null ou une liste de 1 à 4 étapes.

Usage : python scripts/test_grammaire.py   (laisse le serveur lancé)
"""
import json
import sys
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "src"))

CFG = json.loads((RACINE / "config.json").read_text(encoding="utf-8"))

import requests  # noqa: E402

from agent import LlamaServer  # noqa: E402

ACTIONS = ["media", "window", "show_desktop", "open_app", "focus_app", "open_url",
           "type_text", "press_keys", "navigate", "stop"]

ETAPE = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": ACTIONS},
        "args": {"type": "object"},
    },
    "required": ["action", "args"],
    "additionalProperties": False,
}

PLAN = {"type": ["array", "null"], "minItems": 1, "maxItems": 4, "items": ETAPE}

SCHEMA_ONEOF = {
    "type": "object",
    "oneOf": [
        {
            "type": "object",
            "properties": {
                "ready": {"type": "boolean", "const": True},
                "action": {"type": "string", "enum": ACTIONS},
                "args": {"type": "object"},
                "plan": PLAN,
                "wait": {"type": ["string", "null"]},
                "say": {"type": "string"},
            },
            "required": ["ready", "action", "args", "plan", "wait", "say"],
            "additionalProperties": False,
        },
        {
            "type": "object",
            "properties": {
                "ready": {"type": "boolean", "const": False},
                "action": {"type": "string", "enum": ["ask", "ignore"]},
                "say": {"type": "string"},
            },
            "required": ["ready", "action", "say"],
            "additionalProperties": False,
        },
    ],
}

SCHEMA_PLAT = {
    "type": "object",
    "properties": {
        "ready": {"type": "boolean"},
        "action": {"type": "string", "enum": ACTIONS + ["ask", "ignore"]},
        "args": {"type": "object"},
        "plan": PLAN,
        "wait": {"type": ["string", "null"]},
        "say": {"type": "string"},
    },
    "required": ["ready", "action", "args", "plan", "wait", "say"],
    "additionalProperties": False,
}

PROMPT = """Tu es le cerveau d'un agent vocal sur PC Windows. Tu réponds UNIQUEMENT un JSON.
Si la dictée est une commande claire : ready=true, action parmi media, window, show_desktop, open_app, focus_app, open_url, type_text, press_keys, navigate, stop ; plan = étapes suivantes (liste) ou null ; wait = ce qui manque à l'utilisateur pour finir (texte) ou null.
Si la commande est incomplète : ready=false, action="ask", say=la question.
Si ce n'est pas une commande pour le PC (bruit, anglais, récit, remarque) : ready=false, action="ignore", say="".
"""

CAS = [
    "Ouvre les paramètres et va dans la section système.",
    "Ouvre le bloc-notes, ouvre un nouvel onglet et note-moi ceci.",
    "Ouvre le bloc-notes et note-moi ce numéro.",
    "Va dans l'onglet Wikipédia.",
    "Ouvre",
    "Yeah.",
    "Do you have something without ground? Without ground. Oh my god. Yeah.",
    "Je pense que ce film était vraiment bien, l'histoire est un peu longue.",
    "Mets la chanson suivante.",
]


def appeler(base, schema, texte, max_tokens=320):
    corps = {
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": f"DICTÉ : « {texte} »"},
        ],
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_schema", "json_schema": {"name": "decision", "strict": True, "schema": schema}},
    }
    t0 = time.perf_counter()
    r = requests.post(f"{base}/v1/chat/completions", json=corps, timeout=120)
    dt = time.perf_counter() - t0
    if r.status_code != 200:
        return f"ERREUR {r.status_code} : {r.text[:300]}", dt, "?", 0
    d = r.json()
    choix = d["choices"][0]
    return choix["message"]["content"], dt, choix.get("finish_reason"), d.get("usage", {}).get("completion_tokens", 0)


def main():
    serveur = LlamaServer(CFG)
    serveur.demarrer()
    base = f"http://127.0.0.1:{serveur.port}"
    for nom, schema in (("ONEOF", SCHEMA_ONEOF), ("PLAT", SCHEMA_PLAT)):
        print(f"\n===== schéma {nom} =====")
        for cas in CAS:
            contenu, dt, fin, n = appeler(base, schema, cas)
            try:
                json.loads(contenu)
                valable = "json ok"
            except Exception:
                valable = "JSON INVALIDE"
            print(f" [{dt:4.2f}s {n:3d} tok fin={fin} {valable}] « {cas[:45]} »\n      -> {contenu[:330]}")


if __name__ == "__main__":
    main()
