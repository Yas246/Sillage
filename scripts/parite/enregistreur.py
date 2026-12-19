"""Capture les corps de requête que l'agent Python enverrait à llama-server,
sans serveur : Agent._chat est remplacé le temps de l'appel. Lecture seule
sur src/ (aucun fichier de src/ n'est modifié)."""
import copy
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RACINE / "src"))

import agent as agent_mod  # noqa: E402


def _nom_schema(schema: dict) -> str:
    """Identifie le schéma parmi les 4 schémas connus de agent.py."""
    for nom, ref in (
        ("commande", agent_mod.SCHEMA_COMMANDE),
        ("navigation", agent_mod.SCHEMA_NAVIGATION),
        ("navigation_sans_regler", agent_mod.SCHEMA_NAVIGATION_SANS_REGLER),
        ("cible", agent_mod.SCHEMA_CIBLE),
    ):
        if schema == ref:
            return nom
    return "inconnu"


class Enregistreur:
    def __init__(self, reponses=None):
        self.appels = []
        self.reponses = list(reponses or [])

    def __enter__(self):
        self._origine = agent_mod.Agent._chat
        enr = self

        def faux_chat(self_agent, schema, message, max_tokens, temperature=0.1, messages=None):
            base = messages if messages is not None else agent_mod.MESSAGES_BASE
            corps = {
                "messages": copy.deepcopy(base) + [{"role": "user", "content": message}],
                "temperature": temperature,
                "max_tokens": max_tokens,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "reponse", "strict": True, "schema": copy.deepcopy(schema)},
                },
            }
            enr.appels.append({
                "schema_nom": _nom_schema(schema),
                "max_tokens": max_tokens,
                "temperature": temperature,
                "corps": corps,
            })
            self_agent.tronque = False
            brut = enr.reponses.pop(0) if enr.reponses else '{"ready":false,"action":"ignore","say":""}'
            self_agent.brut = brut
            return brut

        agent_mod.Agent._chat = faux_chat
        return self

    def __exit__(self, *exc):
        agent_mod.Agent._chat = self._origine
        return False
