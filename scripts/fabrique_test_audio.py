"""Fabrique des fichiers audio de test en français via edge-tts (voix neurale MS).

Usage : conda run -n thoth python scripts/fabrique_test_audio.py
Produit des .mp3 dans tests/ (whisper-cli lit le mp3 directement).
"""
import asyncio
import sys
from pathlib import Path

import edge_tts

RACINE = Path(__file__).resolve().parent.parent
TESTS = RACINE / "tests"
TESTS.mkdir(exist_ok=True)

PHRASES = {
    "test_ouvre_notepad.mp3": "Ouvre le bloc-notes.",
    "test_type_notepad.mp3": "Tape bonjour le monde.",
    "test_ouvre_spotify.mp3": "Ouvre Spotify.",
    "test_calc.mp3": "Ouvre la calculatrice.",
    "test_incomplet.mp3": "Ouvre",
    "test_ouvre_edge.mp3": "Ouvre Edge et va sur bing point com.",
}

VOIX = "fr-FR-DeniseNeural"


async def fabrique():
    for nom, texte in PHRASES.items():
        await edge_tts.Communicate(texte, VOIX).save(str(TESTS / nom))
        print("ok", nom, "<-", texte)


if __name__ == "__main__":
    sys.exit(asyncio.run(fabrique()) or 0)
