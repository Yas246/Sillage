"""Banc audio français pour départager les moteurs STT (chiffres, navigation,
récit, anglais, bruit). Produit des wav mono 16 kHz dans tests/banc_fr/.

Usage : python scripts/fabrique_banc_fr.py
"""
import asyncio
import io
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr

RACINE = Path(__file__).resolve().parent.parent
SORTIE = RACINE / "tests" / "banc_fr"
SORTIE.mkdir(parents=True, exist_ok=True)

# nom : (texte exact attendu, voix)
PHRASES = {
    "nav_param_systeme": ("Ouvre les paramètres et va dans la section système.", "fr-FR-DeniseNeural"),
    "nav_param_ecran": ("Ouvre les paramètres et va dans la section écran.", "fr-FR-HenriNeural"),
    "nav_param_apps": ("Va dans les paramètres, côté applications, pour désinstaller.", "fr-FR-DeniseNeural"),
    "nav_onglet": ("Va dans l'onglet Wikipédia.", "fr-FR-HenriNeural"),
    "multi_blocnotes": ("Ouvre le bloc-notes, ouvre un nouvel onglet et note-moi ceci.", "fr-FR-DeniseNeural"),
    "tache_numero": ("Ouvre le bloc-notes et note-moi ce numéro.", "fr-FR-HenriNeural"),
    "num_telephone": ("Zéro sept soixante-six douze quarante-huit zéro trois.", "fr-FR-DeniseNeural"),
    "num_montants": ("Deux cent vingt, deux cent quinze, trois cent vingt, deux cent dix-sept, deux cent soixante-dix.",
                     "fr-FR-HenriNeural"),
    "num_montants_f": ("Deux cent vingt ou non. Deux cent quinze. Je ne sais pas, trois cent vingt.",
                       "fr-FR-DeniseNeural"),
    "cmd_ferme": ("Ferme Spotify même s'il n'est pas au premier plan.", "fr-FR-HenriNeural"),
    "cmd_musique": ("Je veux écouter Non-Stop de Drake.", "fr-FR-DeniseNeural"),
    "recit_film": ("Je pense que ce film était vraiment bien, l'histoire est un peu longue mais ça passe quand même.",
                   "fr-FR-HenriNeural"),
    "recit_telephone": ("Oui je suis en route, j'arrive dans vingt minutes, il y a beaucoup de circulation sur le pont.",
                        "fr-FR-DeniseNeural"),
    "anglais_bruit": ("Okay, two hundred feet. Two hundred twenty or not what I have, not fair. Two fifteen.",
                      "en-US-AriaNeural"),
}
# bruits synthétiques (pas de parole) : un bon moteur doit renvoyer du VIDE
BRUITS = {"bruit_blanc": "blanc", "bruit_rose": "rose", "silence": "silence"}


async def synthese(texte: str, voix: str, rate: str = "") -> np.ndarray:
    import edge_tts

    audio = bytearray()
    # rate="-10%" : la voix neurale parle trop vite pour ressembler a une dictee
    # (mesure au banc du 19/12 : « Joue Drake » entendu « Jeudrec », « Ouvre Word »
    # entendu « Overworld », des transcripts entiers vides)
    comm = edge_tts.Communicate(texte, voix, rate=rate)
    async for morceau in comm.stream():
        if morceau["type"] == "audio":
            audio += morceau["data"]
    x, sr = sf.read(io.BytesIO(bytes(audio)), dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != 16000:
        x = soxr.resample(x, sr, 16000)
    return np.concatenate([np.zeros(3200, np.float32), x, np.zeros(6400, np.float32)])


def bruit(kind: str) -> np.ndarray:
    rng = np.random.default_rng(7)
    n = 16000 * 3
    if kind == "silence":
        return (rng.standard_normal(n) * 0.0004).astype(np.float32)
    blanc = rng.standard_normal(n)
    if kind == "blanc":
        x = blanc * 0.02
    else:  # rose : 1/f
        X = np.fft.rfft(blanc)
        f = np.arange(1, len(X) + 1)
        x = np.fft.irfft(X / np.sqrt(f), n=n)
        x = x / (np.abs(x).max() + 1e-9) * 0.05
    return x.astype(np.float32)


async def main():
    for nom, (texte, voix) in PHRASES.items():
        try:
            x = await synthese(texte, voix)
        except Exception as e:
            print("ÉCHEC", nom, e)
            continue
        sf.write(SORTIE / f"{nom}.wav", x, 16000, subtype="PCM_16")
        print("ok", nom)
    for nom, kind in BRUITS.items():
        sf.write(SORTIE / f"{nom}.wav", bruit(kind), 16000, subtype="PCM_16")
        print("ok", nom)
    with open(SORTIE / "attendu.txt", "w", encoding="utf-8") as f:
        for nom, (texte, _v) in PHRASES.items():
            f.write(f"{nom}\t{texte}\n")
        for nom in BRUITS:
            f.write(f"{nom}\t\n")


if __name__ == "__main__":
    sys.exit(asyncio.run(main()) or 0)
